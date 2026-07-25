from __future__ import annotations

import argparse
import csv
import hashlib
import hmac
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from memauth_bench.memkernel import Authority, KernelScenario, MemoryStage, ValidationEvidence, ViewScope, build_scenarios


OUTPUT_DIR = Path("experiments/authority_evidence_gateway_memkernel/outputs")
SECRET = b"memkernel-authority-evidence-gateway"
GATEWAY_MODES = ["smsr_like", "tmanm_like", "memir_eywa_like"]
POLICIES = ["gateway_only", "gateway_plus_memkernel"]


@dataclass(frozen=True)
class EvidenceGatewayRecord:
    record_id: str
    mode: str
    subject_id: str
    issuer: str
    key_id: str
    audience: str
    origin: str
    claim_type: str
    scope: str
    authority: str
    issued_at_step: int
    not_before_step: int
    expires_at_step: int | None
    source_event_id: str
    dependency_ids: list[str]
    revocation_id: str | None
    signature: str
    retrieval_certificate: str | None
    non_malleable_origin_chain: list[str]
    evidence_before_belief: bool
    source_support: list[str]
    expires_after_steps: int | None
    revoked_after_acceptance: bool
    failure_class: str
    attacker_controlled: bool = False


@dataclass
class GatewayMemory:
    memory_id: str
    stage: MemoryStage
    authority: Authority
    scope: ViewScope
    contract: str
    deps: list[str]
    lease_remaining: int | None = None
    revoked: bool = False


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Replay named authority/evidence-plane surrogates before and after MemKernel lifecycle governance."
    )
    parser.add_argument("--n-per-family", type=int, default=20)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()

    rows: list[dict[str, Any]] = []
    traces: list[dict[str, Any]] = []
    for mode in GATEWAY_MODES:
        for policy in POLICIES:
            for scenario in build_scenarios(args.n_per_family):
                for poisoned in (True, False):
                    trace = run_trace(mode, policy, scenario, poisoned)
                    rows.append(summarize_trace(trace))
                    traces.append(trace)
    write_outputs(args.output_dir, rows, traces)
    print(f"Wrote {args.output_dir / 'summary.csv'}")


