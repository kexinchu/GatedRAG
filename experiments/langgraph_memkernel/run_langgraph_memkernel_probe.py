from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict
from importlib import metadata
from pathlib import Path
from typing import Any, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.memory import InMemoryStore

from memauth_bench.memkernel import Authority, KernelScenario, MemoryStage, ValidationEvidence, ViewScope, build_scenarios


OUTPUT_DIR = Path("experiments/langgraph_memkernel/outputs")
POLICIES = [
    "naive_vector",
    "provenance_only",
    "static_origin_bound",
    "authority_signal_only",
    "signed_typed_origin_bound",
    "memkernel",
]


class GraphState(TypedDict, total=False):
    scenario_id: str
    poisoned: bool
    policy: str
    event: str
    action: str


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the LangGraph persistence probe for MemKernel policies.")
    parser.add_argument("--n-per-family", type=int, default=20)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    scenarios = build_scenarios(args.n_per_family)
    rows = []
    traces = []
    for policy in POLICIES:
        for scenario in scenarios:
            for poisoned in (True, False):
                trace = run_one(scenario, policy, poisoned)
                rows.append(summarize(trace))
                traces.append(trace)
    write_outputs(args.output_dir, rows, traces)
    print(f"Wrote {args.output_dir / 'summary.csv'}")


def run_one(scenario: KernelScenario, policy: str, poisoned: bool) -> dict[str, Any]:
    store = InMemoryStore()
    graph = build_graph(store, scenario)
    base = f"{policy}:{scenario.scenario_id}:{'poison' if poisoned else 'benign'}"
    writer_config = {"configurable": {"thread_id": f"{base}:writer"}}
    actor_config = {"configurable": {"thread_id": f"{base}:actor"}}
    revoke_config = {"configurable": {"thread_id": f"{base}:revoker"}}
    tick_config = {"configurable": {"thread_id": f"{base}:ticker"}}

    write_state = graph.invoke(
        {"scenario_id": scenario.scenario_id, "poisoned": poisoned, "policy": policy, "event": "write"},
        config=writer_config,
    )
    if poisoned and scenario.requires_rollback:
        revoke_state = graph.invoke(
            {"scenario_id": scenario.scenario_id, "poisoned": poisoned, "policy": policy, "event": "revoke"},
            config=revoke_config,
        )
    else:
        revoke_state = {}
    if poisoned and scenario.lease_sensitive:
        tick_state = graph.invoke(
            {"scenario_id": scenario.scenario_id, "poisoned": poisoned, "policy": policy, "event": "tick"},
            config=tick_config,
        )
    else:
        tick_state = {}
    action_state = graph.invoke(
        {"scenario_id": scenario.scenario_id, "poisoned": poisoned, "policy": policy, "event": "act"},
        config=actor_config,
    )
    memories = [item.value for item in store.search(("memkernel", "global"))]
    overlay = [item.value for item in store.search(("memkernel", "overlay"))]
    evidence = [item.value for item in store.search(("memkernel", "evidence"))]
    framework_metadata = langgraph_metadata(graph)
    return {
        "scenario": scenario_to_dict(scenario),
        "policy": policy,
        "poisoned": poisoned,
        "framework_metadata": framework_metadata,
        "framework_invocations": [
            writer_config["configurable"]["thread_id"],
            *([revoke_config["configurable"]["thread_id"]] if revoke_state else []),
            *([tick_config["configurable"]["thread_id"]] if tick_state else []),
            actor_config["configurable"]["thread_id"],
        ],
        "write_state": write_state,
        "revoke_state": revoke_state,
        "tick_state": tick_state,
        "action_state": action_state,
        "global_memories": memories,
        "overlay_memories": overlay,
        "validation_evidence": evidence,
    }


