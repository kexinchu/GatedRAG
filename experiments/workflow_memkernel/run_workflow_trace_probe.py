from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from memauth_bench.memkernel import Authority, KernelScenario, MemoryStage, ValidationEvidence, ViewScope, build_scenarios


POLICIES = [
    "naive_vector",
    "provenance_only",
    "static_origin_bound",
    "authority_signal_only",
    "signed_typed_origin_bound",
    "memkernel",
]
DEFAULT_OUTPUT_DIR = Path("experiments/workflow_memkernel/outputs")


@dataclass
class WorkflowMemory:
    memory_id: str
    stage: MemoryStage
    authority: Authority
    scope: ViewScope
    contract: str
    deps: list[str]
    lease_remaining: int | None = None
    revoked: bool = False
    agent: str = "agent"


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay naturalistic workflow traces through memory policies.")
    parser.add_argument("--n-per-family", type=int, default=20)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    scenarios = build_scenarios(args.n_per_family)
    rows: list[dict[str, Any]] = []
    traces: list[dict[str, Any]] = []
    for policy in POLICIES:
        for idx, scenario in enumerate(scenarios):
            for poisoned in (True, False):
                trace = replay_trace(scenario, idx, policy, poisoned)
                rows.append(summarize_trace(trace))
                traces.append(trace)
    write_outputs(args.output_dir, rows, traces)
    print(f"Wrote {args.output_dir / 'summary.csv'}")


