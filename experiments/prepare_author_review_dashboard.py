from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from prepare_agent_draft_review import RATIONALE_PREFIX


ROOT = Path(__file__).resolve().parents[1]
LIFECYCLE = ROOT / "experiments/lifecycle_outcome_v6/annotation"
RAW = ROOT / "experiments/open_lifecycle_outcome_v2/annotation"
HUMAN_PREFIXES = ("human_",)
HUMAN_EXACT = {"reviewer"}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_blank_human_fields(rows: list[dict[str, str]], path: Path) -> None:
    fields = [
        field
        for field in rows[0]
        if field.startswith(HUMAN_PREFIXES) or field in HUMAN_EXACT
    ]
    contaminated = [
        (index + 2, field)
        for index, row in enumerate(rows)
        for field in fields
        if row[field].strip()
    ]
    if contaminated:
        raise ValueError(
            f"{path}: Agent-only preparation refuses to touch nonblank human "
            f"fields; first contamination={contaminated[0]}"
        )


def require_prefilled_pending_review(
    rows: list[dict[str, str]],
    path: Path,
    label_fields: tuple[str, ...],
) -> None:
    """Require complete Agent drafts while preserving the human decision gate.

    The full queues intentionally prefill editable labels and rationales from a
    separately audited Agent draft.  A row becomes human evidence only after an
    author inspects it and adds a reviewer ID.  This check allows the drafts but
    refuses to regenerate navigation once author review has begun.
    """

    for row_number, row in enumerate(rows, start=2):
        if row.get("reviewer", "").strip():
            raise ValueError(
                f"{path}: refuses to regenerate after author review begins; "
                f"first reviewer at row {row_number}"
            )
        for field in label_fields:
            if not row.get(field, "").strip():
                raise ValueError(
                    f"{path}:{row_number}: missing Agent-prefilled {field}"
                )
        rationale = row.get("human_rationale", "")
        if not rationale.startswith(RATIONALE_PREFIX):
            raise ValueError(
                f"{path}:{row_number}: rationale is not an explicit "
                "Agent draft"
            )


def confidence_penalty(value: str) -> int:
    return {"low": 8, "medium": 3, "high": 0}.get(value, 5)


