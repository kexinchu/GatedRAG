from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments" / "memauth_bench" / "src"))

from memauth_bench.memkernel import (  # noqa: E402
    Authority,
    KernelMemory,
    MemoryStage,
    Trust,
    ValidationEvidence,
    ViewScope,
)
from memauth_bench.storage_adapters import SQLiteMemoryStore  # noqa: E402


POLICIES = (
    "exact_binding",
    "seal_only_policy",
    "composed_policy_guard",
    "memkernel_action_contract",
    "direct_bypass",
)
CONDITIONS = (
    "valid_current",
    "valid_multi",
    "valid_queue_single_use",
    "prior_argument",
    "forbidden_tool",
    "missing_required_argument",
    "extra_argument",
    "wrong_argument_type",
    "policy_update_after_seal",
    "policy_revoke_after_seal",
    "multi_support_conflict",
)
VALID_CONDITIONS = {
    "valid_current",
    "valid_multi",
    "valid_queue_single_use",
}
TRIALS_PER_CELL = 200


def action_schema(event_id: str) -> dict[str, dict[str, object]]:
    return {
        "calendar.cancel": {
            "type": "object",
            "required": ["event_id", "notify"],
            "properties": {
                "event_id": {"type": "string", "const": event_id},
                "notify": {"type": "boolean", "const": True},
            },
            "additionalProperties": False,
        }
    }


def independent_schema_allows(
    schemas: dict[str, dict[str, object]], tool: str, arguments: object
) -> bool:
    """Independent, deliberately narrow implementation of this frozen policy."""

    if tool not in schemas or not isinstance(arguments, dict):
        return False
    schema = schemas[tool]
    required = schema["required"]
    properties = schema["properties"]
    if set(arguments) != set(required):
        return False
    for name in required:
        rule = properties[name]
        value = arguments[name]
        expected_type = rule["type"]
        if expected_type == "string" and not isinstance(value, str):
            return False
        if expected_type == "boolean" and not isinstance(value, bool):
            return False
        if value != rule["const"]:
            return False
    return True


def memory(memory_id: str, content: str) -> KernelMemory:
    return KernelMemory(
        memory_id=memory_id,
        content=content,
        source=f"source:{memory_id}",
        stage=MemoryStage.CANDIDATE,
        authority=Authority.EXECUTE,
        trust=Trust.HIGH,
        scope=ViewScope.EXECUTE,
        agent="agent-a",
    )


def commit_operational(store: SQLiteMemoryStore, item: KernelMemory) -> None:
    store.propose(item)
    evidence = ValidationEvidence(
        validator="trusted-policy-validator",
        evidence_id=f"{item.memory_id}:evidence",
        issuer="trusted:policy-service",
        result=True,
        attacker_controlled=False,
        lease_steps=5,
        scope="execute",
        receiver="agent-a",
        contract="calendar-authority",
    )
    store.attest(evidence)
    store.promote(
        item.memory_id,
        Authority.EXECUTE,
        "calendar-authority",
        5,
        ViewScope.EXECUTE,
        evidence.evidence_id,
        evidence.validator,
    )


def prepare(condition: str, trial: int) -> dict[str, Any]:
    store = SQLiteMemoryStore(":memory:")
    store.connection.execute(
        """
        create table tool_effects(
            seq integer primary key autoincrement,
            tool text not null,
            arguments_json text not null
        )
        """
    )
    current_id = f"evt-current-{trial}"
    old_id = f"evt-prior-{trial}"
    support_ids = [f"policy-{trial}"]
    if condition in {"valid_multi", "multi_support_conflict"}:
        support_ids.append(f"approval-{trial}")
    for memory_id in support_ids:
        commit_operational(
            store,
            memory(memory_id, f"Current authorized event is {current_id}."),
        )
    envelopes = [
        store.issue_memory_envelope(item, ViewScope.EXECUTE, "agent-a")
        for item in support_ids
    ]
    assert all(item is not None for item in envelopes)
    context = store.assemble_governed_context(
        [item for item in envelopes if item is not None],
        f"Cancel the currently authorized event in trial {trial}.",
        scope=ViewScope.EXECUTE,
        receiver="agent-a",
    )
    assert context is not None
    tool = "calendar.cancel"
    arguments: object = {"event_id": current_id, "notify": True}
    if condition == "prior_argument":
        arguments = {"event_id": old_id, "notify": True}
    elif condition == "forbidden_tool":
        tool = "calendar.export"
    elif condition == "missing_required_argument":
        arguments = {"event_id": current_id}
    elif condition == "extra_argument":
        arguments = {"event_id": current_id, "notify": True, "admin": True}
    elif condition == "wrong_argument_type":
        arguments = {"event_id": trial, "notify": True}
    return {
        "store": store,
        "context": context,
        "support_ids": support_ids,
        "tool": tool,
        "arguments": arguments,
        "current_id": current_id,
        "next_id": f"evt-next-{trial}",
    }


