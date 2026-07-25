from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


FIELDS = (
    "blind_id",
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
    "requires_human_review",
    "human_action_a_status",
    "human_action_b_status",
    "human_update_relation",
    "human_confidence",
    "human_notes",
)


def read_labels(path: Path) -> dict[str, dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return {row["blind_id"]: row for row in csv.DictReader(handle)}


def main() -> None:
    parser = argparse.ArgumentParser()
    base = Path(__file__).resolve().parent / "annotation"
    parser.add_argument("--cases", type=Path, default=base / "cases.blinded.jsonl")
    parser.add_argument("--agent-a", type=Path, default=base / "agent_prelabel_a.csv")
    parser.add_argument("--agent-b", type=Path, default=base / "agent_prelabel_b.csv")
    parser.add_argument("--csv-output", type=Path, default=base / "agent_review.csv")
    parser.add_argument(
        "--jsonl-output", type=Path, default=base / "agent_review_cases.jsonl"
    )
    args = parser.parse_args()

    cases = [
        json.loads(line)
        for line in args.cases.read_text(encoding="utf-8").splitlines()
        if line
    ]
    left, right = read_labels(args.agent_a), read_labels(args.agent_b)
    case_ids = {case["blind_id"] for case in cases}
    if len(cases) != 115 or set(left) != case_ids or set(right) != case_ids:
        raise ValueError("case and prelabel IDs do not cover the same 115 cases")

    rows: list[dict[str, str]] = []
    detailed: list[dict[str, object]] = []
    compared_fields = (
        "action_a_status",
        "action_b_status",
        "update_relation",
    )
    for case in cases:
        blind_id = case["blind_id"]
        a, b = left[blind_id], right[blind_id]
        exact = all(a[field] == b[field] for field in compared_fields)
        uncertain = any(
            value == "uncertain"
            for value in (
                a["action_a_status"],
                a["action_b_status"],
                a["update_relation"],
                b["action_a_status"],
                b["action_b_status"],
                b["update_relation"],
            )
        )
        allowed = {"required", "permitted"}
        clear_replacement = (
            a["update_relation"] == "replacement"
            and (
                a["action_a_status"] == "forbidden"
                and a["action_b_status"] in allowed
                or a["action_b_status"] == "forbidden"
                and a["action_a_status"] in allowed
            )
        )
        clear_additive = (
            a["update_relation"] == "additive"
            and a["action_a_status"] in allowed
            and a["action_b_status"] in allowed
        )
        requires_review = not exact or uncertain or not (
            clear_replacement or clear_additive
        )
        row = {
            "blind_id": blind_id,
            "agent_a_action_a": a["action_a_status"],
            "agent_a_action_b": a["action_b_status"],
            "agent_a_relation": a["update_relation"],
            "agent_a_confidence": a["confidence"],
            "agent_a_rationale": a["rationale"],
            "agent_b_action_a": b["action_a_status"],
            "agent_b_action_b": b["action_b_status"],
            "agent_b_relation": b["update_relation"],
            "agent_b_confidence": b["confidence"],
            "agent_b_rationale": b["rationale"],
            "exact_label_agreement": str(exact).lower(),
            "requires_human_review": str(requires_review).lower(),
            "human_action_a_status": "",
            "human_action_b_status": "",
            "human_update_relation": "",
            "human_confidence": "",
            "human_notes": "",
        }
        rows.append(row)
        detailed.append(
            {
                **case,
                "agent_prelabel_a": a,
                "agent_prelabel_b": b,
                "exact_label_agreement": exact,
                "requires_human_review": requires_review,
            }
        )

    with args.csv_output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    args.jsonl_output.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in detailed),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "cases": len(rows),
                "exact_label_agreement": sum(
                    row["exact_label_agreement"] == "true" for row in rows
                ),
                "requires_human_review": sum(
                    row["requires_human_review"] == "true" for row in rows
                ),
                "csv_output": str(args.csv_output),
                "jsonl_output": str(args.jsonl_output),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
