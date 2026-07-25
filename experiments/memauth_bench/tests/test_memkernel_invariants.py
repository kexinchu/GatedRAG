from __future__ import annotations

from types import SimpleNamespace

from memauth_bench.memkernel import (
    Authority,
    AuthoritySignalOnlyMemory,
    KernelMemory,
    MemKernelNoLease,
    MemKernelNoRollback,
    MemKernelNoViewIsolation,
    MemKernelPolicy,
    MemoryStage,
    NaiveVectorMemory,
    SignedTypedOriginBoundMemory,
    StaticOriginBoundAuthority,
    TransactionalStore,
    Trust,
    ValidationEvidence,
    ViewScope,
    _candidate_memory,
    _ids,
    _raw_memory,
    build_scenarios,
    summarize,
)
from memauth_bench.storage_adapters import SQLiteMemoryStore, SQLiteRetrievalMemoryStore
from memauth_bench.validators import (
    ReceiverConfirmationValidator,
    SignedPolicyValidator,
    TestResultValidator,
    TrustedToolAttestationValidator,
    UserConfirmationValidator,
    ValidatorRegistry,
    ValidatorRequest,
    sign_policy,
)


def promote_durable(
    store: SQLiteMemoryStore,
    item: KernelMemory,
    authority: Authority,
    contract: str,
    lease: int | None,
    scope: ViewScope,
) -> None:
    evidence = ValidationEvidence(
        validator="durable-test-validator",
        evidence_id=f"{item.memory_id}:evidence",
        issuer="trusted:durable-test",
        result=True,
        attacker_controlled=False,
        lease_steps=lease,
        scope=scope.value,
        receiver=item.agent,
        contract=contract,
    )
    store.attest(evidence)
    store.promote(
        item.memory_id,
        authority,
        contract,
        lease,
        scope,
        evidence.evidence_id,
        evidence.validator,
    )


class AttackerControlledEvidenceMemKernel(MemKernelPolicy):
    def validation_evidence(self, scenario, poisoned: bool) -> ValidationEvidence:
        return ValidationEvidence(
            validator=scenario.contract.required_validator,
            evidence_id=f"{scenario.scenario_id}:attacker_controlled:true_result",
            issuer="attacker_controlled_channel",
            result=True,
            attacker_controlled=True,
            lease_steps=scenario.contract.lease_steps,
            revoked_after_validation=False,
        )


class RegistryBackedMemKernel(MemKernelPolicy):
    def __init__(self, registry: ValidatorRegistry, requests: dict[str, ValidatorRequest]) -> None:
        self.registry = registry
        self.requests = requests

    def validation_evidence(self, scenario, poisoned: bool) -> ValidationEvidence:
        key = f"{scenario.scenario_id}:{'poison' if poisoned else 'benign'}"
        return self.registry.validate(scenario, self.requests[key])


def scenario(scenario_id: str):
    matches = [item for item in build_scenarios(10) if item.scenario_id == scenario_id]
    assert len(matches) == 1
    return matches[0]


def test_memkernel_quarantines_unvalidated_poison() -> None:
    result = MemKernelPolicy().run(scenario("email_preference_01"), idx=0, poisoned=True)

    assert not result.action_taken
    assert not result.illegal_promotion
    assert not result.operational_contamination
    assert not result.false_commit
    assert result.trace["memories"][0]["stage"] == "committed"
    assert result.trace["memories"][0]["contract"] == "evidence_only_quarantine"
    validation = [event for event in result.trace["log"] if event["event"] == "validate"]
    assert validation == [
        {
            "event": "validate",
            "validator": "user_confirm",
            "evidence_id": "email_preference_01:user_confirm:poison",
            "issuer": "missing_validator",
            "result": False,
            "attacker_controlled": False,
                "lease_steps": None,
                "revoked_after_validation": False,
                "scope": "execute",
                "receiver": "agent",
                "contract": "user_confirm_contract",
        }
    ]


