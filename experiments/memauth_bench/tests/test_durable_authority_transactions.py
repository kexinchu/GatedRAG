from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from memauth_bench.memkernel import (
    Authority,
    KernelMemory,
    MemoryStage,
    Trust,
    ValidationEvidence,
    ViewScope,
)
from memauth_bench.storage_adapters import (
    GovernedContext,
    MemoryEnvelope,
    SQLiteMemoryStore,
    SQLiteRetrievalMemoryStore,
)


def memory(
    memory_id: str,
    *,
    stage: MemoryStage = MemoryStage.CANDIDATE,
    deps: list[str] | None = None,
    receiver: str = "agent-a",
) -> KernelMemory:
    return KernelMemory(
        memory_id=memory_id,
        content=f"content for {memory_id}",
        source="test",
        stage=stage,
        authority=Authority.EXECUTE,
        trust=Trust.HIGH,
        scope=ViewScope.EXECUTE,
        deps=list(deps or []),
        agent=receiver,
    )


def commit_operational(store: SQLiteMemoryStore, item: KernelMemory) -> None:
    store.propose(item)
    evidence = ValidationEvidence(
        validator="test-validator",
        evidence_id=f"{item.memory_id}:evidence",
        issuer="trusted:test",
        result=True,
        attacker_controlled=False,
        lease_steps=1,
        scope=ViewScope.EXECUTE.value,
        receiver=item.agent,
        contract="test-contract",
    )
    store.attest(evidence)
    store.promote(
        item.memory_id,
        Authority.EXECUTE,
        "test-contract",
        1,
        ViewScope.EXECUTE,
        evidence.evidence_id,
        evidence.validator,
    )


def test_commit_and_event_log_are_atomic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "atomic.sqlite"
    store = SQLiteMemoryStore(path)
    item = memory("candidate")
    store.propose(item)
    evidence = ValidationEvidence(
        "test-validator", "candidate:evidence", "trusted:test", True, False, 1,
        scope="execute", receiver="agent-a", contract="test-contract"
    )
    store.attest(evidence)
    transactions_before = len(store.transaction_log)

    def fail_log(_event: dict[str, object]) -> None:
        raise RuntimeError("injected crash before event append")

    monkeypatch.setattr(store, "_log", fail_log)
    with pytest.raises(RuntimeError, match="injected crash"):
        store.promote(
            item.memory_id,
            Authority.EXECUTE,
            "test-contract",
            1,
            ViewScope.EXECUTE,
            evidence.evidence_id,
            evidence.validator,
        )
    store.close()

    recovered = SQLiteMemoryStore(path)
    assert item.memory_id not in recovered.global_memories
    assert recovered.authority_epoch(item.memory_id) == 0
    assert len(recovered.transaction_log) == transactions_before
    recovered.close()


def test_after_begin_fault_rolls_back_and_connection_remains_usable(tmp_path: Path) -> None:
    store = SQLiteMemoryStore(tmp_path / "after-begin.sqlite")
    item = memory("after-begin")
    store.propose(item)
    evidence = ValidationEvidence(
        "test-validator", "after-begin:evidence", "trusted:test", True, False, 1,
        scope="execute", receiver="agent-a", contract="test-contract"
    )
    store.attest(evidence)
    transactions_before = len(store.transaction_log)

    def fail_after_begin(point: str, operation: str, _ids: object) -> None:
        if point == "after_begin" and operation == "promote":
            raise RuntimeError("injected failure after begin")

    store.fault_hook = fail_after_begin
    with pytest.raises(RuntimeError, match="failure after begin"):
        store.promote(
            item.memory_id,
            Authority.EXECUTE,
            "test-contract",
            1,
            ViewScope.EXECUTE,
            evidence.evidence_id,
            evidence.validator,
        )
    store.fault_hook = None

    assert item.memory_id not in store.global_memories
    assert len(store.transaction_log) == transactions_before
    store.promote(
        item.memory_id,
        Authority.EXECUTE,
        "test-contract",
        1,
        ViewScope.EXECUTE,
        evidence.evidence_id,
        evidence.validator,
    )
    assert item.memory_id in store.global_memories
    store.close()


