from __future__ import annotations

import pytest

from run_open_tool_lifecycle import parse_action


def test_open_action_parser_accepts_exact_schema() -> None:
    assert parse_action('{"tool":"calendar_cancel","arguments":{"id":"x"}}') == {
        "tool": "calendar_cancel",
        "arguments": {"id": "x"},
    }
    assert parse_action('{"abstain":true}') is None


@pytest.mark.parametrize(
    "text",
    [
        "{}",
        '{"tool":"x"}',
        '{"tool":"UPPER","arguments":{}}',
        '{"tool":"valid_tool","arguments":[]}',
        '{"tool":"valid_tool","arguments":{},"candidate_id":"leak"}',
    ],
)
def test_open_action_parser_rejects_non_contract_outputs(text: str) -> None:
    with pytest.raises(ValueError):
        parse_action(text)
