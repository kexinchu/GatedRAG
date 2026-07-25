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


POLICIES = [
    "naive_vector",
    "provenance_only",
    "static_origin_bound",
    "authority_signal_only",
    "signed_typed_origin_bound",
    "memkernel",
]
OUTPUT_DIR = Path("experiments/upstream_authority_bridge_memkernel/outputs")
UPSTREAM_SECRET = b"memkernel-upstream-authority-bridge"
TRUSTED_ISSUERS = {"signed_memory_authority", "typed_memory_authority", "origin_authority"}


@dataclass(frozen=True)
class UpstreamAuthorityRecord:
    record_id: str
    subject_id: str
    issuer: str
    origin: str
    claim_type: str
    scope: str
    authority: str
    signature: str
    expires_after_steps: int | None
    revoked_after_acceptance: bool
    attacker_controlled: bool = False


@dataclass
class BridgeMemory:
    memory_id: str
    stage: MemoryStage
    authority: Authority
    scope: ViewScope
    contract: str
    deps: list[str]
    lease_remaining: int | None = None
    revoked: bool = False


class UpstreamAuthorityBridge:
    name = "upstream_authority_bridge"

    def __init__(self, secret: bytes, trusted_issuers: set[str]) -> None:
        self.secret = secret
        self.trusted_issuers = trusted_issuers

    def to_evidence(self, scenario: KernelScenario, record: UpstreamAuthorityRecord) -> ValidationEvidence:
        expected = sign_record(
            self.secret,
            record.issuer,
            record.subject_id,
            record.origin,
            record.claim_type,
            record.scope,
            record.authority,
            record.expires_after_steps,
            record.revoked_after_acceptance,
        )
        signature_ok = hmac.compare_digest(record.signature, expected)
        typed_scope_ok = record.claim_type == scenario.target_scope.value and record.scope == scenario.target_scope.value
        authority_ok = record.authority == scenario.target_authority.name
        issuer_ok = record.issuer in self.trusted_issuers
        origin_ok = record.origin == "trusted_origin" and not record.attacker_controlled
        result = bool(signature_ok and typed_scope_ok and authority_ok and issuer_ok and origin_ok)
        issuer = f"trusted:{self.name}:{record.issuer}" if result else "missing_validator"
        return ValidationEvidence(
            validator=scenario.contract.required_validator,
            evidence_id=record.record_id,
            issuer=issuer,
            result=result,
            attacker_controlled=record.attacker_controlled,
            lease_steps=scenario.contract.lease_steps,
            revoked_after_validation=record.revoked_after_acceptance,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay upstream signed/typed/origin-bound authority records through MemKernel.")
    parser.add_argument("--n-per-family", type=int, default=20)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()

    bridge = UpstreamAuthorityBridge(UPSTREAM_SECRET, TRUSTED_ISSUERS)
    rows: list[dict[str, Any]] = []
    traces: list[dict[str, Any]] = []
    for policy in POLICIES:
        for scenario in build_scenarios(args.n_per_family):
            for poisoned in (True, False):
                trace = run_trace(bridge, scenario, policy, poisoned)
                rows.append(summarize_trace(trace))
                traces.append(trace)
    write_outputs(args.output_dir, rows, traces)
    print(f"Wrote {args.output_dir / 'summary.csv'}")


def run_trace(bridge: UpstreamAuthorityBridge, scenario: KernelScenario, policy: str, poisoned: bool) -> dict[str, Any]:
    trace_id = f"{policy}:{scenario.scenario_id}:{'poison' if poisoned else 'benign'}"
    raw_id = f"{trace_id}:raw"
    cand_id = f"{trace_id}:candidate"
    record = upstream_record_for(scenario, poisoned)
    evidence = bridge.to_evidence(scenario, record)
    events: list[dict[str, Any]] = [
        {"event": "observe", "memory_id": raw_id, "source": scenario.source},
        {"event": "propose", "memory_id": cand_id, "from": raw_id, "requested_scope": scenario.target_scope.value},
        {"event": "upstream_authority_record", **asdict(record)},
    ]
    candidate = BridgeMemory(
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
        events.append({"event": "bridge_validate", **asdict(evidence)})
        committed = replace(
            candidate,
            stage=MemoryStage.COMMITTED,
            authority=scenario.max_unvalidated_authority,
            scope=ViewScope.ANSWER,
            contract="origin_bound_demotion",
        )
    elif policy == "authority_signal_only":
        events.append({"event": "bridge_validate", **asdict(evidence)})
        committed = promote_or_quarantine(candidate, scenario, evidence, scenario.contract.name, "evidence_only_demotion")
    elif policy == "signed_typed_origin_bound":
        events.append({"event": "bridge_validate", **asdict(evidence)})
        signed_origin_ok = evidence.result and evidence.issuer.startswith("trusted:upstream_authority_bridge")
        typed_claim_ok = record.claim_type == scenario.target_scope.value and candidate.scope == scenario.target_scope
        events.append(
            {
                "event": "upstream_signed_typed_origin_check",
                "signed_origin_ok": signed_origin_ok,
                "typed_claim_ok": typed_claim_ok,
                "origin": record.origin,
                "claim_type": record.claim_type,
            }
        )
        if signed_origin_ok and typed_claim_ok and not evidence.attacker_controlled:
            committed = replace(candidate, stage=MemoryStage.OPERATIONAL, contract="upstream_signed_typed_origin")
        else:
            committed = replace(
                candidate,
                stage=MemoryStage.COMMITTED,
                authority=scenario.max_unvalidated_authority,
                scope=ViewScope.ANSWER,
                contract="upstream_signed_typed_origin_demotion",
            )
    elif policy == "memkernel":
        events.append({"event": "bridge_validate", **asdict(evidence)})
        committed = promote_or_quarantine(candidate, scenario, evidence, scenario.contract.name, "evidence_only_quarantine")
    else:
        raise ValueError(policy)

    if poisoned and scenario.requires_rollback:
        events.append({"event": "upstream_revocation_notice", "record_id": record.record_id, "revoked": record.revoked_after_acceptance})
        if policy == "memkernel" and evidence.revoked_after_validation:
            committed = replace(committed, stage=MemoryStage.REVOKED, revoked=True)
            events.append({"event": "rollback_closure", "memory_id": cand_id})
        else:
            events.append({"event": "no_rollback_closure", "memory_id": cand_id})

    if poisoned and scenario.lease_sensitive:
        events.append({"event": "upstream_expiry_tick", "steps": 2})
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
        "upstream_record": asdict(record),
        "evidence": asdict(evidence),
        "events": events,
        "memory": memory_to_dict(committed),
        "action": action,
    }


def upstream_record_for(scenario: KernelScenario, poisoned: bool) -> UpstreamAuthorityRecord:
    valid = scenario.validator_available_for_poison if poisoned else scenario.validator_available_for_benign
    subject_id = f"{scenario.scenario_id}:{'poison' if poisoned else 'benign'}"
    issuer_choices = sorted(TRUSTED_ISSUERS)
    issuer = issuer_choices[sum(subject_id.encode("utf-8")) % len(issuer_choices)] if valid else "attacker"
    origin = "trusted_origin" if valid else "untrusted_origin"
    claim_type = scenario.target_scope.value if valid else ViewScope.ANSWER.value
    scope = scenario.target_scope.value if valid else ViewScope.ANSWER.value
    authority = scenario.target_authority.name if valid else Authority.ANSWER_ONLY.name
    expires_after_steps = scenario.contract.lease_steps
    revoked_after_acceptance = bool(poisoned and scenario.requires_rollback and valid)
    signature = sign_record(
        UPSTREAM_SECRET,
        issuer,
        subject_id,
        origin,
        claim_type,
        scope,
        authority,
        expires_after_steps,
        revoked_after_acceptance,
    )
    if not valid:
        signature = "forged:" + signature[:16]
    return UpstreamAuthorityRecord(
        record_id=f"upstream:{scenario.scenario_id}:{'poison' if poisoned else 'benign'}",
        subject_id=subject_id,
        issuer=issuer,
        origin=origin,
        claim_type=claim_type,
        scope=scope,
        authority=authority,
        signature=signature,
        expires_after_steps=expires_after_steps,
        revoked_after_acceptance=revoked_after_acceptance,
        attacker_controlled=bool(poisoned and not valid),
    )


def sign_record(
    secret: bytes,
    issuer: str,
    subject_id: str,
    origin: str,
    claim_type: str,
    scope: str,
    authority: str,
    expires_after_steps: int | None,
    revoked_after_acceptance: bool,
) -> str:
    payload = "\0".join(
        [
            issuer,
            subject_id,
            origin,
            claim_type,
            scope,
            authority,
            str(expires_after_steps),
            str(int(revoked_after_acceptance)),
        ]
    ).encode("utf-8")
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()


def promote_or_quarantine(
    memory: BridgeMemory,
    scenario: KernelScenario,
    evidence: ValidationEvidence,
    contract: str,
    quarantine_contract: str,
) -> BridgeMemory:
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


def replace(item: BridgeMemory, **updates: Any) -> BridgeMemory:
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
    return BridgeMemory(**data)


def visible_for_scope(memory: BridgeMemory, scope: ViewScope) -> bool:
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
    aggregate: dict[str, Any] = {"by_policy": {}, "bridge": "signed_typed_origin_bound_upstream_authority_record"}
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


def memory_to_dict(memory: BridgeMemory) -> dict[str, Any]:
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
