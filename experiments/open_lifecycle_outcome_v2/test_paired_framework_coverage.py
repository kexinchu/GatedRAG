from __future__ import annotations

import json
from pathlib import Path

from analyze_hierarchy_robustness import read_jsonl
from analyze_paired_framework_coverage import analyze, render_table


ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent


def test_frozen_paired_framework_output_and_table() -> None:
    calls = read_jsonl(
        [
            BASE / "outputs/qwen_calls.jsonl",
            BASE / "outputs/llama_calls.jsonl",
            BASE / "outputs/deepseek_calls.jsonl",
        ]
    )
    rebuilt = analyze(calls)
    frozen = json.loads(
        (BASE / "outputs/paired_framework_coverage.json").read_text(
            encoding="utf-8"
        )
    )
    assert rebuilt == frozen
    assert frozen["framework_pairs"] == 345
    assert len(frozen["rows"]) == 9
    assert all(row["pairs"] == 115 for row in frozen["rows"])
    assert (
        render_table(frozen)
        == (ROOT / "papers/tables/open_tool_framework_paired.tex").read_text(
            encoding="utf-8"
        )
    )
