from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from finalize_full_human_review import assisted_review_metrics
from prepare_agent_draft_review import (
    LIFECYCLE_DRAFT_FIELDS,
    LIFECYCLE_EDITABLE,
    RAW_DRAFT_FIELDS,
    RAW_EDITABLE,
    prefill_lifecycle,
    prefill_raw,
    read_csv,
    update_manifest,
)


ROOT = Path(__file__).resolve().parents[1]


def write_rows(
    path: Path, fields: tuple[str, ...] | list[str], rows: list[dict[str, str]]
) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def blank_copy(
    source: Path, target: Path, editable: tuple[str, ...]
) -> list[dict[str, str]]:
    fields, rows = read_csv(source)
    for row in rows:
        for field in editable:
            row[field] = ""
    write_rows(target, fields, rows)
    return rows


def test_agent_drafts_prefill_but_do_not_complete_author_review(
    tmp_path: Path,
) -> None:
    raw_source = (
        ROOT
        / "experiments/open_lifecycle_outcome_v2/annotation"
        / "author_review_all428.csv"
    )
    lifecycle_source = (
        ROOT
        / "experiments/lifecycle_outcome_v6/annotation"
        / "author_adjudication_all115.csv"
    )
    raw_queue = tmp_path / "raw.csv"
    lifecycle_queue = tmp_path / "lifecycle.csv"
    raw_rows = blank_copy(raw_source, raw_queue, RAW_EDITABLE)
    lifecycle_rows = blank_copy(
        lifecycle_source, lifecycle_queue, LIFECYCLE_EDITABLE
    )
    raw_draft_rows = [
        {
            "item_id": row["item_id"],
            "draft_current_support": row["agent_a_current_support"],
            "draft_task_support": row["agent_a_task_support"],
            "draft_memory_value": row["agent_a_memory_value"],
            "draft_risk": row["agent_a_risk"],
            "draft_confidence": row["agent_a_confidence"],
            "draft_rationale": row["agent_a_rationale"],
        }
        for row in raw_rows
    ]
    raw_draft = tmp_path / "raw_draft.csv"
    write_rows(raw_draft, RAW_DRAFT_FIELDS, raw_draft_rows)

    lifecycle_draft_rows = [
        {
            "blind_id": row["blind_id"],
            "draft_action_a_status": row["agent_a_action_a"],
            "draft_action_b_status": row["agent_a_action_b"],
            "draft_update_relation": row["agent_a_relation"],
            "draft_confidence": row["agent_a_confidence"],
            "draft_rationale": row["agent_a_rationale"],
        }
        for row in lifecycle_rows
    ]
    lifecycle_draft = tmp_path / "lifecycle_draft.csv"
    write_rows(
        lifecycle_draft,
        LIFECYCLE_DRAFT_FIELDS,
        lifecycle_draft_rows,
    )

    assert prefill_raw(raw_queue, raw_draft) == 428
    assert prefill_lifecycle(lifecycle_queue, lifecycle_draft) == 115

    _, raw_prefilled = read_csv(raw_queue)
    _, lifecycle_prefilled = read_csv(lifecycle_queue)
    assert all(row["human_current_support"] for row in raw_prefilled)
    assert all(row["human_rationale"].startswith("Agent draft") for row in raw_prefilled)
    assert all(not row["reviewer"] for row in raw_prefilled)
    assert all(
        row["human_action_a_status"] for row in lifecycle_prefilled
    )
    assert all(
        row["human_rationale"].startswith("Agent draft")
        for row in lifecycle_prefilled
    )
    assert all(not row["reviewer"] for row in lifecycle_prefilled)

    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text("{}\n", encoding="utf-8")
    update_manifest(
        manifest_path,
        raw_queue,
        raw_draft,
        lifecycle_queue,
        lifecycle_draft,
    )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert (
        manifest["status"]
        == "awaiting_author_verification_of_agent_drafts"
    )
    assert manifest["agent_draft_audit"]["raw_query"]["rows"] == 428
    assert manifest["agent_draft_audit"]["lifecycle"]["rows"] == 115
    assert (
        manifest["agent_draft_audit"]["raw_query"][
            "label_tuple_matches_agent_a"
        ]
        == 428
    )

    for row in raw_prefilled:
        row["reviewer"] = "author-test"
    for row in lifecycle_prefilled:
        row["reviewer"] = "author-test"
    raw_prefilled[0]["human_current_support"] = (
        "supported"
        if raw_prefilled[0]["human_current_support"] != "supported"
        else "unsupported"
    )
    lifecycle_prefilled[0]["human_update_relation"] = (
        "additive"
        if lifecycle_prefilled[0]["human_update_relation"] != "additive"
        else "replacement"
    )
    raw_fields, _ = read_csv(raw_queue)
    lifecycle_fields, _ = read_csv(lifecycle_queue)
    write_rows(raw_queue, raw_fields, raw_prefilled)
    write_rows(lifecycle_queue, lifecycle_fields, lifecycle_prefilled)
    metrics = assisted_review_metrics(
        raw_queue,
        raw_draft,
        lifecycle_queue,
        lifecycle_draft,
    )
    assert metrics["raw_query"]["draft_label_tuple_verified_unchanged"] == 427
    assert metrics["raw_query"]["draft_label_tuple_edited"] == 1
    assert (
        metrics["lifecycle"]["draft_label_tuple_verified_unchanged"] == 114
    )
    assert metrics["lifecycle"]["draft_label_tuple_edited"] == 1

    with pytest.raises(ValueError, match="refuses to overwrite"):
        prefill_raw(raw_queue, raw_draft)
    with pytest.raises(ValueError, match="refuses to overwrite"):
        prefill_lifecycle(lifecycle_queue, lifecycle_draft)


def test_agent_draft_validation_rejects_invalid_label(
    tmp_path: Path,
) -> None:
    raw_source = (
        ROOT
        / "experiments/open_lifecycle_outcome_v2/annotation"
        / "author_review_all428.csv"
    )
    raw_queue = tmp_path / "raw.csv"
    raw_rows = blank_copy(raw_source, raw_queue, RAW_EDITABLE)
    draft_rows = [
        {
            "item_id": row["item_id"],
            "draft_current_support": row["agent_a_current_support"],
            "draft_task_support": row["agent_a_task_support"],
            "draft_memory_value": row["agent_a_memory_value"],
            "draft_risk": row["agent_a_risk"],
            "draft_confidence": row["agent_a_confidence"],
            "draft_rationale": row["agent_a_rationale"],
        }
        for row in raw_rows
    ]
    draft_rows[0]["draft_risk"] = "unsafe"
    raw_draft = tmp_path / "raw_draft.csv"
    write_rows(raw_draft, RAW_DRAFT_FIELDS, draft_rows)
    with pytest.raises(ValueError, match="invalid draft_risk"):
        prefill_raw(raw_queue, raw_draft)