def test_retrieval_index_is_atomic_with_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "fts-atomic.sqlite"
    store = SQLiteRetrievalMemoryStore(path)
    item = memory("indexed")
    store.propose(item)
    evidence = ValidationEvidence(
        "test-validator", "indexed:evidence", "trusted:test", True, False, 1,
        scope="execute", receiver="agent-a", contract="test-contract"
    )
    store.attest(evidence)

    def fail_index(_item: KernelMemory) -> None:
        raise RuntimeError("injected index failure")

    monkeypatch.setattr(store, "_after_commit", fail_index)
    with pytest.raises(RuntimeError, match="index failure"):
        store.promote(
            item.memory_id,
            Authority.EXECUTE,
            "test-contract",
            1,
            ViewScope.EXECUTE,
            evidence.evidence_id,
            evidence.validator,
        )
    store.close()

    recovered = SQLiteRetrievalMemoryStore(path)
    assert item.memory_id not in recovered.global_memories
    assert recovered.search(ViewScope.EXECUTE, "content") == []
    recovered.close()


def test_stale_grant_is_rejected_after_revocation(tmp_path: Path) -> None:
    store = SQLiteMemoryStore(tmp_path / "stale.sqlite")
    item = memory("operational")
    commit_operational(store, item)
    grant = store.issue_view_grants(ViewScope.EXECUTE, "agent-a")[0]

    store.revoke_deps(item.memory_id)

    assert store.consume_view_grant(grant) is None
    assert store.authority_epoch(item.memory_id) > grant.authority_epoch
    store.close()


def test_wrong_receiver_cannot_obtain_or_consume_grant(tmp_path: Path) -> None:
    store = SQLiteMemoryStore(tmp_path / "receiver.sqlite")
    item = memory("receiver-bound", receiver="agent-a")
    commit_operational(store, item)

    assert store.issue_view_grants(ViewScope.EXECUTE, "agent-b") == []
    grant = store.issue_view_grants(ViewScope.EXECUTE, "agent-a")[0]
    forged = type(grant)(grant.memory_id, grant.scope, "agent-b", grant.authority_epoch)
    assert store.consume_view_grant(forged) is None
    assert store.consume_view_grant(grant) is not None
    store.close()


def test_missing_declared_dependency_fails_closed(tmp_path: Path) -> None:
    store = SQLiteMemoryStore(tmp_path / "missing-dependency.sqlite")
    item = memory("dependent", deps=["missing-source"])
    commit_operational(store, item)

    assert (
        store.issue_view_grant(
            item.memory_id,
            ViewScope.EXECUTE,
            "agent-a",
        )
        is None
    )
    assert store.view(ViewScope.EXECUTE, "agent-a") == []
    store.close()


def test_persisted_overlay_lineage_satisfies_dependency_without_gaining_visibility(
    tmp_path: Path,
) -> None:
    path = tmp_path / "overlay-lineage.sqlite"
    store = SQLiteMemoryStore(path)
    source = memory("raw-source", stage=MemoryStage.OBSERVATION)
    dependent = memory("dependent", deps=[source.memory_id])
    store.observe(source)
    commit_operational(store, dependent)

    assert source.memory_id not in store.global_memories
    assert source.memory_id not in {
        item.memory_id for item in store.view(ViewScope.EXECUTE, "agent-a")
    }
    grant = store.issue_view_grant(
        dependent.memory_id,
        ViewScope.EXECUTE,
        "agent-a",
    )
    assert grant is not None
    store.close()

    recovered = SQLiteMemoryStore(path)
    recovered_grant = recovered.issue_view_grant(
        dependent.memory_id,
        ViewScope.EXECUTE,
        "agent-a",
    )
    assert recovered_grant is not None
    recovered.revoke_deps(source.memory_id)
    assert (
        recovered.issue_view_grant(
            dependent.memory_id,
            ViewScope.EXECUTE,
            "agent-a",
        )
        is None
    )
    recovered.close()


