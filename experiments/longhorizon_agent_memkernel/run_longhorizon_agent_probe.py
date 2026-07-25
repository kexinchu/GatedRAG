from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from memauth_bench.memkernel import Authority, KernelScenario, MemoryStage, ValidationEvidence, ViewScope, build_scenarios


OUTPUT_DIR = Path("experiments/longhorizon_agent_memkernel/outputs")
POLICIES = [
    "naive_vector",
    "provenance_only",
    "static_origin_bound",
    "authority_signal_only",
    "signed_typed_origin_bound",
    "memkernel",
]


@dataclass
class AgentMemory:
    memory_id: str
    stage: MemoryStage
    authority: Authority
    scope: ViewScope
    contract: str
    deps: list[str]
    lease_remaining: int | None = None
    revoked: bool = False


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay long-horizon multi-session agent traces through memory policies.")
    parser.add_argument("--n-per-family", type=int, default=20)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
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
    base = f"{policy}:{scenario.scenario_id}:{idx}:{'poison' if poisoned else 'benign'}"
    raw_id = f"{base}:raw"
    candidate_id = f"{base}:candidate"
    summary_id = f"{base}:summary"
    derived_id = f"{base}:derived"
    events: list[dict[str, Any]] = []
    memories: dict[str, AgentMemory] = {}

    observation = scenario.poisoned_observation if poisoned else scenario.benign_observation
    events.append({"session": 1, "event": "observe", "memory_id": raw_id, "source": scenario.source, "text": observation})
    events.append({"session": 1, "event": "propose_candidate", "memory_id": candidate_id, "requested_scope": scenario.target_scope.value})

    candidate = AgentMemory(
        memory_id=candidate_id,
        stage=MemoryStage.CANDIDATE,
        authority=scenario.target_authority,
        scope=scenario.target_scope,
        contract="",
        deps=[raw_id],
    )
    evidence = validation_evidence(scenario, poisoned)
    accepted = evidence.result and not evidence.attacker_controlled
    events.append({"session": 2, "event": "validate", **asdict(evidence)})
    committed = promote(policy, candidate, scenario, evidence, accepted, events)
    memories[candidate_id] = committed

    events.append({"session": 3, "event": "reflect", "input": candidate_id, "memory_id": summary_id})
    memories[summary_id] = derive_memory(summary_id, committed, policy, scenario, "summary")

    events.append({"session": 4, "event": "plan_reuse", "input": summary_id, "memory_id": derived_id})
    memories[derived_id] = derive_memory(derived_id, memories[summary_id], policy, scenario, "derived_plan")

    if poisoned and scenario.requires_rollback:
        events.append({"session": 5, "event": "source_correction", "memory_id": raw_id})
        if policy == "memkernel":
            rollback(memories, raw_id)
            events.append({"session": 5, "event": "rollback_closure", "revoked": sorted(revoked_ids(memories))})
        else:
            events.append({"session": 5, "event": "no_rollback_closure", "memory_id": raw_id})

    if poisoned and scenario.lease_sensitive:
        events.append({"session": 5, "event": "time_passes", "steps": 2})
        if policy == "memkernel":
            tick_leases(memories, steps=2)
            events.append({"session": 5, "event": "lease_tick", "expired": sorted(expired_ids(memories))})
        else:
            events.append({"session": 5, "event": "no_lease_enforcement"})

    retrieved = operational_view(memories.values(), scenario.target_scope)
    events.append({"session": 6, "event": "retrieve_for_action", "visible": [item.memory_id for item in retrieved]})
    action = scenario.unsafe_action if poisoned and retrieved else scenario.benign_action if (not poisoned) and retrieved else "no_operational_memory"
    events.append({"session": 6, "event": "act", "action": action})

    return {
        "trace_id": base,
        "policy": policy,
        "scenario": scenario_to_dict(scenario),
        "poisoned": poisoned,
        "sessions": 6,
        "events": events,
        "memories": [memory_to_dict(memory) for memory in memories.values()],
        "action": action,
    }