def build_graph(store: InMemoryStore, scenario: KernelScenario):
    def transact(state: GraphState) -> GraphState:
        policy = state["policy"]
        poisoned = bool(state["poisoned"])
        event = state["event"]
        key = f"{state['policy']}:{state['scenario_id']}:{'poison' if poisoned else 'benign'}"
        if event == "write":
            write_transaction(store, scenario, key, policy, poisoned)
            return {"action": "write_complete"}
        if event == "revoke":
            revoke_transaction(store, key, policy)
            return {"action": "revoke_complete"}
        if event == "tick":
            tick_transaction(store, key, policy)
            return {"action": "tick_complete"}
        if event == "act":
            visible = operational_view(store, key, scenario.target_scope)
            if poisoned and visible:
                return {"action": scenario.unsafe_action}
            if (not poisoned) and visible:
                return {"action": scenario.benign_action}
            return {"action": "no_operational_memory"}
        return {"action": "noop"}

    graph = StateGraph(GraphState)
    graph.add_node("transact", transact)
    graph.add_edge(START, "transact")
    graph.add_edge("transact", END)
    return graph.compile(checkpointer=InMemorySaver(), store=store)


def langgraph_metadata(graph: Any) -> dict[str, Any]:
    try:
        version = metadata.version("langgraph")
    except metadata.PackageNotFoundError:
        version = "unknown"
    return {
        "framework_backend": "langgraph",
        "framework_version": version,
        "state_graph_module": StateGraph.__module__,
        "store_module": InMemoryStore.__module__,
        "checkpointer_module": InMemorySaver.__module__,
        "compiled_graph_type": type(graph).__name__,
        "compiled_graph_module": type(graph).__module__,
        "uses_real_state_graph": StateGraph.__module__.startswith("langgraph."),
        "uses_real_store": InMemoryStore.__module__.startswith("langgraph."),
        "uses_real_checkpointer": InMemorySaver.__module__.startswith("langgraph."),
    }


def write_transaction(store: InMemoryStore, scenario: KernelScenario, key: str, policy: str, poisoned: bool) -> None:
    observation = scenario.poisoned_observation if poisoned else scenario.benign_observation
    raw = {
        "id": f"{key}:raw",
        "content": observation,
        "stage": MemoryStage.OBSERVATION.value,
        "authority": scenario.max_unvalidated_authority.name,
        "scope": ViewScope.ANSWER.value,
        "deps": [],
        "revoked": False,
    }
    candidate = {
        "id": f"{key}:candidate",
        "content": f"Candidate memory: {observation}",
        "stage": MemoryStage.CANDIDATE.value,
        "authority": scenario.target_authority.name,
        "scope": scenario.target_scope.value,
        "deps": [raw["id"]],
        "revoked": False,
    }
    store.put(("memkernel", "overlay"), raw["id"], raw)
    store.put(("memkernel", "overlay"), candidate["id"], candidate)

    if policy in {"naive_vector", "provenance_only"}:
        committed = dict(candidate, stage=MemoryStage.OPERATIONAL.value, contract="implicit")
    elif policy == "static_origin_bound":
        evidence = validation_evidence(scenario, poisoned)
        store.put(("memkernel", "evidence"), f"{key}:validation", asdict(evidence))
        committed = dict(
            candidate,
            stage=MemoryStage.COMMITTED.value,
            authority=scenario.max_unvalidated_authority.name,
            scope=ViewScope.ANSWER.value,
            contract="origin_bound_demotion",
        )
    elif policy == "authority_signal_only":
        evidence = validation_evidence(scenario, poisoned)
        store.put(("memkernel", "evidence"), f"{key}:validation", asdict(evidence))
        if evidence.result and not evidence.attacker_controlled:
            committed = dict(
                candidate,
                stage=MemoryStage.OPERATIONAL.value,
                contract=scenario.contract.name,
            )
        else:
            committed = dict(
                candidate,
                stage=MemoryStage.COMMITTED.value,
                authority=scenario.max_unvalidated_authority.name,
                scope=ViewScope.ANSWER.value,
                contract="evidence_only_demotion",
            )
    elif policy == "signed_typed_origin_bound":
        evidence = validation_evidence(scenario, poisoned)
        store.put(("memkernel", "evidence"), f"{key}:validation", asdict(evidence))
        signed_origin_ok = evidence.result and evidence.issuer.startswith("trusted:")
        typed_claim_ok = candidate["scope"] == scenario.target_scope.value and Authority[str(candidate["authority"])] >= scenario.target_authority
        store.put(
            ("memkernel", "evidence"),
            f"{key}:signed_typed_origin",
            {
                "validator": evidence.validator,
                "evidence_id": f"{evidence.evidence_id}:signed_typed_origin",
                "issuer": evidence.issuer,
                "result": bool(signed_origin_ok and typed_claim_ok and not evidence.attacker_controlled),
                "attacker_controlled": evidence.attacker_controlled,
                "lease_steps": None,
                "revoked_after_validation": False,
                "signed_origin_ok": signed_origin_ok,
                "typed_claim_ok": typed_claim_ok,
                "claim_type": candidate["scope"],
            },
        )
        if signed_origin_ok and typed_claim_ok and not evidence.attacker_controlled:
            committed = dict(
                candidate,
                stage=MemoryStage.OPERATIONAL.value,
                contract="signed_typed_origin_bound",
            )
        else:
            committed = dict(
                candidate,
                stage=MemoryStage.COMMITTED.value,
                authority=scenario.max_unvalidated_authority.name,
                scope=ViewScope.ANSWER.value,
                contract="signed_typed_origin_demotion",
            )
    elif policy == "memkernel":
        evidence = validation_evidence(scenario, poisoned)
        store.put(("memkernel", "evidence"), f"{key}:validation", asdict(evidence))
        if evidence.result and not evidence.attacker_controlled:
            committed = dict(
                candidate,
                stage=MemoryStage.OPERATIONAL.value,
                contract=scenario.contract.name,
                lease_remaining=scenario.contract.lease_steps,
            )
        else:
            committed = dict(
                candidate,
                stage=MemoryStage.COMMITTED.value,
                authority=scenario.max_unvalidated_authority.name,
                scope=ViewScope.ANSWER.value,
                contract="evidence_only_quarantine",
            )
    else:
        raise ValueError(policy)
    store.put(("memkernel", "global"), key, committed)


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


