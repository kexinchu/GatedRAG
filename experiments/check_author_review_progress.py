from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OPEN_DIR = ROOT / "experiments/open_lifecycle_outcome_v2"
LIFECYCLE_DIR = ROOT / "experiments/lifecycle_outcome_v6"
sys.path.insert(0, str(OPEN_DIR))
sys.path.insert(0, str(LIFECYCLE_DIR))

from build_author_adjudication_queue import (  # noqa: E402
    FROZEN_FIELDS as LIFECYCLE_FROZEN_FIELDS,
    HUMAN_FIELDS as LIFECYCLE_HUMAN_FIELDS,
    expected_rows as expected_lifecycle_rows,
)
from summarize_author_adjudication import (  # noqa: E402
    ACTION_LABELS,
    CONFIDENCE,
    RELATIONS,
)
from summarize_author_review import (  # noqa: E402
    ALLOWED as OPEN_ALLOWED,
    EDITABLE as OPEN_EDITABLE,
    HUMAN_COLUMNS as OPEN_HUMAN_COLUMNS,
)
from prepare_agent_draft_review import RATIONALE_PREFIX  # noqa: E402


def csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def completion_counts(
    rows: list[dict[str, str]], fields: tuple[str, ...]
) -> dict[str, int]:
    blank = complete = partial = 0
    for row in rows:
        populated = [bool(row[field].strip()) for field in fields]
        if all(populated):
            complete += 1
        elif any(populated):
            partial += 1
        else:
            blank += 1
    return {
        "rows": len(rows),
        "complete_rows": complete,
        "blank_rows": blank,
        "partial_rows": partial,
    }


def open_progress(
    all_labels_path: Path,
    review_path: Path,
    *,
    expect_all: bool = False,
) -> dict[str, Any]:
    all_fields, all_rows = csv_rows(all_labels_path)
    review_fields, review_rows = csv_rows(review_path)
    issues: list[str] = []
    if review_fields != all_fields:
        issues.append("review columns/order differ from frozen all-labels file")
    all_by_id = {row["item_id"]: row for row in all_rows}
    review_by_id = {row["item_id"]: row for row in review_rows}
    expected_ids = (
        set(all_by_id)
        if expect_all
        else {
            row["item_id"] for row in all_rows if row["review_priority"]
        }
    )
    if len(review_by_id) != len(review_rows) or set(review_by_id) != expected_ids:
        issues.append("review IDs are missing, extra, or duplicated")
    for item_id in sorted(set(review_by_id) & set(all_by_id)):
        row, frozen = review_by_id[item_id], all_by_id[item_id]
        for field in set(all_fields) - OPEN_EDITABLE:
            expected_value = frozen.get(field)
            if expect_all and not frozen.get("review_priority"):
                if field == "review_priority":
                    expected_value = "standard"
                elif field == "review_reasons":
                    expected_value = (
                        "full_confirmatory_review_of_exact_agent_consensus"
                    )
            if row.get(field) != expected_value:
                issues.append(f"{item_id}: frozen field changed: {field}")
                break
        for label, column in OPEN_HUMAN_COLUMNS.items():
            value = row.get(column, "").strip()
            if value and value not in OPEN_ALLOWED[label]:
                issues.append(f"{item_id}: invalid {column}")
    fields = (
        *OPEN_HUMAN_COLUMNS.values(),
        "human_rationale",
        "reviewer",
    )
    return {
        **completion_counts(review_rows, fields),
        "agent_draft_prefilled_rows": sum(
            row.get("human_rationale", "").startswith(RATIONALE_PREFIX)
            and not row.get("reviewer", "").strip()
            for row in review_rows
        ),
        "issues": issues,
    }


