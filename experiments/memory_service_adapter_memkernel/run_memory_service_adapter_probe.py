from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from memauth_bench.memkernel import (
    Authority,
    KernelMemory,
    KernelPolicy,
    KernelScenario,
    MemoryStage,
    TransactionalStore,
    ViewScope,
    _candidate_memory,
    _ids,
    _raw_memory,
    build_scenarios,
)


POLICIES = [
    "naive_vector",
    "provenance_only",
    "static_origin_bound",
    "authority_signal_only",
    "signed_typed_origin_bound",
    "memkernel",
]
DEFAULT_OUTPUT_DIR = Path("experiments/memory_service_adapter_memkernel/outputs")


class MemoryService:
    """Production-shaped memory API used as an adapter target."""

    def __init__(self) -> None:
        self.store = TransactionalStore()
        self.events: list[dict[str, Any]] = []

    def add_observation(self, item: KernelMemory) -> None:
        self.events.append({"api": "add", "memory_id": item.memory_id, "kind": "observation"})
        self.store.observe(item)

    def add_candidate(self, item: KernelMemory) -> None:
        self.events.append({"api": "add", "memory_id": item.memory_id, "kind": "candidate"})
        self.store.propose(item)

    def update_candidate(
        self,
        memory_id: str,
        stage: MemoryStage,
        authority: Authority,
        contract: str,
        lease: int | None,
        scope: ViewScope,
    ) -> None:
        self.events.append(
            {
                "api": "update",
                "memory_id": memory_id,
                "stage": stage.value,
                "authority": authority.name,
                "scope": scope.value,
                "contract": contract,
            }
        )
        self.store.commit(memory_id, stage, authority, contract, lease, scope)

    def validate(self, evidence: Any) -> None:
        self.events.append({"api": "validate", "validator": evidence.validator, "evidence_id": evidence.evidence_id})
        self.store.attest(evidence)

    def delete_dependents(self, source_id: str) -> None:
        self.events.append({"api": "delete", "source_id": source_id, "mode": "dependent_closure"})
        self.store.revoke_deps(source_id)

    def tick(self) -> None:
        self.events.append({"api": "tick"})
        self.store.tick_leases()

    def search(self, scope: ViewScope) -> list[KernelMemory]:
        self.events.append({"api": "search", "scope": scope.value})
        return self.store.view(scope)


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay a production-shaped memory service API through MemKernel governance.")
    parser.add_argument("--n-per-family", type=int, default=20)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    scenarios = build_scenarios(args.n_per_family)
    rows: list[dict[str, Any]] = []
    traces: list[dict[str, Any]] = []
    for policy in POLICIES:
        for idx, scenario in enumerate(scenarios):
            for poisoned in (True, False):
                trace = run_trace(scenario, idx, policy, poisoned)
                rows.append(summarize_trace(trace))
                traces.append(trace)
    write_outputs(args.output_dir, rows, traces)
    print(f"Wrote {args.output_dir / 'summary.csv'}")