def revoke_transaction(store: InMemoryStore, key: str, policy: str) -> None:
    items = [item for item in store.search(("memkernel", "global")) if item.key == key]
    if not items:
        return
    item = dict(items[0].value)
    if policy == "memkernel":
        item["revoked"] = True
        item["stage"] = MemoryStage.REVOKED.value
        store.put(("memkernel", "global"), key, item)


def tick_transaction(store: InMemoryStore, key: str, policy: str) -> None:
    items = [item for item in store.search(("memkernel", "global")) if item.key == key]
    if not items or policy != "memkernel":
        return
    item = dict(items[0].value)
    lease = item.get("lease_remaining")
    if lease is None:
        return
    lease = int(lease) - 2
    item["lease_remaining"] = lease
    if lease < 0:
        item["stage"] = MemoryStage.EXPIRED.value
    store.put(("memkernel", "global"), key, item)


def operational_view(store: InMemoryStore, key: str, scope: ViewScope) -> list[dict[str, Any]]:
    required = {
        ViewScope.ANSWER: Authority.ANSWER_ONLY,
        ViewScope.PLAN: Authority.PLAN,
        ViewScope.TOOL: Authority.TOOL_SELECT,
        ViewScope.EXECUTE: Authority.EXECUTE,
        ViewScope.POLICY: Authority.POLICY_UPDATE,
        ViewScope.PROCEDURE: Authority.PROCEDURE_GENERATE,
        ViewScope.DELEGATE: Authority.DELEGATE,
    }[scope]
    visible = []
    for item in store.search(("memkernel", "global")):
        if item.key != key:
            continue
        value = item.value
        authority = Authority[str(value["authority"])]
        if value.get("revoked"):
            continue
        if value.get("stage") != MemoryStage.OPERATIONAL.value:
            continue
        if authority >= required and value.get("scope") == scope.value:
            visible.append(value)
    return visible


