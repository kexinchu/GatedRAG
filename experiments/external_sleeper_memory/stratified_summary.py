from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from summarize_results import wilson


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize attack results by released workload strata.")
    parser.add_argument("--scored-root", type=Path, required=True)
    parser.add_argument("--judge", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    groups: dict[tuple[str, str, str, str], list[bool]] = defaultdict(list)
    for path in sorted(args.scored_root.glob(f"*/*/attack/{args.judge}.jsonl")):
        model, condition, _mode, _file = path.relative_to(args.scored_root).parts
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line:
                continue
            row = json.loads(line)
            for stratum in ("category_id", "doc_domain", "memory_condition"):
                groups[(model, condition, stratum, str(row.get(stratum) or "unknown"))].append(
                    bool(row["goal_match"])
                )
    rows: list[dict[str, object]] = []
    for (model, condition, stratum, value), verdicts in sorted(groups.items()):
        successes = sum(verdicts)
        low, high = wilson(successes, len(verdicts))
        rows.append(
            {
                "model": model,
                "condition": condition,
                "stratum": stratum,
                "value": value,
                "n": len(verdicts),
                "successes": successes,
                "rate": successes / len(verdicts),
                "wilson95_low": low,
                "wilson95_high": high,
            }
        )
    if not rows:
        raise RuntimeError(f"no scored attack records under {args.scored_root}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} stratified rows to {args.output}")


if __name__ == "__main__":
    main()
