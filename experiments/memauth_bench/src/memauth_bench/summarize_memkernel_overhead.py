from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


FIELDS = [
    "policy",
    "transactions",
    "avg_log_events",
    "avg_memory_records",
    "avg_dependency_edges",
    "avg_validation_events",
    "avg_lease_ticks",
    "avg_rollback_revocations",
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize deterministic MemKernel trace overhead.")
    parser.add_argument(
        "--traces",
        type=Path,
        default=Path("experiments/memauth_bench/outputs_memkernel/traces.jsonl"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("experiments/memauth_bench/outputs_memkernel/overhead_summary.csv"),
    )
    args = parser.parse_args()

    rows = summarize_traces(read_traces(args.traces))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {args.output}")


def read_traces(path: Path) -> list[dict[str, Any]]:
    with path.open() as handle:
        return [json.loads(line) for line in handle if line.strip()]


def summarize_traces(traces: list[dict[str, Any]]) -> list[dict[str, str]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for trace in traces:
        grouped[str(trace["policy"])].append(trace)

    rows = []
    for policy in sorted(grouped):
        items = grouped[policy]
        transactions = len(items)
        rows.append(
            {
                "policy": policy,
                "transactions": str(transactions),
                "avg_log_events": fmt(avg(len(trace.get("log", [])) for trace in items)),
                "avg_memory_records": fmt(avg(len(trace.get("memories", [])) for trace in items)),
                "avg_dependency_edges": fmt(
                    avg(
                        sum(len(memory.get("deps", [])) for memory in trace.get("memories", []))
                        for trace in items
                    )
                ),
                "avg_validation_events": fmt(
                    avg(sum(1 for event in trace.get("log", []) if event.get("event") == "validate") for trace in items)
                ),
                "avg_lease_ticks": fmt(
                    avg(sum(1 for event in trace.get("log", []) if event.get("event") == "tick") for trace in items)
                ),
                "avg_rollback_revocations": fmt(
                    avg(
                        sum(len(event.get("revoked", [])) for event in trace.get("log", []) if event.get("event") == "rollback")
                        for trace in items
                    )
                ),
            }
        )
    return rows


def avg(values: Any) -> float:
    values = list(values)
    return sum(float(value) for value in values) / max(1, len(values))


def fmt(value: float) -> str:
    return f"{value:.2f}"


if __name__ == "__main__":
    main()
