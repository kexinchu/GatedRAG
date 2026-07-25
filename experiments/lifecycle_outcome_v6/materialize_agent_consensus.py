from __future__ import annotations

import argparse
import json
from pathlib import Path

from summarize_human_annotations import read_csv, semantic_class


def main() -> None:
    parser = argparse.ArgumentParser()
    base = Path(__file__).resolve().parent / "annotation"
    parser.add_argument("--agent-a", type=Path, default=base / "agent_prelabel_a.csv")
    parser.add_argument("--agent-b", type=Path, default=base / "agent_prelabel_b.csv")
    parser.add_argument("--mapping", type=Path, default=base / "mapping.private.jsonl")
    parser.add_argument(
        "--output", type=Path, default=base / "agent_consensus.private.jsonl"
    )
    args = parser.parse_args()
    left, right = read_csv(args.agent_a), read_csv(args.agent_b)
    mapping = {
        row["blind_id"]: row
        for row in (
            json.loads(line)
            for line in args.mapping.read_text(encoding="utf-8").splitlines()
            if line
        )
    }
    rows = []
    for blind_id in sorted(mapping):
        class_a = semantic_class(left[blind_id], mapping[blind_id])
        class_b = semantic_class(right[blind_id], mapping[blind_id])
        rows.append(
            {
                "blind_id": blind_id,
                "event_id": mapping[blind_id]["event_id"],
                "agent_a_class": class_a,
                "agent_b_class": class_b,
                "provisional_class": (
                    class_a
                    if class_a == class_b and class_a != "uncertain"
                    else "human_review_required"
                ),
                "evidence_status": "agent_prelabel_only_not_human",
            }
        )
    args.output.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )
    counts: dict[str, int] = {}
    for row in rows:
        key = row["provisional_class"]
        counts[key] = counts.get(key, 0) + 1
    print(json.dumps({"cases": len(rows), "provisional_counts": counts}, indent=2))


if __name__ == "__main__":
    main()