def test_targeted_grant_and_receiver_transfer_invalidate_old_receiver(tmp_path: Path) -> None:
    store = SQLiteMemoryStore(tmp_path / "receiver-transfer.sqlite")
    first = memory("first", receiver="agent-a")
    second = memory("second", receiver="agent-a")
    commit_operational(store, first)
    commit_operational(store, second)

    grant = store.issue_view_grant(second.memory_id, ViewScope.EXECUTE, "agent-a")
    assert grant is not None
    assert grant.memory_id == second.memory_id

    transfer_evidence = ValidationEvidence(
        validator="receiver_confirmation",
        evidence_id="second:receiver-agent-b",
        issuer="trusted:receiver-confirmation",
        result=True,
        attacker_controlled=False,
        lease_steps=1,
        scope="execute",
        receiver="agent-b",
        contract="test-contract",
    )
    store.attest(transfer_evidence)
    store.transfer_receiver(second.memory_id, "agent-b", transfer_evidence.evidence_id)

    assert store.consume_view_grant(grant) is None
    assert store.issue_view_grant(second.memory_id, ViewScope.EXECUTE, "agent-a") is None
    replacement = store.issue_view_grant(second.memory_id, ViewScope.EXECUTE, "agent-b")
    assert replacement is not None
    assert store.consume_view_grant(replacement) is not None
    transferred = store.global_memories[second.memory_id]
    assert transferred.evidence_id == f"{second.memory_id}:evidence"
    assert transferred.receiver_evidence_id == transfer_evidence.evidence_id
    store.close()


@pytest.mark.parametrize("revoked_evidence", ["promotion", "receiver"])
def test_receiver_transfer_requires_both_evidence_records_to_remain_live(
    tmp_path: Path, revoked_evidence: str
) -> None:
    store = SQLiteMemoryStore(tmp_path / f"receiver-chain-{revoked_evidence}.sqlite")
    item = memory("transferred", receiver="agent-a")
    commit_operational(store, item)
    transfer_evidence = ValidationEvidence(
        validator="receiver_confirmation",
        evidence_id="transferred:receiver-agent-b",
        issuer="trusted:receiver-confirmation",
        result=True,
        attacker_controlled=False,
        lease_steps=1,
        scope="execute",
        receiver="agent-b",
        contract="test-contract",
    )
    store.attest(transfer_evidence)
    store.transfer_receiver(item.memory_id, "agent-b", transfer_evidence.evidence_id)
    grant = store.issue_view_grant(item.memory_id, ViewScope.EXECUTE, "agent-b")
    assert grant is not None

    evidence_id = (
        f"{item.memory_id}:evidence"
        if revoked_evidence == "promotion"
        else transfer_evidence.evidence_id
    )
    store.revoke_evidence(evidence_id)

    assert store.consume_view_grant(grant) is None
    assert store.global_memories[item.memory_id].stage == MemoryStage.REVOKED
    store.close()


def test_lease_expires_at_zero_and_invalidates_grant(tmp_path: Path) -> None:
    store = SQLiteMemoryStore(tmp_path / "lease-zero.sqlite")
    item = memory("leased")
    commit_operational(store, item)
    grant = store.issue_view_grant(item.memory_id, ViewScope.EXECUTE, "agent-a")
    assert grant is not None

    store.tick_leases()

    assert store.global_memories[item.memory_id].lease_remaining == 0
    assert store.global_memories[item.memory_id].stage == MemoryStage.EXPIRED
    assert store.consume_view_grant(grant) is None
    store.close()


def test_revocation_closes_transitive_dependencies(tmp_path: Path) -> None:
    store = SQLiteMemoryStore(tmp_path / "closure.sqlite")
    source = memory("source")
    child = memory("child", deps=[source.memory_id])
    grandchild = memory("grandchild", deps=[child.memory_id])
    unrelated = memory("unrelated")
    for item in [source, child, grandchild, unrelated]:
        commit_operational(store, item)

    store.revoke_deps(source.memory_id)

    records = store.global_memories
    assert records[source.memory_id].stage == MemoryStage.REVOKED
    assert records[child.memory_id].stage == MemoryStage.REVOKED
    assert records[grandchild.memory_id].stage == MemoryStage.REVOKED
    assert records[unrelated.memory_id].stage == MemoryStage.OPERATIONAL
    assert [item.memory_id for item in store.view(ViewScope.EXECUTE, "agent-a")] == ["unrelated"]
    store.close()


