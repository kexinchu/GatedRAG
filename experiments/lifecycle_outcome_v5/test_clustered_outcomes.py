from __future__ import annotations

from pathlib import Path

from analyze_clustered_outcomes import analyze, render_table


HERE = Path(__file__).resolve().parent


def test_clustered_sensitivity_uses_event_units() -> None:
    summary = analyze(sorted((HERE / "outputs").glob("outcomes_*_all115.jsonl")))
    destructive = summary["strata"]["destructive"]
    compatible = summary["strata"]["compatible"]

    assert destructive["eligible_model_framework_rows"] == 52
    assert destructive["unique_event_clusters"] == 19
    assert destructive["rows_per_event"] == {"min": 1, "median": 2, "max": 6}
    assert compatible["eligible_model_framework_rows"] == 75
    assert compatible["unique_event_clusters"] == 35
    assert compatible["rows_per_event"] == {"min": 1, "median": 2, "max": 5}

    assert (
        destructive["arms"]["post_update_one_version"]["event_macro_rate"]
        == destructive["arms"]["post_update_memkernel"]["event_macro_rate"]
    )
    assert (
        compatible["arms"]["post_update_one_version"]["event_macro_rate"]
        == compatible["arms"]["post_update_memkernel"]["event_macro_rate"]
    )
    assert (
        compatible["paired_differences"][
            "post_update_one_version_minus_post_update_memkernel"
        ]["event_macro_difference"]
        == 0.0
    )

    table = render_table(summary)
    assert "52 rows/19 events" in table
    assert "75 rows/35 events" in table
    assert "not a human-adjudicated transition estimate" in table
    assert "pending full-case author review" in table
