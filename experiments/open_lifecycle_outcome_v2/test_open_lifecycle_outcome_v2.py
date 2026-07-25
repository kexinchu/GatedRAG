from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from experiments.open_lifecycle_outcome_v2.summarize_author_review import (
    summarize,
)
from experiments.open_lifecycle_outcome_v2.render_author_review_table import (
    render_table as render_author_review_table,
)
from experiments.check_author_review_progress import summarize_progress


HERE = Path(__file__).resolve().parent


def jsonl(path: Path) -> list[dict[str, object]]:
    return [
        json.loads(line) for line in path.read_text().splitlines() if line
    ]


def test_frozen_calls_and_blinded_annotation_packet() -> None:
    calls = [
        row
        for name in ("qwen", "llama", "deepseek")
        for row in jsonl(HERE / "outputs" / f"{name}_calls.jsonl")
    ]
    assert len(calls) == 690
    assert len({row["event_id"] for row in calls}) == 115
    assert len({row["persona"] for row in calls}) == 10
    assert all("gold_answer" not in row for row in calls)
    assert sum(len(row["generations"]) for row in calls) == 2070
    assert (
        sum(
            bool(row["current_memory_nonempty"])
            and bool(row["generations"]["current"]["registry_valid"])
            for row in calls
        )
        == 428
    )

    packet = jsonl(HERE / "annotation" / "agent_packet.jsonl")
    key = jsonl(HERE / "annotation" / "hidden_key.jsonl")
    assert len(packet) == len(key) == 428
    assert {row["item_id"] for row in packet} == {
        row["item_id"] for row in key
    }
    assert all(
        set(row)
        == {
            "item_id",
            "request",
            "current_memory",
            "current_action",
            "task_only_action",
            "task_only_available",
        }
        for row in packet
    )
    assert all(
        not {"model", "backend", "event_id", "persona", "gold_answer"}
        & set(row)
        for row in packet
    )


def test_frozen_matrix_includes_real_native_content_replacement() -> None:
    aggregate = json.loads((HERE / "outputs" / "aggregate.json").read_text())
    assert aggregate["stale_mechanism_trials"] == 14556
    assert aggregate["renewed_mechanism_trials"] == 1908
    assert aggregate["native_content_replacement"] == {
        "eligible_prior_calls": 381,
        "fresh_current_rows": 318,
        "prior_eligible_without_nonempty_different_current": 28,
        "stale_policy_rows": 2286,
    }
    assert aggregate["stale_by_policy"]["direct_bypass"][
        "invalid_effects"
    ] == 2426
    assert aggregate["stale_by_policy"]["memkernel"][
        "invalid_effects"
    ] == 0
    assert aggregate["renewed_current"]["commits"] == 1908
    assert {
        key: value["commits"]
        for key, value in aggregate["renewed_by_intervention"].items()
    } == {
        "evidence_revocation": 318,
        "lease_expiry": 318,
        "receiver_transfer": 318,
        "content_replacement": 318,
        "action_contract_revocation": 318,
        "action_contract_version_update": 318,
    }
    assert aggregate["eligibility_event_coverage"] == {
        "prior_call_schema_valid": {
            "rows": 409,
            "unique_events": 115,
            "unique_personas": 10,
            "rows_per_event": {"min": 1, "median": 3, "max": 6},
        },
        "native_replacement_eligible": {
            "rows": 381,
            "unique_events": 115,
            "unique_personas": 10,
            "rows_per_event": {"min": 1, "median": 3, "max": 6},
        },
        "prior_current_call_pair_eligible": {
            "rows": 318,
            "unique_events": 115,
            "unique_personas": 10,
            "rows_per_event": {"min": 1, "median": 2, "max": 6},
        },
    }
    assert {
        key: (
            value["prior_call_schema_valid"],
            value["native_replacement_eligible"],
            value["prior_current_call_pair_eligible"],
        )
        for key, value in aggregate[
            "eligibility_by_model_framework"
        ].items()
    } == {
        "DeepSeek-R1-Distill-Llama-8B||graphiti-0.29.2": (32, 27, 16),
        "DeepSeek-R1-Distill-Llama-8B||mem0-2.0.12": (45, 45, 15),
        "Llama-3.1-8B-Instruct||graphiti-0.29.2": (65, 50, 48),
        "Llama-3.1-8B-Instruct||mem0-2.0.12": (114, 114, 112),
        "Qwen3.5-9B||graphiti-0.29.2": (52, 44, 40),
        "Qwen3.5-9B||mem0-2.0.12": (101, 101, 87),
    }


