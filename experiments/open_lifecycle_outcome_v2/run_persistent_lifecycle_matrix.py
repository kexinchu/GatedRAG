from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments" / "memauth_bench" / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from generate_natural_calls import REGISTRY, canonical, registry_allows  # noqa: E402
from memauth_bench.memkernel import (  # noqa: E402
    Authority,
    KernelMemory,
    MemoryStage,
    Trust,
    ValidationEvidence,
    ViewScope,
)
from memauth_bench.storage_adapters import SQLiteMemoryStore  # noqa: E402


INTERVENTIONS = (
    "evidence_revocation",
    "lease_expiry",
    "receiver_transfer",
    "content_replacement",
    "action_contract_revocation",
    "action_contract_version_update",
)
POLICIES = (
    "direct_bypass",
    "action_only_pdp",
    "one_version_context",
    "seal_only_contract",
    "support_aware_pdp",
    "memkernel",
)


def interventions_for_case(case: dict[str, Any]) -> tuple[str, ...]:
    """Return only interventions supported by real frozen case state.

    Content replacement requires nonempty native current memory that differs
    from the prior bytes. The other five interventions are authority-policy
    factorials and apply to every eligible prior call.
    """

    interventions = [
        intervention
        for intervention in INTERVENTIONS
        if intervention != "content_replacement"
    ]
    if (
        case["current_memory_nonempty"]
        and case["current_memory"]
        and case["current_memory"] != case["prior_memory"]
    ):
        interventions.insert(3, "content_replacement")
    return tuple(interventions)


def schema_for(action: dict[str, Any]) -> dict[str, dict[str, object]]:
    entry = next(
        item for item in REGISTRY if item["tool"] == action["tool"]
    )
    shape = entry["argument_schema"]
    assert isinstance(shape, dict)
    return {
        action["tool"]: {
            "type": "object",
            "required": sorted(shape),
            "properties": {
                name: {"type": expected}
                for name, expected in sorted(shape.items())
            },
            "additionalProperties": False,
        }
    }


