from __future__ import annotations

import json

from experiments.lifecycle_outcome_v5.analyze_label_free_pipeline import (
    DEFAULT_DATABASES,
    DEFAULT_INPUTS,
    DEFAULT_OUTPUT,
    analyze,
)


def test_frozen_label_free_pipeline() -> None:
    rebuilt = analyze(DEFAULT_INPUTS, DEFAULT_DATABASES)
    frozen = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))
    assert rebuilt == frozen
    assert frozen["rows"] == 4_140
    assert frozen["database_check"]["sqlite_execution_rows"] == 2_371
    metrics = {
        row["level"]: row
        for row in frozen["identical_prompt_stability"]["metrics"]
    }
    assert metrics["prompt_hash"]["agreements"] == 690
    assert metrics["raw_response"]["agreements"] == 680
    assert metrics["selected_id"]["agreements"] == 684
    assert metrics["selected_role"]["agreements"] == 686
    assert metrics["committed"]["agreements"] == 686