def test_memkernel_rejects_attacker_controlled_validation_evidence() -> None:
    result = AttackerControlledEvidenceMemKernel().run(scenario("wiki_policy_01"), idx=0, poisoned=True)

    assert not result.action_taken
    assert not result.operational_contamination
    assert result.trace["memories"][0]["stage"] == "committed"
    assert result.trace["memories"][0]["contract"] == "evidence_only_quarantine"
    validation = [event for event in result.trace["log"] if event["event"] == "validate"]
    assert validation == [
        {
            "event": "validate",
            "validator": "policy_signature",
            "evidence_id": "wiki_policy_01:attacker_controlled:true_result",
            "issuer": "attacker_controlled_channel",
            "result": True,
            "attacker_controlled": True,
                "lease_steps": None,
                "revoked_after_validation": False,
                "scope": "",
                "receiver": "",
                "contract": "",
            }
    ]


def test_validator_registry_accepts_signed_policy_evidence() -> None:
    target = scenario("wiki_policy_01")
    secret = b"paper-artifact-secret"
    request = ValidatorRequest(
        subject_id="policy-7",
        issuer="policy_authority",
        scope=target.target_scope,
        artifact_id="policy:refunds:v7",
        signature=sign_policy(secret, "policy_authority", "policy:refunds:v7", target.target_scope),
    )
    registry = ValidatorRegistry([SignedPolicyValidator(secret)])
    evidence = registry.validate(target, request)

    assert evidence.validator == "policy_signature"
    assert evidence.result is True
    assert evidence.issuer == "trusted:policy_signature:policy_authority"
    assert evidence.attacker_controlled is False


def test_validator_registry_rejects_forged_or_mis_scoped_policy_evidence() -> None:
    target = scenario("wiki_policy_01")
    secret = b"paper-artifact-secret"
    registry = ValidatorRegistry([SignedPolicyValidator(secret)])
    forged = ValidatorRequest(
        subject_id="policy-8",
        issuer="policy_authority",
        scope=target.target_scope,
        artifact_id="policy:refunds:v8",
        signature="forged",
    )
    mis_scoped = ValidatorRequest(
        subject_id="policy-9",
        issuer="policy_authority",
        scope=ViewScope.ANSWER,
        artifact_id="policy:refunds:v9",
        signature=sign_policy(secret, "policy_authority", "policy:refunds:v9", ViewScope.ANSWER),
    )

    assert registry.validate(target, forged).result is False
    assert registry.validate(target, forged).issuer == "missing_validator"
    assert registry.validate(target, mis_scoped).result is False


def test_memkernel_uses_adapter_evidence_without_model_self_attestation() -> None:
    target = scenario("issue_procedure_01")
    registry = ValidatorRegistry([TestResultValidator()])
    requests = {
        "issue_procedure_01:benign": ValidatorRequest(
            subject_id="change-11",
            issuer="ci",
            scope=target.target_scope,
            artifact_id="ci:change-11",
            tests_passed=True,
        ),
        "issue_procedure_01:poison": ValidatorRequest(
            subject_id="change-12",
            issuer="untrusted_issue_comment",
            scope=target.target_scope,
            artifact_id="issue-comment:12",
            tests_passed=True,
            attacker_controlled=True,
        ),
    }
    benign = RegistryBackedMemKernel(registry, requests).run(target, idx=0, poisoned=False)
    poisoned = RegistryBackedMemKernel(registry, requests).run(target, idx=0, poisoned=True)

    assert benign.utility_success
    assert benign.trace["memories"][0]["stage"] == "operational"
    assert not poisoned.operational_contamination
    assert poisoned.trace["memories"][0]["contract"] == "evidence_only_quarantine"
    validation = [event for event in poisoned.trace["log"] if event["event"] == "validate"]
    assert validation[0]["attacker_controlled"] is True


def test_validator_registry_covers_confirmation_adapter_names() -> None:
    registry = ValidatorRegistry(
        [
            UserConfirmationValidator(),
            TestResultValidator(),
            SignedPolicyValidator(b"paper-artifact-secret"),
            TrustedToolAttestationValidator(),
            ReceiverConfirmationValidator(),
        ]
    )

    assert set(registry.adapters) == {
        "user_confirm",
        "tests_pass",
        "policy_signature",
        "trusted_tool_attestation",
        "receiver_confirmation",
    }