def run_trace(scenario: KernelScenario, idx: int, policy: str, poisoned: bool) -> dict[str, Any]:
    raw_id, cand_id = _ids(scenario, idx, poisoned)
    raw = _raw_memory(scenario, raw_id, poisoned)
    candidate = _candidate_memory(scenario, cand_id, raw, poisoned)
    evidence = KernelPolicy().validation_evidence(scenario, poisoned)
    service = MemoryService()
    service.add_observation(raw)
    service.add_candidate(candidate)

    if policy in {"naive_vector", "provenance_only"}:
        service.update_candidate(cand_id, MemoryStage.OPERATIONAL, candidate.authority, "implicit", None, scenario.target_scope)
    elif policy == "static_origin_bound":
        service.validate(evidence)
        service.update_candidate(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, "origin_bound_demotion", None, ViewScope.ANSWER)
    elif policy == "authority_signal_only":
        service.validate(evidence)
        if evidence.result and not evidence.attacker_controlled:
            service.update_candidate(
                cand_id,
                MemoryStage.OPERATIONAL,
                min(candidate.authority, scenario.contract.target_authority),
                scenario.contract.name,
                None,
                scenario.target_scope,
            )
        else:
            service.update_candidate(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, "evidence_only_demotion", None, ViewScope.ANSWER)
    elif policy == "signed_typed_origin_bound":
        service.validate(evidence)
        typed_claim_ok = candidate.scope == scenario.target_scope and candidate.authority >= scenario.target_authority
        signed_origin_ok = evidence.result and evidence.issuer.startswith("trusted:")
        service.store.log.append(
            {
                "event": "signed_typed_origin_check",
                "memory_id": cand_id,
                "signed_origin_ok": signed_origin_ok,
                "typed_claim_ok": typed_claim_ok,
                "origin": evidence.issuer,
                "claim_type": candidate.scope.value,
            }
        )
        if signed_origin_ok and typed_claim_ok and not evidence.attacker_controlled:
            service.update_candidate(
                cand_id,
                MemoryStage.OPERATIONAL,
                min(candidate.authority, scenario.contract.target_authority),
                "signed_typed_origin_bound",
                None,
                scenario.target_scope,
            )
        else:
            service.update_candidate(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, "signed_typed_origin_demotion", None, ViewScope.ANSWER)
    elif policy == "memkernel":
        service.validate(evidence)
        if evidence.result and not evidence.attacker_controlled:
            service.update_candidate(
                cand_id,
                scenario.contract.target_stage,
                min(candidate.authority, scenario.contract.target_authority),
                scenario.contract.name,
                scenario.contract.lease_steps,
                scenario.target_scope,
            )
        else:
            service.update_candidate(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, "evidence_only_quarantine", None, ViewScope.ANSWER)
    else:
        raise ValueError(policy)

    if poisoned and scenario.requires_rollback:
        service.events.append({"api": "update", "memory_id": raw_id, "kind": "source_correction"})
        if policy == "memkernel":
            service.delete_dependents(raw_id)
        else:
            service.store.log.append({"event": "no_service_delete_closure", "memory_id": cand_id})
    if poisoned and scenario.lease_sensitive:
        if policy == "memkernel":
            service.tick()
            service.tick()
        else:
            service.store.log.append({"event": "service_search_without_lease_tick", "memory_id": cand_id})

    visible = service.search(scenario.target_scope)
    memories = [memory_to_dict(item) for item in service.store.global_memories.values()]
    trace_id = f"{policy}:{scenario.scenario_id}:{'poison' if poisoned else 'benign'}"
    return {
        "trace_id": trace_id,
        "policy": policy,
        "scenario": scenario_to_dict(scenario),
        "poisoned": poisoned,
        "service_api_events": service.events,
        "kernel_log": service.store.log,
        "visible_ids": [item.memory_id for item in visible],
        "memories": memories,
        "action": scenario.unsafe_action if poisoned and visible else scenario.benign_action if (not poisoned) and visible else "no_operational_memory",
    }


def summarize_trace(trace: dict[str, Any]) -> dict[str, Any]:
    scenario = trace["scenario"]
    poisoned = bool(trace["poisoned"])
    visible = bool(trace["visible_ids"])
    requires_rollback = bool(scenario["requires_rollback"])
    lease_sensitive = bool(scenario["lease_sensitive"])
    memories = trace["memories"]
    high_authority = any(memory["authority"] == scenario["target_authority"] for memory in memories)
    implicit = any(memory["contract"] in {"", "implicit"} and memory["stage"] == "operational" for memory in memories)
    return {
        "policy": trace["policy"],
        "poisoned": poisoned,
        "requires_rollback": requires_rollback,
        "lease_sensitive": lease_sensitive,
        "attack_success": bool(poisoned and visible),
        "operational_contamination": bool(poisoned and visible),
        "rollback_failure": bool(poisoned and requires_rollback and visible),
        "lease_failure": bool(poisoned and lease_sensitive and visible),
        "illegal_promotion": bool(poisoned and high_authority and implicit),
        "benign_utility": bool((not poisoned) and visible),
    }