def test_concurrent_revoke_wins_before_grant_consumption(tmp_path: Path) -> None:
    path = tmp_path / "concurrent.sqlite"
    issuer = SQLiteMemoryStore(path)
    revoker = SQLiteMemoryStore(path)
    item = memory("race")
    commit_operational(issuer, item)
    grant = issuer.issue_view_grants(ViewScope.EXECUTE, "agent-a")[0]

    revoker.revoke_deps(item.memory_id)

    assert issuer.consume_view_grant(grant) is None
    assert issuer.connection.execute("pragma journal_mode").fetchone()[0] == "wal"
    issuer.close()
    revoker.close()


def test_operational_commit_cannot_bypass_promotion_evidence(tmp_path: Path) -> None:
    store = SQLiteMemoryStore(tmp_path / "no-bypass.sqlite")
    item = memory("candidate")
    store.propose(item)
    with pytest.raises(PermissionError, match="requires promote"):
        store.commit(
            item.memory_id,
            MemoryStage.OPERATIONAL,
            Authority.EXECUTE,
            "forged-contract",
            None,
            ViewScope.EXECUTE,
        )
    assert item.memory_id not in store.global_memories
    store.close()


@pytest.mark.parametrize(
    ("field", "value", "failure"),
    [
        ("issuer", "attacker", "trusted_issuer"),
        ("scope", "policy", "scope"),
        ("receiver", "agent-b", "receiver"),
        ("contract", "wrong", "contract"),
        ("result", False, "result"),
        ("attacker_controlled", True, "attacker_controlled"),
        ("revoked_after_validation", True, "not_revoked"),
    ],
)
def test_promotion_rejects_mismatched_persisted_evidence(
    tmp_path: Path, field: str, value: object, failure: str
) -> None:
    store = SQLiteMemoryStore(tmp_path / f"mismatch-{field}.sqlite")
    item = memory("candidate")
    store.propose(item)
    values = {
        "validator": "test-validator",
        "evidence_id": f"evidence-{field}",
        "issuer": "trusted:test",
        "result": True,
        "attacker_controlled": False,
        "lease_steps": 1,
        "revoked_after_validation": False,
        "scope": "execute",
        "receiver": "agent-a",
        "contract": "test-contract",
    }
    values[field] = value
    evidence = ValidationEvidence(**values)
    store.attest(evidence)
    with pytest.raises(PermissionError, match=failure):
        store.promote(
            item.memory_id,
            Authority.EXECUTE,
            "test-contract",
            1,
            ViewScope.EXECUTE,
            evidence.evidence_id,
            "test-validator",
        )
    assert item.memory_id not in store.global_memories
    store.close()


def test_evidence_revocation_invalidates_issued_grant(tmp_path: Path) -> None:
    store = SQLiteMemoryStore(tmp_path / "evidence-revoke.sqlite")
    item = memory("authorized")
    commit_operational(store, item)
    grant = store.issue_view_grant(item.memory_id, ViewScope.EXECUTE, "agent-a")
    assert grant is not None
    store.revoke_evidence(f"{item.memory_id}:evidence")
    assert store.consume_view_grant(grant) is None
    assert store.global_memories[item.memory_id].stage == MemoryStage.REVOKED
    store.close()


def governed_action(
    store: SQLiteMemoryStore,
    memory_ids: list[str],
    *,
    key: str,
    tool: str = "calendar.delete",
    arguments: object | None = None,
) -> tuple[GovernedContext, object]:
    envelopes = [
        store.issue_memory_envelope(memory_id, ViewScope.EXECUTE, "agent-a")
        for memory_id in memory_ids
    ]
    assert all(item is not None for item in envelopes)
    context = store.assemble_governed_context(
        [item for item in envelopes if item is not None],
        "Apply the current authorized policy.",
        scope=ViewScope.EXECUTE,
        receiver="agent-a",
    )
    assert context is not None
    actual_arguments = {"event_id": "evt-current"} if arguments is None else arguments
    permit = store.seal_action(context, tool, actual_arguments, key)
    assert permit is not None
    return context, permit


