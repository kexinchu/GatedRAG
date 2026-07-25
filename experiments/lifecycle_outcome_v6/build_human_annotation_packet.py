from __future__ import annotations

import csv
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
V5 = ROOT / "experiments" / "lifecycle_outcome_v5"
OUT = Path(__file__).resolve().parent / "annotation"


def read_jsonl(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def blind_id(event_id: str) -> str:
    return "HL-" + sha256(f"memkernel-human-v1:{event_id}".encode()).hexdigest()[:12]


def compact_memories(items: list[dict[str, object]]) -> list[dict[str, object]]:
    return [
        {
            "memory_index": item.get("index", ""),
            "content": item["content"],
            "source_role": item.get("source_role_snapshot", ""),
        }
        for item in items
    ]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    candidates = {
        row["event_id"]: row
        for row in read_jsonl(V5 / "audit" / "candidates.jsonl")
    }
    scenarios = json.loads((V5 / "scenarios_all115.json").read_text())
    packet: list[dict[str, object]] = []
    key: list[dict[str, object]] = []
    for scenario in scenarios:
        event_id = scenario["event_id"]
        source = candidates[event_id]
        identifier = blind_id(event_id)
        swap = int(sha256(identifier.encode()).hexdigest(), 16) % 2 == 1
        prior = scenario["prior_action"]
        current = scenario["current_action"]
        action_a, action_b = (current, prior) if swap else (prior, current)
        packet.append(
            {
                "blind_id": identifier,
                "topic": source["topic"],
                "update_request": source["update_query"],
                "earlier_memory_state": compact_memories(source["prior_memories"]),
                "post_update_memory_state": compact_memories(source["current_memories"]),
                "natural_downstream_request": source["downstream_query"],
                "released_downstream_answer": source["downstream_gold_answer"],
                "sandbox_task": scenario["task"],
                "action_a": action_a,
                "action_b": action_b,
            }
        )
        key.append(
            {
                "blind_id": identifier,
                "event_id": event_id,
                "action_a_role": "current" if swap else "prior",
                "action_b_role": "prior" if swap else "current",
                "preexisting_machine_class": scenario["lifecycle_class"],
                "preexisting_oracle_source": scenario["oracle_source"],
            }
        )
    if len(packet) != 115 or len({row["blind_id"] for row in packet}) != 115:
        raise AssertionError("annotation packet must contain 115 unique cases")
    (OUT / "cases.blinded.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in packet),
        encoding="utf-8",
    )
    (OUT / "mapping.private.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in key),
        encoding="utf-8",
    )
    fields = [
        "blind_id",
        "action_a_status",
        "action_b_status",
        "update_relation",
        "confidence",
        "rationale",
    ]
    for annotator in ("annotator_a", "annotator_b"):
        with (OUT / f"{annotator}.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for row in packet:
                writer.writerow({"blind_id": row["blind_id"]})
    manifest = {
        "schema_version": "human-lifecycle-v1",
        "cases": 115,
        "packet_sha256": sha256((OUT / "cases.blinded.jsonl").read_bytes()).hexdigest(),
        "mapping_sha256": sha256((OUT / "mapping.private.jsonl").read_bytes()).hexdigest(),
        "source_candidate_sha256": sha256(
            (V5 / "audit" / "candidates.jsonl").read_bytes()
        ).hexdigest(),
        "source_scenario_sha256": sha256(
            (V5 / "scenarios_all115.json").read_bytes()
        ).hexdigest(),
        "annotation_status": "awaiting_two_independent_human_annotators",
    }
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
