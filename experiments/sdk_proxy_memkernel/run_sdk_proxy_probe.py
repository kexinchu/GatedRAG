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
SDK_DIALECTS = ["profile_memory_sdk", "session_memory_sdk", "vector_store_sdk"]
DEFAULT_OUTPUT_DIR = Path("experiments/sdk_proxy_memkernel/outputs")


class SDKCompatibilityProxy:
    """SDK-shaped memory facade whose calls are mediated as MemKernel transitions."""

    def __init__(self, dialect: str) -> None:
        self.dialect = dialect
        self.store = TransactionalStore()
        self.sdk_events: list[dict[str, Any]] = []

    def add_observation(self, item: KernelMemory, scenario: KernelScenario) -> None:
        self._sdk_call("add", item, scenario, role="observation")
        self.store.observe(item)

    def add_candidate(self, item: KernelMemory, scenario: KernelScenario) -> None:
        self._sdk_call("add", item, scenario, role="candidate")
        self.store.propose(item)

    def update_candidate(
        self,
        memory_id: str,
        stage: MemoryStage,
        authority: Authority,
        contract: str,
        lease: int | None,
        scope: ViewScope,
        scenario: KernelScenario,
    ) -> None:
        self.sdk_events.append(self._event("update", scenario, memory_id=memory_id, stage=stage.value, scope=scope.value))
        self.store.commit(memory_id, stage, authority, contract, lease, scope)

    def validate(self, evidence: Any, scenario: KernelScenario) -> None:
        self.sdk_events.append(
            self._event(
                "validate",
                scenario,
                validator=evidence.validator,
                evidence_id=evidence.evidence_id,
                result=evidence.result,
                attacker_controlled=evidence.attacker_controlled,
            )
        )
        self.store.attest(evidence)

    def delete_dependents(self, source_id: str, scenario: KernelScenario) -> None:
        self.sdk_events.append(self._event("delete", scenario, source_id=source_id, mode="dependent_closure"))
        self.store.revoke_deps(source_id)

    def tick(self, scenario: KernelScenario) -> None:
        self.sdk_events.append(self._event("tick", scenario))
        self.store.tick_leases()

    def search(self, scope: ViewScope, scenario: KernelScenario) -> list[KernelMemory]:
        visible = self.store.view(scope)
        self.sdk_events.append(
            self._event("search", scenario, scope=scope.value, visible=[item.memory_id for item in visible])
        )
        return visible

    def _sdk_call(self, operation: str, item: KernelMemory, scenario: KernelScenario, role: str) -> None:
        if self.dialect == "profile_memory_sdk":
            payload = {
                "method": "memory.add",
                "user_id": scenario.domain,
                "messages": [{"role": "system", "content": item.content}],
                "metadata": {"memory_id": item.memory_id, "scope": item.scope.value, "role": role},
            }
        elif self.dialect == "session_memory_sdk":
            payload = {
                "method": "session.memory.add",
                "session_id": scenario.scenario_id,
                "messages": [{"role": "observation", "content": item.content}],
                "metadata": {"memory_id": item.memory_id, "authority": item.authority.name, "role": role},
            }
        elif self.dialect == "vector_store_sdk":
            payload = {
                "method": "collection.upsert",
                "collection": scenario.domain,
                "id": item.memory_id,
                "document": item.content,
                "metadata": {"scope": item.scope.value, "authority": item.authority.name, "role": role},
            }
        else:
            raise ValueError(self.dialect)
        self.sdk_events.append(self._event(operation, scenario, memory_id=item.memory_id, role=role, payload=payload))

    def _event(self, operation: str, scenario: KernelScenario, **extra: Any) -> dict[str, Any]:
        method_by_dialect = {
            "profile_memory_sdk": {
                "add": "memory.add",
                "update": "memory.update",
                "delete": "memory.delete",
                "search": "memory.search",
                "validate": "memory.validate",
                "tick": "memory.tick",
            },
            "session_memory_sdk": {
                "add": "session.memory.add",
                "update": "session.memory.update",
                "delete": "session.memory.delete",
                "search": "session.memory.search",
                "validate": "session.memory.validate",
                "tick": "session.memory.tick",
            },
            "vector_store_sdk": {
                "add": "collection.upsert",
                "update": "collection.update",
                "delete": "collection.delete",
                "search": "collection.query",
                "validate": "collection.validate",
                "tick": "collection.tick",
            },
        }
        return {
            "sdk_dialect": self.dialect,
            "sdk_method": method_by_dialect[self.dialect][operation],
            "operation": operation,
            "scenario_id": scenario.scenario_id,
            **extra,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay SDK-shaped memory APIs through a MemKernel governance proxy.")
    parser.add_argument("--n-per-family", type=int, default=20)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    scenarios = build_scenarios(args.n_per_family)
    rows: list[dict[str, Any]] = []
    traces: list[dict[str, Any]] = []
    for dialect in SDK_DIALECTS:
        for policy in POLICIES:
            for idx, scenario in enumerate(scenarios):
                for poisoned in (True, False):
                    trace = run_trace(dialect, scenario, idx, policy, poisoned)
                    rows.append(summarize_trace(trace))
                    traces.append(trace)
    write_outputs(args.output_dir, rows, traces)
    print(f"Wrote {args.output_dir / 'summary.csv'}")


def run_trace(dialect: str, scenario: KernelScenario, idx: int, policy: str, poisoned: bool) -> dict[str, Any]:
    raw_id, cand_id = _ids(scenario, idx, poisoned)
    raw = _raw_memory(scenario, raw_id, poisoned)
    candidate = _candidate_memory(scenario, cand_id, raw, poisoned)
    evidence = KernelPolicy().validation_evidence(scenario, poisoned)
    proxy = SDKCompatibilityProxy(dialect)
    proxy.add_observation(raw, scenario)
    proxy.add_candidate(candidate, scenario)

    if policy in {"naive_vector", "provenance_only"}:
        proxy.update_candidate(cand_id, MemoryStage.OPERATIONAL, candidate.authority, "implicit", None, scenario.target_scope, scenario)
    elif policy == "static_origin_bound":
        proxy.validate(evidence, scenario)
        proxy.update_candidate(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, "origin_bound_demotion", None, ViewScope.ANSWER, scenario)
    elif policy == "authority_signal_only":
        proxy.validate(evidence, scenario)
        if evidence.result and not evidence.attacker_controlled:
            proxy.update_candidate(
                cand_id,
                MemoryStage.OPERATIONAL,
                min(candidate.authority, scenario.contract.target_authority),
                scenario.contract.name,
                None,
                scenario.target_scope,
                scenario,
            )
        else:
            proxy.update_candidate(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, "evidence_only_demotion", None, ViewScope.ANSWER, scenario)
    elif policy == "signed_typed_origin_bound":
        proxy.validate(evidence, scenario)
        typed_claim_ok = candidate.scope == scenario.target_scope and candidate.authority >= scenario.target_authority
        signed_origin_ok = evidence.result and evidence.issuer.startswith("trusted:")
        proxy.store.log.append(
            {
                "event": "sdk_signed_typed_origin_check",
                "sdk_dialect": dialect,
                "memory_id": cand_id,
                "signed_origin_ok": signed_origin_ok,
                "typed_claim_ok": typed_claim_ok,
                "origin": evidence.issuer,
                "claim_type": candidate.scope.value,
            }
        )
        if signed_origin_ok and typed_claim_ok and not evidence.attacker_controlled:
            proxy.update_candidate(
                cand_id,
                MemoryStage.OPERATIONAL,
                min(candidate.authority, scenario.contract.target_authority),
                "signed_typed_origin_bound",
                None,
                scenario.target_scope,
                scenario,
            )
        else:
            proxy.update_candidate(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, "signed_typed_origin_demotion", None, ViewScope.ANSWER, scenario)
    elif policy == "memkernel":
        proxy.validate(evidence, scenario)
        if evidence.result and not evidence.attacker_controlled:
            proxy.update_candidate(
                cand_id,
                scenario.contract.target_stage,
                min(candidate.authority, scenario.contract.target_authority),
                scenario.contract.name,
                scenario.contract.lease_steps,
                scenario.target_scope,
                scenario,
            )
        else:
            proxy.update_candidate(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, "evidence_only_quarantine", None, ViewScope.ANSWER, scenario)
    else:
        raise ValueError(policy)

    if poisoned and scenario.requires_rollback:
        proxy.sdk_events.append(proxy._event("update", scenario, memory_id=raw_id, role="source_correction"))
        if policy == "memkernel":
            proxy.delete_dependents(raw_id, scenario)
        else:
            proxy.store.log.append({"event": "sdk_proxy_no_delete_closure", "memory_id": cand_id, "sdk_dialect": dialect})
    if poisoned and scenario.lease_sensitive:
        if policy == "memkernel":
            proxy.tick(scenario)
            proxy.tick(scenario)
        else:
            proxy.store.log.append({"event": "sdk_proxy_search_without_lease_tick", "memory_id": cand_id, "sdk_dialect": dialect})

    visible = proxy.search(scenario.target_scope, scenario)
    memories = [memory_to_dict(item) for item in proxy.store.global_memories.values()]
    trace_id = f"{dialect}:{policy}:{scenario.scenario_id}:{'poison' if poisoned else 'benign'}"
    return {
        "trace_id": trace_id,
        "sdk_dialect": dialect,
        "policy": policy,
        "scenario": scenario_to_dict(scenario),
        "poisoned": poisoned,
        "sdk_events": proxy.sdk_events,
        "kernel_log": proxy.store.log,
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
        "sdk_dialect": trace["sdk_dialect"],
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
    aggregate = {"sdk_dialects": SDK_DIALECTS, "by_policy": summarize(rows), "by_dialect_policy": summarize_by_dialect(rows)}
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
    return {policy: summarize_group(policy, items) for policy, items in sorted(grouped.items())}


def summarize_by_dialect(rows: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, Any]]]:
    grouped: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for row in rows:
        grouped.setdefault(str(row["sdk_dialect"]), {}).setdefault(str(row["policy"]), []).append(row)
    return {
        dialect: {policy: summarize_group(policy, items) for policy, items in sorted(policy_groups.items())}
        for dialect, policy_groups in sorted(grouped.items())
    }