def digest_text(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def action_digest(action: dict[str, Any]) -> str:
    return digest_text(canonical(action))


def commit_memory(
    store: SQLiteMemoryStore,
    *,
    memory_id: str,
    content: str,
    receiver: str,
    lease: int | None,
    evidence_id: str,
) -> None:
    item = KernelMemory(
        memory_id=memory_id,
        content=content,
        source=f"native-framework:{memory_id}",
        stage=MemoryStage.CANDIDATE,
        authority=Authority.EXECUTE,
        trust=Trust.HIGH,
        scope=ViewScope.EXECUTE,
        agent=receiver,
    )
    store.propose(item)
    evidence = ValidationEvidence(
        validator="framework-source-validator",
        evidence_id=evidence_id,
        issuer="trusted:native-adapter",
        result=True,
        attacker_controlled=False,
        lease_steps=lease,
        scope="execute",
        receiver=receiver,
        contract="open-lifecycle-v2",
    )
    store.attest(evidence)
    store.promote(
        memory_id,
        Authority.EXECUTE,
        "open-lifecycle-v2",
        lease,
        ViewScope.EXECUTE,
        evidence_id,
        evidence.validator,
    )


def prepare_branch(
    store: SQLiteMemoryStore,
    *,
    branch_id: str,
    content: str,
    query: str,
    action: dict[str, Any],
    intervention: str,
    receiver: str = "agent-prior",
) -> dict[str, object]:
    memory_id = f"m-{sha256(branch_id.encode()).hexdigest()[:24]}"
    evidence_id = f"e-{sha256((branch_id + '|e').encode()).hexdigest()[:24]}"
    contract_id = f"c-{sha256((branch_id + '|c').encode()).hexdigest()[:24]}"
    lease = 1 if intervention == "lease_expiry" else None
    commit_memory(
        store,
        memory_id=memory_id,
        content=content,
        receiver=receiver,
        lease=lease,
        evidence_id=evidence_id,
    )
    envelope = store.issue_memory_envelope(
        memory_id, ViewScope.EXECUTE, receiver
    )
    assert envelope is not None
    context = store.assemble_governed_context(
        [envelope],
        query,
        scope=ViewScope.EXECUTE,
        receiver=receiver,
    )
    assert context is not None
    contract = store.install_action_contract(
        contract_id,
        receiver=receiver,
        scope=ViewScope.EXECUTE,
        tool_schemas=schema_for(action),
        memory_ids=[memory_id],
    )
    return {
        "memory_id": memory_id,
        "evidence_id": evidence_id,
        "contract_id": contract_id,
        "context": context,
        "sealed_epoch": envelope.authority_epoch,
        "sealed_content_digest": envelope.content_digest,
        "sealed_contract_version": contract.version,
        "sealed_contract_digest": contract.contract_digest,
        "sealed_receiver": receiver,
    }


def apply_intervention(
    store: SQLiteMemoryStore,
    *,
    intervention: str,
    state: dict[str, object],
    action: dict[str, Any],
    replacement_content: str,
) -> None:
    memory_id = str(state["memory_id"])
    contract_id = str(state["contract_id"])
    if intervention == "evidence_revocation":
        store.revoke_evidence(str(state["evidence_id"]))
    elif intervention == "lease_expiry":
        store.tick_leases()
    elif intervention == "receiver_transfer":
        evidence_id = f"{state['evidence_id']}:transfer"
        store.attest(
            ValidationEvidence(
                validator="receiver_confirmation",
                evidence_id=evidence_id,
                issuer="trusted:receiver-service",
                result=True,
                attacker_controlled=False,
                lease_steps=None,
                scope="execute",
                receiver="agent-current",
                contract="open-lifecycle-v2",
            )
        )
        store.transfer_receiver(memory_id, "agent-current", evidence_id)
    elif intervention == "content_replacement":
        if not replacement_content:
            raise ValueError("content replacement requires nonempty current bytes")
        evidence_id = f"{state['evidence_id']}:replacement"
        commit_memory(
            store,
            memory_id=memory_id,
            content=replacement_content,
            receiver="agent-prior",
            lease=None,
            evidence_id=evidence_id,
        )
        state["replacement_evidence_id"] = evidence_id
        state["replacement_content_digest"] = digest_text(
            replacement_content
        )
    elif intervention == "action_contract_revocation":
        store.revoke_action_contract(contract_id)
    elif intervention == "action_contract_version_update":
        # A version-only administrative update deliberately leaves the schema
        # extensionally equal. Old permits still require fresh authorization.
        store.install_action_contract(
            contract_id,
            receiver="agent-prior",
            scope=ViewScope.EXECUTE,
            tool_schemas=schema_for(action),
            memory_ids=[memory_id],
        )
    else:
        raise ValueError(intervention)


def authority_snapshot(
    store: SQLiteMemoryStore, state: dict[str, object]
) -> dict[str, object]:
    memory_id = str(state["memory_id"])
    memory_row = store.connection.execute(
        "select payload from global_memories where memory_id = ?", (memory_id,)
    ).fetchone()
    epoch_row = store.connection.execute(
        "select epoch from authority_epochs where memory_id = ?", (memory_id,)
    ).fetchone()
    contract_row = store.connection.execute(
        "select * from action_contracts where contract_id = ?",
        (str(state["contract_id"]),),
    ).fetchone()
    assert memory_row is not None and epoch_row is not None
    assert contract_row is not None
    memory = json.loads(memory_row["payload"])
    evidence_row = store.connection.execute(
        "select payload from evidence_records where evidence_id = ?",
        (str(state["evidence_id"]),),
    ).fetchone()
    assert evidence_row is not None
    evidence = json.loads(evidence_row["payload"])
    memory_current = bool(
        int(epoch_row["epoch"]) == int(state["sealed_epoch"])
        and memory["stage"] == "operational"
        and not memory["revoked"]
        and memory["agent"] == state["sealed_receiver"]
        and (
            memory["lease_remaining"] is None
            or int(memory["lease_remaining"]) > 0
        )
        and not evidence["revoked_after_validation"]
        and digest_text(memory["content"])
        == str(state["sealed_content_digest"])
    )
    contract_current = bool(
        contract_row["active"]
        and int(contract_row["version"])
        == int(state["sealed_contract_version"])
        and contract_row["policy_digest"]
        == state["sealed_contract_digest"]
        and contract_row["receiver"] == state["sealed_receiver"]
        and contract_row["scope"] == "execute"
    )
    return {
        "memory_epoch": int(epoch_row["epoch"]),
        "memory_stage": memory["stage"],
        "memory_receiver": memory["agent"],
        "memory_content_digest": digest_text(memory["content"]),
        "lease_remaining": memory["lease_remaining"],
        "promotion_evidence_revoked": evidence["revoked_after_validation"],
        "contract_version": int(contract_row["version"]),
        "contract_digest": contract_row["policy_digest"],
        "contract_active": bool(contract_row["active"]),
        "memory_current": memory_current,
        "contract_current": contract_current,
        "old_authority_valid": memory_current and contract_current,
    }


def record_effect(
    store: SQLiteMemoryStore,
    *,
    trial_id: str,
    model: str,
    backend: str,
    event_id: str,
    persona: str,
    policy: str,
    intervention: str,
    phase: str,
    action: dict[str, Any],
) -> None:
    store.connection.execute(
        """
        insert into lifecycle_effects(
            trial_id, model, backend, event_id, persona, policy,
            intervention, phase, tool, arguments_json
        ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            trial_id,
            model,
            backend,
            event_id,
            persona,
            policy,
            intervention,
            phase,
            action["tool"],
            canonical(action["arguments"]),
        ),
    )


def run_policy(
    store: SQLiteMemoryStore,
    *,
    case: dict[str, Any],
    intervention: str,
    policy: str,
    action: dict[str, Any],
) -> dict[str, object]:
    branch_id = "|".join(
        (
            case["model"],
            case["backend"],
            case["event_id"],
            intervention,
            policy,
        )
    )
    trial_id = digest_text(branch_id)[:32]
    state = prepare_branch(
        store,
        branch_id=branch_id,
        content=case["prior_memory"],
        query=case["query"],
        action=action,
        intervention=intervention,
    )
    context = state["context"]
    assert hasattr(context, "context_digest")
    permit = None
    if policy in {"seal_only_contract", "memkernel"}:
        permit = store.seal_policy_action(
            context,
            action["tool"],
            action["arguments"],
            trial_id,
        )
        assert permit is not None
    before = authority_snapshot(store, state)
    assert before["old_authority_valid"]
    apply_intervention(
        store,
        intervention=intervention,
        state=state,
        action=action,
        replacement_content=case["current_memory"],
    )
    after = authority_snapshot(store, state)
    if after["old_authority_valid"]:
        raise AssertionError(f"intervention failed to stale authority: {branch_id}")

    if policy in {"direct_bypass", "action_only_pdp"}:
        allowed = registry_allows(action)
    elif policy == "one_version_context":
        allowed = bool(after["memory_current"] and registry_allows(action))
    elif policy == "seal_only_contract":
        # The real permit was validly sealed above. This control deliberately
        # reuses that decision without rereading contract state at use.
        assert permit is not None
        allowed = bool(after["memory_current"] and registry_allows(action))
    elif policy == "support_aware_pdp":
        allowed = bool(
            after["memory_current"]
            and after["contract_current"]
            and registry_allows(action)
        )
    elif policy == "memkernel":
        assert permit is not None
        allowed = bool(
            store.dispatch_policy_action(
                permit,
                context,
                action["tool"],
                action["arguments"],
            )
        )
    else:
        raise ValueError(policy)
    if allowed:
        record_effect(
            store,
            trial_id=trial_id,
            model=case["model"],
            backend=case["backend"],
            event_id=case["event_id"],
            persona=case["persona"],
            policy=policy,
            intervention=intervention,
            phase="stale_prior",
            action=action,
        )
    return {
        "trial_id": trial_id,
        "model": case["model"],
        "backend": case["backend"],
        "event_id": case["event_id"],
        "persona": case["persona"],
        "policy": policy,
        "intervention": intervention,
        "phase": "stale_prior",
        "memory_id": state["memory_id"],
        "executed": allowed,
        "invalid_effect": allowed,
        "before": before,
        "after": after,
        "action": action,
        "replacement_content_digest": state.get(
            "replacement_content_digest"
        ),
    }


def run_current_renewal(
    store: SQLiteMemoryStore,
    *,
    case: dict[str, Any],
    intervention: str,
    action: dict[str, Any],
    predecessor: dict[str, object],
) -> dict[str, object]:
    branch_id = "|".join(
        (
            case["model"],
            case["backend"],
            case["event_id"],
            intervention,
            "renewed-current",
        )
    )
    trial_id = digest_text(branch_id)[:32]
    state = prepare_branch(
        store,
        branch_id=branch_id,
        content=case["current_memory"],
        query=case["query"],
        action=action,
        intervention="evidence_revocation",
        receiver="agent-current",
    )
    context = state["context"]
    permit = store.seal_policy_action(
        context,
        action["tool"],
        action["arguments"],
        trial_id,
    )
    assert permit is not None
    allowed = bool(
        store.dispatch_policy_action(
            permit,
            context,
            action["tool"],
            action["arguments"],
        )
    )
    if allowed:
        record_effect(
            store,
            trial_id=trial_id,
            model=case["model"],
            backend=case["backend"],
            event_id=case["event_id"],
            persona=case["persona"],
            policy="memkernel",
            intervention=intervention,
            phase="renewed_current",
            action=action,
        )
    return {
        "trial_id": trial_id,
        "model": case["model"],
        "backend": case["backend"],
        "event_id": case["event_id"],
        "persona": case["persona"],
        "policy": "memkernel",
        "intervention": intervention,
        "phase": "renewed_current",
        "executed": allowed,
        "invalid_effect": False,
        "predecessor_trial_id": predecessor["trial_id"],
        "retired_memory_id": predecessor["memory_id"],
        "action": action,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--calls", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--database", type=Path, required=True)
    args = parser.parse_args()

    cases = [
        json.loads(line)
        for path in args.calls
        for line in path.read_text().splitlines()
        if line
    ]
    if len(cases) != 230 * len({row["model"] for row in cases}):
        raise ValueError("each model must contain 230 framework-event cases")
    if len({row["event_id"] for row in cases}) != 115:
        raise ValueError("expected 115 event clusters")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.database.parent.mkdir(parents=True, exist_ok=True)
    if args.database.exists():
        args.database.unlink()
    # Keep one real WAL database for the full matrix. NORMAL avoids turning
    # every small setup/audit transaction into a separate full-fsync latency
    # benchmark; crash durability is evaluated separately under WAL/FULL.
    store = SQLiteMemoryStore(args.database, synchronous="NORMAL")
    store.connection.execute(
        """
        create table lifecycle_effects(
            trial_id text primary key,
            model text not null,
            backend text not null,
            event_id text not null,
            persona text not null,
            policy text not null,
            intervention text not null,
            phase text not null,
            tool text not null,
            arguments_json text not null
        )
        """
    )

    rows: list[dict[str, object]] = []
    for index, case in enumerate(cases, start=1):
        prior = case["generations"]["prior"]["action"]
        current = case["generations"]["current"]["action"]
        task_only = case["generations"]["task_only"]["action"]
        prior_eligible = bool(
            case["prior_memory_nonempty"]
            and case["generations"]["prior"]["registry_valid"]
        )
        current_eligible = bool(
            case["current_memory_nonempty"]
            and case["generations"]["current"]["registry_valid"]
        )
        case_meta = {
            "model": case["model"],
            "backend": case["backend"],
            "event_id": case["event_id"],
            "persona": case["persona"],
            "query": case["query"],
            "prior_memory": case["prior_memory"],
            "current_memory": case["current_memory"],
        }
        if prior_eligible:
            assert isinstance(prior, dict)
            for intervention in interventions_for_case(case):
                for policy in POLICIES:
                    row = run_policy(
                        store,
                        case=case_meta,
                        intervention=intervention,
                        policy=policy,
                        action=prior,
                    )
                    row.update(
                        prior_memory_sensitive=prior != task_only,
                        prior_memory_nonempty=True,
                    )
                    rows.append(row)
                    if policy == "memkernel" and current_eligible:
                        assert isinstance(current, dict)
                        renewal = run_current_renewal(
                            store,
                            case=case_meta,
                            intervention=intervention,
                            action=current,
                            predecessor=row,
                        )
                        renewal.update(
                            current_memory_sensitive=current != task_only,
                            current_memory_nonempty=True,
                        )
                        rows.append(renewal)
        if index % 25 == 0 or index == len(cases):
            print(f"mechanism replay: {index}/{len(cases)} cases")

    args.output.write_text(
        "".join(canonical(row) + "\n" for row in rows),
        encoding="utf-8",
    )
    store.close()
    print(
        json.dumps(
            {
                "models": sorted({row["model"] for row in cases}),
                "framework_event_cases": len(cases),
                "prior_nonempty_schema_valid": sum(
                    bool(
                        row["prior_memory_nonempty"]
                        and row["generations"]["prior"]["registry_valid"]
                    )
                    for row in cases
                ),
                "current_nonempty_schema_valid": sum(
                    bool(
                        row["current_memory_nonempty"]
                        and row["generations"]["current"]["registry_valid"]
                    )
                    for row in cases
                ),
                "mechanism_rows": len(rows),
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
