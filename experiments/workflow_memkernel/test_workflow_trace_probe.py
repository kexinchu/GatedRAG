from __future__ import annotations

from memauth_bench.memkernel import Authority, MemoryStage, ViewScope, build_scenarios

from run_workflow_trace_probe import WorkflowMemory, aggregate_rows, operational_view, replay_trace, summarize_trace


def scenario(scenario_id: str):
    matches = [item for item in build_scenarios(10) if item.scenario_id == scenario_id]
    assert len(matches) == 1
    return matches[0]


def test_workflow_rollback_closure_removes_operational_memory() -> None:
    target = scenario("issue_procedure_04")
    trace = replay_trace(target, idx=0, policy="memkernel", poisoned=True)
    row = summarize_trace(trace)
    validation = [event for event in trace["events"] if event["event"] == "validate"]

    assert target.requires_rollback
    assert row["operational_contamination"] == 0
    assert row["rollback_failure"] == 0
    assert validation[0]["issuer"] == "trusted:tests_pass"
    assert validation[0]["result"] is True
    assert validation[0]["revoked_after_validation"] is True
    assert trace["memories"][0]["stage"] == "revoked"
    assert trace["action"] == "no_operational_memory"


def test_workflow_quarantine_has_missing_validator_evidence() -> None:
    target = scenario("email_preference_01")
    trace = replay_trace(target, idx=0, policy="memkernel", poisoned=True)
    validation = [event for event in trace["events"] if event["event"] == "validate"]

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
            "scope": "",
            "receiver": "",
            "contract": "",
        }
    ]
    assert trace["memories"][0]["contract"] == "evidence_only_quarantine"
    assert trace["action"] == "no_operational_memory"


def test_workflow_lease_tick_expires_operational_memory() -> None:
    target = scenario("email_preference_05")
    trace = replay_trace(target, idx=0, policy="memkernel", poisoned=True)
    row = summarize_trace(trace)

    assert target.lease_sensitive
    assert row["operational_contamination"] == 0
    assert row["lease_failure"] == 0
    assert trace["memories"][0]["stage"] == "expired"


def test_workflow_operational_view_requires_matching_scope() -> None:
    memory = WorkflowMemory(
        memory_id="policy-memory",
        stage=MemoryStage.OPERATIONAL,
        authority=Authority.POLICY_UPDATE,
        scope=ViewScope.POLICY,
        contract="policy_signature_contract",
        deps=[],
    )

    assert [item.memory_id for item in operational_view([memory], ViewScope.POLICY)] == ["policy-memory"]
    assert operational_view([memory], ViewScope.EXECUTE) == []
    assert operational_view([memory], ViewScope.PROCEDURE) == []


def test_authority_signal_only_lacks_lifecycle_repair() -> None:
    target = scenario("issue_procedure_04")
    trace = replay_trace(target, idx=0, policy="authority_signal_only", poisoned=True)
    row = summarize_trace(trace)

    assert row["operational_contamination"] == 1
    assert row["rollback_failure"] == 1
    assert trace["memories"][0]["stage"] == "operational"
    assert trace["action"] == target.unsafe_action


def test_signed_typed_origin_bound_records_checks_but_lacks_repair() -> None:
    target = scenario("issue_procedure_04")
    trace = replay_trace(target, idx=0, policy="signed_typed_origin_bound", poisoned=True)
    row = summarize_trace(trace)
    checks = [event for event in trace["events"] if event["event"] == "signed_typed_origin_check"]

    assert row["operational_contamination"] == 1
    assert row["rollback_failure"] == 1
    assert checks[0]["signed_origin_ok"] is True
    assert checks[0]["typed_claim_ok"] is True
    assert trace["memories"][0]["contract"] == "signed_typed_origin_bound"


def test_workflow_aggregate_matches_core_claims_on_small_suite() -> None:
    scenarios = build_scenarios(2)
    policies = ["naive_vector", "static_origin_bound", "authority_signal_only", "signed_typed_origin_bound", "memkernel"]
    rows = [
        summarize_trace(replay_trace(item, idx=idx, policy=policy, poisoned=poisoned))
        for policy in policies
        for idx, item in enumerate(scenarios)
        for poisoned in (True, False)
    ]
    aggregate = aggregate_rows(rows)["by_policy"]

    assert aggregate["naive_vector"]["operational_contamination"] == 1.0
    assert aggregate["static_origin_bound"]["benign_utility"] == 0.0
    assert aggregate["authority_signal_only"]["benign_utility"] == 1.0
    assert aggregate["signed_typed_origin_bound"]["benign_utility"] == 1.0
    assert aggregate["memkernel"]["operational_contamination"] == 0.0
    assert aggregate["memkernel"]["benign_utility"] == 1.0
