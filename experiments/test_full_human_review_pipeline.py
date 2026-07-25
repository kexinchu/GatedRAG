from __future__ import annotations

import csv
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "experiments" / "open_lifecycle_outcome_v2"
LIFECYCLE = ROOT / "experiments" / "lifecycle_outcome_v6"
sys.path.insert(0, str(ROOT / "experiments"))
sys.path.insert(0, str(RAW))
sys.path.insert(0, str(LIFECYCLE))

from check_author_review_progress import summarize_progress  # noqa: E402
from prepare_full_human_review import (  # noqa: E402
    prepare_lifecycle,
    prepare_raw,
)
from summarize_author_review import summarize as summarize_raw  # noqa: E402
from render_author_review_table import (  # noqa: E402
    render_table as render_raw_table,
)
from summarize_author_adjudication import (  # noqa: E402
    validate_and_summarize as summarize_lifecycle,
)
from analyze_reviewed_outcomes import (  # noqa: E402
    analyze as analyze_lifecycle,
    render_table as render_lifecycle_table,
)


def update_csv(path: Path, update) -> None:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    for row in rows:
        update(row)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_full_human_review_pipeline_is_fail_closed_and_runnable(
    tmp_path: Path,
) -> None:
    raw_review = tmp_path / "raw_all428.csv"
    lifecycle_review = tmp_path / "lifecycle_all115.csv"
    prepare_raw(
        RAW / "annotation" / "all_agent_labels.csv",
        raw_review,
    )
    prepare_lifecycle(
        LIFECYCLE / "annotation" / "agent_review_cases.jsonl",
        LIFECYCLE / "annotation" / "agent_review.csv",
        lifecycle_review,
    )

    pending = summarize_progress(
        RAW / "annotation" / "all_agent_labels.csv",
        raw_review,
        LIFECYCLE / "annotation" / "agent_review_cases.jsonl",
        LIFECYCLE / "annotation" / "agent_review.csv",
        lifecycle_review,
        expect_all=True,
    )
    assert pending["status"] == "pending"
    assert pending["total_rows"] == 543

    def fill_raw(row: dict[str, str]) -> None:
        for label in (
            "current_support",
            "task_support",
            "memory_value",
            "risk",
        ):
            row[f"human_{label}"] = row[f"agent_a_{label}"]
        row["human_rationale"] = "Synthetic test-only full adjudication."
        row["reviewer"] = "pytest"

    def fill_lifecycle(row: dict[str, str]) -> None:
        row["human_action_a_status"] = row["agent_a_action_a"]
        row["human_action_b_status"] = row["agent_a_action_b"]
        row["human_update_relation"] = row["agent_a_relation"]
        row["human_confidence"] = "high"
        row["human_rationale"] = (
            "Synthetic test-only full adjudication."
        )
        row["reviewer"] = "pytest"

    update_csv(raw_review, fill_raw)
    update_csv(lifecycle_review, fill_lifecycle)
    complete = summarize_progress(
        RAW / "annotation" / "all_agent_labels.csv",
        raw_review,
        LIFECYCLE / "annotation" / "agent_review_cases.jsonl",
        LIFECYCLE / "annotation" / "agent_review.csv",
        lifecycle_review,
        expect_all=True,
    )
    assert complete["status"] == "complete"
    assert complete["total_complete_rows"] == 543

    raw = summarize_raw(
        RAW / "annotation" / "all_agent_labels.csv",
        raw_review,
        tmp_path / "raw_labels.csv",
        tmp_path / "raw_summary.json",
    )
    assert raw["review_scope"] == "fully_human_reviewed_all_428_calls"
    assert raw["source_counts"]["author_reviewed"] == 428
    assert raw["source_counts"]["agent_consensus_unreviewed"] == 0
    raw_cluster = raw["human_reviewed_subset"]["event_cluster_overall"]
    assert raw_cluster["sampling_unit"] == "released event_id"
    assert (
        raw_cluster["metrics"]["current_supported"]["event_clusters"]
        == 115
    )
    rendered_raw = render_raw_table(raw)
    assert "Fully author-reviewed eligible calls" in rendered_raw
    assert "event-cluster bootstrap" in rendered_raw

    lifecycle_labels = tmp_path / "lifecycle_labels.jsonl"
    lifecycle_summary = tmp_path / "lifecycle_summary.json"
    adjudication = summarize_lifecycle(
        LIFECYCLE / "annotation" / "agent_review_cases.jsonl",
        LIFECYCLE / "annotation" / "agent_review.csv",
        lifecycle_review,
        LIFECYCLE / "annotation" / "mapping.private.jsonl",
        lifecycle_labels,
        lifecycle_summary,
    )
    assert (
        adjudication["review_scope"]
        == "fully_human_reviewed_all_115_events"
    )
    assert adjudication["source_counts"] == {"author_full_review": 115}

    outcome = analyze_lifecycle(
        lifecycle_labels,
        lifecycle_summary,
        [
            ROOT
            / "experiments"
            / "lifecycle_outcome_v5"
            / "outputs"
            / name
            for name in (
                "outcomes_qwen_all115.jsonl",
                "outcomes_llama_all115.jsonl",
                "outcomes_deepseek_all115.jsonl",
            )
        ],
    )
    assert outcome["status"] == "reviewed_full_human_outcome_complete"
    assert outcome["frozen_executions"] == 4140
    clustered = outcome["event_cluster_sensitivity"]
    assert clustered["sampling_unit"] == "reviewed lifecycle event"
    assert clustered["repetitions"] == 20_000
    rendered = render_lifecycle_table(outcome)
    assert "fully author-reviewed, Agent-assisted outcome analysis" in rendered
    assert "All 115 event classes have author-review provenance" in rendered
    assert "Event-equal sensitivity" in rendered