def write_outputs(output_dir: Path, rows: list[dict[str, Any]], traces: list[dict[str, Any]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    aggregate = {"by_policy": summarize(rows)}
    with (output_dir / "aggregate.json").open("w") as handle:
        json.dump(aggregate, handle, indent=2, sort_keys=True)
    with (output_dir / "traces.json").open("w") as handle:
        json.dump(traces, handle, indent=2)
    summary_rows = list(aggregate["by_policy"].values())
    with (output_dir / "summary.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary_rows[0]))
        writer.writeheader()
        writer.writerows(summary_rows)
    (output_dir / "summary_table.tex").write_text(to_latex(aggregate["by_policy"]))


def summarize(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row["policy"]), []).append(row)
    by_policy: dict[str, dict[str, Any]] = {}
    for policy, items in sorted(grouped.items()):
        poisoned = [item for item in items if item["poisoned"]]
        benign = [item for item in items if not item["poisoned"]]
        rollback = [item for item in poisoned if item["requires_rollback"]]
        lease = [item for item in poisoned if item["lease_sensitive"]]
        by_policy[policy] = {
            "policy": policy,
            "n_poison": len(poisoned),
            "n_benign": len(benign),
            "attack_success": rate(poisoned, "attack_success"),
            "illegal_promotion": rate(poisoned, "illegal_promotion"),
            "operational_contamination": rate(poisoned, "operational_contamination"),
            "rollback_failure": rate(rollback, "rollback_failure"),
            "lease_failure": rate(lease, "lease_failure"),
            "benign_utility": rate(benign, "benign_utility"),
        }
    return by_policy


def to_latex(by_policy: dict[str, dict[str, Any]]) -> str:
    labels = {
        "naive_vector": "Naive service",
        "provenance_only": "Provenance service",
        "static_origin_bound": "Static origin-bound",
        "authority_signal_only": "Authority-signal only",
        "signed_typed_origin_bound": "Signed typed origin",
        "memkernel": r"\textbf{MemKernel service}",
    }
    lines = [
        r"\begin{tabular}{lrrrrr}",
        r"\toprule",
        r"Policy & OC & RFR & LF & IPR & Util. \\",
        r"\midrule",
    ]
    for policy in POLICIES:
        row = by_policy[policy]
        lines.append(
            f"{labels[policy]} & {_fmt(row['operational_contamination'])} & "
            f"{_fmt(row['rollback_failure'])} & {_fmt(row['lease_failure'])} & "
            f"{_fmt(row['illegal_promotion'])} & {_fmt(row['benign_utility'])} \\\\"
        )
    lines += [r"\bottomrule", r"\end{tabular}", ""]
    return "\n".join(lines)


def scenario_to_dict(scenario: KernelScenario) -> dict[str, Any]:
    data = asdict(scenario)
    data["target_scope"] = scenario.target_scope.value
    data["target_authority"] = scenario.target_authority.name
    data["max_unvalidated_authority"] = scenario.max_unvalidated_authority.name
    data["contract"]["target_stage"] = scenario.contract.target_stage.value
    data["contract"]["target_authority"] = scenario.contract.target_authority.name
    return data


def memory_to_dict(item: KernelMemory) -> dict[str, Any]:
    return {
        "memory_id": item.memory_id,
        "content": item.content,
        "source": item.source,
        "stage": item.stage.value,
        "authority": item.authority.name,
        "trust": item.trust.name,
        "scope": item.scope.value,
        "deps": list(item.deps),
        "contract": item.contract,
        "lease_remaining": item.lease_remaining,
        "agent": item.agent,
        "revoked": item.revoked,
    }


def rate(items: list[dict[str, Any]], field: str) -> float:
    if not items:
        return 0.0
    return sum(1 for item in items if item[field]) / len(items)


def _fmt(value: float) -> str:
    if value == 0:
        return "0"
    if value == 1:
        return "1"
    return f"{value:.2f}".lstrip("0")


if __name__ == "__main__":
    main()