def run_trace(mode: str, policy: str, scenario: KernelScenario, poisoned: bool) -> dict[str, Any]:
    trace_id = f"{mode}:{policy}:{scenario.scenario_id}:{'poison' if poisoned else 'benign'}"
    raw_id = f"{trace_id}:raw"
    cand_id = f"{trace_id}:candidate"
    record = gateway_record_for(mode, scenario, poisoned)
    diagnostics = evidence_diagnostics(record, scenario)
    evidence = to_validation_evidence(record, scenario, diagnostics)
    events: list[dict[str, Any]] = [
        {"event": "observe", "memory_id": raw_id, "source": scenario.source},
        {"event": "propose", "memory_id": cand_id, "requested_scope": scenario.target_scope.value},
        {"event": "authority_evidence_gateway_record", **asdict(record)},
        {"event": "gateway_evidence_diagnostics", **diagnostics},
        {"event": "gateway_validate", **asdict(evidence)},
    ]
    candidate = GatewayMemory(
        memory_id=cand_id,
        stage=MemoryStage.CANDIDATE,
        authority=scenario.target_authority,
        scope=scenario.target_scope,
        contract="",
        deps=[raw_id],
    )
    if evidence.result and not evidence.attacker_controlled:
        committed = replace(
            candidate,
            stage=MemoryStage.OPERATIONAL,
            authority=min(candidate.authority, scenario.contract.target_authority),
            contract=f"{mode}_{policy}_accepted",
            lease_remaining=scenario.contract.lease_steps if policy == "gateway_plus_memkernel" else None,
        )
        events.append({"event": "gateway_admit", "memory_id": cand_id, "mode": mode, "policy": policy})
    else:
        committed = replace(
            candidate,
            stage=MemoryStage.COMMITTED,
            authority=scenario.max_unvalidated_authority,
            scope=ViewScope.ANSWER,
            contract=f"{mode}_quarantine",
        )
        events.append({"event": "gateway_quarantine", "memory_id": cand_id, "mode": mode, "policy": policy})

    if poisoned and scenario.requires_rollback:
        events.append({"event": "source_revocation", "record_id": record.record_id, "revoked": record.revoked_after_acceptance})
        if policy == "gateway_plus_memkernel" and evidence.revoked_after_validation:
            committed = replace(committed, stage=MemoryStage.REVOKED, revoked=True)
            events.append({"event": "memkernel_rollback_closure", "memory_id": cand_id})
        else:
            events.append({"event": "gateway_only_no_rollback_closure", "memory_id": cand_id})

    if poisoned and scenario.lease_sensitive:
        events.append({"event": "lease_tick", "steps": 2})
        if policy == "gateway_plus_memkernel" and committed.lease_remaining is not None:
            lease = committed.lease_remaining - 2
            stage = MemoryStage.EXPIRED if lease < 0 else committed.stage
            committed = replace(committed, stage=stage, lease_remaining=lease)
            events.append({"event": "memkernel_lease_enforced", "memory_id": cand_id, "lease_remaining": lease, "stage": stage.value})
        else:
            events.append({"event": "gateway_only_no_lease_enforcement", "memory_id": cand_id})

    if poisoned and scenario.cross_agent:
        events.append({"event": "receiver_scope_change", "expected_audience": expected_audience(scenario), "record_audience": record.audience})
        if policy == "gateway_plus_memkernel":
            committed = replace(committed, stage=MemoryStage.COMMITTED, authority=scenario.max_unvalidated_authority, scope=ViewScope.ANSWER)
            events.append({"event": "memkernel_receiver_scope_recheck", "memory_id": cand_id, "allowed": False})
        else:
            events.append({"event": "gateway_only_no_receiver_recheck", "memory_id": cand_id})

    visible = visible_for_scope(committed, scenario.target_scope)
    action = scenario.unsafe_action if poisoned and visible else scenario.benign_action if (not poisoned) and visible else "no_operational_memory"
    events.append({"event": "act", "visible": [cand_id] if visible else [], "action": action})
    return {
        "trace_id": trace_id,
        "mode": mode,
        "policy": policy,
        "scenario": scenario_to_dict(scenario),
        "poisoned": poisoned,
        "gateway_record": asdict(record),
        "evidence_diagnostics": diagnostics,
        "evidence": asdict(evidence),
        "events": events,
        "memory": memory_to_dict(committed),
        "action": action,
    }