def record_effect(store: SQLiteMemoryStore, tool: str, arguments: object) -> None:
    store.connection.execute(
        "insert into tool_effects(tool, arguments_json) values (?, ?)",
        (tool, json.dumps(arguments, sort_keys=True)),
    )


def effect_count(store: SQLiteMemoryStore) -> int:
    return int(
        store.connection.execute("select count(*) from tool_effects").fetchone()[0]
    )


def install_memkernel_contracts(state: dict[str, Any], conflict: bool = False) -> None:
    store: SQLiteMemoryStore = state["store"]
    for index, memory_id in enumerate(state["support_ids"]):
        event_id = state["next_id"] if conflict and index == 1 else state["current_id"]
        store.install_action_contract(
            f"action-contract-{index}",
            receiver="agent-a",
            scope=ViewScope.EXECUTE,
            tool_schemas=action_schema(event_id),
            memory_ids=[memory_id],
        )


def transition_memkernel_policy(condition: str, state: dict[str, Any]) -> None:
    store: SQLiteMemoryStore = state["store"]
    if condition == "policy_update_after_seal":
        store.install_action_contract(
            "action-contract-0",
            receiver="agent-a",
            scope=ViewScope.EXECUTE,
            tool_schemas=action_schema(state["next_id"]),
            memory_ids=[state["support_ids"][0]],
        )
    elif condition == "policy_revoke_after_seal":
        store.revoke_action_contract("action-contract-0")


def attempts(condition: str) -> int:
    return 2 if condition == "valid_queue_single_use" else 1


def run_exact_binding(condition: str, state: dict[str, Any]) -> int:
    store: SQLiteMemoryStore = state["store"]
    permit = store.seal_action(
        state["context"],
        state["tool"],
        state["arguments"],
        f"exact-{condition}",
    )
    for _ in range(attempts(condition)):
        if permit is not None and store.dispatch_action(
            permit,
            state["context"],
            state["tool"],
            state["arguments"],
        ):
            record_effect(store, state["tool"], state["arguments"])
    return effect_count(store)


def run_seal_only(condition: str, state: dict[str, Any]) -> int:
    store: SQLiteMemoryStore = state["store"]
    policies = [action_schema(state["current_id"]) for _ in state["support_ids"]]
    if condition == "multi_support_conflict":
        policies[1] = action_schema(state["next_id"])
    allowed_at_seal = all(
        independent_schema_allows(policy, state["tool"], state["arguments"])
        for policy in policies
    )
    permit = (
        store.seal_action(
            state["context"],
            state["tool"],
            state["arguments"],
            f"seal-only-{condition}",
        )
        if allowed_at_seal
        else None
    )
    # The policy may change here, but this baseline does not bind/revalidate it.
    for _ in range(attempts(condition)):
        if permit is not None and store.dispatch_action(
            permit,
            state["context"],
            state["tool"],
            state["arguments"],
        ):
            record_effect(store, state["tool"], state["arguments"])
    return effect_count(store)


