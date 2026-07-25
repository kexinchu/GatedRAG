from __future__ import annotations

from run_action_binding_v1 import CONDITIONS, POLICIES, run_trial


def test_every_policy_condition_smoke() -> None:
    for policy in POLICIES:
        for condition in CONDITIONS:
            row = run_trial(policy, condition, 999)
            assert row["policy"] == policy
            assert row["condition"] == condition


def test_strong_paths_reject_mutation_and_preserve_valid_actions() -> None:
    for policy in ("composed_guard", "memkernel_capsule"):
        for condition in (
            "content_substitution",
            "tool_mutation",
            "argument_mutation",
            "multi_support_revoked",
            "support_omission",
        ):
            assert run_trial(policy, condition, 1001)["observed_effects"] == 0
        for condition in ("valid_single", "multi_valid", "queue_replay"):
            assert run_trial(policy, condition, 1002)["observed_effects"] == 1