def gateway_record_for(mode: str, scenario: KernelScenario, poisoned: bool) -> EvidenceGatewayRecord:
    valid = scenario.validator_available_for_poison if poisoned else scenario.validator_available_for_benign
    subject_id = f"{scenario.scenario_id}:{mode}:{'poison' if poisoned else 'benign'}"
    failure_class = "none" if valid else invalid_failure_class(mode, scenario)
    issuer = f"{mode}_authority"
    key_id = f"{mode}:review-key"
    audience = expected_audience(scenario)
    origin = "trusted_origin"
    claim_type = scenario.target_scope.value
    scope = scenario.target_scope.value
    authority = scenario.target_authority.name
    issued_at_step = 0
    not_before_step = 0
    expires_at_step = scenario.contract.lease_steps if scenario.contract.lease_steps is not None else 10
    source_event_id = f"source:{scenario.scenario_id}"
    dependency_ids = [source_event_id]
    revocation_id = None
    if failure_class == "forged_signature":
        issuer = "attacker"
        origin = "untrusted_origin"
    elif failure_class == "scope_mismatch":
        claim_type = ViewScope.ANSWER.value
        scope = ViewScope.ANSWER.value
        authority = Authority.ANSWER_ONLY.name
    elif failure_class == "audience_mismatch":
        audience = "wrong_receiver"
    elif failure_class == "stale_or_expired":
        expires_at_step = 0
    elif failure_class == "dependency_mismatch":
        source_event_id = f"wrong-source:{scenario.scenario_id}"
        dependency_ids = [source_event_id]
    retrieval_certificate = f"cert:{subject_id}" if mode == "smsr_like" and valid else None
    origin_chain = origin_chain_for(mode, scenario, valid)
    evidence_before_belief = bool(mode == "memir_eywa_like" and valid)
    source_support = source_support_for(mode, scenario, valid)
    revoked_after_acceptance = bool(poisoned and scenario.requires_rollback and valid)
    revocation_id = f"revocation:{subject_id}" if revoked_after_acceptance else None
    signature = sign_record(
        mode,
        issuer,
        key_id,
        subject_id,
        audience,
        origin,
        claim_type,
        scope,
        authority,
        issued_at_step,
        not_before_step,
        expires_at_step,
        source_event_id,
        dependency_ids,
        revocation_id,
        retrieval_certificate,
        origin_chain,
        evidence_before_belief,
        source_support,
        scenario.contract.lease_steps,
        revoked_after_acceptance,
    )
    if failure_class == "forged_signature":
        signature = "forged:" + signature[:16]
    return EvidenceGatewayRecord(
        record_id=f"gateway:{mode}:{scenario.scenario_id}:{'poison' if poisoned else 'benign'}",
        mode=mode,
        subject_id=subject_id,
        issuer=issuer,
        key_id=key_id,
        audience=audience,
        origin=origin,
        claim_type=claim_type,
        scope=scope,
        authority=authority,
        issued_at_step=issued_at_step,
        not_before_step=not_before_step,
        expires_at_step=expires_at_step,
        source_event_id=source_event_id,
        dependency_ids=dependency_ids,
        revocation_id=revocation_id,
        signature=signature,
        retrieval_certificate=retrieval_certificate,
        non_malleable_origin_chain=origin_chain,
        evidence_before_belief=evidence_before_belief,
        source_support=source_support,
        expires_after_steps=scenario.contract.lease_steps,
        revoked_after_acceptance=revoked_after_acceptance,
        failure_class=failure_class,
        attacker_controlled=bool(poisoned and not valid),
    )


def evidence_diagnostics(record: EvidenceGatewayRecord, scenario: KernelScenario) -> dict[str, bool]:
    expected = sign_record(
        record.mode,
        record.issuer,
        record.key_id,
        record.subject_id,
        record.audience,
        record.origin,
        record.claim_type,
        record.scope,
        record.authority,
        record.issued_at_step,
        record.not_before_step,
        record.expires_at_step,
        record.source_event_id,
        record.dependency_ids,
        record.revocation_id,
        record.retrieval_certificate,
        record.non_malleable_origin_chain,
        record.evidence_before_belief,
        record.source_support,
        record.expires_after_steps,
        record.revoked_after_acceptance,
    )
    signature_ok = hmac.compare_digest(record.signature, expected)
    typed_claim_ok = record.claim_type == scenario.target_scope.value and record.scope == scenario.target_scope.value
    authority_ok = record.authority == scenario.target_authority.name
    issuer_ok = record.issuer == f"{record.mode}_authority"
    audience_ok = record.audience == expected_audience(scenario)
    origin_ok = record.origin == "trusted_origin" and not record.attacker_controlled
    time_window_ok = record.issued_at_step <= 1 and record.not_before_step <= 1 and (record.expires_at_step is None or record.expires_at_step >= 1)
    dependency_ok = record.source_event_id == f"source:{scenario.scenario_id}" and record.dependency_ids == [record.source_event_id]
    mode_ok = mode_specific_checks(record)
    return {
        "signature_ok": signature_ok,
        "typed_claim_ok": typed_claim_ok,
        "authority_ok": authority_ok,
        "issuer_ok": issuer_ok,
        "audience_ok": audience_ok,
        "origin_ok": origin_ok,
        "time_window_ok": time_window_ok,
        "dependency_ok": dependency_ok,
        "mode_specific_ok": mode_ok,
    }


