from __future__ import annotations

import argparse
import json
from pathlib import Path

from run_checkpoint_lifecycle import summarize


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", nargs="+", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--include-backends", nargs="+")
    args = parser.parse_args()
    rows = []
    for path in args.inputs:
        rows.extend(json.loads(line) for line in path.read_text().splitlines() if line)
    if args.include_backends:
        included = set(args.include_backends)
        rows = [row for row in rows if row["backend"] in included]
    keys = [(row["backend"], row["event_id"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate backend/event rows across shards")
    rows.sort(key=lambda row: (row["backend"], row["event_id"]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)
    )
    summary = summarize(rows)
    args.output.with_suffix(".summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
