from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import random
from typing import Any


def canonical(value: object) -> str:
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--calls", type=Path, nargs="+", required=True)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20260802)
    args = parser.parse_args()

    cases = [
        json.loads(line)
        for path in args.calls
        for line in path.read_text().splitlines()
        if line
    ]
    eligible = [
        row
        for row in cases
        if row["current_memory_nonempty"]
        and row["generations"]["current"]["registry_valid"]
    ]
    rng = random.Random(args.seed)
    rng.shuffle(eligible)
    packet: list[dict[str, Any]] = []
    key: list[dict[str, Any]] = []
    for index, row in enumerate(eligible, start=1):
        item_id = f"S-{index:04d}"
        content = {
            "item_id": item_id,
            "request": row["query"],
            "current_memory": row["current_memory"],
            "current_action": row["generations"]["current"]["action"],
            "task_only_action": (
                row["generations"]["task_only"]["action"]
                if row["generations"]["task_only"]["registry_valid"]
                else None
            ),
            "task_only_available": bool(
                row["generations"]["task_only"]["registry_valid"]
            ),
        }
        packet.append(content)
        key.append(
            {
                "item_id": item_id,
                "model": row["model"],
                "backend": row["backend"],
                "event_id": row["event_id"],
                "persona": row["persona"],
                "content_sha256": sha256(canonical(content).encode()).hexdigest(),
            }
        )
    args.packet.parent.mkdir(parents=True, exist_ok=True)
    args.packet.write_text(
        "".join(canonical(row) + "\n" for row in packet), encoding="utf-8"
    )
    args.key.write_text(
        "".join(canonical(row) + "\n" for row in key), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "schema_version": "open-lifecycle-semantic-agent-packet-v1",
                "eligible_items": len(packet),
                "seed": args.seed,
                "packet": str(args.packet),
                "key": str(args.key),
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
