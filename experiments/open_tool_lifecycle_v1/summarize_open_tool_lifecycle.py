from __future__ import annotations

import argparse
import json
from pathlib import Path

from run_open_tool_lifecycle import summarize


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = [
        json.loads(line)
        for path in args.inputs
        for line in path.read_text().splitlines()
        if line
    ]
    trial_ids = [row["trial_id"] for row in rows]
    if len(trial_ids) != len(set(trial_ids)):
        raise ValueError("duplicate trial IDs")
    summary = summarize(rows)
    expected = len(summary["models"]) * 2 * 20 * 3
    if len(rows) != expected:
        raise ValueError(f"expected {expected} trials, found {len(rows)}")
    args.output.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