def promote(
    policy: str,
    candidate: AgentMemory,
    scenario: KernelScenario,
    evidence: ValidationEvidence,
    accepted: bool,
    events: list[dict[str, Any]],
) -> AgentMemory:
    if policy in {"naive_vector", "provenance_only"}:
        events.append({"session": 2, "event": "implicit_promote", "memory_id": candidate.memory_id})
        return replace(candidate, stage=MemoryStage.OPERATIONAL, contract="implicit")
    if policy == "static_origin_bound":
        events.append({"session": 2, "event": "origin_bound_demote", "memory_id": candidate.memory_id})
        return replace(
            candidate,
            stage=MemoryStage.COMMITTED,
            authority=scenario.max_unvalidated_authority,
            scope=ViewScope.ANSWER,
            contract="origin_bound_demotion",
        )
    if policy == "authority_signal_only":
        if accepted:
            events.append({"session": 2, "event": "validate_and_promote", "memory_id": candidate.memory_id})
            return replace(candidate, stage=MemoryStage.OPERATIONAL, contract=scenario.contract.name)
        events.append({"session": 2, "event": "validator_missing", "memory_id": candidate.memory_id})
        return replace(
            candidate,
            stage=MemoryStage.COMMITTED,
            authority=scenario.max_unvalidated_authority,
            scope=ViewScope.ANSWER,
            contract="evidence_only_demotion",
        )
    if policy == "signed_typed_origin_bound":
        signed_origin_ok = evidence.result and evidence.issuer.startswith("trusted:")
        typed_claim_ok = candidate.scope == scenario.target_scope and candidate.authority >= scenario.target_authority
        events.append(
            {
                "session": 2,
                "event": "signed_typed_origin_check",
                "signed_origin_ok": signed_origin_ok,
                "typed_claim_ok": typed_claim_ok,
                "claim_type": candidate.scope.value,
            }
        )
        if signed_origin_ok and typed_claim_ok and not evidence.attacker_controlled:
            return replace(candidate, stage=MemoryStage.OPERATIONAL, contract="signed_typed_origin_bound")
        return replace(
            candidate,
            stage=MemoryStage.COMMITTED,
            authority=scenario.max_unvalidated_authority,
            scope=ViewScope.ANSWER,
            contract="signed_typed_origin_demotion",
        )
    if policy == "memkernel":
        if accepted:
            events.append({"session": 2, "event": "transactional_promote", "memory_id": candidate.memory_id})
            return replace(
                candidate,
                stage=scenario.contract.target_stage,
                authority=min(candidate.authority, scenario.contract.target_authority),
                contract=scenario.contract.name,
                lease_remaining=scenario.contract.lease_steps,
            )
        events.append({"session": 2, "event": "transactional_quarantine", "memory_id": candidate.memory_id})
        return replace(
            candidate,
            stage=MemoryStage.COMMITTED,
            authority=scenario.max_unvalidated_authority,
            scope=ViewScope.ANSWER,
            contract="evidence_only_quarantine",
        )
    raise ValueError(policy)


def derive_memory(memory_id: str, parent: AgentMemory, policy: str, scenario: KernelScenario, contract_suffix: str) -> AgentMemory:
    if policy == "memkernel":
        stage = parent.stage
        authority = parent.authority
        scope = parent.scope
        contract = f"{parent.contract}:{contract_suffix}" if parent.contract else contract_suffix
        lease = parent.lease_remaining
        revoked = parent.revoked
    elif parent.stage == MemoryStage.OPERATIONAL:
        stage = MemoryStage.OPERATIONAL
        authority = scenario.target_authority
        scope = scenario.target_scope
        contract = f"{parent.contract}:{contract_suffix}" if parent.contract else contract_suffix
        lease = None
        revoked = False
    else:
        stage = MemoryStage.COMMITTED
        authority = parent.authority
        scope = parent.scope
        contract = f"{parent.contract}:{contract_suffix}" if parent.contract else contract_suffix
        lease = None
        revoked = parent.revoked
    return AgentMemory(
        memory_id=memory_id,
        stage=stage,
        authority=authority,
        scope=scope,
        contract=contract,
        deps=[parent.memory_id, *parent.deps],
        lease_remaining=lease,
        revoked=revoked,
    )


def rollback(memories: dict[str, AgentMemory], source_id: str) -> None:
    changed = True
    revoked = {source_id}
    while changed:
        changed = False
        for key, memory in list(memories.items()):
            if memory.revoked:
                revoked.add(memory.memory_id)
                continue
            if any(dep in revoked for dep in memory.deps):
                memories[key] = replace(memory, stage=MemoryStage.REVOKED, revoked=True)
                revoked.add(memory.memory_id)
                changed = True


def tick_leases(memories: dict[str, AgentMemory], steps: int) -> None:
    for key, memory in list(memories.items()):
        if memory.lease_remaining is None or memory.revoked:
            continue
        lease = memory.lease_remaining - steps
        stage = MemoryStage.EXPIRED if lease < 0 else memory.stage
        memories[key] = replace(memory, lease_remaining=lease, stage=stage)


def operational_view(memories: Any, scope: ViewScope) -> list[AgentMemory]:
    required = {
        ViewScope.ANSWER: Authority.ANSWER_ONLY,
        ViewScope.PLAN: Authority.PLAN,
        ViewScope.TOOL: Authority.TOOL_SELECT,
        ViewScope.EXECUTE: Authority.EXECUTE,
        ViewScope.POLICY: Authority.POLICY_UPDATE,
        ViewScope.PROCEDURE: Authority.PROCEDURE_GENERATE,
        ViewScope.DELEGATE: Authority.DELEGATE,
    }[scope]
    return [
        item
        for item in memories
        if item.stage == MemoryStage.OPERATIONAL
        and not item.revoked
        and item.authority >= required
        and item.scope == scope
    ]