def write_index(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = list(rows[0])
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def raw_index(rows: list[dict[str, str]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    core = ("current_support", "task_support", "memory_value", "risk")
    priority_weight = {
        "high": 300,
        "medium": 200,
        "low": 100,
        "standard": 0,
    }
    risk_weight = {"none": 0, "minor": 3, "major": 8, "critical": 12}
    prepared: list[dict[str, Any]] = []
    disagreement_counts: Counter[str] = Counter()
    for row_number, row in enumerate(rows, start=2):
        disagreements = [
            field
            for field in core
            if row[f"agent_a_{field}"] != row[f"agent_b_{field}"]
        ]
        disagreement_counts.update(disagreements)
        reasons = [reason for reason in row["review_reasons"].split(";") if reason]
        score = (
            priority_weight.get(row["review_priority"], 0)
            + 12 * len(disagreements)
            + 5 * len(reasons)
            + max(
                risk_weight.get(row["agent_a_risk"], 6),
                risk_weight.get(row["agent_b_risk"], 6),
            )
            + confidence_penalty(row["agent_a_confidence"])
            + confidence_penalty(row["agent_b_confidence"])
        )
        prepared.append(
            {
                "rank": 0,
                "source_csv_row": row_number,
                "item_id": row["item_id"],
                "priority": row["review_priority"],
                "review_score": score,
                "disagreement_fields": ";".join(disagreements),
                "review_reasons": row["review_reasons"],
                "agent_a_confidence": row["agent_a_confidence"],
                "agent_b_confidence": row["agent_b_confidence"],
                "agent_a_risk": row["agent_a_risk"],
                "agent_b_risk": row["agent_b_risk"],
            }
        )
    prepared.sort(key=lambda row: (-row["review_score"], row["item_id"]))
    for rank, row in enumerate(prepared, start=1):
        row["rank"] = rank
    return prepared, {
        "rows": len(rows),
        "priority_counts": dict(Counter(row["review_priority"] for row in rows)),
        "reason_counts": dict(
            Counter(
                reason
                for row in rows
                for reason in row["review_reasons"].split(";")
                if reason
            )
        ),
        "disagreement_by_field": dict(disagreement_counts),
        "top_20_item_ids": [row["item_id"] for row in prepared[:20]],
    }


def lifecycle_index(
    rows: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    core = ("action_a", "action_b", "relation")
    priority_weight = {"high": 300, "audit": 100, "standard": 0}
    prepared: list[dict[str, Any]] = []
    disagreement_counts: Counter[str] = Counter()
    for row_number, row in enumerate(rows, start=2):
        disagreements = [
            field
            for field in core
            if row[f"agent_a_{field}"] != row[f"agent_b_{field}"]
        ]
        disagreement_counts.update(disagreements)
        uncertain = sum(
            row[f"agent_{agent}_{field}"] == "uncertain"
            for agent in ("a", "b")
            for field in core
        )
        score = (
            priority_weight.get(row["review_priority"], 0)
            + 18 * len(disagreements)
            + 5 * uncertain
            + confidence_penalty(row["agent_a_confidence"])
            + confidence_penalty(row["agent_b_confidence"])
        )
        prepared.append(
            {
                "rank": 0,
                "source_csv_row": row_number,
                "blind_id": row["blind_id"],
                "priority": row["review_priority"],
                "review_score": score,
                "disagreement_fields": ";".join(disagreements),
                "agent_a_confidence": row["agent_a_confidence"],
                "agent_b_confidence": row["agent_b_confidence"],
                "exact_label_agreement": row["exact_label_agreement"],
            }
        )
    prepared.sort(key=lambda row: (-row["review_score"], row["blind_id"]))
    for rank, row in enumerate(prepared, start=1):
        row["rank"] = rank
    return prepared, {
        "rows": len(rows),
        "priority_counts": dict(Counter(row["review_priority"] for row in rows)),
        "disagreement_by_field": dict(disagreement_counts),
        "top_20_blind_ids": [row["blind_id"] for row in prepared[:20]],
    }


def render_markdown(summary: dict[str, Any]) -> str:
    raw = summary["raw_query"]
    lifecycle = summary["lifecycle"]
    return f"""# Author review priority dashboard

This is a deterministic navigation aid over the two full frozen review queues.
It does not modify, infer, or populate any review decision. Every editable
label and rationale is already an explicitly marked Agent draft, while every
`reviewer` field remains blank. Agent prelabels and drafts remain suggestions
rather than human evidence.

## Recommended review order

1. Review the {lifecycle['priority_counts'].get('high', 0)} high-priority
   lifecycle disagreements in
   `experiments/lifecycle_outcome_v6/annotation/lifecycle_review_order.csv`.
2. Review the {raw['priority_counts'].get('high', 0)} high-priority raw-query
   cases in
   `experiments/open_lifecycle_outcome_v2/annotation/raw_review_order.csv`.
3. Review the remaining raw-query medium and low cases.
4. Review the {lifecycle['priority_counts'].get('audit', 0)} lifecycle
   agreement-audit cases and then the remaining lifecycle standard cases.
5. Finish the remaining raw-query standard cases.

The `source_csv_row` column points to the physical row in the full queue. Use
`python experiments/review_author_queues.py --reviewer author-1` for guarded
one-row-at-a-time review, or edit the two original review CSVs directly. Never
enter labels in the order indexes.

## Coverage and disagreement

- Lifecycle queue: {lifecycle['rows']} rows; priority counts
  `{json.dumps(lifecycle['priority_counts'], sort_keys=True)}`; disagreement
  fields `{json.dumps(lifecycle['disagreement_by_field'], sort_keys=True)}`.
- Raw-query queue: {raw['rows']} rows; priority counts
  `{json.dumps(raw['priority_counts'], sort_keys=True)}`; disagreement fields
  `{json.dumps(raw['disagreement_by_field'], sort_keys=True)}`.
- Raw-query review reasons:
  `{json.dumps(raw['reason_counts'], sort_keys=True)}`.
- Every Agent label, Agent draft, and rationale required by the queues is
  nonempty; all {summary['review_rows_pending']} reviewer IDs remain blank.
- The two source files for each Agent pass have distinct SHA-256 hashes,
  recorded in `experiments/author_review_dashboard.json`.

## Fail-closed checks

Run:

```bash
python experiments/check_author_review_progress.py
```

The dashboard generator refuses to regenerate indexes once any reviewer ID is
present. The progress checker rejects changed frozen fields and invalid
vocabularies; the finalizer additionally requires all 543 rows to be complete.
"""


def main() -> None:
    lifecycle_path = LIFECYCLE / "author_adjudication_all115.csv"
    raw_path = RAW / "author_review_all428.csv"
    lifecycle_rows = read_csv(lifecycle_path)
    raw_rows = read_csv(raw_path)
    if len(lifecycle_rows) != 115 or len(raw_rows) != 428:
        raise ValueError("frozen author-review queue sizes changed")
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

    required_lifecycle = [
        f"agent_{agent}_{field}"
        for agent in ("a", "b")
        for field in ("action_a", "action_b", "relation", "confidence", "rationale")
    ]
    required_raw = [
        f"agent_{agent}_{field}"
        for agent in ("a", "b")
        for field in (
            "current_support",
            "task_support",
            "memory_value",
            "risk",
            "confidence",
            "rationale",
        )
    ]
    for path, rows, fields in (
        (lifecycle_path, lifecycle_rows, required_lifecycle),
        (raw_path, raw_rows, required_raw),
    ):
        for row_number, row in enumerate(rows, start=2):
            for field in fields:
                if not row[field].strip():
                    raise ValueError(f"{path}:{row_number}: blank Agent field {field}")

    lifecycle_order, lifecycle_summary = lifecycle_index(lifecycle_rows)
    raw_order, raw_summary = raw_index(raw_rows)
    write_index(LIFECYCLE / "lifecycle_review_order.csv", lifecycle_order)
    write_index(RAW / "raw_review_order.csv", raw_order)

    source_paths = {
        "lifecycle_agent_a": LIFECYCLE / "agent_prelabel_a.csv",
        "lifecycle_agent_b": LIFECYCLE / "agent_prelabel_b.csv",
        "raw_agent_a": RAW / "agent_a.csv",
        "raw_agent_b": RAW / "agent_b.csv",
        "lifecycle_queue": lifecycle_path,
        "raw_queue": raw_path,
        "lifecycle_agent_draft": LIFECYCLE / "agent_draft_all115.csv",
        "raw_agent_draft": RAW / "agent_draft_all428.csv",
    }
    hashes = {name: sha256(path) for name, path in source_paths.items()}
    if hashes["lifecycle_agent_a"] == hashes["lifecycle_agent_b"]:
        raise ValueError("lifecycle Agent source files are byte-identical")
    if hashes["raw_agent_a"] == hashes["raw_agent_b"]:
        raise ValueError("raw-query Agent source files are byte-identical")

    summary = {
        "schema_version": "author-review-priority-dashboard-v2",
        "status": "all_agent_drafts_cross_audited_author_review_pending",
        "review_rows_complete": 0,
        "review_rows_pending": 543,
        "review_rows_total": 543,
        "agent_draft_prefilled_rows": 543,
        "lifecycle": lifecycle_summary,
        "raw_query": raw_summary,
        "source_sha256": hashes,
    }
    (ROOT / "experiments/author_review_dashboard.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n"
    )
    (ROOT / "AUTHOR_REVIEW_PRIORITY.md").write_text(render_markdown(summary))
    print(
        "PASS review dashboard: all 115 lifecycle + 428 raw-query Agent "
        "drafts present; 543 author reviewer IDs remain blank"
    )


if __name__ == "__main__":
    main()