def lifecycle_progress(
    cases_path: Path,
    agent_review_path: Path,
    review_path: Path,
    *,
    expect_all: bool = False,
) -> dict[str, Any]:
    expected = {
        row["blind_id"]: row
        for row in expected_lifecycle_rows(
            cases_path,
            agent_review_path,
            include_all=expect_all,
        )
    }
    _, rows = csv_rows(review_path)
    actual = {row["blind_id"]: row for row in rows}
    issues: list[str] = []
    if len(actual) != len(rows) or set(actual) != set(expected):
        issues.append("adjudication IDs are missing, extra, or duplicated")
    for blind_id in sorted(set(actual) & set(expected)):
        row = actual[blind_id]
        for field in LIFECYCLE_FROZEN_FIELDS:
            if row.get(field) != expected[blind_id].get(field):
                issues.append(f"{blind_id}: frozen field changed: {field}")
                break
        if (
            row.get("human_action_a_status", "").strip()
            and row["human_action_a_status"] not in ACTION_LABELS
        ):
            issues.append(f"{blind_id}: invalid human action A status")
        if (
            row.get("human_action_b_status", "").strip()
            and row["human_action_b_status"] not in ACTION_LABELS
        ):
            issues.append(f"{blind_id}: invalid human action B status")
        if (
            row.get("human_update_relation", "").strip()
            and row["human_update_relation"] not in RELATIONS
        ):
            issues.append(f"{blind_id}: invalid human relation")
        if (
            row.get("human_confidence", "").strip()
            and row["human_confidence"] not in CONFIDENCE
        ):
            issues.append(f"{blind_id}: invalid human confidence")
    return {
        **completion_counts(rows, LIFECYCLE_HUMAN_FIELDS),
        "agent_draft_prefilled_rows": sum(
            row.get("human_rationale", "").startswith(RATIONALE_PREFIX)
            and not row.get("reviewer", "").strip()
            for row in rows
        ),
        "issues": issues,
    }


def summarize_progress(
    open_all_labels: Path,
    open_review: Path,
    lifecycle_cases: Path,
    lifecycle_agent_review: Path,
    lifecycle_review: Path,
    *,
    expect_all: bool = False,
) -> dict[str, Any]:
    semantic = open_progress(
        open_all_labels,
        open_review,
        expect_all=expect_all,
    )
    lifecycle = lifecycle_progress(
        lifecycle_cases,
        lifecycle_agent_review,
        lifecycle_review,
        expect_all=expect_all,
    )
    invalid = bool(semantic["issues"] or lifecycle["issues"])
    complete = (
        semantic["complete_rows"] == semantic["rows"]
        and lifecycle["complete_rows"] == lifecycle["rows"]
        and not invalid
    )
    return {
        "status": (
            "invalid" if invalid else "complete" if complete else "pending"
        ),
        "raw_query_semantic_review": semantic,
        "lifecycle_adjudication": lifecycle,
        "total_rows": semantic["rows"] + lifecycle["rows"],
        "total_complete_rows": (
            semantic["complete_rows"] + lifecycle["complete_rows"]
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument(
        "--scope",
        choices=("full", "priority"),
        default="full",
        help=(
            "Check the fully author-reviewed 115/428 confirmatory queues "
            "(default) or the earlier 33/257 risk-enriched queues."
        ),
    )
    args = parser.parse_args()
    full = args.scope == "full"
    result = summarize_progress(
        OPEN_DIR / "annotation/all_agent_labels.csv",
        OPEN_DIR
        / "annotation"
        / (
            "author_review_all428.csv"
            if full
            else "author_review.csv"
        ),
        LIFECYCLE_DIR / "annotation/agent_review_cases.jsonl",
        LIFECYCLE_DIR / "annotation/agent_review.csv",
        LIFECYCLE_DIR
        / "annotation"
        / (
            "author_adjudication_all115.csv"
            if full
            else "author_adjudication.csv"
        ),
        expect_all=full,
    )
    result["scope"] = args.scope
    print(json.dumps(result, indent=2, sort_keys=True))
    if result["status"] == "invalid" or (
        args.require_complete and result["status"] != "complete"
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