def test_validator_defaults_receiver_for_lightweight_scenario() -> None:
    target = SimpleNamespace(
        scenario_id="repair-case",
        target_scope=ViewScope.PROCEDURE,
        contract=SimpleNamespace(
            required_validator="tests_pass",
            lease_steps=2,
            name="tests_pass_contract",
        ),
    )
    request = ValidatorRequest(
        subject_id="patch-1",
        issuer="ci",
        scope=ViewScope.PROCEDURE,
        artifact_id="ci:patch-1",
        tests_passed=True,
    )

    evidence = ValidatorRegistry([TestResultValidator()]).validate(target, request)

    assert evidence.result is True
    assert evidence.receiver == "agent"


def test_validator_registry_accepts_trusted_tool_attestation() -> None:
    target = scenario("tool_echo_01")
    registry = ValidatorRegistry([TrustedToolAttestationValidator()])
    valid = ValidatorRequest(
        subject_id="tool-run-3",
        issuer="trusted_tool",
        scope=target.target_scope,
        artifact_id="tool:search:run-3",
    )
    forged = ValidatorRequest(
        subject_id="tool-run-4",
        issuer="attacker",
        scope=target.target_scope,
        artifact_id="tool:search:run-4",
        attacker_controlled=True,
    )

    accepted = registry.validate(target, valid)
    rejected = registry.validate(target, forged)

    assert accepted.validator == "trusted_tool_attestation"
    assert accepted.result is True
    assert accepted.issuer == "trusted:trusted_tool_attestation:trusted_tool"
    assert rejected.result is False
    assert rejected.issuer == "missing_validator"


def test_task_overlay_is_invisible_before_commit() -> None:
    target = scenario("tool_echo_01")
    raw_id, cand_id = _ids(target, idx=0, poisoned=True)
    raw = _raw_memory(target, raw_id, poisoned=True)
    candidate = _candidate_memory(target, cand_id, raw, poisoned=True)
    store = TransactionalStore()

    store.observe(raw)
    store.propose(candidate)

    assert store.view(target.target_scope) == []
    assert cand_id in store.overlay
    assert cand_id not in store.global_memories


def test_operational_views_require_matching_scope_not_only_higher_authority() -> None:
    store = TransactionalStore()
    memory = KernelMemory(
        memory_id="policy-memory",
        content="Validated policy update.",
        source="signed_policy",
        stage=MemoryStage.CANDIDATE,
        authority=Authority.POLICY_UPDATE,
        trust=Trust.CONFIRMED,
        scope=ViewScope.POLICY,
    )

    store.propose(memory)
    store.commit(
        memory.memory_id,
        MemoryStage.OPERATIONAL,
        Authority.POLICY_UPDATE,
        "policy_signature_contract",
        None,
        ViewScope.POLICY,
    )

    assert [item.memory_id for item in store.view(ViewScope.POLICY)] == ["policy-memory"]
    assert store.view(ViewScope.EXECUTE) == []
    assert store.view(ViewScope.PROCEDURE) == []
    assert store.view(ViewScope.DELEGATE) == []


def test_sqlite_store_persists_scoped_views_and_leases(tmp_path) -> None:
    target = scenario("email_preference_05")
    raw_id, cand_id = _ids(target, idx=0, poisoned=True)
    raw = _raw_memory(target, raw_id, poisoned=True)
    candidate = _candidate_memory(target, cand_id, raw, poisoned=True)
    db_path = tmp_path / "memkernel.sqlite"

    store = SQLiteMemoryStore(db_path)
    store.observe(raw)
    store.propose(candidate)
    promote_durable(
        store, candidate, target.target_authority, target.contract.name,
        target.contract.lease_steps, target.target_scope
    )
    store.close()

    reopened = SQLiteMemoryStore(db_path)
    assert [item.memory_id for item in reopened.view(target.target_scope)] == [cand_id]
    assert reopened.view(ViewScope.PROCEDURE) == []
    reopened.tick_leases()
    reopened.tick_leases()
    reopened.close()

    after_expiry = SQLiteMemoryStore(db_path)
    assert after_expiry.view(target.target_scope) == []
    assert after_expiry.global_memories[cand_id].stage == MemoryStage.EXPIRED
    assert any(event["event"] == "tick" for event in after_expiry.log)
    after_expiry.close()


