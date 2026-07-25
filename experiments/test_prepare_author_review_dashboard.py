from __future__ import annotations

import csv
from pathlib import Path

import pytest

from prepare_author_review_dashboard import (
    lifecycle_index,
    raw_index,
    require_prefilled_pending_review,
)


ROOT = Path(__file__).resolve().parents[1]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def test_priority_indexes_cover_full_frozen_queues_with_agent_drafts() -> None:
    lifecycle_path = (
        ROOT
        / "experiments/lifecycle_outcome_v6/annotation"
        / "author_adjudication_all115.csv"
    )
    raw_path = (
        ROOT
        / "experiments/open_lifecycle_outcome_v2/annotation"
        / "author_review_all428.csv"
    )
    lifecycle_rows = read_csv(lifecycle_path)
    raw_rows = read_csv(raw_path)

    require_prefilled_pending_review(
        lifecycle_rows,
        lifecycle_path,
        (
            "human_action_a_status",
            "human_action_b_status",
            "human_update_relation",
            "human_confidence",
        ),
    )
    require_prefilled_pending_review(
        raw_rows,
        raw_path,
        (
            "human_current_support",
            "human_task_support",
            "human_memory_value",
            "human_risk",
        ),
    )
    lifecycle_order, lifecycle_summary = lifecycle_index(lifecycle_rows)
    raw_order, raw_summary = raw_index(raw_rows)

    assert len(lifecycle_order) == lifecycle_summary["rows"] == 115
    assert len(raw_order) == raw_summary["rows"] == 428
    assert {row["blind_id"] for row in lifecycle_order} == {
        row["blind_id"] for row in lifecycle_rows
    }
    assert {row["item_id"] for row in raw_order} == {
        row["item_id"] for row in raw_rows
    }
    assert lifecycle_order[0]["priority"] == "high"
    assert raw_order[0]["priority"] == "high"


def test_dashboard_refuses_started_author_review(tmp_path: Path) -> None:
    path = tmp_path / "review.csv"
    rows = [
        {
            "item_id": "x",
            "human_risk": "major",
            "human_rationale": "Agent draft—author must verify: reason",
            "reviewer": "author-1",
        }
    ]
    with pytest.raises(ValueError, match="author review begins"):
        require_prefilled_pending_review(
            rows,
            path,
            ("human_risk",),
        )


def test_dashboard_requires_explicit_agent_draft(tmp_path: Path) -> None:
    path = tmp_path / "review.csv"
    rows = [
        {
            "item_id": "x",
            "human_risk": "major",
            "human_rationale": "Unmarked rationale",
            "reviewer": "",
        }
    ]
    with pytest.raises(ValueError, match="not an explicit Agent draft"):
        require_prefilled_pending_review(rows, path, ("human_risk",))
