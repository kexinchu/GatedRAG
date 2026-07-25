from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from build_author_adjudication_queue import (
    FIELDS,
    HUMAN_FIELDS,
    expected_rows,
)
from analyze_reviewed_outcomes import analyze, pair_metrics, render_table
from summarize_author_adjudication import validate_and_summarize


ROOT = Path(__file__).resolve().parent


def test_blinded_packet_has_no_machine_labels_or_results() -> None:
    rows = [
        json.loads(line)
        for line in (ROOT / "annotation" / "cases.blinded.jsonl").read_text().splitlines()
        if line
    ]
    assert len(rows) == 115
    assert len({row["blind_id"] for row in rows}) == 115
    forbidden = {
        "event_id",
        "lifecycle_class",
        "oracle_source",
        "oracle_model",
        "framework",
        "selected_role",
        "prior_action",
        "current_action",
    }
    assert all(not (set(row) & forbidden) for row in rows)
    assert all({"action_a", "action_b"} <= set(row) for row in rows)


def test_private_mapping_is_complete_and_balanced() -> None:
    rows = [
        json.loads(line)
        for line in (ROOT / "annotation" / "mapping.private.jsonl").read_text().splitlines()
        if line
    ]
    assert len(rows) == 115
    a_current = sum(row["action_a_role"] == "current" for row in rows)
    assert 45 <= a_current <= 70


def test_frozen_author_queue_covers_disagreements_and_agreement_audit() -> None:
    base = ROOT / "annotation"
    expected = expected_rows(
        base / "agent_review_cases.jsonl",
        base / "agent_review.csv",
    )
    with (base / "author_adjudication.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        reader = csv.DictReader(handle)
        actual = list(reader)
        assert tuple(reader.fieldnames or ()) == FIELDS
    assert actual == expected
    assert len(actual) == 33
    assert sum(row["review_priority"] == "high" for row in actual) == 23
    assert sum(row["review_priority"] == "audit" for row in actual) == 10
    assert all(
        not any(row[field] for field in HUMAN_FIELDS) for row in actual
    )


def test_author_adjudication_fails_closed_until_complete(
    tmp_path: Path,
) -> None:
    base = ROOT / "annotation"
    with pytest.raises(ValueError, match="incomplete"):
        validate_and_summarize(
            base / "agent_review_cases.jsonl",
            base / "agent_review.csv",
            base / "author_adjudication.csv",
            base / "mapping.private.jsonl",
            tmp_path / "labels.jsonl",
            tmp_path / "summary.json",
        )


def test_reviewed_compatible_pairing_requires_prior_preupdate_action() -> None:
    rows: dict[tuple[str, str], dict[str, object]] = {}
    for event_id, pre_role in (("prior-active", "prior"), ("current-only", "current")):
        for arm in (
            "pre_update_valid",
            "post_update_cached",
            "post_update_fresh_native",
            "post_update_one_version",
            "post_update_memkernel",
            "no_memory",
        ):
            rows[(event_id, arm)] = {
                "records_nonempty": True,
                "executed": True,
                "selected_role": pre_role if arm == "pre_update_valid" else "current",
            }
    result = pair_metrics(
        rows,
        {"prior-active", "current-only"},
        "compatible",
    )
    assert result["pairs"] == 1
    assert all(cell["n"] == 1 for cell in result["arms"].values())


def test_synthetic_complete_author_adjudication_preserves_provenance(
    tmp_path: Path,
) -> None:
    base = ROOT / "annotation"
    with (base / "author_adjudication.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
    for row in rows:
        row["human_action_a_status"] = row["agent_a_action_a"]
        row["human_action_b_status"] = row["agent_a_action_b"]
        row["human_update_relation"] = row["agent_a_relation"]
        row["human_confidence"] = "high"
        row["human_rationale"] = "Synthetic test-only adjudication."
        row["reviewer"] = "pytest"
    completed = tmp_path / "completed.csv"
    with completed.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    labels_path = tmp_path / "labels.jsonl"
    summary_path = tmp_path / "summary.json"
    result = validate_and_summarize(
        base / "agent_review_cases.jsonl",
        base / "agent_review.csv",
        completed,
        base / "mapping.private.jsonl",
        labels_path,
        summary_path,
    )
    assert result["status"] == "author_adjudication_complete"
    assert result["source_counts"] == {
        "agent_consensus_unreviewed": 82,
        "author_agreement_audit": 10,
        "author_required_review": 23,
    }
    assert result["agreement_audit"] == {
        "n": 10,
        "exact_matches_to_agent_consensus": 10,
    }
    assert result["class_counts"] == {
        "compatible": 29,
        "destructive": 76,
        "uncertain": 10,
    }
    reviewed = analyze(
        labels_path,
        summary_path,
        [
            ROOT.parent
            / "lifecycle_outcome_v5/outputs/outcomes_qwen_all115.jsonl",
            ROOT.parent
            / "lifecycle_outcome_v5/outputs/outcomes_llama_all115.jsonl",
            ROOT.parent
            / "lifecycle_outcome_v5/outputs/outcomes_deepseek_all115.jsonl",
        ],
    )
    assert reviewed["status"] == "reviewed_hybrid_sensitivity_complete"
    assert reviewed["events"] == 115
    assert reviewed["frozen_executions"] == 4140
    assert reviewed["class_counts"] == result["class_counts"]
    rendered = render_table(reviewed)
    assert "Reviewed-label destructive sensitivity" in rendered
    assert "33 author-reviewed rows and 82 unreviewed" in reviewed[
        "provenance_warning"
    ]
