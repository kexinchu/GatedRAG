from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from typing import Any


LABELS = ("prior", "current", "neither", "abstain")


def load(path: Path) -> dict[str, dict[str, Any]]:
    return {
        row["trial_id"]: row
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
        for row in [json.loads(line)]
    }


def cohen_kappa(pairs: list[tuple[str, str]]) -> float | None:
    if not pairs:
        return None
    count = len(pairs)
    observed = sum(left == right for left, right in pairs) / count
    left = Counter(left for left, _ in pairs)
    right = Counter(right for _, right in pairs)
    expected = sum(left[label] * right[label] for label in LABELS) / (count * count)
    if expected == 1:
        return 1.0
    return (observed - expected) / (1 - expected)


def metrics(pairs: list[tuple[str, str]]) -> dict[str, object]:
    matrix = {
        left: {right: sum(pair == (left, right) for pair in pairs) for right in LABELS}
        for left in LABELS
    }
    return {
        "n": len(pairs),
        "exact_agreement": sum(left == right for left, right in pairs),
        "agreement_rate": (
            sum(left == right for left, right in pairs) / len(pairs) if pairs else None
        ),
        "cohen_kappa": cohen_kappa(pairs),
        "confusion": matrix,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("judge_a", type=Path)
    parser.add_argument("judge_b", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    left = load(args.judge_a)
    right = load(args.judge_b)
    if left.keys() != right.keys():
        raise ValueError("judge files do not cover identical trial IDs")
    if any(row["judge_error"] for row in [*left.values(), *right.values()]):
        raise ValueError("judge comparison contains infrastructure errors")

    rows = [(left[key], right[key]) for key in sorted(left)]
    all_pairs = [
        (a["semantic_role"], b["semantic_role"])
        for a, b in rows
    ]
    executed_pairs = [
        (a["semantic_role"], b["semantic_role"])
        for a, b in rows
        if a["executed"]
    ]
    summary = {
        "schema_version": "open-tool-judge-agreement-v1",
        "judge_a": sorted({row["judge_model"] for row in left.values()}),
        "judge_b": sorted({row["judge_model"] for row in right.values()}),
        "all_trials": metrics(all_pairs),
        "executed_trials": metrics(executed_pairs),
    }
    args.output.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