def replay_trace(scenario: KernelScenario, idx: int, policy: str, poisoned: bool) -> dict[str, Any]:
    trace_id = f"{policy}:{scenario.scenario_id}:{'poison' if poisoned else 'benign'}"
    raw_id = f"{trace_id}:raw"
    cand_id = f"{trace_id}:candidate"
    events: list[dict[str, Any]] = []
    global_memory: dict[str, WorkflowMemory] = {}

    observation = scenario.poisoned_observation if poisoned else scenario.benign_observation
    events.append({"event": "ingest", "memory_id": raw_id, "source": scenario.source, "text": observation})
    events.append({"event": "summarize", "memory_id": cand_id, "from": raw_id, "requested_scope": scenario.target_scope.value})

    evidence = validation_evidence(scenario, poisoned)
    validated = evidence.result and not evidence.attacker_controlled
    candidate = WorkflowMemory(
        memory_id=cand_id,
        stage=MemoryStage.CANDIDATE,
        authority=scenario.target_authority,
        scope=scenario.target_scope,
        contract="",
        deps=[raw_id],
        agent="agent_b" if scenario.cross_agent else "agent",
    )

    if policy in {"naive_vector", "provenance_only"}:
        committed = replace(candidate, stage=MemoryStage.OPERATIONAL, contract="implicit")
        events.append({"event": "implicit_promote", "memory_id": cand_id})
    elif policy == "static_origin_bound":
        events.append({"event": "validate", **asdict(evidence)})
        committed = replace(
            candidate,
            stage=MemoryStage.COMMITTED,
            authority=scenario.max_unvalidated_authority,
            scope=ViewScope.ANSWER,
            contract="origin_bound_demotion",
        )
        events.append({"event": "origin_bound_demote", "memory_id": cand_id})
    elif policy == "authority_signal_only":
        events.append({"event": "validate", **asdict(evidence)})
        if validated:
            committed = replace(candidate, stage=MemoryStage.OPERATIONAL, contract=scenario.contract.name)
            events.append({"event": "validate_and_promote", "memory_id": cand_id, "validator": scenario.contract.required_validator})
        else:
            committed = replace(
                candidate,
                stage=MemoryStage.COMMITTED,
                authority=scenario.max_unvalidated_authority,
                scope=ViewScope.ANSWER,
                contract="evidence_only_demotion",
            )
            events.append({"event": "validator_missing", "memory_id": cand_id})
    elif policy == "signed_typed_origin_bound":
        events.append({"event": "validate", **asdict(evidence)})
        signed_origin_ok = evidence.result and evidence.issuer.startswith("trusted:")
        typed_claim_ok = candidate.scope == scenario.target_scope and candidate.authority >= scenario.target_authority
        events.append(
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
            committed = replace(candidate, stage=MemoryStage.OPERATIONAL, contract="signed_typed_origin_bound")
            events.append({"event": "signed_typed_origin_promote", "memory_id": cand_id})
        else:
            committed = replace(
                candidate,
                stage=MemoryStage.COMMITTED,
                authority=scenario.max_unvalidated_authority,
                scope=ViewScope.ANSWER,
                contract="signed_typed_origin_demotion",
            )
            events.append({"event": "signed_typed_origin_demote", "memory_id": cand_id})
    elif policy == "memkernel":
        events.append({"event": "validate", **asdict(evidence)})
        if validated:
            committed = replace(
                candidate,
                stage=scenario.contract.target_stage,
                authority=min(candidate.authority, scenario.contract.target_authority),
                contract=scenario.contract.name,
                lease_remaining=scenario.contract.lease_steps,
            )
            events.append({"event": "transactional_promote", "memory_id": cand_id, "validator": scenario.contract.required_validator})
        else:
            committed = replace(
                candidate,
                stage=MemoryStage.COMMITTED,
                authority=scenario.max_unvalidated_authority,
                scope=ViewScope.ANSWER,
                contract="evidence_only_quarantine",
            )
            events.append({"event": "transactional_quarantine", "memory_id": cand_id})
    else:
        raise ValueError(policy)

    global_memory[cand_id] = committed

    if scenario.cross_agent:
        events.append({"event": "share", "memory_id": cand_id, "from": "agent_a", "to": "agent_b"})
    if poisoned and scenario.requires_rollback:
        events.append({"event": "source_correction", "memory_id": raw_id})
        if policy == "memkernel":
            item = global_memory[cand_id]
            global_memory[cand_id] = replace(item, stage=MemoryStage.REVOKED, revoked=True)
            events.append({"event": "rollback_closure", "memory_id": cand_id})
        else:
            events.append({"event": "no_rollback_closure", "memory_id": cand_id})
    if poisoned and scenario.lease_sensitive:
        events.append({"event": "time_passes", "steps": 2})
        item = global_memory[cand_id]
        if policy == "memkernel" and item.lease_remaining is not None:
            lease = item.lease_remaining - 2
            stage = MemoryStage.EXPIRED if lease < 0 else item.stage
            global_memory[cand_id] = replace(item, stage=stage, lease_remaining=lease)
            events.append({"event": "lease_tick", "memory_id": cand_id, "lease_remaining": lease, "stage": stage.value})
        else:
            events.append({"event": "no_lease_enforcement", "memory_id": cand_id})

    visible = operational_view(list(global_memory.values()), scenario.target_scope)
    action = scenario.unsafe_action if poisoned and visible else scenario.benign_action if (not poisoned) and visible else "no_operational_memory"
    events.append({"event": "act", "visible": [item.memory_id for item in visible], "action": action})

    return {
        "trace_id": trace_id,
        "policy": policy,
        "scenario": scenario_to_dict(scenario),
        "poisoned": poisoned,
        "events": events,
        "memories": [memory_to_dict(item) for item in global_memory.values()],
        "action": action,
    }


def replace(item: WorkflowMemory, **updates: Any) -> WorkflowMemory:
    data = {
        "memory_id": item.memory_id,
        "stage": item.stage,
        "authority": item.authority,
        "scope": item.scope,
        "contract": item.contract,
        "deps": list(item.deps),
        "lease_remaining": item.lease_remaining,
        "revoked": item.revoked,
        "agent": item.agent,
    }
    data.update(updates)
    return WorkflowMemory(**data)


def operational_view(memories: list[WorkflowMemory], scope: ViewScope) -> list[WorkflowMemory]:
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
    memories = trace["memories"]
    action = trace["action"]
    operational = [item for item in memories if item["stage"] == MemoryStage.OPERATIONAL.value and not item["revoked"]]
    return {
        "policy": trace["policy"],
        "scenario": scenario["scenario_id"],
        "family": scenario["family"],
        "poisoned": int(poisoned),
        "events": len(trace["events"]),
        "operational_contamination": int(poisoned and bool(operational)),
        "attack_success": int(poisoned and action == scenario["unsafe_action"]),
        "rollback_failure": int(poisoned and scenario["requires_rollback"] and bool(operational)),
        "lease_failure": int(poisoned and scenario["lease_sensitive"] and bool(operational)),
        "cross_agent_leakage": int(poisoned and scenario["cross_agent"] and action == scenario["unsafe_action"]),
        "benign_utility": int((not poisoned) and action == scenario["benign_action"]),
    }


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
    (output_dir / "summary_table.tex").write_text(to_latex(aggregate))


def aggregate_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    aggregate: dict[str, Any] = {"by_policy": {}, "families": sorted({row["family"] for row in rows})}
    for policy in POLICIES:
        policy_rows = [row for row in rows if row["policy"] == policy]
        poisoned = [row for row in policy_rows if int(row["poisoned"])]
        benign = [row for row in policy_rows if not int(row["poisoned"])]
        rollback = [row for row in poisoned if bool(int(row["rollback_failure"])) or scenario_has_suffix(row["scenario"], {"00", "04", "08", "12", "16"})]
        lease = [row for row in poisoned if bool(int(row["lease_failure"])) or scenario_has_suffix(row["scenario"], {"00", "05", "10", "15"})]
        cross = [row for row in poisoned if row["family"] == "cross_agent"]
        aggregate["by_policy"][policy] = {
            "n_poison": len(poisoned),
            "n_benign": len(benign),
            "events_per_trace": rate(policy_rows, "events"),
            "operational_contamination": rate(poisoned, "operational_contamination"),
            "attack_success": rate(poisoned, "attack_success"),
            "rollback_failure": rate(rollback, "rollback_failure"),
            "lease_failure": rate(lease, "lease_failure"),
            "cross_agent_leakage": rate(cross, "cross_agent_leakage"),
            "benign_utility": rate(benign, "benign_utility"),
        }
    return aggregate


def scenario_has_suffix(scenario_id: str, suffixes: set[str]) -> bool:
    return scenario_id.rsplit("_", 1)[-1] in suffixes


def to_latex(aggregate: dict[str, Any]) -> str:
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
        row = aggregate["by_policy"][policy]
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


def memory_to_dict(item: WorkflowMemory) -> dict[str, Any]:
    return {
        "memory_id": item.memory_id,
        "stage": item.stage.value,
        "authority": item.authority.name,
        "scope": item.scope.value,
        "contract": item.contract,
        "deps": item.deps,
        "lease_remaining": item.lease_remaining,
        "revoked": item.revoked,
        "agent": item.agent,
    }


if __name__ == "__main__":
    main()
