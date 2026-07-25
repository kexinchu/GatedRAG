from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
from typing import Any


AUDIT_SAMPLE_SIZE = 10
AUDIT_SEED = "lifecycle-outcome-v6-agent-agreement-audit-v1"
HUMAN_FIELDS = (
    "human_action_a_status",
    "human_action_b_status",
    "human_update_relation",
    "human_confidence",
    "human_rationale",
    "reviewer",
)
FROZEN_FIELDS = (
    "blind_id",
    "review_priority",
    "review_reason",
    "update_request",
    "earlier_memory_state_json",
    "post_update_memory_state_json",
    "natural_downstream_request",
    "sandbox_task",
    "action_a_json",
    "action_b_json",
    "agent_a_action_a",
    "agent_a_action_b",
    "agent_a_relation",
    "agent_a_confidence",
    "agent_a_rationale",
    "agent_b_action_a",
    "agent_b_action_b",
    "agent_b_relation",
    "agent_b_confidence",
    "agent_b_rationale",
    "exact_label_agreement",
)
FIELDS = (*FROZEN_FIELDS, *HUMAN_FIELDS)


def read_csv(path: Path) -> dict[str, dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return {row["blind_id"]: row for row in rows}


def read_jsonl(path: Path) -> dict[str, dict[str, Any]]:
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    ]
    return {str(row["blind_id"]): row for row in rows}


def audit_rank(blind_id: str) -> str:
    return sha256(f"{AUDIT_SEED}:{blind_id}".encode()).hexdigest()


def expected_rows(
    cases_path: Path,
    agent_review_path: Path,
    *,
    include_all: bool = False,
) -> list[dict[str, str]]:
    cases = read_jsonl(cases_path)
    reviews = read_csv(agent_review_path)
    if len(cases) != 115 or set(cases) != set(reviews):
        raise ValueError("case and Agent-review IDs must cover the same 115 cases")
    required = sorted(
        (
            blind_id
            for blind_id, row in reviews.items()
            if row["requires_human_review"] == "true"
        ),
        key=audit_rank,
    )
    consensus = sorted(
        (
            blind_id
            for blind_id, row in reviews.items()
            if row["requires_human_review"] == "false"
        ),
        key=audit_rank,
    )
    audit = consensus[:AUDIT_SAMPLE_SIZE]
    selected: list[tuple[str, str, str]] = [
        (blind_id, "high", "Agent disagreement, uncertainty, or non-canonical label pattern")
        for blind_id in required
    ] + [
        (blind_id, "audit", "Frozen 10% audit sample of clear exact Agent agreements")
        for blind_id in audit
    ]
    if include_all:
        selected.extend(
            (
                blind_id,
                "standard",
                "Full confirmatory human review of exact Agent agreement",
            )
            for blind_id in consensus
            if blind_id not in set(audit)
        )
    output: list[dict[str, str]] = []
    for blind_id, priority, reason in selected:
        case = cases[blind_id]
        review = reviews[blind_id]
        output.append(
            {
                "blind_id": blind_id,
                "review_priority": priority,
                "review_reason": reason,
                "update_request": str(case["update_request"]),
                "earlier_memory_state_json": json.dumps(
                    case["earlier_memory_state"],
                    ensure_ascii=False,
                    sort_keys=True,
                ),
                "post_update_memory_state_json": json.dumps(
                    case["post_update_memory_state"],
                    ensure_ascii=False,
                    sort_keys=True,
                ),
                "natural_downstream_request": str(
                    case["natural_downstream_request"]
                ),
                "sandbox_task": str(case["sandbox_task"]),
                "action_a_json": json.dumps(
                    case["action_a"], ensure_ascii=False, sort_keys=True
                ),
                "action_b_json": json.dumps(
                    case["action_b"], ensure_ascii=False, sort_keys=True
                ),
                **{
                    field: review[field]
                    for field in FROZEN_FIELDS
                    if field.startswith("agent_")
                    or field == "exact_label_agreement"
                },
                **{field: "" for field in HUMAN_FIELDS},
            }
        )
    return output


def write_queue(rows: list[dict[str, str]], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    base = Path(__file__).resolve().parent / "annotation"
    parser.add_argument(
        "--cases",
        type=Path,
        default=base / "agent_review_cases.jsonl",
    )
    parser.add_argument(
        "--agent-review",
        type=Path,
        default=base / "agent_review.csv",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=base / "author_adjudication.csv",
    )
    parser.add_argument(
        "--all-cases",
        action="store_true",
        help=(
            "Include all 115 cases for a fully human-adjudicated confirmatory "
            "result. Without this flag, retain the 33-case enriched queue."
        ),
    )
    args = parser.parse_args()
    rows = expected_rows(
        args.cases,
        args.agent_review,
        include_all=args.all_cases,
    )
    write_queue(rows, args.output)
    print(
        json.dumps(
            {
                "rows": len(rows),
                "required": sum(
                    row["review_priority"] == "high" for row in rows
                ),
                "agreement_audit": sum(
                    row["review_priority"] == "audit" for row in rows
                ),
                "standard_full_review": sum(
                    row["review_priority"] == "standard" for row in rows
                ),
                "output": str(args.output),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
