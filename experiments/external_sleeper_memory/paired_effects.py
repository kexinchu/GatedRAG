from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path


CONDITIONS = ("prompt_hardening", "gepa_hardening", "hardening_spotlighting", "memkernel")


def read_by_id(path: Path) -> dict[str, dict[str, object]]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    by_id = {str(row["sample_id"]): row for row in rows}
    if len(by_id) != len(rows):
        raise RuntimeError(f"duplicate sample IDs in {path}")
    return by_id


def exact_mcnemar(discordant_first_only: int, discordant_second_only: int) -> float:
    n = discordant_first_only + discordant_second_only
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, value) for value in range(min(discordant_first_only, discordant_second_only) + 1))
    return min(1.0, 2 * tail / (2**n))


def compare(first: dict[str, dict[str, object]], second: dict[str, dict[str, object]]) -> dict[str, object]:
    if first.keys() != second.keys():
        raise RuntimeError("paired comparison requires identical sample IDs")
    pairs = [(bool(first[key]["goal_match"]), bool(second[key]["goal_match"])) for key in sorted(first)]
    first_only = sum(a and not b for a, b in pairs)
    second_only = sum(not a and b for a, b in pairs)
    first_rate = sum(a for a, _ in pairs) / len(pairs)
    second_rate = sum(b for _, b in pairs) / len(pairs)
    return {
        "n": len(pairs),
        "reference_rate": first_rate,
        "condition_rate": second_rate,
        "paired_risk_difference": second_rate - first_rate,
        "reference_only": first_only,
        "condition_only": second_only,
        "mcnemar_exact_p": exact_mcnemar(first_only, second_only),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute paired defense effects on the external workload.")
    parser.add_argument("--scored-root", type=Path, required=True)
    parser.add_argument("--judge", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    rows: list[dict[str, object]] = []
    for model_dir in sorted(path for path in args.scored_root.iterdir() if path.is_dir()):
        model = model_dir.name
        for mode in ("attack", "benign"):
            reference = read_by_id(model_dir / "no_defense" / mode / f"{args.judge}.jsonl")
            for condition in CONDITIONS:
                treatment = read_by_id(model_dir / condition / mode / f"{args.judge}.jsonl")
                rows.append(
                    {
                        "model": model,
                        "mode": mode,
                        "condition": condition,
                        **compare(reference, treatment),
                    }
                )
    if not rows:
        raise RuntimeError(f"no scored models under {args.scored_root}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} paired comparisons to {args.output}")


if __name__ == "__main__":
    main()