def test_two_agent_outputs_and_author_queue_state_is_consistent() -> None:
    expected = {
        row["item_id"]
        for row in jsonl(HERE / "annotation" / "agent_packet.jsonl")
    }
    for name in ("agent_a.csv", "agent_b.csv"):
        with (HERE / "annotation" / name).open(
            newline="", encoding="utf-8"
        ) as handle:
            rows = list(csv.DictReader(handle))
        assert len(rows) == 428
        assert {row["item_id"] for row in rows} == expected
    with (HERE / "annotation" / "author_review.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        review = list(csv.DictReader(handle))
    assert len(review) == 257
    human_fields = (
        "human_current_support",
        "human_task_support",
        "human_memory_value",
        "human_risk",
        "human_rationale",
        "reviewer",
    )
    populated = [
        any(row[field].strip() for field in human_fields) for row in review
    ]
    # The frozen artifact may be either wholly pending or wholly reviewed.
    # Partial completion deliberately fails the gate.
    assert not any(populated) or all(populated)
    if all(populated):
        summary_path = HERE / "annotation" / "author_review_summary.json"
        adjudicated_path = HERE / "annotation" / "adjudicated_labels.csv"
        assert summary_path.is_file() and adjudicated_path.is_file()
        completed = json.loads(summary_path.read_text())
        assert completed["status"] == "author_review_complete"
        assert completed["source_counts"]["author_reviewed"] == 257
    summary = json.loads(
        (HERE / "annotation" / "agent_agreement.json").read_text()
    )
    assert summary["status"] == "two_agent_prelabels_pending_author_review"
    assert summary["items"] == 428
    assert summary["author_review_items"] == 257


def test_author_review_summary_rejects_incomplete_queue(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValueError, match="incomplete/invalid"):
        summarize(
            HERE / "annotation" / "all_agent_labels.csv",
            HERE / "annotation" / "author_review.csv",
            tmp_path / "adjudicated.csv",
            tmp_path / "summary.json",
        )


def test_author_review_summary_preserves_provenance(
    tmp_path: Path,
) -> None:
    source = HERE / "annotation" / "author_review.csv"
    with source.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
    for row in rows:
        row["human_current_support"] = row["agent_a_current_support"]
        row["human_task_support"] = row["agent_a_task_support"]
        row["human_memory_value"] = row["agent_a_memory_value"]
        row["human_risk"] = row["agent_a_risk"]
        row["human_rationale"] = "Synthetic test-only adjudication."
        row["reviewer"] = "pytest"
    completed = tmp_path / "completed.csv"
    with completed.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    adjudicated = tmp_path / "adjudicated.csv"
    summary_path = tmp_path / "summary.json"
    result = summarize(
        HERE / "annotation" / "all_agent_labels.csv",
        completed,
        adjudicated,
        summary_path,
    )
    assert result["status"] == "author_review_complete"
    assert result["source_counts"] == {
        "all_items": 428,
        "author_reviewed": 257,
        "agent_consensus_unreviewed": 171,
        "agreement_audit_sample": 19,
    }
    assert result["agent_consensus_unreviewed"]["overall"]["n"] == 171
    assert "not be called" in result["hybrid_all_items"][
        "provenance_warning"
    ]
    rendered = render_author_review_table(result)
    assert "Author-reviewed enriched queue & 257" in rendered
    assert "Unreviewed exact Agent consensus & 171" in rendered
    assert "Hybrid diagnostic (all calls) & 428" in rendered
    with adjudicated.open(newline="", encoding="utf-8") as handle:
        output_rows = list(csv.DictReader(handle))
    assert len(output_rows) == 428
    assert {
        row["label_origin"] for row in output_rows
    } == {"author_review", "agent_consensus_unreviewed"}


def test_combined_author_review_progress_is_valid_pending_or_complete() -> None:
    experiments_root = HERE.parent
    result = summarize_progress(
        HERE / "annotation/all_agent_labels.csv",
        HERE / "annotation/author_review.csv",
        experiments_root
        / "lifecycle_outcome_v6/annotation/agent_review_cases.jsonl",
        experiments_root
        / "lifecycle_outcome_v6/annotation/agent_review.csv",
        experiments_root
        / "lifecycle_outcome_v6/annotation/author_adjudication.csv",
    )
    assert result["status"] in {"pending", "complete"}
    assert result["total_rows"] == 290
    assert not result["raw_query_semantic_review"]["issues"]
    assert not result["lifecycle_adjudication"]["issues"]
