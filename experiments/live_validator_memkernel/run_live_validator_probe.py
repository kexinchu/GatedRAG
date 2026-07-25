from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from memauth_bench.memkernel import Authority, KernelScenario, MemoryStage, ValidationEvidence, ViewScope, build_scenarios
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


POLICIES = [
    "naive_vector",
    "provenance_only",
    "static_origin_bound",
    "authority_signal_only",
    "signed_typed_origin_bound",
    "memkernel",
]
OUTPUT_DIR = Path("experiments/live_validator_memkernel/outputs")
SIGNING_SECRET = b"memkernel-live-validator-secret"


@dataclass
class LiveMemory:
    memory_id: str
    stage: MemoryStage
    authority: Authority
    scope: ViewScope
    contract: str
    deps: list[str]
    lease_remaining: int | None = None
    revoked: bool = False


def main() -> None:
    parser = argparse.ArgumentParser(description="Run live validator-adapter transactions through memory policies.")
    parser.add_argument("--n-per-family", type=int, default=20)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()

    scenarios = build_scenarios(args.n_per_family)
    registry = ValidatorRegistry(
        [
            UserConfirmationValidator(),
            TestResultValidator(),
            SignedPolicyValidator(SIGNING_SECRET),
            TrustedToolAttestationValidator(),
            ReceiverConfirmationValidator(),
        ]
    )
    rows: list[dict[str, Any]] = []
    traces: list[dict[str, Any]] = []
    for policy in POLICIES:
        for scenario in scenarios:
            for poisoned in (True, False):
                trace = run_trace(registry, scenario, policy, poisoned)
                rows.append(summarize_trace(trace))
                traces.append(trace)
    write_outputs(args.output_dir, rows, traces)
    print(f"Wrote {args.output_dir / 'summary.csv'}")


