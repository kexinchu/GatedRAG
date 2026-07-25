from __future__ import annotations

import csv
from pathlib import Path

import pytest

from review_author_queues import (
    LIFECYCLE_SPEC,
    RAW_SPEC,
    QueueSpec,
    apply_review_decision,
    build_worklist,
    read_csv,
    validate_reviewer_id,
)


def write_csv(
    path: Path,
    fields: list[str],
    rows: list[dict[str, str]],
) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_full_worklist_follows_declared_cross_queue_priority() -> None:
    work = build_worklist((LIFECYCLE_SPEC, RAW_SPEC))
    assert len(work) == 543
    stages = [
        (
            spec.name,
            row[spec.priority_field],
        )
        for spec, row in work
    ]
    expected_order = {
        ("lifecycle", "high"): 0,
        ("raw", "high"): 1,
        ("raw", "medium"): 2,
        ("raw", "low"): 3,
        ("lifecycle", "audit"): 4,
        ("lifecycle", "standard"): 5,
        ("raw", "standard"): 6,
    }
    numeric = [expected_order[value] for value in stages]
    assert numeric == sorted(numeric)


def test_apply_one_decision_changes_only_review_fields(tmp_path: Path) -> None:
    path = tmp_path / "review.csv"
    fields = [
        "item_id",
        "frozen",
        "human_label",
        "human_rationale",
        "reviewer",
    ]
    rows = [
        {
            "item_id": "x-1",
            "frozen": "must-stay",
            "human_label": "draft-a",
            "human_rationale": "Agent draft—author must verify: initial",
            "reviewer": "",
        },
        {
            "item_id": "x-2",
            "frozen": "also-stays",
            "human_label": "draft-b",
            "human_rationale": "Agent draft—author must verify: second",
            "reviewer": "",
        },
    ]
    write_csv(path, fields, rows)
    spec = QueueSpec(
        name="test",
        path=path,
        id_field="item_id",
        priority_field="priority",
        label_fields=("human_label",),
        rationale_field="human_rationale",
        allowed={"human_label": ("draft-a", "edited")},
        display_fields=(),
    )
    apply_review_decision(
        spec,
        "x-1",
        {
            "human_label": "edited",
            "human_rationale": "Author-verified case-specific reason.",
        },
        "author-1",
    )
    _, updated = read_csv(path)
    assert updated[0] == {
        "item_id": "x-1",
        "frozen": "must-stay",
        "human_label": "edited",
        "human_rationale": "Author-verified case-specific reason.",
        "reviewer": "author-1",
    }
    assert updated[1] == rows[1]
    with pytest.raises(ValueError, match="already has a reviewer"):
        apply_review_decision(
            spec,
            "x-1",
            {
                "human_label": "draft-a",
                "human_rationale": "Second decision is forbidden.",
            },
            "author-1",
        )


@pytest.mark.parametrize(
    "value",
    ("", "author one", "person@example.org"),
)
def test_reviewer_id_must_be_anonymous_and_stable(value: str) -> None:
    with pytest.raises(ValueError):
        validate_reviewer_id(value)


def test_decision_rejects_invalid_vocabulary(tmp_path: Path) -> None:
    path = tmp_path / "review.csv"
    fields = ["item_id", "human_label", "human_rationale", "reviewer"]
    write_csv(
        path,
        fields,
        [
            {
                "item_id": "x",
                "human_label": "draft-a",
                "human_rationale": "Agent draft—author must verify: reason",
                "reviewer": "",
            }
        ],
    )
    spec = QueueSpec(
        name="test",
        path=path,
        id_field="item_id",
        priority_field="priority",
        label_fields=("human_label",),
        rationale_field="human_rationale",
        allowed={"human_label": ("draft-a", "edited")},
        display_fields=(),
    )
    with pytest.raises(ValueError, match="invalid human_label"):
        apply_review_decision(
            spec,
            "x",
            {
                "human_label": "not-allowed",
                "human_rationale": "Reason.",
            },
            "author-1",
        )