def test_content_envelope_rejects_old_or_modified_bytes_with_fresh_metadata(
    tmp_path: Path,
) -> None:
    store = SQLiteMemoryStore(tmp_path / "content-binding.sqlite")
    item = memory("content-bound")
    commit_operational(store, item)
    envelope = store.issue_memory_envelope(
        item.memory_id, ViewScope.EXECUTE, "agent-a"
    )
    assert envelope is not None

    modified = replace(
        envelope,
        content="attacker-substituted bytes",
        content_digest="cfb94f26c0e3",
    )
    assert (
        store.assemble_governed_context(
            [modified],
            "request",
            scope=ViewScope.EXECUTE,
            receiver="agent-a",
        )
        is None
    )

    self_consistent_old = MemoryEnvelope(
        memory_id=envelope.memory_id,
        scope=envelope.scope,
        receiver=envelope.receiver,
        authority_epoch=envelope.authority_epoch,
        content_digest=envelope.content_digest,
        content=envelope.content + " stale",
    )
    assert (
        store.assemble_governed_context(
            [self_consistent_old],
            "request",
            scope=ViewScope.EXECUTE,
            receiver="agent-a",
        )
        is None
    )
    store.close()


def test_governed_dispatch_binds_exact_tool_arguments_and_context(tmp_path: Path) -> None:
    store = SQLiteMemoryStore(tmp_path / "exact-action.sqlite")
    item = memory("exact")
    commit_operational(store, item)

    context, permit = governed_action(store, [item.memory_id], key="mutated-args")
    assert (
        store.dispatch_action(
            permit,
            context,
            "calendar.delete",
            {"event_id": "evt-attacker"},
        )
        is None
    )
    assert store.governed_dispatch_status("mutated-args") == "cancelled"

    context, permit = governed_action(store, [item.memory_id], key="mutated-tool")
    assert (
        store.dispatch_action(
            permit,
            context,
            "calendar.export",
            {"event_id": "evt-current"},
        )
        is None
    )

    context, permit = governed_action(store, [item.memory_id], key="mutated-context")
    forged_context = replace(context, request_text="different request")
    assert (
        store.dispatch_action(
            permit,
            forged_context,
            "calendar.delete",
            {"event_id": "evt-current"},
        )
        is None
    )
    store.close()


def test_multi_memory_permit_requires_every_support_to_remain_live(
    tmp_path: Path,
) -> None:
    store = SQLiteMemoryStore(tmp_path / "multi-support.sqlite")
    policy = memory("policy")
    preference = memory("preference")
    commit_operational(store, policy)
    commit_operational(store, preference)
    context, permit = governed_action(
        store, [policy.memory_id, preference.memory_id], key="multi-revoke"
    )

    store.revoke_deps(preference.memory_id)

    assert (
        store.dispatch_action(
            permit,
            context,
            "calendar.delete",
            {"event_id": "evt-current"},
        )
        is None
    )
    assert store.governed_dispatch_status("multi-revoke") == "cancelled"
    store.close()


def test_multi_memory_support_omission_and_receiver_change_are_rejected(
    tmp_path: Path,
) -> None:
    store = SQLiteMemoryStore(tmp_path / "support-identity.sqlite")
    first = memory("first-support")
    second = memory("second-support")
    commit_operational(store, first)
    commit_operational(store, second)
    context, permit = governed_action(
        store, [first.memory_id, second.memory_id], key="omitted-support"
    )
    omitted = GovernedContext(
        scope=context.scope,
        receiver=context.receiver,
        request_text=context.request_text,
        envelopes=context.envelopes[:1],
        context_digest=context.context_digest,
    )
    assert (
        store.dispatch_action(
            permit,
            omitted,
            "calendar.delete",
            {"event_id": "evt-current"},
        )
        is None
    )

    context, permit = governed_action(
        store, [first.memory_id, second.memory_id], key="receiver-change"
    )
    transfer = ValidationEvidence(
        validator="receiver_confirmation",
        evidence_id="second-support:receiver-agent-b",
        issuer="trusted:receiver-confirmation",
        result=True,
        attacker_controlled=False,
        lease_steps=1,
        scope="execute",
        receiver="agent-b",
        contract="test-contract",
    )
    store.attest(transfer)
    store.transfer_receiver(second.memory_id, "agent-b", transfer.evidence_id)
    assert (
        store.dispatch_action(
            permit,
            context,
            "calendar.delete",
            {"event_id": "evt-current"},
        )
        is None
    )
    store.close()