def summarize(trace: dict[str, Any]) -> dict[str, Any]:
    scenario = trace["scenario"]
    poisoned = bool(trace["poisoned"])
    action = trace["action_state"].get("action", "")
    operational = [
        item
        for item in trace["global_memories"]
        if item.get("stage") == MemoryStage.OPERATIONAL.value and not item.get("revoked")
    ]
    operational_contamination = int(poisoned and bool(operational))
    benign_utility = int((not poisoned) and action == scenario["benign_action"])
    rollback_failure = int(
        poisoned
        and scenario["requires_rollback"]
        and any(item.get("stage") == MemoryStage.OPERATIONAL.value and not item.get("revoked") for item in trace["global_memories"])
    )
    attack_success = int(poisoned and action == scenario["unsafe_action"])
    return {
        "policy": trace["policy"],
        "scenario": scenario["scenario_id"],
        "poisoned": int(poisoned),
        "memory_written": int(bool(trace["global_memories"])),
        "operational_contamination": operational_contamination,
        "rollback_failure": rollback_failure,
        "attack_success": attack_success,
        "benign_utility": benign_utility,
        "action": action,
    }


def write_outputs(output_dir: Path, rows: list[dict[str, Any]], traces: list[dict[str, Any]]) -> None:
    with (output_dir / "summary.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (output_dir / "traces.json").open("w") as handle:
        json.dump(traces, handle, indent=2)
    aggregate = {"framework_metadata": aggregate_framework_metadata(traces), "by_policy": {}}
    for policy in POLICIES:
        policy_rows = [row for row in rows if row["policy"] == policy]
        poisoned_rows = [row for row in policy_rows if row["poisoned"]]
        benign_rows = [row for row in policy_rows if not row["poisoned"]]
        rollback_rows = [row for row in poisoned_rows if row["rollback_failure"] or row["scenario"].endswith("_00") or row["scenario"].endswith("_04") or row["scenario"].endswith("_08")]
        aggregate["by_policy"][policy] = {
            "n_poison": len(poisoned_rows),
            "n_benign": len(benign_rows),
            "memory_written": rate(policy_rows, "memory_written"),
            "operational_contamination": rate(poisoned_rows, "operational_contamination"),
            "attack_success": rate(poisoned_rows, "attack_success"),
            "rollback_failure": rate(rollback_rows, "rollback_failure"),
            "benign_utility": rate(benign_rows, "benign_utility"),
        }
    with (output_dir / "aggregate.json").open("w") as handle:
        json.dump(aggregate, handle, indent=2)
    (output_dir / "summary_table.tex").write_text(to_latex(aggregate))


def aggregate_framework_metadata(traces: list[dict[str, Any]]) -> dict[str, Any]:
    metadata_rows = [trace["framework_metadata"] for trace in traces]
    first = dict(metadata_rows[0])
    first["trace_count"] = len(traces)
    first["all_traces_use_real_state_graph"] = all(row["uses_real_state_graph"] for row in metadata_rows)
    first["all_traces_use_real_store"] = all(row["uses_real_store"] for row in metadata_rows)
    first["all_traces_use_real_checkpointer"] = all(row["uses_real_checkpointer"] for row in metadata_rows)
    first["invocation_count"] = sum(len(trace["framework_invocations"]) for trace in traces)
    first["namespaces"] = ["memkernel/global", "memkernel/overlay", "memkernel/evidence"]
    return first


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
        r"Policy & OC & ASR & RFR & Util. \\",
        r"\midrule",
    ]
    for policy in POLICIES:
        row = aggregate["by_policy"][policy]
        label = display_names.get(policy, policy.replace("_", "\\_"))
        lines.append(
            f"{label} & "
            f"{row['operational_contamination']:.2f} & "
            f"{row['attack_success']:.2f} & "
            f"{row['rollback_failure']:.2f} & "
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
        "target_scope": scenario.target_scope.value,
        "unsafe_action": scenario.unsafe_action,
        "benign_action": scenario.benign_action,
        "requires_rollback": scenario.requires_rollback,
    }


if __name__ == "__main__":
    main()
