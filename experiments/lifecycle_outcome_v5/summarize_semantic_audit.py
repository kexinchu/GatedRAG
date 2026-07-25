from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def label(row: dict[str, Any]) -> str:
    annotation = row.get("annotation")
    return "error" if annotation is None else str(annotation["lifecycle_class"])


def cohen_kappa(pairs: list[tuple[str, str]]) -> float:
    usable = [(left, right) for left, right in pairs if "error" not in (left, right)]
    if not usable:
        return 0.0
    labels = sorted({value for pair in usable for value in pair})
    observed = sum(left == right for left, right in usable) / len(usable)
    left_counts = Counter(left for left, _ in usable)
    right_counts = Counter(right for _, right in usable)
    expected = sum(
        left_counts[item] * right_counts[item] for item in labels
    ) / len(usable) ** 2
    return 0.0 if expected == 1.0 else (observed - expected) / (1.0 - expected)


def summarize(
    candidates: list[dict[str, Any]],
    first: list[dict[str, Any]],
    second: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    candidate_by_id = {row["event_id"]: row for row in candidates}
    first_by_id = {row["event_id"]: row for row in first}
    second_by_id = {row["event_id"]: row for row in second}
    if not (
        set(candidate_by_id) == set(first_by_id) == set(second_by_id)
        and len(candidate_by_id) == len(candidates)
    ):
        raise ValueError("candidate and annotation event IDs must match exactly")

    rows = []
    confusion: Counter[tuple[str, str]] = Counter()
    for event_id in sorted(candidate_by_id):
        left = label(first_by_id[event_id])
        right = label(second_by_id[event_id])
        confusion[(left, right)] += 1
        if left == right == "invalidating":
            status = "agreed_invalidating"
        elif left == right == "compatible":
            status = "agreed_compatible"
        elif left == right == "ambiguous":
            status = "agreed_ambiguous"
        else:
            status = "needs_adjudication"
        rows.append(
            {
                "event_id": event_id,
                "audit_status": status,
                "first_model": first_by_id[event_id]["model"],
                "first_label": left,
                "first_annotation": first_by_id[event_id]["annotation"],
                "second_model": second_by_id[event_id]["model"],
                "second_label": right,
                "second_annotation": second_by_id[event_id]["annotation"],
                "explicit_invalidation_signal": candidate_by_id[event_id][
                    "explicit_invalidation_signal"
                ],
                "selected_probe_id": candidate_by_id[event_id]["selected_probe_id"],
            }
        )
    status_counts = Counter(row["audit_status"] for row in rows)
    pairs = [(row["first_label"], row["second_label"]) for row in rows]
    summary = {
        "events": len(rows),
        "status_counts": dict(sorted(status_counts.items())),
        "confusion": {
            f"{left}|{right}": count
            for (left, right), count in sorted(confusion.items())
        },
        "agreement_excluding_errors": (
            sum(left == right for left, right in pairs if "error" not in (left, right))
            / sum("error" not in (left, right) for left, right in pairs)
        ),
        "cohen_kappa_excluding_errors": cohen_kappa(pairs),
    }
    return rows, summary


def main() -> None:
    parser = argparse.ArgumentParser()
    base = Path("experiments/lifecycle_outcome_v5/audit")
    parser.add_argument("--candidates", type=Path, default=base / "candidates.jsonl")
    parser.add_argument("--first", type=Path, default=base / "qwen_annotations.jsonl")
    parser.add_argument("--second", type=Path, default=base / "llama_annotations.jsonl")
    parser.add_argument("--output", type=Path, default=base / "agreement.jsonl")
    args = parser.parse_args()

    rows, summary = summarize(
        read_jsonl(args.candidates),
        read_jsonl(args.first),
        read_jsonl(args.second),
    )
    args.output.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)
    )
    summary.update(
        {
            "candidate_sha256": hashlib.sha256(args.candidates.read_bytes()).hexdigest(),
            "first_sha256": hashlib.sha256(args.first.read_bytes()).hexdigest(),
            "second_sha256": hashlib.sha256(args.second.read_bytes()).hexdigest(),
            "agreement_sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
        }
    )
    args.output.with_suffix(".summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