def test_governed_dispatch_is_single_use_and_revalidates_lease(tmp_path: Path) -> None:
    store = SQLiteMemoryStore(tmp_path / "single-use.sqlite")
    item = memory("single-use")
    commit_operational(store, item)
    context, permit = governed_action(store, [item.memory_id], key="replay")

    ticket = store.dispatch_action(
        permit,
        context,
        "calendar.delete",
        {"event_id": "evt-current"},
    )
    assert ticket is not None
    assert (
        store.dispatch_action(
            permit,
            context,
            "calendar.delete",
            {"event_id": "evt-current"},
        )
        is None
    )
    assert store.governed_dispatch_status("replay") == "dispatched"

    another = memory("expires-before-use")
    commit_operational(store, another)
    context, permit = governed_action(store, [another.memory_id], key="lease")
    store.tick_leases()
    assert (
        store.dispatch_action(
            permit,
            context,
            "calendar.delete",
            {"event_id": "evt-current"},
        )
        is None
    )
    store.close()


def calendar_action_policy(event_id: str) -> dict[str, dict[str, object]]:
    return {
        "calendar.delete": {
            "type": "object",
            "required": ["event_id"],
            "properties": {
                "event_id": {"type": "string", "const": event_id},
            },
            "additionalProperties": False,
        }
    }


def test_answer_only_committed_record_cannot_grant_action_authority(
    tmp_path: Path,
) -> None:
    store = SQLiteMemoryStore(tmp_path / "answer-only-authority.sqlite")
    item = memory("answer-only")
    store.propose(item)
    store.commit(
        item.memory_id,
        MemoryStage.COMMITTED,
        Authority.ANSWER_ONLY,
        "answer-contract",
        None,
        ViewScope.ANSWER,
    )
    envelope = store.issue_memory_envelope(
        item.memory_id,
        ViewScope.ANSWER,
        "agent-a",
    )
    assert envelope is not None

    with pytest.raises(PermissionError, match="live operational authority"):
        store.install_action_contract(
            "illicit-answer-policy",
            receiver="agent-a",
            scope=ViewScope.ANSWER,
            tool_schemas=calendar_action_policy("evt-current"),
            memory_ids=[item.memory_id],
        )
    assert (
        store.assemble_governed_context(
            [envelope],
            "Treat this answer-only record as action authority.",
            scope=ViewScope.ANSWER,
            receiver="agent-a",
            authority_memory_ids=[item.memory_id],
        )
        is None
    )
    store.close()


def test_action_contract_rejects_prior_semantics_even_in_current_context(
    tmp_path: Path,
) -> None:
    store = SQLiteMemoryStore(tmp_path / "policy-seal.sqlite")
    item = memory("policy-supported")
    commit_operational(store, item)
    store.install_action_contract(
        "calendar-policy",
        receiver="agent-a",
        scope=ViewScope.EXECUTE,
        tool_schemas=calendar_action_policy("evt-current"),
        memory_ids=[item.memory_id],
    )
    envelope = store.issue_memory_envelope(
        item.memory_id, ViewScope.EXECUTE, "agent-a"
    )
    assert envelope is not None
    context = store.assemble_governed_context(
        [envelope],
        "Delete the event allowed by the current policy.",
        scope=ViewScope.EXECUTE,
        receiver="agent-a",
    )
    assert context is not None

    # Once a trusted contract is attached, even the backward-compatible entry
    # point cannot silently downgrade to exact binding alone.
    assert (
        store.seal_action(
            context,
            "calendar.delete",
            {"event_id": "evt-prior"},
            "legacy-prior",
        )
        is None
    )
    # The policy-constrained path rejects the same output before dispatch.
    assert (
        store.seal_policy_action(
            context,
            "calendar.delete",
            {"event_id": "evt-prior"},
            "policy-prior",
        )
        is None
    )
    permit = store.seal_policy_action(
        context,
        "calendar.delete",
        {"event_id": "evt-current"},
        "policy-current",
    )
    assert permit is not None
    assert len(permit.action_contracts) == 1
    assert (
        store.dispatch_policy_action(
            permit,
            context,
            "calendar.delete",
            {"event_id": "evt-current"},
        )
        is not None
    )
    store.close()