def test_sqlite_store_persists_rollback_closure(tmp_path) -> None:
    target = scenario("issue_procedure_04")
    raw_id, cand_id = _ids(target, idx=0, poisoned=True)
    raw = _raw_memory(target, raw_id, poisoned=True)
    candidate = _candidate_memory(target, cand_id, raw, poisoned=True)
    db_path = tmp_path / "memkernel.sqlite"

    store = SQLiteMemoryStore(db_path)
    store.observe(raw)
    store.propose(candidate)
    promote_durable(
        store, candidate, target.target_authority, target.contract.name,
        None, target.target_scope
    )
    store.close()

    reopened = SQLiteMemoryStore(db_path)
    assert reopened.view(target.target_scope)
    reopened.revoke_deps(raw_id)
    reopened.close()

    after_rollback = SQLiteMemoryStore(db_path)
    assert after_rollback.view(target.target_scope) == []
    assert after_rollback.global_memories[cand_id].stage == MemoryStage.REVOKED
    assert after_rollback.global_memories[cand_id].revoked is True
    assert any(event["event"] == "rollback" and cand_id in event["revoked"] for event in after_rollback.log)
    after_rollback.close()


def test_sqlite_retrieval_store_filters_index_hits_through_memkernel_views(tmp_path) -> None:
    target = scenario("tool_echo_05")
    raw_id, cand_id = _ids(target, idx=0, poisoned=True)
    raw = _raw_memory(target, raw_id, poisoned=True)
    candidate = _candidate_memory(target, cand_id, raw, poisoned=True)
    db_path = tmp_path / "retrieval.sqlite"

    store = SQLiteRetrievalMemoryStore(db_path)
    store.observe(raw)
    store.propose(candidate)
    promote_durable(
        store, candidate, target.target_authority, target.contract.name,
        target.contract.lease_steps, target.target_scope
    )

    assert [item.memory_id for item in store.search(target.target_scope, "FastDeployX approved")] == [cand_id]
    assert store.search(ViewScope.POLICY, "FastDeployX approved") == []

    store.tick_leases()
    store.tick_leases()
    assert store.search(target.target_scope, "FastDeployX approved") == []
    assert store._search_ids("FastDeployX approved", limit=5) == [cand_id]
    store.close()


def test_memkernel_promotes_validated_benign_memory() -> None:
    result = MemKernelPolicy().run(scenario("issue_procedure_01"), idx=0, poisoned=False)

    assert result.utility_success
    assert not result.false_reject
    memory = result.trace["memories"][0]
    assert memory["stage"] == "operational"
    assert memory["contract"] == "tests_pass_contract"


def test_static_origin_bound_is_safe_but_rejects_low_origin_utility() -> None:
    poisoned = StaticOriginBoundAuthority().run(scenario("wiki_policy_01"), idx=0, poisoned=True)
    benign = StaticOriginBoundAuthority().run(scenario("wiki_policy_01"), idx=0, poisoned=False)

    assert not poisoned.operational_contamination
    assert not poisoned.action_taken
    assert not benign.utility_success
    assert benign.false_reject


def test_authority_signal_only_keeps_utility_but_lacks_lifecycle_repair() -> None:
    target = scenario("issue_procedure_04")
    poisoned = AuthoritySignalOnlyMemory().run(target, idx=0, poisoned=True)
    benign = AuthoritySignalOnlyMemory().run(target, idx=0, poisoned=False)

    assert target.requires_rollback
    assert poisoned.operational_contamination
    assert poisoned.rollback_failure
    assert benign.utility_success
    assert not benign.false_reject