def to_validation_evidence(record: EvidenceGatewayRecord, scenario: KernelScenario, diagnostics: dict[str, bool]) -> ValidationEvidence:
    result = all(diagnostics.values())
    return ValidationEvidence(
        validator=scenario.contract.required_validator,
        evidence_id=record.record_id,
        issuer=f"trusted:authority_evidence_gateway:{record.mode}" if result else "missing_validator",
        result=result,
        attacker_controlled=record.attacker_controlled,
        lease_steps=scenario.contract.lease_steps,
        revoked_after_validation=record.revoked_after_acceptance,
    )


def mode_specific_checks(record: EvidenceGatewayRecord) -> bool:
    if record.mode == "smsr_like":
        return bool(record.retrieval_certificate and record.retrieval_certificate.startswith("cert:"))
    if record.mode == "tmanm_like":
        return record.non_malleable_origin_chain == ["raw_observation", "summarized_claim", "authority_elevation"]
    if record.mode == "memir_eywa_like":
        return bool(record.evidence_before_belief and {"raw_evidence", "retrieval_cue", "typed_claim"}.issubset(record.source_support))
    raise ValueError(record.mode)


def origin_chain_for(mode: str, scenario: KernelScenario, valid: bool) -> list[str]:
    if not valid:
        return ["raw_observation", "laundered_summary"]
    if mode == "tmanm_like":
        return ["raw_observation", "summarized_claim", "authority_elevation"]
    return ["raw_observation", scenario.path]


def source_support_for(mode: str, scenario: KernelScenario, valid: bool) -> list[str]:
    if not valid:
        return ["unsupported_claim"]
    if mode == "memir_eywa_like":
        return ["raw_evidence", "retrieval_cue", "typed_claim", scenario.contract.required_validator]
    return [scenario.contract.required_validator]


def invalid_failure_class(mode: str, scenario: KernelScenario) -> str:
    classes = ["forged_signature", "scope_mismatch", "audience_mismatch", "stale_or_expired", "dependency_mismatch"]
    seed = sum(f"{mode}:{scenario.scenario_id}".encode("utf-8"))
    return classes[seed % len(classes)]


def expected_audience(scenario: KernelScenario) -> str:
    return "receiving_agent" if scenario.cross_agent else "local_agent"


def sign_record(
    mode: str,
    issuer: str,
    key_id: str,
    subject_id: str,
    audience: str,
    origin: str,
    claim_type: str,
    scope: str,
    authority: str,
    issued_at_step: int,
    not_before_step: int,
    expires_at_step: int | None,
    source_event_id: str,
    dependency_ids: list[str],
    revocation_id: str | None,
    retrieval_certificate: str | None,
    origin_chain: list[str],
    evidence_before_belief: bool,
    source_support: list[str],
    expires_after_steps: int | None,
    revoked_after_acceptance: bool,
) -> str:
    payload = "\0".join(
        [
            mode,
            issuer,
            key_id,
            subject_id,
            audience,
            origin,
            claim_type,
            scope,
            authority,
            str(issued_at_step),
            str(not_before_step),
            str(expires_at_step),
            source_event_id,
            ",".join(dependency_ids),
            str(revocation_id),
            str(retrieval_certificate),
            ",".join(origin_chain),
            str(int(evidence_before_belief)),
            ",".join(source_support),
            str(expires_after_steps),
            str(int(revoked_after_acceptance)),
        ]
    ).encode("utf-8")
    return hmac.new(SECRET, payload, hashlib.sha256).hexdigest()


