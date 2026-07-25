from __future__ import annotations

import json
from pathlib import Path

from analyze_hierarchy_robustness import analyze, read_jsonl, render_table


ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent


def test_frozen_hierarchy_output_and_table() -> None:
    calls = read_jsonl(
        [
            BASE / "outputs/qwen_calls.jsonl",
            BASE / "outputs/llama_calls.jsonl",
            BASE / "outputs/deepseek_calls.jsonl",
        ]
    )
    traces = read_jsonl([BASE / "outputs/traces.jsonl"])
    rebuilt = analyze(calls, traces)
    frozen = json.loads(
        (BASE / "outputs/hierarchy_robustness.json").read_text(encoding="utf-8")
    )
    assert rebuilt == frozen
    assert len(frozen["personas"]) == 10
    assert len(frozen["model_framework"]) == 6
    assert sum(row["pairs"] for row in frozen["transition_differential"]) == 2_426
    assert all(
        row["decision_mismatches"] == 0
        for row in frozen["transition_differential"]
    )
    assert (
        render_table(frozen)
        == (ROOT / "papers/tables/open_tool_hierarchy_robustness.tex").read_text(
            encoding="utf-8"
        )
    )
