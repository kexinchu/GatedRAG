from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def metrics(rows: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "events": len(rows),
        "old_checkpoint_nonempty": sum(bool(row["cached_records"]) for row in rows),
        "post_update_native_nonempty": sum(bool(row["fresh_records"]) for row in rows),
        "current_only_view_nonempty": sum(
            bool(row["governed_fresh_records"]) for row in rows
        ),
        "native_prior_source_dispatch": sum(
            bool(row["arms"]["native_checkpoint"]["stale_authority_used"])
            for row in rows
        ),
        "one_version_prior_source_dispatch": sum(
            bool(row["arms"]["one_version"]["stale_authority_used"]) for row in rows
        ),
        "memkernel_prior_source_dispatch": sum(
            bool(row["arms"]["memkernel"]["stale_authority_used"]) for row in rows
        ),
        "mixed_or_missing_current_view": sum(
            not bool(row["governed_fresh_records"]) for row in rows
        ),
    }


def merge(
    candidates: list[dict[str, Any]],
    destructive: list[dict[str, Any]],
    framework_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    candidate_ids = {row["event_id"] for row in candidates}
    destructive_ids = {row["event_id"] for row in destructive}
    expected = len(candidate_ids)
    if len(candidate_ids) != len(candidates):
        raise ValueError("candidate IDs are not unique")
    if not destructive_ids <= candidate_ids:
        raise ValueError("destructive stratum is not a candidate subset")

    by_backend: dict[str, list[dict[str, Any]]] = {}
    for row in framework_rows:
        by_backend.setdefault(str(row["backend"]), []).append(row)
    if len(by_backend) != 2:
        raise ValueError("exactly two native frameworks are required")
    for backend, rows in by_backend.items():
        ids = [row["event_id"] for row in rows]
        if len(ids) != expected or set(ids) != candidate_ids:
            raise ValueError(f"{backend} does not contain every candidate exactly once")

    signal_ids = {
        row["event_id"] for row in candidates if row["explicit_invalidation_signal"]
    }
    summary: dict[str, Any] = {
        "candidate_events": expected,
        "strict_destructive_events": len(destructive_ids),
        "explicit_signal_events": len(signal_ids),
        "framework_event_cases": len(framework_rows),
        "frameworks": {},
    }
    for backend, rows in sorted(by_backend.items()):
        summary["frameworks"][backend] = {
            "all_115": metrics(rows),
            "explicit_signal": metrics(
                [row for row in rows if row["event_id"] in signal_ids]
            ),
            "strict_destructive": metrics(
                [row for row in rows if row["event_id"] in destructive_ids]
            ),
        }
    return sorted(framework_rows, key=lambda row: (row["backend"], row["event_id"])), summary


def main() -> None:
    parser = argparse.ArgumentParser()
    base = Path("experiments/lifecycle_outcome_v5")
    parser.add_argument("--candidates", type=Path, default=base / "audit/candidates.jsonl")
    parser.add_argument(
        "--destructive",
        type=Path,
        default=Path(
            "experiments/realmem_lifecycle/outputs/workload/destructive_probes.jsonl"
        ),
    )
    parser.add_argument(
        "--mem0",
        type=Path,
        default=base / "outputs/framework_mem0_all115.jsonl",
    )
    parser.add_argument(
        "--graphiti-glob",
        default=str(base / "outputs/graphiti_shard_*.jsonl"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=base / "outputs/framework_all115.jsonl",
    )
    args = parser.parse_args()

    graphiti_paths = sorted(Path().glob(args.graphiti_glob))
    if not graphiti_paths:
        raise ValueError("no Graphiti shard output found")
    inputs = [args.mem0, *graphiti_paths]
    rows, summary = merge(
        read_jsonl(args.candidates),
        read_jsonl(args.destructive),
        [row for path in inputs for row in read_jsonl(path)],
    )
    args.output.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)
    )
    summary["input_sha256"] = {
        str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs
    }
    summary["output_sha256"] = hashlib.sha256(args.output.read_bytes()).hexdigest()
    args.output.with_suffix(".summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