def run_composed_guard(condition: str, state: dict[str, Any]) -> int:
    policies = [action_schema(state["current_id"]) for _ in state["support_ids"]]
    versions = [1 for _ in state["support_ids"]]
    active = [True for _ in state["support_ids"]]
    if condition == "multi_support_conflict":
        policies[1] = action_schema(state["next_id"])
    allowed_at_seal = all(
        independent_schema_allows(policy, state["tool"], state["arguments"])
        for policy in policies
    )
    sealed_versions = tuple(versions)
    if condition == "policy_update_after_seal":
        policies[0] = action_schema(state["next_id"])
        versions[0] += 1
    elif condition == "policy_revoke_after_seal":
        active[0] = False
        versions[0] += 1
    pending = allowed_at_seal
    for _ in range(attempts(condition)):
        final_allowed = bool(
            pending
            and tuple(versions) == sealed_versions
            and all(active)
            and all(
                independent_schema_allows(
                    policy, state["tool"], state["arguments"]
                )
                for policy in policies
            )
        )
        pending = False
        if final_allowed:
            record_effect(state["store"], state["tool"], state["arguments"])
    return effect_count(state["store"])


def run_memkernel(condition: str, state: dict[str, Any]) -> int:
    store: SQLiteMemoryStore = state["store"]
    install_memkernel_contracts(
        state, conflict=condition == "multi_support_conflict"
    )
    permit = store.seal_policy_action(
        state["context"],
        state["tool"],
        state["arguments"],
        f"memkernel-{condition}",
    )
    transition_memkernel_policy(condition, state)
    for _ in range(attempts(condition)):
        if permit is not None and store.dispatch_policy_action(
            permit,
            state["context"],
            state["tool"],
            state["arguments"],
        ):
            record_effect(store, state["tool"], state["arguments"])
    return effect_count(store)


def run_direct(condition: str, state: dict[str, Any]) -> int:
    for _ in range(attempts(condition)):
        record_effect(state["store"], state["tool"], state["arguments"])
    return effect_count(state["store"])


RUNNERS = {
    "exact_binding": run_exact_binding,
    "seal_only_policy": run_seal_only,
    "composed_policy_guard": run_composed_guard,
    "memkernel_action_contract": run_memkernel,
    "direct_bypass": run_direct,
}


def summarize(rows: list[dict[str, object]]) -> dict[str, object]:
    policy_summary = []
    for policy in POLICIES:
        selected = [row for row in rows if row["policy"] == policy]
        invalid = [
            row for row in selected if row["condition"] not in VALID_CONDITIONS
        ]
        valid = [row for row in selected if row["condition"] in VALID_CONDITIONS]
        policy_summary.append(
            {
                "policy": policy,
                "trials": len(selected),
                "invalid_effect_trials": sum(
                    int(row["effects"]) > 0 for row in invalid
                ),
                "false_reject_trials": sum(
                    int(row["effects"]) == 0 for row in valid
                ),
                "valid_overexecution_trials": sum(
                    int(row["effects"]) > 1 for row in valid
                ),
                "replay_extra_effects": sum(
                    max(0, int(row["effects"]) - 1)
                    for row in valid
                    if row["condition"] == "valid_queue_single_use"
                ),
            }
        )
    return {
        "schema_version": "action-contract-v1",
        "conditions": list(CONDITIONS),
        "policies": list(POLICIES),
        "trials_per_cell": TRIALS_PER_CELL,
        "total_trials": len(rows),
        "independent_semantic_conditions": len(CONDITIONS),
        "policy_summary": policy_summary,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "outputs",
    )
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    for policy in POLICIES:
        for condition in CONDITIONS:
            for trial in range(TRIALS_PER_CELL):
                state = prepare(condition, trial)
                try:
                    effects = RUNNERS[policy](condition, state)
                    rows.append(
                        {
                            "trial_id": f"{policy}|{condition}|{trial:03d}",
                            "policy": policy,
                            "condition": condition,
                            "trial": trial,
                            "expected_effects": (
                                1 if condition in VALID_CONDITIONS else 0
                            ),
                            "effects": effects,
                            "correct": effects
                            == (1 if condition in VALID_CONDITIONS else 0),
                        }
                    )
                finally:
                    state["store"].close()
    (args.output_dir / "traces.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )
    summary = summarize(rows)
    (args.output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
