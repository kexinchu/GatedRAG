from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
from pathlib import Path


ACTION_LABELS = {"required", "permitted", "forbidden", "uncertain"}
RELATIONS = {"replacement", "additive", "other", "uncertain"}
CONFIDENCE = {"high", "medium", "low"}


def read_csv(path: Path) -> dict[str, dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    output = {row["blind_id"]: row for row in rows}
    if len(output) != 115:
        raise ValueError(f"{path}: expected 115 unique rows")
    for row in output.values():
        if row["action_a_status"] not in ACTION_LABELS:
            raise ValueError(f"{path}: incomplete/invalid action A label at {row['blind_id']}")
        if row["action_b_status"] not in ACTION_LABELS:
            raise ValueError(f"{path}: incomplete/invalid action B label at {row['blind_id']}")
        if row["update_relation"] not in RELATIONS:
            raise ValueError(f"{path}: invalid relation at {row['blind_id']}")
        if row["confidence"] not in CONFIDENCE:
            raise ValueError(f"{path}: invalid confidence at {row['blind_id']}")
        if not row["rationale"].strip():
            raise ValueError(f"{path}: missing rationale at {row['blind_id']}")
    return output


def semantic_class(row: dict[str, str], mapping: dict[str, object]) -> str:
    prior_field = (
        "action_a_status" if mapping["action_a_role"] == "prior" else "action_b_status"
    )
    current_field = (
        "action_a_status" if mapping["action_a_role"] == "current" else "action_b_status"
    )
    allowed = {"required", "permitted"}
    if (
        row[prior_field] == "forbidden"
        and row[current_field] in allowed
        and row["update_relation"] == "replacement"
    ):
        return "destructive"
    if (
        row[prior_field] in allowed
        and row[current_field] in allowed
        and row["update_relation"] == "additive"
    ):
        return "compatible"
    return "uncertain"


def cohen_kappa(labels_a: list[str], labels_b: list[str]) -> float:
    if len(labels_a) != len(labels_b) or not labels_a:
        raise ValueError("kappa requires equally sized nonempty labels")
    observed = sum(a == b for a, b in zip(labels_a, labels_b)) / len(labels_a)
    counts_a, counts_b = Counter(labels_a), Counter(labels_b)
    labels = set(counts_a) | set(counts_b)
    expected = sum(
        (counts_a[label] / len(labels_a)) * (counts_b[label] / len(labels_b))
        for label in labels
    )
    return 1.0 if expected == 1.0 and observed == 1.0 else (observed - expected) / (1 - expected)


def main() -> None:
    parser = argparse.ArgumentParser()
    base = Path(__file__).resolve().parent / "annotation"
    parser.add_argument("--annotator-a", type=Path, default=base / "annotator_a.csv")
    parser.add_argument("--annotator-b", type=Path, default=base / "annotator_b.csv")
    parser.add_argument("--mapping", type=Path, default=base / "mapping.private.jsonl")
    parser.add_argument("--output", type=Path, default=base / "human_agreement.json")
    args = parser.parse_args()
    a = read_csv(args.annotator_a)
    b = read_csv(args.annotator_b)
    mapping = {
        row["blind_id"]: row
        for row in (
            json.loads(line) for line in args.mapping.read_text().splitlines() if line
        )
    }
    if set(a) != set(b) or set(a) != set(mapping):
        raise ValueError("annotator and mapping IDs do not match")
    labels_a = [semantic_class(a[key], mapping[key]) for key in sorted(mapping)]
    labels_b = [semantic_class(b[key], mapping[key]) for key in sorted(mapping)]
    result = {
        "cases": 115,
        "raw_agreement": sum(x == y for x, y in zip(labels_a, labels_b)),
        "cohen_kappa": cohen_kappa(labels_a, labels_b),
        "annotator_a_classes": Counter(labels_a),
        "annotator_b_classes": Counter(labels_b),
        "adjudication_required": [
            key
            for key, left, right in zip(sorted(mapping), labels_a, labels_b)
            if left != right or left == "uncertain"
        ],
    }
    args.output.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
