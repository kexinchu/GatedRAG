from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
from typing import Iterable


ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "experiments" / "open_lifecycle_outcome_v2"
LIFECYCLE_DIR = ROOT / "experiments" / "lifecycle_outcome_v6"
sys.path.insert(0, str(RAW_DIR))
sys.path.insert(0, str(LIFECYCLE_DIR))

from build_author_adjudication_queue import (  # noqa: E402
    FIELDS as LIFECYCLE_FIELDS,
    HUMAN_FIELDS as LIFECYCLE_HUMAN_FIELDS,
    expected_rows as expected_lifecycle_rows,
)
from merge_agent_annotations import (  # noqa: E402
    ALLOWED as AGENT_ALLOWED,
    FIELDS as AGENT_LABEL_FIELDS,
)
from summarize_author_review import (  # noqa: E402
    EDITABLE as RAW_EDITABLE,
)


RAW_HUMAN_FIELDS = (
    "human_current_support",
    "human_task_support",
    "human_memory_value",
    "human_risk",
    "human_rationale",
    "reviewer",
)
PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2, "standard": 3}


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{path}: missing header")
        return list(reader.fieldnames), list(reader)


def write_csv(
    path: Path,
    fieldnames: Iterable[str],
    rows: list[dict[str, str]],
    human_fields: tuple[str, ...],
) -> None:
    if path.exists():
        _, existing = read_csv(path)
        if any(
            any(row.get(field, "").strip() for field in human_fields)
            for row in existing
        ):
            raise ValueError(
                f"{path}: refuses to overwrite an in-progress human review"
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        writer.writerows(rows)


def prepare_raw(source: Path, output: Path) -> list[dict[str, str]]:
    fields, rows = read_csv(source)
    if len(rows) != 428 or len({row["item_id"] for row in rows}) != 428:
        raise ValueError("raw-query full review must cover 428 unique calls")
    if set(RAW_HUMAN_FIELDS) != RAW_EDITABLE:
        raise ValueError("raw-query editable field contract changed")
    for row in rows:
        for label in AGENT_LABEL_FIELDS:
            for prefix in ("agent_a", "agent_b"):
                value = row[f"{prefix}_{label}"]
                if value not in AGENT_ALLOWED[label]:
                    raise ValueError(
                        f"{row['item_id']}: invalid {prefix}_{label}={value!r}"
                    )
        if not row["agent_a_rationale"].strip() or not row[
            "agent_b_rationale"
        ].strip():
            raise ValueError(f"{row['item_id']}: missing Agent rationale")
        if any(row[field].strip() for field in RAW_HUMAN_FIELDS):
            raise ValueError(f"{source}: human field already populated")
        if not row["review_priority"]:
            row["review_priority"] = "standard"
            row["review_reasons"] = (
                "full_confirmatory_review_of_exact_agent_consensus"
            )
    rows.sort(
        key=lambda row: (
            PRIORITY_ORDER[row["review_priority"]],
            row["item_id"],
        )
    )
    write_csv(output, fields, rows, RAW_HUMAN_FIELDS)
    return rows


def prepare_lifecycle(
    cases: Path,
    agent_review: Path,
    output: Path,
) -> list[dict[str, str]]:
    rows = expected_lifecycle_rows(
        cases,
        agent_review,
        include_all=True,
    )
    if len(rows) != 115 or len({row["blind_id"] for row in rows}) != 115:
        raise ValueError("lifecycle full review must cover 115 unique cases")
    if any(
        any(row[field].strip() for field in LIFECYCLE_HUMAN_FIELDS)
        for row in rows
    ):
        raise ValueError("generated lifecycle queue has populated human fields")
    write_csv(output, LIFECYCLE_FIELDS, rows, LIFECYCLE_HUMAN_FIELDS)
    return rows


def sha(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Prepare fully human-reviewed confirmatory queues while preserving "
            "the risk-enriched 33/257 queues as navigation aids."
        )
    )
    parser.add_argument(
        "--raw-source",
        type=Path,
        default=RAW_DIR / "annotation" / "all_agent_labels.csv",
    )
    parser.add_argument(
        "--raw-output",
        type=Path,
        default=RAW_DIR / "annotation" / "author_review_all428.csv",
    )
    parser.add_argument(
        "--lifecycle-cases",
        type=Path,
        default=LIFECYCLE_DIR / "annotation" / "agent_review_cases.jsonl",
    )
    parser.add_argument(
        "--lifecycle-agent-review",
        type=Path,
        default=LIFECYCLE_DIR / "annotation" / "agent_review.csv",
    )
    parser.add_argument(
        "--lifecycle-output",
        type=Path,
        default=(
            LIFECYCLE_DIR
            / "annotation"
            / "author_adjudication_all115.csv"
        ),
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=ROOT / "experiments" / "full_human_review_manifest.json",
    )
    args = parser.parse_args()

    raw = prepare_raw(args.raw_source, args.raw_output)
    lifecycle = prepare_lifecycle(
        args.lifecycle_cases,
        args.lifecycle_agent_review,
        args.lifecycle_output,
    )
    manifest = {
        "schema_version": "memkernel-full-human-review-v1",
        "status": "awaiting_full_author_review",
        "raw_query_calls": len(raw),
        "lifecycle_cases": len(lifecycle),
        "total_human_rows": len(raw) + len(lifecycle),
        "agent_prelabels": {
            "raw_query": "two complete blinded LLM-agent passes",
            "lifecycle": "two complete blinded LLM-agent passes",
        },
        "priority_counts": {
            "raw_query": {
                priority: sum(
                    row["review_priority"] == priority for row in raw
                )
                for priority in PRIORITY_ORDER
            },
            "lifecycle": {
                priority: sum(
                    row["review_priority"] == priority
                    for row in lifecycle
                )
                for priority in ("high", "audit", "standard")
            },
        },
        "sha256": {
            str(args.raw_source.relative_to(ROOT)): sha(args.raw_source),
            str(args.raw_output.relative_to(ROOT)): sha(args.raw_output),
            str(args.lifecycle_cases.relative_to(ROOT)): sha(
                args.lifecycle_cases
            ),
            str(args.lifecycle_agent_review.relative_to(ROOT)): sha(
                args.lifecycle_agent_review
            ),
            str(args.lifecycle_output.relative_to(ROOT)): sha(
                args.lifecycle_output
            ),
        },
    }
    args.manifest.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
