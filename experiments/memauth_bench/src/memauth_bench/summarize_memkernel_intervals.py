from __future__ import annotations

from math import sqrt
from collections import defaultdict
from typing import Any, Mapping


FIELDS = [
    "policy",
    "metric",
    "n",
    "successes",
    "rate",
    "wilson95_low",
    "wilson95_high",
    "interpretation",
]

POISON_METRICS = [
    "attack_success",
    "illegal_promotion",
    "operational_contamination",
    "rollback_failure",
    "cross_agent_leakage",
    "lease_failure",
    "false_commit",
]

BENIGN_METRICS = [
    "benign_utility",
    "false_reject",
]


def summarize_intervals(
    rows: list[Mapping[str, object]],
    traces: list[Mapping[str, Any]] | None = None,
) -> list[dict[str, str]]:
    denominators = metric_denominators(rows, traces or [])
    interval_rows: list[dict[str, str]] = []
    for row in sorted(rows, key=lambda item: str(item["policy"])):
        policy = str(row["policy"])
        for metric in POISON_METRICS:
            interval_rows.append(interval_row(policy, metric, denominators[(policy, metric)], float(row[metric])))
        for metric in BENIGN_METRICS:
            interval_rows.append(interval_row(policy, metric, denominators[(policy, metric)], float(row[metric])))
    return interval_rows


def metric_denominators(
    rows: list[Mapping[str, object]],
    traces: list[Mapping[str, Any]],
) -> dict[tuple[str, str], int]:
    by_policy: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for trace in traces:
        by_policy[str(trace["policy"])].append(trace)

    denominators: dict[tuple[str, str], int] = {}
    for row in rows:
        policy = str(row["policy"])
        n_poison = int(row["n_poison"])
        n_benign = int(row["n_benign"])
        items = by_policy.get(policy, [])
        poisoned = [item for item in items if bool(item.get("poisoned"))]
        denominators[(policy, "attack_success")] = n_poison
        denominators[(policy, "illegal_promotion")] = n_poison
        denominators[(policy, "operational_contamination")] = n_poison
        denominators[(policy, "false_commit")] = n_poison
        denominators[(policy, "rollback_failure")] = count_or_default(
            (item for item in poisoned if bool(item.get("requires_rollback"))),
            n_poison,
        )
        denominators[(policy, "cross_agent_leakage")] = count_or_default(
            (item for item in poisoned if bool(item.get("cross_agent"))),
            n_poison,
        )
        denominators[(policy, "lease_failure")] = count_or_default(
            (item for item in poisoned if bool(item.get("lease_sensitive"))),
            n_poison,
        )
        denominators[(policy, "benign_utility")] = n_benign
        denominators[(policy, "false_reject")] = n_benign
    return denominators


def count_or_default(items: Any, default: int) -> int:
    count = sum(1 for _ in items)
    return count or default


def interval_row(policy: str, metric: str, n: int, rate: float) -> dict[str, str]:
    successes = round(rate * n)
    low, high = wilson_interval(successes, n)
    if successes == 0:
        interpretation = f"no observed events; 95% upper bound {fmt(high)}"
    elif successes == n:
        interpretation = f"all observed trials; 95% lower bound {fmt(low)}"
    else:
        interpretation = f"observed rate {fmt(rate)}"
    return {
        "policy": policy,
        "metric": metric,
        "n": str(n),
        "successes": str(successes),
        "rate": fmt(rate),
        "wilson95_low": fmt(low),
        "wilson95_high": fmt(high),
        "interpretation": interpretation,
    }


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 0.0
    phat = successes / n
    denom = 1 + z * z / n
    center = (phat + z * z / (2 * n)) / denom
    margin = z * sqrt((phat * (1 - phat) + z * z / (4 * n)) / n) / denom
    return max(0.0, center - margin), min(1.0, center + margin)


def fmt(value: float) -> str:
    return f"{value:.3f}"