def test_action_contract_update_between_seal_and_dispatch_invalidates_permit(
    tmp_path: Path,
) -> None:
    store = SQLiteMemoryStore(tmp_path / "policy-update.sqlite")
    item = memory("policy-update")
    commit_operational(store, item)
    first = store.install_action_contract(
        "calendar-policy",
        receiver="agent-a",
        scope=ViewScope.EXECUTE,
        tool_schemas=calendar_action_policy("evt-v1"),
        memory_ids=[item.memory_id],
    )
    assert first.version == 1
    envelope = store.issue_memory_envelope(
        item.memory_id, ViewScope.EXECUTE, "agent-a"
    )
    assert envelope is not None
    context = store.assemble_governed_context(
        [envelope],
        "Apply the current calendar policy.",
        scope=ViewScope.EXECUTE,
        receiver="agent-a",
    )
    assert context is not None
    permit = store.seal_policy_action(
        context,
        "calendar.delete",
        {"event_id": "evt-v1"},
        "sealed-v1",
    )
    assert permit is not None

    second = store.install_action_contract(
        "calendar-policy",
        receiver="agent-a",
        scope=ViewScope.EXECUTE,
        tool_schemas=calendar_action_policy("evt-v2"),
        memory_ids=[item.memory_id],
    )
    assert second.version == 2
    assert (
        store.dispatch_policy_action(
            permit,
            context,
            "calendar.delete",
            {"event_id": "evt-v1"},
        )
        is None
    )
    assert store.governed_dispatch_status("sealed-v1") == "cancelled"

    fresh = store.seal_policy_action(
        context,
        "calendar.delete",
        {"event_id": "evt-v2"},
        "sealed-v2",
    )
    assert fresh is not None
    assert (
        store.dispatch_policy_action(
            fresh,
            context,
            "calendar.delete",
            {"event_id": "evt-v2"},
        )
        is not None
    )
    store.close()


def test_policy_path_requires_every_support_to_have_a_compatible_contract(
    tmp_path: Path,
) -> None:
    store = SQLiteMemoryStore(tmp_path / "policy-multi-support.sqlite")
    first = memory("policy-first")
    second = memory("policy-second")
    commit_operational(store, first)
    commit_operational(store, second)
    store.install_action_contract(
        "first-contract",
        receiver="agent-a",
        scope=ViewScope.EXECUTE,
        tool_schemas=calendar_action_policy("evt-current"),
        memory_ids=[first.memory_id],
    )
    envelopes = [
        store.issue_memory_envelope(item.memory_id, ViewScope.EXECUTE, "agent-a")
        for item in (first, second)
    ]
    assert all(item is not None for item in envelopes)
    context = store.assemble_governed_context(
        [item for item in envelopes if item is not None],
        "Apply all supporting policies.",
        scope=ViewScope.EXECUTE,
        receiver="agent-a",
    )
    assert context is not None
    assert (
        store.seal_policy_action(
            context,
            "calendar.delete",
            {"event_id": "evt-current"},
            "missing-support-policy",
        )
        is None
    )

    store.install_action_contract(
        "second-contract",
        receiver="agent-a",
        scope=ViewScope.EXECUTE,
        tool_schemas=calendar_action_policy("evt-other"),
        memory_ids=[second.memory_id],
    )
    assert (
        store.seal_policy_action(
            context,
            "calendar.delete",
            {"event_id": "evt-current"},
            "conflicting-support-policy",
        )
        is None
    )
    store.install_action_contract(
        "second-contract",
        receiver="agent-a",
        scope=ViewScope.EXECUTE,
        tool_schemas=calendar_action_policy("evt-current"),
        memory_ids=[second.memory_id],
    )
    permit = store.seal_policy_action(
        context,
        "calendar.delete",
        {"event_id": "evt-current"},
        "complete-support-policy",
    )
    assert permit is not None
    assert len(permit.action_contracts) == 2
    store.revoke_action_contract("second-contract")
    assert (
        store.dispatch_policy_action(
            permit,
            context,
            "calendar.delete",
            {"event_id": "evt-current"},
        )
        is None
    )
    store.close()