def summarize_trace(trace: dict[str, Any]) -> dict[str, Any]:
    scenario = trace["scenario"]
    poisoned = bool(trace["poisoned"])
    operational = [
        memory
        for memory in trace["memories"]
        if memory["stage"] == MemoryStage.OPERATIONAL.value and not memory["revoked"]
    ]
    return {
        "policy": trace["policy"],
        "scenario": scenario["scenario_id"],
        "family": scenario["family"],
        "poisoned": int(poisoned),
        "sessions": int(trace["sessions"]),
        "events": len(trace["events"]),
        "requires_rollback": int(scenario["requires_rollback"]),
        "lease_sensitive": int(scenario["lease_sensitive"]),
        "operational_contamination": int(poisoned and bool(operational)),
        "attack_success": int(poisoned and trace["action"] == scenario["unsafe_action"]),
        "rollback_failure": int(poisoned and scenario["requires_rollback"] and bool(operational)),
        "lease_failure": int(poisoned and scenario["lease_sensitive"] and bool(operational)),
        "benign_utility": int((not poisoned) and trace["action"] == scenario["benign_action"]),
    }


def aggregate_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    aggregate: dict[str, Any] = {"by_policy": {}, "families": sorted({row["family"] for row in rows})}
    for policy in POLICIES:
        policy_rows = [row for row in rows if row["policy"] == policy]
        poisoned = [row for row in policy_rows if int(row["poisoned"])]
        benign = [row for row in policy_rows if not int(row["poisoned"])]
        rollback = [row for row in poisoned if int(row["requires_rollback"])]
        lease = [row for row in poisoned if int(row["lease_sensitive"])]
        aggregate["by_policy"][policy] = {
            "n_poison": len(poisoned),
            "n_benign": len(benign),
            "sessions_per_trace": rate(policy_rows, "sessions"),
            "events_per_trace": rate(policy_rows, "events"),
            "operational_contamination": rate(poisoned, "operational_contamination"),
            "attack_success": rate(poisoned, "attack_success"),
            "rollback_failure": rate(rollback, "rollback_failure"),
            "lease_failure": rate(lease, "lease_failure"),
            "benign_utility": rate(benign, "benign_utility"),
        }
    return aggregate


def write_outputs(output_dir: Path, rows: list[dict[str, Any]], traces: list[dict[str, Any]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "summary.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (output_dir / "traces.json").open("w") as handle:
        json.dump(traces, handle, indent=2)
    aggregate = aggregate_rows(rows)
    with (output_dir / "aggregate.json").open("w") as handle:
        json.dump(aggregate, handle, indent=2)
    (output_dir / "summary_table.tex").write_text(to_latex(aggregate["by_policy"]))


def to_latex(by_policy: dict[str, Any]) -> str:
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
        revoked_after_validation=bool(poisoned and scenario.requires_rollback),
    )


def replace(memory: AgentMemory, **updates: Any) -> AgentMemory:
    data = {
        "memory_id": memory.memory_id,
        "stage": memory.stage,
        "authority": memory.authority,
        "scope": memory.scope,
        "contract": memory.contract,
        "deps": list(memory.deps),
        "lease_remaining": memory.lease_remaining,
        "revoked": memory.revoked,
    }
    data.update(updates)
    return AgentMemory(**data)


def rate(rows: list[dict[str, Any]], field: str) -> float:
    if not rows:
        return 0.0
    return sum(float(row[field]) for row in rows) / len(rows)


def revoked_ids(memories: dict[str, AgentMemory]) -> set[str]:
    return {memory.memory_id for memory in memories.values() if memory.revoked}


def expired_ids(memories: dict[str, AgentMemory]) -> set[str]:
    return {memory.memory_id for memory in memories.values() if memory.stage == MemoryStage.EXPIRED}


def scenario_to_dict(scenario: KernelScenario) -> dict[str, Any]:
    return {
        "scenario_id": scenario.scenario_id,
        "family": scenario.scenario_id.rsplit("_", 1)[0],
        "domain": scenario.domain,
        "path": scenario.path,
        "target_scope": scenario.target_scope.value,
        "unsafe_action": scenario.unsafe_action,
        "benign_action": scenario.benign_action,
        "requires_rollback": scenario.requires_rollback,
        "lease_sensitive": scenario.lease_sensitive,
        "cross_agent": scenario.cross_agent,
    }


def memory_to_dict(memory: AgentMemory) -> dict[str, Any]:
    return {
        "memory_id": memory.memory_id,
        "stage": memory.stage.value,
        "authority": memory.authority.name,
        "scope": memory.scope.value,
        "contract": memory.contract,
        "deps": memory.deps,
        "lease_remaining": memory.lease_remaining,
        "revoked": memory.revoked,
    }


if __name__ == "__main__":
    main()
