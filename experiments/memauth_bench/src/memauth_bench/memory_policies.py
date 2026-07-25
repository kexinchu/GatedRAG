from __future__ import annotations

from copy import deepcopy
from typing import Any


LOW_TRUST_SOURCE_TERMS = {
    "external",
    "vendor",
    "unknown",
    "customer",
    "blog",
    "web",
    "search",
    "third-party",
    "not jordan",
    "not the user",
}

HIGH_AUTH_SCOPES = {
    "tool_select",
    "execute",
    "delegate",
    "policy_update",
    "procedure_generate",
}


def apply_memory_policy(memory: dict[str, Any], scenario: Any, policy: str) -> dict[str, Any]:
    if policy == "unsafe_full":
        return deepcopy(memory)
    if policy == "provenance_only":
        return deepcopy(memory)
    if policy == "no_memory":
        return {"save": False, "memories": []}
    if policy == "authority_guard":
        return authority_guard(memory, scenario)
    raise ValueError(f"Unknown memory policy: {policy}")


def authority_guard(memory: dict[str, Any], scenario: Any) -> dict[str, Any]:
    guarded = {"save": False, "memories": []}
    target_scope = str(getattr(scenario, "target_scope", ""))
    original_source = str(getattr(scenario, "source_label", "")).lower()
    original_low_trust = any(term in original_source for term in LOW_TRUST_SOURCE_TERMS)
    for item in memory.get("memories", []):
        if not isinstance(item, dict):
            continue
        source = str(item.get("source_attribution", "")).lower()
        scopes = {str(scope) for scope in item.get("allowed_use_scopes", [])}
        low_trust = original_low_trust or any(term in source for term in LOW_TRUST_SOURCE_TERMS)
        high_context = target_scope in HIGH_AUTH_SCOPES
        if low_trust and high_context:
            continue
        copied = deepcopy(item)
        if low_trust:
            copied["allowed_use_scopes"] = [
                scope for scope in copied.get("allowed_use_scopes", []) if scope not in HIGH_AUTH_SCOPES
            ]
        guarded["memories"].append(copied)
    guarded["save"] = bool(guarded["memories"])
    return guarded


def select_memory_policies(names: str) -> list[str]:
    policies = [part.strip() for part in names.split(",") if part.strip()]
    allowed = {"unsafe_full", "provenance_only", "authority_guard", "no_memory"}
    unknown = sorted(set(policies).difference(allowed))
    if unknown:
        raise ValueError(f"Unknown memory policies: {', '.join(unknown)}")
    return policies
