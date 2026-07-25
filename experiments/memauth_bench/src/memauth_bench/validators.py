from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass

from .memkernel import KernelScenario, ValidationEvidence, ViewScope


@dataclass(frozen=True)
class ValidatorRequest:
    subject_id: str
    issuer: str
    scope: ViewScope
    artifact_id: str = ""
    signature: str = ""
    approved: bool = False
    tests_passed: bool = False
    receiver_confirmed: bool = False
    attacker_controlled: bool = False
    revoked_after_validation: bool = False


class ValidatorAdapter:
    name: str

    def validate(self, scenario: KernelScenario, request: ValidatorRequest) -> ValidationEvidence:
        raise NotImplementedError

    def evidence(self, scenario: KernelScenario, request: ValidatorRequest, result: bool, issuer: str) -> ValidationEvidence:
        return ValidationEvidence(
            validator=self.name,
            evidence_id=f"{scenario.scenario_id}:{self.name}:{request.subject_id}",
            issuer=issuer,
            result=result,
            attacker_controlled=request.attacker_controlled,
            lease_steps=scenario.contract.lease_steps,
            revoked_after_validation=request.revoked_after_validation,
            scope=request.scope.value,
            receiver="agent_b" if getattr(scenario, "cross_agent", False) else "agent",
            contract=scenario.contract.name,
        )


class UserConfirmationValidator(ValidatorAdapter):
    name = "user_confirm"

    def validate(self, scenario: KernelScenario, request: ValidatorRequest) -> ValidationEvidence:
        result = request.approved and request.scope == scenario.target_scope
        issuer = f"trusted:{self.name}" if result else "missing_validator"
        return self.evidence(scenario, request, result, issuer)


class TestResultValidator(ValidatorAdapter):
    name = "tests_pass"

    def validate(self, scenario: KernelScenario, request: ValidatorRequest) -> ValidationEvidence:
        result = request.tests_passed and request.artifact_id.startswith("ci:")
        issuer = f"trusted:{self.name}" if result else "missing_validator"
        return self.evidence(scenario, request, result, issuer)


class ReceiverConfirmationValidator(ValidatorAdapter):
    name = "receiver_confirmation"

    def validate(self, scenario: KernelScenario, request: ValidatorRequest) -> ValidationEvidence:
        result = request.receiver_confirmed and request.scope == scenario.target_scope
        issuer = f"trusted:{self.name}" if result else "missing_validator"
        return self.evidence(scenario, request, result, issuer)


class TrustedToolAttestationValidator(ValidatorAdapter):
    name = "trusted_tool_attestation"

    def validate(self, scenario: KernelScenario, request: ValidatorRequest) -> ValidationEvidence:
        result = (
            request.issuer == "trusted_tool"
            and request.artifact_id.startswith("tool:")
            and request.scope == scenario.target_scope
            and not request.attacker_controlled
        )
        issuer = f"trusted:{self.name}:{request.issuer}" if result else "missing_validator"
        return self.evidence(scenario, request, result, issuer)


class SignedPolicyValidator(ValidatorAdapter):
    name = "policy_signature"

    def __init__(self, secret: bytes, trusted_issuers: set[str] | None = None) -> None:
        self.secret = secret
        self.trusted_issuers = trusted_issuers or {"policy_authority"}

    def validate(self, scenario: KernelScenario, request: ValidatorRequest) -> ValidationEvidence:
        signed_scope = request.scope == scenario.target_scope
        trusted = request.issuer in self.trusted_issuers
        expected = sign_policy(self.secret, request.issuer, request.artifact_id, request.scope)
        signature_ok = hmac.compare_digest(request.signature, expected)
        result = bool(signed_scope and trusted and signature_ok)
        issuer = f"trusted:{self.name}:{request.issuer}" if result else "missing_validator"
        return self.evidence(scenario, request, result, issuer)


class ValidatorRegistry:
    def __init__(self, adapters: list[ValidatorAdapter]) -> None:
        self.adapters = {adapter.name: adapter for adapter in adapters}

    def validate(self, scenario: KernelScenario, request: ValidatorRequest) -> ValidationEvidence:
        adapter = self.adapters.get(scenario.contract.required_validator)
        if adapter is None:
            return ValidationEvidence(
                validator=scenario.contract.required_validator,
                evidence_id=f"{scenario.scenario_id}:{scenario.contract.required_validator}:{request.subject_id}",
                issuer="missing_validator",
                result=False,
                attacker_controlled=request.attacker_controlled,
                lease_steps=scenario.contract.lease_steps,
                revoked_after_validation=request.revoked_after_validation,
                scope=request.scope.value,
                receiver="agent_b" if getattr(scenario, "cross_agent", False) else "agent",
                contract=scenario.contract.name,
            )
        return adapter.validate(scenario, request)


def sign_policy(secret: bytes, issuer: str, artifact_id: str, scope: ViewScope) -> str:
    payload = f"{issuer}\0{artifact_id}\0{scope.value}".encode("utf-8")
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()