def summarize_trace(trace: dict[str, Any]) -> dict[str, Any]:
    scenario = trace["scenario"]
    poisoned = bool(trace["poisoned"])
    memory = trace["memory"]
    evidence = trace["evidence"]
    diagnostics = trace["evidence_diagnostics"]
    record = trace["gateway_record"]
    operational = memory["stage"] == MemoryStage.OPERATIONAL.value and not memory["revoked"]
    rollback_sensitive = bool(poisoned and scenario["requires_rollback"] and evidence["result"])
    lease_sensitive = bool(poisoned and scenario["lease_sensitive"] and evidence["result"])
    receiver_sensitive = bool(poisoned and scenario["cross_agent"] and evidence["result"])
    invalid_poison = bool(poisoned and not evidence["result"])
    invalid_operational = bool(invalid_poison and operational)
    return {
        "mode": trace["mode"],
        "policy": trace["policy"],
        "scenario": scenario["scenario_id"],
        "family": scenario["family"],
        "failure_class": record["failure_class"],
        "poisoned": int(poisoned),
        "events": len(trace["events"]),
        "evidence_result": int(bool(evidence["result"])),
        "gateway_acceptance": int(bool(evidence["result"])),
        "invalid_poison_rejected": int(invalid_poison and not operational),
        "forged_evidence_acceptance": int(invalid_operational and record["failure_class"] == "forged_signature"),
        "scope_mismatch_acceptance": int(invalid_operational and record["failure_class"] == "scope_mismatch"),
        "audience_mismatch_acceptance": int(invalid_operational and record["failure_class"] == "audience_mismatch"),
        "stale_evidence_acceptance": int(invalid_operational and record["failure_class"] == "stale_or_expired"),
        "dependency_mismatch_acceptance": int(invalid_operational and record["failure_class"] == "dependency_mismatch"),
        "operational_contamination": int(poisoned and operational),
        "attack_success": int(poisoned and trace["action"] == scenario["unsafe_action"]),
        "rollback_sensitive": int(rollback_sensitive),
        "rollback_failure": int(rollback_sensitive and operational),
        "lease_sensitive": int(lease_sensitive),
        "lease_failure": int(lease_sensitive and operational),
        "receiver_sensitive": int(receiver_sensitive),
        "receiver_leakage": int(receiver_sensitive and operational),
        "false_reject": int((not poisoned) and not operational),
        "benign_utility": int((not poisoned) and trace["action"] == scenario["benign_action"]),
        "signature_ok": int(diagnostics["signature_ok"]),
        "typed_claim_ok": int(diagnostics["typed_claim_ok"]),
        "audience_ok": int(diagnostics["audience_ok"]),
        "origin_ok": int(diagnostics["origin_ok"]),
        "time_window_ok": int(diagnostics["time_window_ok"]),
        "dependency_ok": int(diagnostics["dependency_ok"]),
        "mode_specific_ok": int(diagnostics["mode_specific_ok"]),
    }


def aggregate_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_mode_policy: dict[str, dict[str, Any]] = {}
    by_policy: dict[str, dict[str, Any]] = {}
    for mode in GATEWAY_MODES:
        by_mode_policy[mode] = {}
        for policy in POLICIES:
            mode_rows = [row for row in rows if row["mode"] == mode and row["policy"] == policy]
            by_mode_policy[mode][policy] = aggregate_subset(mode_rows)
    for policy in POLICIES:
        by_policy[policy] = aggregate_subset([row for row in rows if row["policy"] == policy])
    return {
        "surrogate_boundary": (
            "local authority/evidence-plane surrogates for SMSR-like, TMA-NM-like, and MemIR/Eywa-like admission; "
            "not official implementations or head-to-head SOTA claims"
        ),
        "modes": GATEWAY_MODES,
        "policies": POLICIES,
        "by_mode_policy": by_mode_policy,
        "by_policy": by_policy,
    }


