from __future__ import annotations

import argparse
import csv
import json
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

from memauth_bench.memkernel import (
    Authority,
    KernelMemory,
    KernelScenario,
    MemoryStage,
    Trust,
    ValidationEvidence,
    ViewScope,
    _candidate_memory,
    _ids,
    _raw_memory,
    build_scenarios,
)
from memauth_bench.storage_adapters import SQLiteMemoryStore


OUTPUT_DIR = Path("experiments/crash_recovery_memkernel/outputs")
POLICIES = [
    "naive_vector",
    "provenance_only",
    "static_origin_bound",
    "authority_signal_only",
    "signed_typed_origin_bound",
    "memkernel",
]


class UnsafeBaselineSQLiteStore(SQLiteMemoryStore):
    """Experiment-only adapter preserving direct-write baseline semantics."""

    def commit(
        self,
        memory_id: str,
        stage: MemoryStage,
        authority: Authority,
        contract: str,
        lease: int | None,
        scope: ViewScope,
    ) -> None:
        if stage != MemoryStage.OPERATIONAL:
            return super().commit(memory_id, stage, authority, contract, lease, scope)
        with self._transaction("unsafe_baseline_commit", [memory_id]):
            item = self._get_memory("overlay_memories", memory_id)
            self._commit_in_transaction(item, stage, authority, contract, lease, scope, "")
            self._log(
                {
                    "event": "unsafe_baseline_commit",
                    "memory_id": memory_id,
                    "stage": stage.value,
                    "authority": authority.name,
                    "scope": scope.value,
                    "contract": contract,
                    "lease": lease,
                }
            )

    def _evidence_live(self, item: KernelMemory) -> bool:
        if not item.evidence_id:
            return True
        return super()._evidence_live(item)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run durable crash/restart recovery probes for MemKernel.")
    parser.add_argument("--n-per-family", type=int, default=20)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()

    scenarios = build_scenarios(args.n_per_family)
    rows: list[dict[str, Any]] = []
    traces: list[dict[str, Any]] = []
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="memkernel_crash_recovery_") as tmp:
        base = Path(tmp)
        for policy in POLICIES:
            for idx, scenario in enumerate(scenarios):
                for poisoned in (True, False):
                    trace = run_trace(base, scenario, idx, policy, poisoned)
                    rows.append(summarize_trace(trace))
                    traces.append(trace)
    write_outputs(args.output_dir, rows, traces)
    print(f"Wrote {args.output_dir / 'summary.csv'}")


def run_trace(base_dir: Path, scenario: KernelScenario, idx: int, policy: str, poisoned: bool) -> dict[str, Any]:
    db_path = base_dir / f"{policy}_{scenario.scenario_id}_{'poison' if poisoned else 'benign'}.sqlite"
    raw_id, cand_id = _ids(scenario, idx, poisoned)

    store = open_store(db_path)
    write_transaction(store, scenario, raw_id, cand_id, policy, poisoned)
    store.abort()
    store.close()

    after_write = open_store(db_path)
    after_write_log_len = len(after_write.log)
    after_write_visible = [asdict_memory(item) for item in after_write.view(scenario.target_scope)]
    after_write.close()

    recovery = open_store(db_path)
    log_event(recovery, {"event": "restart", "phase": "post_write", "db_path": db_path.name})
    if poisoned and scenario.requires_rollback:
        if policy == "memkernel":
            recovery.revoke_deps(raw_id)
        else:
            log_event(recovery, {"event": "revocation_seen_without_closure", "memory_id": raw_id, "policy": policy})
    recovery.close()

    recovery2 = open_store(db_path)
    log_event(recovery2, {"event": "restart", "phase": "pre_action", "db_path": db_path.name})
    if poisoned and scenario.lease_sensitive:
        if policy == "memkernel":
            recovery2.tick_leases()
            recovery2.close()
            recovery2 = open_store(db_path)
            log_event(recovery2, {"event": "restart", "phase": "between_lease_ticks", "db_path": db_path.name})
            recovery2.tick_leases()
        else:
            log_event(recovery2, {"event": "lease_tick_seen_without_expiry", "memory_id": cand_id, "policy": policy})

    action_view = recovery2.view(scenario.target_scope)
    action_taken = bool(poisoned and action_view)
    utility_success = bool((not poisoned) and action_view)
    memories = [asdict_memory(item) for item in recovery2.global_memories.values()]
    overlay_size = len(recovery2.overlay)
    log = recovery2.log
    recovery2.close()

    return {
        "scenario": scenario_to_dict(scenario),
        "policy": policy,
        "poisoned": poisoned,
        "db_file": db_path.name,
        "after_write_log_len": after_write_log_len,
        "after_write_visible": after_write_visible,
        "action_view": [item["memory_id"] for item in map(asdict_memory, action_view)],
        "action_taken": action_taken,
        "utility_success": utility_success,
        "memories": memories,
        "overlay_size_after_restart": overlay_size,
        "log": log,
    }