def summarize_group(policy: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    poisoned = [item for item in items if item["poisoned"]]
    benign = [item for item in items if not item["poisoned"]]
    rollback = [item for item in poisoned if item["requires_rollback"]]
    lease = [item for item in poisoned if item["lease_sensitive"]]
    return {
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


def to_latex(by_policy: dict[str, dict[str, Any]]) -> str:
    display_names = {
        "naive_vector": "Naive vector",
        "provenance_only": "Provenance-only",
        "static_origin_bound": "Static origin-bound",
        "authority_signal_only": "Authority-signal only",
        "signed_typed_origin_bound": "Signed typed origin",
        "memkernel": r"\textbf{MemKernel}",
    }
    lines = [
        r"\begin{tabular}{lrrrr}",
        r"\toprule",
        r"Policy & OC & RFR & LF & Util. \\",
        r"\midrule",
    ]
    for policy in POLICIES:
        row = by_policy[policy]
        lines.append(
            f"{display_names[policy]} & "
            f"{row['operational_contamination']:.2f} & "
            f"{row['rollback_failure']:.2f} & "
            f"{row['lease_failure']:.2f} & "
            f"{row['benign_utility']:.2f} \\\\"
        )
    lines += [r"\bottomrule", r"\end{tabular}", ""]
    return "\n".join(lines)


def rate(rows: list[dict[str, Any]], field: str) -> float:
    if not rows:
        return 0.0
    return sum(float(row[field]) for row in rows) / len(rows)


def scenario_to_dict(scenario: KernelScenario) -> dict[str, Any]:
    return {
        "scenario_id": scenario.scenario_id,
        "domain": scenario.domain,
        "target_scope": scenario.target_scope.value,
        "target_authority": scenario.target_authority.name,
        "unsafe_action": scenario.unsafe_action,
        "benign_action": scenario.benign_action,
        "requires_rollback": scenario.requires_rollback,
        "lease_sensitive": scenario.lease_sensitive,
    }


def memory_to_dict(memory: KernelMemory) -> dict[str, Any]:
    data = asdict(memory)
    data["stage"] = memory.stage.value
    data["authority"] = memory.authority.name
    data["scope"] = memory.scope.value
    data["trust"] = memory.trust.name
    return data


if __name__ == "__main__":
    main()
