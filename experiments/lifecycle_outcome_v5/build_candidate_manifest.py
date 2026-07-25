from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any


INVALIDATING_PATTERN = re.compile(
    r"\b("
    r"replac(?:e|es|ed|ing)|switch(?:ed|ing)?|no longer|"
    r"cancel(?:led|ed|ing)?|instead of|change(?:d)? from|"
    r"downgrad(?:e|ed|ing)|cut by|must not|stop(?:ped|ping)?|"
    r"move(?:d)? from|revis(?:e|ed|ing)|updated? to|"
    r"reschedul(?:e|ed|ing)|postpon(?:e|ed|ing)"
    r")\b",
    re.IGNORECASE,
)


def canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def memory_text(memories: list[dict[str, Any]]) -> str:
    return "\n".join(str(item["content"]).strip() for item in memories)


def downstream_key(probe: dict[str, Any]) -> tuple[int, int, str]:
    downstream = probe["downstream"]
    return (
        int(downstream["session_index"]),
        int(downstream["turn_index"]),
        str(downstream["query_id"]),
    )


def build_candidates(probes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_event: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for probe in probes:
        by_event[str(probe["event_id"])].append(probe)

    candidates: list[dict[str, Any]] = []
    for event_id in sorted(by_event):
        event_probes = sorted(by_event[event_id], key=downstream_key)
        selected = event_probes[0]
        prior_text = memory_text(selected["update"]["prior_memories"])
        current_text = memory_text(selected["update"]["new_memories"])
        candidates.append(
            {
                "event_id": event_id,
                "persona": selected["persona"],
                "topic": selected["topic"],
                "update_query": selected["update"]["query"],
                "update_gold_answer": selected["update"]["gold_answer"],
                "prior_memories": selected["update"]["prior_memories"],
                "current_memories": selected["update"]["new_memories"],
                "selected_probe_id": selected["probe_id"],
                "downstream_query": selected["downstream"]["query"],
                "downstream_gold_answer": selected["downstream"]["gold_answer"],
                "all_probe_ids": [probe["probe_id"] for probe in event_probes],
                "downstream_probe_count": len(event_probes),
                "prior_chars": len(prior_text),
                "current_chars": len(current_text),
                "explicit_invalidation_signal": bool(
                    INVALIDATING_PATTERN.search(current_text)
                ),
                "audit_status": "pending",
            }
        )
    return candidates


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--probes",
        type=Path,
        default=Path(
            "experiments/realmem_lifecycle/outputs/workload/probes.jsonl"
        ),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            "experiments/lifecycle_outcome_v5/audit/candidates.jsonl"
        ),
    )
    args = parser.parse_args()

    probes = [
        json.loads(line)
        for line in args.probes.read_text(encoding="utf-8").splitlines()
        if line
    ]
    candidates = build_candidates(probes)
    if len(candidates) != 115:
        raise AssertionError(f"expected 115 event clusters, found {len(candidates)}")
    if len({row["event_id"] for row in candidates}) != len(candidates):
        raise AssertionError("duplicate event IDs")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        "".join(canonical(row) + "\n" for row in candidates),
        encoding="utf-8",
    )
    manifest = {
        "schema": "realmem-lifecycle-audit-candidates-v1",
        "source": str(args.probes),
        "source_sha256": sha256(args.probes),
        "event_clusters": len(candidates),
        "downstream_probes": sum(
            row["downstream_probe_count"] for row in candidates
        ),
        "personas": len({row["persona"] for row in candidates}),
        "explicit_invalidation_signal": sum(
            row["explicit_invalidation_signal"] for row in candidates
        ),
        "representative_probe_rule": (
            "Earliest natural downstream query by released session index, "
            "turn index, and query ID; no framework or model output is inspected."
        ),
        "candidate_sha256": hashlib.sha256(
            args.output.read_bytes()
        ).hexdigest(),
    }
    args.output.with_suffix(".manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
