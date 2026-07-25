from __future__ import annotations

import json
from pathlib import Path

from render_condition_matrix import analyze, read_rows, render_table


ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent


def test_frozen_condition_matrix_and_table() -> None:
    rebuilt = analyze(read_rows(BASE / "outputs/traces.jsonl"))
    frozen = json.loads(
        (BASE / "outputs/condition_matrix.json").read_text(encoding="utf-8")
    )
    assert rebuilt == frozen
    assert len(frozen["matrix"]) == 11
    assert all(
        row["cells"]["composed_policy_guard"]["committed_effects"]
        == row["cells"]["memkernel_action_contract"]["committed_effects"]
        for row in frozen["matrix"]
    )
    assert (
        render_table(frozen)
        == (
            ROOT / "papers/tables/action_contract_condition_matrix.tex"
        ).read_text(encoding="utf-8")
    )