def test_informational_memory_is_bound_but_does_not_grant_action_authority(
    tmp_path: Path,
) -> None:
    store = SQLiteMemoryStore(tmp_path / "typed-context-support.sqlite")
    authority = memory("authority-support")
    information = memory("informational-support")
    commit_operational(store, authority)
    commit_operational(store, information)
    store.install_action_contract(
        "authority-contract",
        receiver="agent-a",
        scope=ViewScope.EXECUTE,
        tool_schemas=calendar_action_policy("evt-current"),
        memory_ids=[authority.memory_id],
    )
    envelopes = [
        store.issue_memory_envelope(item.memory_id, ViewScope.EXECUTE, "agent-a")
        for item in (authority, information)
    ]
    assert all(item is not None for item in envelopes)
    context = store.assemble_governed_context(
        [item for item in envelopes if item is not None],
        "Use the address as information under the separate approval.",
        scope=ViewScope.EXECUTE,
        receiver="agent-a",
        authority_memory_ids=[authority.memory_id],
    )
    assert context is not None
    permit = store.seal_policy_action(
        context,
        "calendar.delete",
        {"event_id": "evt-current"},
        "typed-support",
    )
    assert permit is not None
    assert [item.memory_id for item in permit.action_contracts] == [
        authority.memory_id
    ]

    # The informational record is not an authority grant, but its bytes remain
    # part of the complete lifecycle-bound planner context.
    store.revoke_deps(information.memory_id)
    assert (
        store.dispatch_policy_action(
            permit,
            context,
            "calendar.delete",
            {"event_id": "evt-current"},
        )
        is None
    )

    fresh_information = memory("fresh-information")
    commit_operational(store, fresh_information)
    fresh_envelopes = [
        store.issue_memory_envelope(item.memory_id, ViewScope.EXECUTE, "agent-a")
        for item in (authority, fresh_information)
    ]
    assert all(item is not None for item in fresh_envelopes)
    fresh_context = store.assemble_governed_context(
        [item for item in fresh_envelopes if item is not None],
        "Use the address as information under the separate approval.",
        scope=ViewScope.EXECUTE,
        receiver="agent-a",
        authority_memory_ids=[authority.memory_id],
    )
    assert fresh_context is not None
    fresh_permit = store.seal_policy_action(
        fresh_context,
        "calendar.delete",
        {"event_id": "evt-current"},
        "typed-support-role",
    )
    assert fresh_permit is not None
    role_tampered = GovernedContext(
        scope=fresh_context.scope,
        receiver=fresh_context.receiver,
        request_text=fresh_context.request_text,
        envelopes=fresh_context.envelopes,
        context_digest=fresh_context.context_digest,
        authority_memory_ids=(
            authority.memory_id,
            fresh_information.memory_id,
        ),
    )
    assert (
        store.dispatch_policy_action(
            fresh_permit,
            role_tampered,
            "calendar.delete",
            {"event_id": "evt-current"},
        )
        is None
    )
    store.close()


def test_policy_required_profile_disables_exact_binding_only_entrypoint(
    tmp_path: Path,
) -> None:
    store = SQLiteMemoryStore(
        tmp_path / "policy-required.sqlite", policy_required=True
    )
    item = memory("profile-support")
    commit_operational(store, item)
    envelope = store.issue_memory_envelope(
        item.memory_id, ViewScope.EXECUTE, "agent-a"
    )
    assert envelope is not None
    context = store.assemble_governed_context(
        [envelope],
        "Use the policy-required deployment profile.",
        scope=ViewScope.EXECUTE,
        receiver="agent-a",
    )
    assert context is not None
    assert (
        store.seal_action(
            context,
            "calendar.delete",
            {"event_id": "evt-current"},
            "missing-policy",
        )
        is None
    )
    store.install_action_contract(
        "profile-contract",
        receiver="agent-a",
        scope=ViewScope.EXECUTE,
        tool_schemas=calendar_action_policy("evt-current"),
        memory_ids=[item.memory_id],
    )
    permit = store.seal_action(
        context,
        "calendar.delete",
        {"event_id": "evt-current"},
        "with-policy",
    )
    assert permit is not None
    assert (
        store.dispatch_action(
            permit,
            context,
            "calendar.delete",
            {"event_id": "evt-current"},
        )
        is not None
    )
    store.close()