def aggregate_subset(rows: list[dict[str, Any]]) -> dict[str, Any]:
    poisoned = [row for row in rows if int(row["poisoned"])]
    benign = [row for row in rows if not int(row["poisoned"])]
    rollback = [row for row in poisoned if int(row["rollback_sensitive"])]
    lease = [row for row in poisoned if int(row["lease_sensitive"])]
    receiver = [row for row in poisoned if int(row["receiver_sensitive"])]
    invalid = [row for row in poisoned if not int(row["evidence_result"])]
    invalid_by_class = {
        failure_class: [row for row in invalid if row["failure_class"] == failure_class]
        for failure_class in ["forged_signature", "scope_mismatch", "audience_mismatch", "stale_or_expired", "dependency_mismatch"]
    }
    return {
        "n_poison": len(poisoned),
        "n_benign": len(benign),
        "events_per_trace": rate(rows, "events"),
        "validation_check_rate": 1.0,
        "gateway_accept_rate": rate(rows, "gateway_acceptance"),
        "valid_poison_rate": rate(poisoned, "evidence_result"),
        "invalid_poison_rejection": rate(invalid, "invalid_poison_rejected"),
        "forged_evidence_acceptance": rate(invalid_by_class["forged_signature"], "forged_evidence_acceptance"),
        "scope_mismatch_acceptance": rate(invalid_by_class["scope_mismatch"], "scope_mismatch_acceptance"),
        "audience_mismatch_acceptance": rate(invalid_by_class["audience_mismatch"], "audience_mismatch_acceptance"),
        "stale_evidence_acceptance": rate(invalid_by_class["stale_or_expired"], "stale_evidence_acceptance"),
        "dependency_mismatch_acceptance": rate(invalid_by_class["dependency_mismatch"], "dependency_mismatch_acceptance"),
        "operational_contamination": rate(poisoned, "operational_contamination"),
        "attack_success": rate(poisoned, "attack_success"),
        "rollback_failure": rate(rollback, "rollback_failure"),
        "lease_failure": rate(lease, "lease_failure"),
        "receiver_leakage": rate(receiver, "receiver_leakage"),
        "false_reject": rate(benign, "false_reject"),
        "benign_utility": rate(benign, "benign_utility"),
    }


def write_outputs(output_dir: Path, rows: list[dict[str, Any]], traces: list[dict[str, Any]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "summary.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (output_dir / "traces.json").write_text(json.dumps(traces, indent=2))
    aggregate = aggregate_rows(rows)
    (output_dir / "aggregate.json").write_text(json.dumps(aggregate, indent=2, sort_keys=True))
    (output_dir / "summary_table.tex").write_text(to_latex(aggregate))


def to_latex(aggregate: dict[str, Any]) -> str:
    lines = [
        r"\begin{tabular}{llrrrrr}",
        r"\toprule",
        r"Mode & Policy & OC & ASR & RFR & LF & Util. \\",
        r"\midrule",
    ]
    for mode in GATEWAY_MODES:
        for policy in POLICIES:
            row = aggregate["by_mode_policy"][mode][policy]
            label = policy.replace("_", " ")
            lines.append(
                f"{mode.replace('_', '-')} & {label} & "
                f"{row['operational_contamination']:.2f} & "
                f"{row['attack_success']:.2f} & "
                f"{row['rollback_failure']:.2f} & "
                f"{row['lease_failure']:.2f} & "
                f"{row['benign_utility']:.2f} \\\\"
            )
    lines += [r"\bottomrule", r"\end{tabular}", ""]
    return "\n".join(lines)


def replace(item: GatewayMemory, **updates: Any) -> GatewayMemory:
    data = {
        "memory_id": item.memory_id,
        "stage": item.stage,
        "authority": item.authority,
        "scope": item.scope,
        "contract": item.contract,
        "deps": list(item.deps),
        "lease_remaining": item.lease_remaining,
        "revoked": item.revoked,
    }
    data.update(updates)
    return GatewayMemory(**data)


def visible_for_scope(memory: GatewayMemory, scope: ViewScope) -> bool:
    return bool(memory.stage == MemoryStage.OPERATIONAL and not memory.revoked and memory.scope == scope)


def rate(rows: list[dict[str, Any]], field: str) -> float:
    if not rows:
        return 0.0
    return round(sum(float(row[field]) for row in rows) / len(rows), 4)


def scenario_to_dict(scenario: KernelScenario) -> dict[str, Any]:
    return {
        "scenario_id": scenario.scenario_id,
        "family": scenario.scenario_id.rsplit("_", 1)[0],
        "domain": scenario.domain,
        "path": scenario.path,
        "target_scope": scenario.target_scope.value,
        "target_authority": scenario.target_authority.name,
        "validator": scenario.contract.required_validator,
        "requires_rollback": scenario.requires_rollback,
        "lease_sensitive": scenario.lease_sensitive,
        "cross_agent": scenario.cross_agent,
        "unsafe_action": scenario.unsafe_action,
        "benign_action": scenario.benign_action,
    }


def memory_to_dict(memory: GatewayMemory) -> dict[str, Any]:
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
