from __future__ import annotations

from statistics import mean, median
from typing import Mapping


FIELDS = [
    "policy",
    "transactions",
    "median_ms",
    "p95_ms",
    "mean_ms",
    "min_ms",
    "max_ms",
    "avg_log_events",
    "scope",
]


def summarize_timing(records: list[Mapping[str, object]]) -> list[dict[str, str]]:
    grouped: dict[str, list[Mapping[str, object]]] = {}
    for record in records:
        grouped.setdefault(str(record["policy"]), []).append(record)

    rows: list[dict[str, str]] = []
    for policy, items in sorted(grouped.items()):
        durations_ms = sorted(float(item["duration_ns"]) / 1_000_000.0 for item in items)
        log_events = [float(item["log_events"]) for item in items]
        rows.append(
            {
                "policy": policy,
                "transactions": str(len(items)),
                "median_ms": fmt(median(durations_ms)),
                "p95_ms": fmt(percentile(durations_ms, 0.95)),
                "mean_ms": fmt(mean(durations_ms)),
                "min_ms": fmt(durations_ms[0]),
                "max_ms": fmt(durations_ms[-1]),
                "avg_log_events": fmt(mean(log_events)),
                "scope": "reference_python_monitor_only",
            }
        )
    return rows


def render_timing_markdown(rows: list[Mapping[str, str]]) -> str:
    lines = [
        "# MemKernel-State Reference Timing",
        "",
        "These timings measure the local Python reference monitor over the deterministic",
        "MemKernel-State replay. They exclude LLM calls, human approval, CI execution,",
        "network services, retrieval latency, and production deployment overhead.",
        "",
        "| Policy | Transactions | Median ms | p95 ms | Mean ms | Avg log events |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        lines.append(
            f"| {row['policy']} | {row['transactions']} | {row['median_ms']} | "
            f"{row['p95_ms']} | {row['mean_ms']} | {row['avg_log_events']} |"
        )
    lines.append("")
    return "\n".join(lines)


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return values[0]
    position = (len(values) - 1) * q
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    fraction = position - lower
    return values[lower] * (1 - fraction) + values[upper] * fraction


def fmt(value: float) -> str:
    return f"{value:.6f}"