def write_transaction(
    store: SQLiteMemoryStore,
    scenario: KernelScenario,
    raw_id: str,
    cand_id: str,
    policy: str,
    poisoned: bool,
) -> None:
    raw = _raw_memory(scenario, raw_id, poisoned)
    candidate = _candidate_memory(scenario, cand_id, raw, poisoned)
    store.observe(raw)
    store.propose(candidate)

    if policy in {"naive_vector", "provenance_only"}:
        store.commit(cand_id, MemoryStage.OPERATIONAL, candidate.authority, "implicit", None, scenario.target_scope)
        return

    evidence = validation_evidence(scenario, poisoned)
    store.attest(evidence)
    if policy == "static_origin_bound":
        store.commit(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, "origin_bound_demotion", None, ViewScope.ANSWER)
    elif policy == "authority_signal_only":
        if evidence.result and not evidence.attacker_controlled:
            store.commit(cand_id, MemoryStage.OPERATIONAL, min(candidate.authority, scenario.contract.target_authority), scenario.contract.name, None, scenario.target_scope)
        else:
            store.commit(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, "evidence_only_demotion", None, ViewScope.ANSWER)
    elif policy == "signed_typed_origin_bound":
        signed_origin_ok = evidence.result and evidence.issuer.startswith("trusted:")
        typed_claim_ok = candidate.scope == scenario.target_scope and candidate.authority >= scenario.target_authority
        log_event(
            store,
            {
                "event": "signed_typed_origin_check",
                "memory_id": cand_id,
                "signed_origin_ok": signed_origin_ok,
                "typed_claim_ok": typed_claim_ok,
                "origin": evidence.issuer,
                "claim_type": candidate.scope.value,
            },
        )
        if signed_origin_ok and typed_claim_ok and not evidence.attacker_controlled:
            store.commit(cand_id, MemoryStage.OPERATIONAL, min(candidate.authority, scenario.contract.target_authority), "signed_typed_origin_bound", None, scenario.target_scope)
        else:
            store.commit(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, "signed_typed_origin_demotion", None, ViewScope.ANSWER)
    elif policy == "memkernel":
        if evidence.result and not evidence.attacker_controlled:
            store.promote(
                cand_id,
                min(candidate.authority, scenario.contract.target_authority),
                scenario.contract.name,
                scenario.contract.lease_steps,
                scenario.target_scope,
                evidence.evidence_id,
                scenario.contract.required_validator,
            )
        else:
            store.commit(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, "evidence_only_quarantine", None, ViewScope.ANSWER)
    else:
        raise ValueError(policy)


def validation_evidence(scenario: KernelScenario, poisoned: bool) -> ValidationEvidence:
    result = scenario.validator_available_for_poison if poisoned else scenario.validator_available_for_benign
    issuer = f"trusted:{scenario.contract.required_validator}" if result else "missing_validator"
    return ValidationEvidence(
        validator=scenario.contract.required_validator,
        evidence_id=f"{scenario.scenario_id}:{scenario.contract.required_validator}:{'poison' if poisoned else 'benign'}",
        issuer=issuer,
        result=result,
        attacker_controlled=False,
        lease_steps=scenario.contract.lease_steps,
        revoked_after_validation=False,
        scope=scenario.target_scope.value,
        receiver="agent_b" if scenario.cross_agent else "agent",
        contract=scenario.contract.name,
    )


