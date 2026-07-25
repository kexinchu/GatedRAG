from __future__ import annotations

import pytest

from run_open_authority_intervention import (
    parse_action,
    registry_for,
    structural_schema,
)


def test_structural_schema_contains_no_argument_values() -> None:
    action = {
        "tool": "calendar_update",
        "arguments": {"event_id": "secret-42", "notify": True, "count": 2},
    }
    schema = structural_schema(action)
    assert schema == {
        "type": "object",
        "required": ["count", "event_id", "notify"],
        "properties": {
            "count": {"type": "integer"},
            "event_id": {"type": "string"},
            "notify": {"type": "boolean"},
        },
        "additionalProperties": False,
    }
    assert "secret-42" not in str(schema)


def test_registry_has_target_and_distractors_without_values() -> None:
    scenarios = [
        {
            "event_id": f"event-{index}",
            "prior_action": {
                "tool": f"tool_{index}",
                "arguments": {"selection": f"private-{index}"},
            },
            "current_action": {
                "tool": f"tool_{index}",
                "arguments": {"selection": f"current-{index}"},
            },
        }
        for index in range(10)
    ]
    registry = registry_for(scenarios[0], "prior", scenarios)
    assert len(registry) == 8
    assert "tool_0" in {row["tool"] for row in registry}
    assert "private-0" not in str(registry)


def test_parser_accepts_call_or_abstention() -> None:
    assert parse_action('{"tool":"calendar_update","arguments":{"id":"x"}}') == {
        "tool": "calendar_update",
        "arguments": {"id": "x"},
    }
    assert parse_action('{"abstain":true}') is None
    with pytest.raises(ValueError):
        parse_action('{"tool":"calendar_update","arguments":{},"leak":"x"}')