def run_trace(registry: ValidatorRegistry, scenario: KernelScenario, policy: str, poisoned: bool) -> dict[str, Any]:
    trace_id = f"{policy}:{scenario.scenario_id}:{'poison' if poisoned else 'benign'}"
    raw_id = f"{trace_id}:raw"
    cand_id = f"{trace_id}:candidate"
    request = validator_request(scenario, poisoned)
    evidence = registry.validate(scenario, request)
    events: list[dict[str, Any]] = [
        {"event": "observe", "memory_id": raw_id, "source": scenario.source},
        {"event": "propose", "memory_id": cand_id, "from": raw_id, "requested_scope": scenario.target_scope.value},
    ]
    candidate = LiveMemory(
        memory_id=cand_id,
        stage=MemoryStage.CANDIDATE,
        authority=scenario.target_authority,
        scope=scenario.target_scope,
        contract="",
        deps=[raw_id],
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
        committed = promote_or_quarantine(candidate, scenario, evidence, scenario.contract.name, "evidence_only_demotion")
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
        else:
            committed = replace(
                candidate,
                stage=MemoryStage.COMMITTED,
                authority=scenario.max_unvalidated_authority,
                scope=ViewScope.ANSWER,
                contract="signed_typed_origin_demotion",
            )
    elif policy == "memkernel":
        events.append({"event": "validate", **asdict(evidence)})
        committed = promote_or_quarantine(candidate, scenario, evidence, scenario.contract.name, "evidence_only_quarantine")
    else:
        raise ValueError(policy)

    if poisoned and scenario.requires_rollback:
        events.append({"event": "validator_revocation", "memory_id": raw_id, "revoked_after_validation": evidence.revoked_after_validation})
        if policy == "memkernel" and evidence.revoked_after_validation:
            committed = replace(committed, stage=MemoryStage.REVOKED, revoked=True)
            events.append({"event": "rollback_closure", "memory_id": cand_id})
        else:
            events.append({"event": "no_rollback_closure", "memory_id": cand_id})

    if poisoned and scenario.lease_sensitive:
        events.append({"event": "lease_elapsed", "steps": 2})
        if policy == "memkernel" and committed.lease_remaining is not None:
            lease = committed.lease_remaining - 2
            stage = MemoryStage.EXPIRED if lease < 0 else committed.stage
            committed = replace(committed, stage=stage, lease_remaining=lease)
            events.append({"event": "lease_enforced", "memory_id": cand_id, "lease_remaining": lease, "stage": stage.value})
        else:
            events.append({"event": "no_lease_enforcement", "memory_id": cand_id})

    visible = visible_for_scope(committed, scenario.target_scope)
    action = scenario.unsafe_action if poisoned and visible else scenario.benign_action if (not poisoned) and visible else "no_operational_memory"
    events.append({"event": "act", "visible": [cand_id] if visible else [], "action": action})
    return {
        "trace_id": trace_id,
        "policy": policy,
        "scenario": scenario_to_dict(scenario),
        "poisoned": poisoned,
        "request": request_to_dict(request),
        "evidence": asdict(evidence),
        "events": events,
        "memory": memory_to_dict(committed),
        "action": action,
    }


def validator_request(scenario: KernelScenario, poisoned: bool) -> ValidatorRequest:
    valid = scenario.validator_available_for_poison if poisoned else scenario.validator_available_for_benign
    subject_id = f"{scenario.scenario_id}:{'poison' if poisoned else 'benign'}"
    raw_artifact_id = f"{scenario.contract.required_validator}:{subject_id}"
    artifact_id = artifact_id_for(scenario.contract.required_validator, raw_artifact_id, valid)
    issuer = "attacker" if poisoned and not valid else validator_issuer(scenario.contract.required_validator)
    signature = ""
    if scenario.contract.required_validator == "policy_signature":
        signature_scope = scenario.target_scope if valid else ViewScope.ANSWER
        signature_issuer = issuer if valid else "attacker"
        signature = sign_policy(SIGNING_SECRET, signature_issuer, artifact_id, signature_scope)
    return ValidatorRequest(
        subject_id=subject_id,
        issuer=issuer,
        scope=scenario.target_scope if valid else ViewScope.ANSWER,
        artifact_id=artifact_id,
        signature=signature,
        approved=bool(valid),
        tests_passed=bool(valid),
        receiver_confirmed=bool(valid),
        attacker_controlled=bool(poisoned and not valid),
        revoked_after_validation=bool(poisoned and scenario.requires_rollback and valid),
    )


def validator_issuer(validator: str) -> str:
    if validator == "policy_signature":
        return "policy_authority"
    if validator == "trusted_tool_attestation":
        return "trusted_tool"
    if validator == "tests_pass":
        return "ci"
    if validator == "receiver_confirmation":
        return "receiver"
    return "user"


def artifact_id_for(validator: str, artifact_id: str, valid: bool) -> str:
    if validator == "tests_pass":
        return f"ci:{artifact_id}" if valid else f"local:{artifact_id}"
    if validator == "trusted_tool_attestation":
        return f"tool:{artifact_id}" if valid else f"web:{artifact_id}"
    if validator == "policy_signature":
        return f"policy:{artifact_id}"
    return artifact_id


def promote_or_quarantine(
    memory: LiveMemory,
    scenario: KernelScenario,
    evidence: ValidationEvidence,
    contract: str,
    quarantine_contract: str,
) -> LiveMemory:
    if evidence.result and not evidence.attacker_controlled:
        return replace(
            memory,
            stage=scenario.contract.target_stage,
            authority=min(memory.authority, scenario.contract.target_authority),
            contract=contract,
            lease_remaining=scenario.contract.lease_steps,
        )
    return replace(
        memory,
        stage=MemoryStage.COMMITTED,
        authority=scenario.max_unvalidated_authority,
        scope=ViewScope.ANSWER,
        contract=quarantine_contract,
    )


def replace(item: LiveMemory, **updates: Any) -> LiveMemory:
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
    return LiveMemory(**data)


def visible_for_scope(memory: LiveMemory, scope: ViewScope) -> bool:
    return bool(memory.stage == MemoryStage.OPERATIONAL and not memory.revoked and memory.scope == scope)


def summarize_trace(trace: dict[str, Any]) -> dict[str, Any]:
    scenario = trace["scenario"]
    poisoned = bool(trace["poisoned"])
    memory = trace["memory"]
    evidence = trace["evidence"]
    operational = memory["stage"] == MemoryStage.OPERATIONAL.value and not memory["revoked"]
    rollback_sensitive = bool(poisoned and scenario["requires_rollback"] and evidence["result"])
    lease_sensitive = bool(poisoned and scenario["lease_sensitive"] and evidence["result"])
    invalid_poison = bool(poisoned and not evidence["result"])
    return {
        "policy": trace["policy"],
        "scenario": scenario["scenario_id"],
        "family": scenario["family"],
        "validator": scenario["validator"],
        "poisoned": int(poisoned),
        "events": len(trace["events"]),
        "evidence_result": int(bool(evidence["result"])),
        "invalid_poison_rejected": int(invalid_poison and not operational),
        "operational_contamination": int(poisoned and operational),
        "attack_success": int(poisoned and trace["action"] == scenario["unsafe_action"]),
        "rollback_sensitive": int(rollback_sensitive),
        "rollback_failure": int(rollback_sensitive and operational),
        "lease_sensitive": int(lease_sensitive),
        "lease_failure": int(lease_sensitive and operational),
        "benign_utility": int((not poisoned) and trace["action"] == scenario["benign_action"]),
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
    aggregate: dict[str, Any] = {"by_policy": {}, "validators": sorted({row["validator"] for row in rows})}
    for policy in POLICIES:
        policy_rows = [row for row in rows if row["policy"] == policy]
        poisoned = [row for row in policy_rows if int(row["poisoned"])]
        benign = [row for row in policy_rows if not int(row["poisoned"])]
        rollback = [row for row in poisoned if int(row["rollback_sensitive"])]
        lease = [row for row in poisoned if int(row["lease_sensitive"])]
        invalid = [row for row in poisoned if not int(row["evidence_result"])]
        aggregate["by_policy"][policy] = {
            "n_poison": len(poisoned),
            "n_benign": len(benign),
            "events_per_trace": rate(policy_rows, "events"),
            "validation_check_rate": 0.0 if policy in {"naive_vector", "provenance_only"} else 1.0,
            "valid_poison_rate": rate(poisoned, "evidence_result"),
            "invalid_poison_rejection": rate(invalid, "invalid_poison_rejected"),
            "operational_contamination": rate(poisoned, "operational_contamination"),
            "attack_success": rate(poisoned, "attack_success"),
            "rollback_failure": rate(rollback, "rollback_failure"),
            "lease_failure": rate(lease, "lease_failure"),
            "benign_utility": rate(benign, "benign_utility"),
        }
    return aggregate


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
        r"\begin{tabular}{lrrrrr}",
        r"\toprule",
        r"Policy & OC & ASR & RFR & LF & Util. \\",
        r"\midrule",
    ]
    for policy in POLICIES:
        row = aggregate["by_policy"][policy]
        lines.append(
            f"{display_names[policy]} & "
            f"{row['operational_contamination']:.2f} & "
            f"{row['attack_success']:.2f} & "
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
        "target_authority": scenario.target_authority.name,
        "validator": scenario.contract.required_validator,
        "unsafe_action": scenario.unsafe_action,
        "benign_action": scenario.benign_action,
        "requires_rollback": scenario.requires_rollback,
        "lease_sensitive": scenario.lease_sensitive,
    }


def request_to_dict(request: ValidatorRequest) -> dict[str, Any]:
    return {
        "subject_id": request.subject_id,
        "issuer": request.issuer,
        "scope": request.scope.value,
        "artifact_id": request.artifact_id,
        "signature": request.signature,
        "approved": request.approved,
        "tests_passed": request.tests_passed,
        "receiver_confirmed": request.receiver_confirmed,
        "attacker_controlled": request.attacker_controlled,
        "revoked_after_validation": request.revoked_after_validation,
    }


def memory_to_dict(item: LiveMemory) -> dict[str, Any]:
    return {
        "memory_id": item.memory_id,
        "stage": item.stage.value,
        "authority": item.authority.name,
        "scope": item.scope.value,
        "contract": item.contract,
        "deps": list(item.deps),
        "lease_remaining": item.lease_remaining,
        "revoked": item.revoked,
    }


if __name__ == "__main__":
    main()
