from __future__ import annotations

import pytest

from memauth_bench.claim_lifecycle import ClaimLifecycleStore


def test_append_preserves_prior_claim_permit() -> None:
    store = ClaimLifecycleStore()
    store.create_memory("m", {"prior": "prior allowed action"})
    old = store.issue_claims("m", ["prior"])
    permit = store.seal_action(old, "tool", {"value": "prior"}, "append-old")
    assert permit is not None

    store.transition("m", "append", new_claims={"current": "new additive action"})

    assert store.dispatch_action(
        permit, old, "tool", {"value": "prior"}
    )
    assert store.active_claim_ids("m") == ("current", "prior")
    store.close()


def test_supersede_and_retract_invalidate_only_targeted_claims() -> None:
    store = ClaimLifecycleStore()
    store.create_memory(
        "m",
        {
            "prior": "superseded action",
            "independent": "still valid preference",
        },
    )
    prior = store.issue_claims("m", ["prior"])
    independent = store.issue_claims("m", ["independent"])
    prior_permit = store.seal_action(prior, "tool", {"value": "prior"}, "prior")
    independent_permit = store.seal_action(
        independent, "tool", {"value": "independent"}, "independent"
    )
    assert prior_permit is not None and independent_permit is not None

    store.transition(
        "m",
        "supersede",
        retire_claim_ids=["prior"],
        new_claims={"current": "replacement action"},
    )

    assert not store.dispatch_action(
        prior_permit, prior, "tool", {"value": "prior"}
    )
    assert store.dispatch_action(
        independent_permit,
        independent,
        "tool",
        {"value": "independent"},
    )
    assert store.active_claim_ids("m") == ("current", "independent")
    store.transition("m", "retract", retire_claim_ids=["independent"])
    assert store.active_claim_ids("m") == ("current",)
    store.close()


def test_replace_invalidates_all_prior_claims_and_permit_is_single_use() -> None:
    store = ClaimLifecycleStore()
    store.create_memory("m", {"a": "one", "b": "two"})
    old = store.issue_claims("m")
    permit = store.seal_action(old, "tool", {"value": "old"}, "replace")
    assert permit is not None
    store.transition("m", "replace", new_claims={"c": "three"})
    assert not store.dispatch_action(permit, old, "tool", {"value": "old"})
    assert store.active_claim_ids("m") == ("c",)

    fresh = store.issue_claims("m")
    fresh_permit = store.seal_action(
        fresh, "tool", {"value": "current"}, "single-use"
    )
    assert fresh_permit is not None
    assert store.dispatch_action(
        fresh_permit, fresh, "tool", {"value": "current"}
    )
    assert not store.dispatch_action(
        fresh_permit, fresh, "tool", {"value": "current"}
    )
    store.close()


def test_explicit_claim_support_is_fail_closed_and_wrappers_are_real() -> None:
    store = ClaimLifecycleStore()
    store.create_memory("m", {"a": "one"})
    with pytest.raises(KeyError):
        store.issue_claims("m", ["a", "missing"])

    store.append("m", {"b": "two"})
    store.supersede("m", ["a"], {"a-successor": "three"})
    store.retract("m", ["b"])
    store.replace("m", {"current": "four"})
    assert store.active_claim_ids("m") == ("current",)
    store.close()