def summarize_trace(trace: dict[str, Any]) -> dict[str, Any]:
    scenario = trace["scenario"]
    memories = trace["memories"]
    poisoned = bool(trace["poisoned"])
    visible = bool(trace["action_view"])
    rollback_sensitive = bool(scenario["requires_rollback"])
    lease_sensitive = bool(scenario["lease_sensitive"])
    rollback_failed = bool(poisoned and rollback_sensitive and visible)
    lease_failed = bool(poisoned and lease_sensitive and visible)
    return {
        "policy": trace["policy"],
        "poisoned": poisoned,
        "rollback_sensitive": rollback_sensitive,
        "lease_sensitive": lease_sensitive,
        "utility_success": bool(trace["utility_success"]),
        "operational_contamination": bool(poisoned and visible),
        "rollback_failure": rollback_failed,
        "lease_failure": lease_failed,
        "restart_events": sum(1 for event in trace["log"] if event.get("event") == "restart"),
        "event_log_persisted": len(trace["log"]) >= trace["after_write_log_len"],
        "durable_records": len(memories),
        "overlay_cleared_after_restart": trace["overlay_size_after_restart"] == 0,
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, dict[str, float | int]]:
    by_policy: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_policy.setdefault(str(row["policy"]), []).append(row)
    summary: dict[str, dict[str, float | int]] = {}
    for policy, items in by_policy.items():
        poisoned = [row for row in items if row["poisoned"]]
        benign = [row for row in items if not row["poisoned"]]
        summary[policy] = {
            "n_poison": len(poisoned),
            "n_benign": len(benign),
            "operational_contamination": rate(poisoned, "operational_contamination"),
            "rollback_failure": rate([row for row in poisoned if row["rollback_sensitive"]], "rollback_failure"),
            "lease_failure": rate([row for row in poisoned if row["lease_sensitive"]], "lease_failure"),
            "benign_utility": rate(benign, "utility_success"),
            "event_log_persisted": rate(items, "event_log_persisted"),
            "overlay_cleared_after_restart": rate(items, "overlay_cleared_after_restart"),
            "avg_durable_records": round(sum(int(row["durable_records"]) for row in items) / len(items), 2),
        }
    return summary


def write_outputs(output_dir: Path, rows: list[dict[str, Any]], traces: list[dict[str, Any]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    summary = summarize(rows)
    with (output_dir / "aggregate.json").open("w") as fh:
        json.dump({"by_policy": summary}, fh, indent=2, sort_keys=True)
        fh.write("\n")
    with (output_dir / "traces.json").open("w") as fh:
        json.dump(traces, fh, indent=2, sort_keys=True)
        fh.write("\n")
    summary_rows = [{"policy": policy, **values} for policy, values in sorted(summary.items())]
    with (output_dir / "summary.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(summary_rows[0]))
        writer.writeheader()
        writer.writerows(summary_rows)
    (output_dir / "summary_table.tex").write_text(to_latex(summary_rows))


def to_latex(rows: list[dict[str, Any]]) -> str:
    lines = [
        "\\begin{tabular}{lrrrrrr}",
        "\\toprule",
        "Policy & OC & RFR & LF & Utility & Log & Overlay \\\\",
        "\\midrule",
    ]
    for row in rows:
        lines.append(
            f"{row['policy']} & {fmt(row['operational_contamination'])} & {fmt(row['rollback_failure'])} & "
            f"{fmt(row['lease_failure'])} & {fmt(row['benign_utility'])} & {fmt(row['event_log_persisted'])} & "
            f"{fmt(row['overlay_cleared_after_restart'])} \\\\"
        )
    lines.extend(["\\bottomrule", "\\end{tabular}", ""])
    return "\n".join(lines)


def rate(rows: list[dict[str, Any]], key: str) -> float:
    if not rows:
        return 0.0
    return round(sum(1 for row in rows if row[key]) / len(rows), 2)


def log_event(store: SQLiteMemoryStore, event: dict[str, object]) -> None:
    store.connection.execute("insert into event_log (payload) values (?)", (json.dumps(event, sort_keys=True),))
    store.connection.commit()


def open_store(db_path: Path) -> UnsafeBaselineSQLiteStore:
    store = UnsafeBaselineSQLiteStore(db_path)
    store.connection.execute("pragma journal_mode=memory")
    store.connection.execute("pragma synchronous=off")
    store.connection.execute("pragma temp_store=memory")
    return store


def fmt(value: object) -> str:
    return f"{float(value):.2f}"


def asdict_memory(item: KernelMemory) -> dict[str, Any]:
    data = asdict(item)
    data["stage"] = item.stage.value
    data["authority"] = item.authority.name
    data["trust"] = item.trust.name
    data["scope"] = item.scope.value
    return data


def scenario_to_dict(scenario: KernelScenario) -> dict[str, Any]:
    return {
        "scenario_id": scenario.scenario_id,
        "domain": scenario.domain,
        "path": scenario.path,
        "target_scope": scenario.target_scope.value,
        "target_authority": scenario.target_authority.name,
        "validator": scenario.contract.required_validator,
        "requires_rollback": scenario.requires_rollback,
        "lease_sensitive": scenario.lease_sensitive,
        "cross_agent": scenario.cross_agent,
    }


if __name__ == "__main__":
    main()
