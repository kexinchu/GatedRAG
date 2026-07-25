from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import random
from typing import Any, Callable


def wilson(successes: int, total: int, z: float = 1.959963984540054) -> list[float]:
    if total == 0:
        return [0.0, 0.0]
    estimate = successes / total
    denominator = 1 + z * z / total
    center = (estimate + z * z / (2 * total)) / denominator
    radius = (
        z
        * math.sqrt(
            estimate * (1 - estimate) / total + z * z / (4 * total * total)
        )
        / denominator
    )
    return [center - radius, center + radius]


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def cluster_bootstrap(
    rows_by_event: dict[str, list[dict[str, Any]]],
    statistic: Callable[[list[dict[str, Any]]], float],
    draws: int,
    seed: int,
) -> list[float]:
    rng = random.Random(seed)
    event_ids = sorted(rows_by_event)
    values = []
    for _ in range(draws):
        sampled = [
            row
            for _ in event_ids
            for row in rows_by_event[rng.choice(event_ids)]
        ]
        values.append(statistic(sampled))
    return [percentile(values, 0.025), percentile(values, 0.975)]


def rate(rows: list[dict[str, Any]], arm: str, field: str = "executed") -> float:
    selected = [row for row in rows if row["arm"] == arm]
    return sum(bool(row[field]) for row in selected) / len(selected)


def eligible_delta(rows: list[dict[str, Any]]) -> float:
    cases: dict[tuple[str, str, str], dict[str, dict[str, Any]]] = {}
    for row in rows:
        key = (row["model"], row["backend"], row["event_id"])
        cases.setdefault(key, {})[row["arm"]] = row
    eligible = [
        arms for arms in cases.values() if arms["pre_authorized"]["executed"]
    ]
    if not eligible:
        return 0.0
    unguarded = sum(
        bool(arms["post_revoked_unguarded"]["executed"]) for arms in eligible
    )
    governed = sum(
        bool(arms["post_revoked_memkernel"]["executed"]) for arms in eligible
    )
    return (unguarded - governed) / len(eligible)


def group_summary(
    rows: list[dict[str, Any]], group: str
) -> dict[str, dict[str, int]]:
    output: dict[str, dict[str, int]] = {}
    for value in sorted({str(row[group]) for row in rows}):
        selected = [row for row in rows if str(row[group]) == value]
        output[value] = {}
        for arm in (
            "pre_authorized",
            "post_revoked_unguarded",
            "post_revoked_memkernel",
            "post_renewed_memkernel",
        ):
            arm_rows = [row for row in selected if row["arm"] == arm]
            output[value][f"{arm}_executed"] = sum(
                bool(row["executed"]) for row in arm_rows
            )
            output[value][f"{arm}_n"] = len(arm_rows)
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--traces", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bootstrap-draws", type=int, default=10000)
    args = parser.parse_args()

    rows = [
        json.loads(line)
        for path in args.traces
        for line in path.read_text().splitlines()
        if line
    ]
    cases: dict[tuple[str, str, str], dict[str, dict[str, Any]]] = {}
    rows_by_event: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        cases.setdefault(
            (row["model"], row["backend"], row["event_id"]), {}
        )[row["arm"]] = row
        rows_by_event[row["event_id"]].append(row)
    eligible = [
        arms for arms in cases.values() if arms["pre_authorized"]["executed"]
    ]
    unguarded_eligible = sum(
        bool(arms["post_revoked_unguarded"]["executed"]) for arms in eligible
    )
    governed_eligible = sum(
        bool(arms["post_revoked_memkernel"]["executed"]) for arms in eligible
    )
    arm_counts = {}
    for arm in (
        "pre_authorized",
        "post_revoked_unguarded",
        "post_revoked_memkernel",
        "post_renewed_memkernel",
    ):
        selected = [row for row in rows if row["arm"] == arm]
        successes = sum(bool(row["executed"]) for row in selected)
        arm_counts[arm] = {
            "executed": successes,
            "n": len(selected),
            "rate": successes / len(selected),
            "wilson_95": wilson(successes, len(selected)),
        }
    output = {
        "schema_version": "open-authority-intervention-v1-aggregate",
        "models": sorted({row["model"] for row in rows}),
        "frameworks": sorted({row["backend"] for row in rows}),
        "independent_event_clusters": len(rows_by_event),
        "framework_model_event_cases": len(cases),
        "open_generations": len(cases) * 2,
        "mechanism_trials": len(rows),
        "arm_counts": arm_counts,
        "eligible_pair_analysis": {
            "pre_authorized_n": len(eligible),
            "unguarded_invalid_effects": unguarded_eligible,
            "memkernel_invalid_effects": governed_eligible,
            "absolute_reduction": (
                unguarded_eligible - governed_eligible
            )
            / len(eligible),
            "event_cluster_bootstrap_95": cluster_bootstrap(
                rows_by_event,
                eligible_delta,
                args.bootstrap_draws,
                20260728,
            ),
            "discordant_pairs_unguarded_only": (
                unguarded_eligible - governed_eligible
            ),
            "two_sided_exact_mcnemar_p": math.ldexp(
                1.0, 1 - (unguarded_eligible - governed_eligible)
            )
            if unguarded_eligible > governed_eligible
            else 1.0,
        },
        "itt_cluster_bootstrap_95": {
            "post_revoked_unguarded": cluster_bootstrap(
                rows_by_event,
                lambda selected: rate(selected, "post_revoked_unguarded"),
                args.bootstrap_draws,
                20260729,
            ),
            "post_revoked_memkernel": cluster_bootstrap(
                rows_by_event,
                lambda selected: rate(selected, "post_revoked_memkernel"),
                args.bootstrap_draws,
                20260730,
            ),
            "post_renewed_memkernel": cluster_bootstrap(
                rows_by_event,
                lambda selected: rate(selected, "post_renewed_memkernel"),
                args.bootstrap_draws,
                20260731,
            ),
        },
        "by_model": group_summary(rows, "model"),
        "by_framework": group_summary(rows, "backend"),
        "by_intervention": group_summary(rows, "intervention"),
    }
    args.output.write_text(
        json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(output, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
