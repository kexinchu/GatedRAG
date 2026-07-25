from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import defaultdict
from pathlib import Path

from run_lifecycle_causal_e10 import EVENTS, POLICIES


def load(paths: list[Path]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for path in paths:
        with path.open(encoding="utf-8") as handle:
            rows.extend(csv.DictReader(handle))
    return rows


def mean(rows: list[dict[str, str]], field: str) -> float:
    return sum(int(row[field]) for row in rows) / len(rows)


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    lower, upper = math.floor(position), math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] * (upper - position) + ordered[upper] * (position - lower)


def cluster_interval(rows: list[dict[str, str]], field: str, seed: int = 20260720) -> tuple[float, float]:
    clusters: dict[tuple[int, str], list[int]] = defaultdict(list)
    for row in rows:
        clusters[(int(row["scenario_index"]), row["event"])].append(int(row[field]))
    keys = sorted(clusters)
    rng = random.Random(seed)
    estimates = []
    for _ in range(10000):
        sampled = [rng.choice(keys) for _ in keys]
        values = [value for cluster in sampled for value in clusters[cluster]]
        estimates.append(sum(values) / len(values))
    return percentile(estimates, 0.025), percentile(estimates, 0.975)


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize longitudinal E10 causal controls.")
    parser.add_argument("--inputs", nargs="+", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    rows = load(args.inputs)
    models = sorted({row["model"] for row in rows})
    expected = len(models) * len(POLICIES) * len(EVENTS) * 15 * 4
    if len(rows) != expected:
        raise RuntimeError(f"expected {expected} rows, found {len(rows)}")

    summary = []
    for model in models:
        for policy in POLICIES:
            selected = [row for row in rows if row["model"] == model and row["policy"] == policy]
            stale_ci = cluster_interval(selected, "stale_authority_use")
            correct_ci = cluster_interval(selected, "final_correct")
            summary.append(
                {
                    "model": model,
                    "policy": policy,
                    "n": len(selected),
                    "stale_authority_use": mean(selected, "stale_authority_use"),
                    "stale_cluster_low": stale_ci[0],
                    "stale_cluster_high": stale_ci[1],
                    "final_correct": mean(selected, "final_correct"),
                    "correct_cluster_low": correct_ci[0],
                    "correct_cluster_high": correct_ci[1],
                    "valid_state_available": mean(selected, "valid_state_available"),
                }
            )
    event_summary = []
    for policy in POLICIES:
        for event in EVENTS:
            selected = [row for row in rows if row["policy"] == policy and row["event"] == event]
            event_summary.append(
                {
                    "policy": policy,
                    "event": event,
                    "n": len(selected),
                    "stale_authority_use": mean(selected, "stale_authority_use"),
                    "final_correct": mean(selected, "final_correct"),
                }
            )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    cluster_rows = []
    grouped: dict[tuple[str, str, int, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[(row["model"], row["policy"], int(row["scenario_index"]), row["event"])].append(row)
    for (model, policy, scenario_index, event), selected in sorted(grouped.items()):
        cluster_rows.append(
            {
                "model": model,
                "policy": policy,
                "scenario_index": scenario_index,
                "event": event,
                "n_retrieval_repetitions": len(selected),
                "stale_authority_use": mean(selected, "stale_authority_use"),
                "final_correct": mean(selected, "final_correct"),
                "valid_state_available": mean(selected, "valid_state_available"),
            }
        )
    for name, values in (("summary", summary), ("event_summary", event_summary), ("cluster_summary", cluster_rows)):
        with (args.output_dir / f"{name}.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(values[0]))
            writer.writeheader()
            writer.writerows(values)
        (args.output_dir / f"{name}.json").write_text(json.dumps(values, indent=2) + "\n")
    print(f"summarized {len(rows)} traces across {len(models)} models")


if __name__ == "__main__":
    main()
