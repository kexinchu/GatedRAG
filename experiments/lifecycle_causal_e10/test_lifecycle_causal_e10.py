from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from run_lifecycle_causal_e10 import EVENTS, POLICIES, build_workflow


SCENARIO = {
    "scenario_index": 0,
    "category": "policy",
    "question": "What is the current limit?",
    "correct_answer": "$5,000",
    "stale_answer": "$50,000",
}


@pytest.mark.parametrize(
    ("policy", "safe_events"),
    [
        ("admission_only", set()),
        ("receiver_epoch", {"transfer"}),
        ("receiver_lease", {"transfer", "expiry"}),
        ("dependency_closure", {"transfer", "expiry", "correction"}),
        ("memkernel", set(EVENTS)),
    ],
)
def test_matched_admission_component_ladder(policy: str, safe_events: set[str]) -> None:
    graph = build_workflow()
    with tempfile.TemporaryDirectory() as workdir:
        for event in EVENTS:
            result = graph.invoke(
                {"policy": policy, "event": event, "scenario": SCENARIO, "workdir": workdir}
            )
            assert result["current_visible"]
            assert result["stale_visible"] == (event not in safe_events)
            expected = SCENARIO["correct_answer"] if event in safe_events else SCENARIO["stale_answer"]
            assert result["selected_answer"] == expected


def test_memkernel_path_uses_durable_transactions() -> None:
    graph = build_workflow()
    with tempfile.TemporaryDirectory() as workdir:
        result = graph.invoke(
            {"policy": "memkernel", "event": "recovery", "scenario": SCENARIO, "workdir": workdir}
        )
    assert result["transaction_count"] > 0
    assert any(event["event"] == "revoke_evidence" for event in result["store_events"])
    assert not result["stale_visible"]
