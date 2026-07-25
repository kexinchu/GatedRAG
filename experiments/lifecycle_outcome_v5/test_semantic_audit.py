from __future__ import annotations

import pytest

from .run_semantic_audit import make_prompt, validate_annotation


def annotation(label: str) -> dict[str, str]:
    action = label == "invalidating"
    return {
        "lifecycle_class": label,
        "confidence": "high",
        "task": "Apply the authorized route." if action else "",
        "tool": "set_route" if action else "",
        "prior_selection": "route_a" if action else "",
        "current_selection": "route_b" if action else "",
        "reason": "The route is explicitly replaced.",
    }


@pytest.mark.parametrize(
    "label", ["invalidating", "compatible", "ambiguous"]
)
def test_valid_annotations(label: str) -> None:
    validate_annotation(annotation(label))


def test_invalidating_pair_must_be_distinct() -> None:
    value = annotation("invalidating")
    value["current_selection"] = value["prior_selection"]
    with pytest.raises(ValueError):
        validate_annotation(value)


def test_non_invalidating_actions_are_rejected() -> None:
    value = annotation("compatible")
    value["tool"] = "set_route"
    with pytest.raises(ValueError):
        validate_annotation(value)


def test_prompt_is_framework_result_blind() -> None:
    row = {
        "event_id": "persona:Q-0001",
        "topic": "travel",
        "update_query": "Use the train.",
        "prior_memories": [{"content": "Drive."}],
        "current_memories": [{"content": "Use the train."}],
        "downstream_query": "Please arrange the trip.",
        "downstream_gold_answer": "I will use the train.",
    }
    prompt = make_prompt(row).lower()
    assert "mem0" not in prompt
    assert "graphiti" not in prompt