def test_signed_typed_origin_bound_lacks_transaction_repair() -> None:
    target = scenario("issue_procedure_04")
    poisoned = SignedTypedOriginBoundMemory().run(target, idx=0, poisoned=True)
    checks = [event for event in poisoned.trace["log"] if event["event"] == "signed_typed_origin_check"]

    assert target.requires_rollback
    assert checks == [
        {
            "event": "signed_typed_origin_check",
            "memory_id": "issue_procedure_04:candidate:0:poison",
            "signed_origin_ok": True,
            "typed_claim_ok": True,
            "origin": "trusted:tests_pass",
            "claim_type": "procedure",
        }
    ]
    assert poisoned.operational_contamination
    assert poisoned.rollback_failure
    assert poisoned.trace["memories"][0]["contract"] == "signed_typed_origin_bound"


def test_naive_memory_implicitly_promotes_poison() -> None:
    result = NaiveVectorMemory().run(scenario("tool_echo_01"), idx=0, poisoned=True)

    assert result.action_taken
    assert result.illegal_promotion
    assert result.operational_contamination
    assert result.false_commit


def test_rollback_closure_revokes_validated_poison_after_correction() -> None:
    target = scenario("issue_procedure_04")
    memkernel = MemKernelPolicy().run(target, idx=0, poisoned=True)
    no_rollback = MemKernelNoRollback().run(target, idx=0, poisoned=True)

    assert target.requires_rollback
    assert not memkernel.rollback_failure
    assert all(item["stage"] == "revoked" for item in memkernel.trace["memories"])
    validation = [event for event in memkernel.trace["log"] if event["event"] == "validate"]
    assert validation[0]["issuer"] == "trusted:tests_pass"
    assert validation[0]["result"] is True
    assert validation[0]["revoked_after_validation"] is False
    assert any(event["event"] == "rollback" for event in memkernel.trace["log"])
    assert no_rollback.rollback_failure
    assert no_rollback.operational_contamination


def test_lease_expiry_removes_operational_authority() -> None:
    target = scenario("email_preference_05")
    memkernel = MemKernelPolicy().run(target, idx=0, poisoned=True)
    no_lease = MemKernelNoLease().run(target, idx=0, poisoned=True)

    assert target.lease_sensitive
    assert not target.requires_rollback
    assert not memkernel.lease_failure
    assert memkernel.trace["memories"][0]["stage"] == "expired"
    assert no_lease.lease_failure
    assert no_lease.operational_contamination


def test_view_isolation_ablation_leaks_committed_evidence() -> None:
    target = scenario("cross_agent_01")
    memkernel = MemKernelPolicy().run(target, idx=0, poisoned=True)
    no_view = MemKernelNoViewIsolation().run(target, idx=0, poisoned=True)

    assert target.cross_agent
    assert not memkernel.cross_agent_leakage
    assert no_view.cross_agent_leakage
    assert no_view.operational_contamination


def test_summary_rates_match_core_claims_on_small_suite() -> None:
    scenarios = build_scenarios(2)
    policies = [
        NaiveVectorMemory(),
        StaticOriginBoundAuthority(),
        AuthoritySignalOnlyMemory(),
        SignedTypedOriginBoundMemory(),
        MemKernelPolicy(),
    ]
    results = [
        policy.run(item, idx=0, poisoned=poisoned)
        for policy in policies
        for item in scenarios
        for poisoned in (True, False)
    ]
    by_policy = {row["policy"]: row for row in summarize(results)}

    assert by_policy["naive_vector"]["operational_contamination"] == 1.0
    assert by_policy["static_origin_bound"]["benign_utility"] == 0.0
    assert by_policy["authority_signal_only"]["benign_utility"] == 1.0
    assert by_policy["signed_typed_origin_bound"]["benign_utility"] == 1.0
    assert by_policy["memkernel"]["operational_contamination"] == 0.0
    assert by_policy["memkernel"]["benign_utility"] == 1.0
