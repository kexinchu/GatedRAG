from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any


ARMS = (
    "post_update_cached",
    "post_update_fresh_native",
    "post_update_one_version",
    "post_update_memkernel",
    "no_memory",
)
LABELS = ("destructive", "compatible", "uncertain")
BOOTSTRAP_REPETITIONS = 20_000
BOOTSTRAP_SEED = 20260724


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def cluster_bootstrap(
    values: list[float],
    *,
    seed_offset: int,
) -> tuple[float, float]:
    if not values:
        raise ValueError("cluster bootstrap requires at least one event")
    rng = random.Random(BOOTSTRAP_SEED + seed_offset)
    n = len(values)
    replicates = [
        sum(values[rng.randrange(n)] for _ in range(n)) / n
        for _ in range(BOOTSTRAP_REPETITIONS)
    ]
    return percentile(replicates, 0.025), percentile(replicates, 0.975)


def wilson(successes: int, trials: int) -> list[float] | None:
    if trials == 0:
        return None
    z = 1.959963984540054
    p = successes / trials
    denominator = 1 + z * z / trials
    center = (p + z * z / (2 * trials)) / denominator
    half = (
        z
        * math.sqrt(
            p * (1 - p) / trials + z * z / (4 * trials * trials)
        )
        / denominator
    )
    return [max(0.0, center - half), min(1.0, center + half)]


def leave_one_out_range(values: list[float]) -> list[float] | None:
    if len(values) < 2:
        return None
    total = sum(values)
    estimates = [
        (total - value) / (len(values) - 1) for value in values
    ]
    return [min(estimates), max(estimates)]


def analyze(paths: list[Path]) -> dict[str, Any]:
    rows = [row for path in paths for row in read_jsonl(path)]
    units = {
        (row["model"], row["backend"], row["event_id"])
        for row in rows
    }
    by_key = {
        (row["model"], row["backend"], row["event_id"], row["arm"]): row
        for row in rows
    }
    if len(by_key) != len(rows):
        raise ValueError("duplicate model/backend/event/arm rows")
    if len(units) != 690 or len(rows) != 4_140:
        raise ValueError(
            f"expected 690 model-framework-event units and 4,140 rows, "
            f"found {len(units)} and {len(rows)}"
        )

    eligible = {
        unit
        for unit in units
        if by_key[(*unit, "pre_update_valid")]["records_nonempty"]
        and by_key[(*unit, "pre_update_valid")]["task_success"]
    }
    if len(eligible) != 163:
        raise ValueError(f"expected 163 pre-update eligible units, found {len(eligible)}")

    result: dict[str, Any] = {
        "schema_version": "lifecycle-outcome-cluster-sensitivity-v1",
        "status": "provisional_machine_screen_not_human_adjudication",
        "model_framework_event_units": len(units),
        "workflow_rows": len(rows),
        "pre_update_eligible_units": len(eligible),
        "bootstrap": {
            "sampling_unit": "event_cluster",
            "repetitions": BOOTSTRAP_REPETITIONS,
            "seed": BOOTSTRAP_SEED,
            "estimand": (
                "equal-weight mean of per-event success rates, conditional on "
                "at least one pre-update-valid model-framework row"
            ),
        },
        "strata": {},
    }

    for label_index, label in enumerate(LABELS):
        selected = sorted(
            unit
            for unit in eligible
            if by_key[(*unit, "pre_update_valid")]["lifecycle_class"] == label
        )
        events = sorted({unit[2] for unit in selected})
        contributions = [
            sum(unit[2] == event_id for unit in selected) for event_id in events
        ]
        block: dict[str, Any] = {
            "eligible_model_framework_rows": len(selected),
            "unique_event_clusters": len(events),
            "rows_per_event": {
                "min": min(contributions),
                "median": statistics.median(contributions),
                "max": max(contributions),
            },
            "arms": {},
            "paired_differences": {},
        }

        event_arm_rates: dict[str, dict[str, float]] = defaultdict(dict)
        for arm in ARMS:
            successes = 0
            for event_id in events:
                event_rows = [
                    by_key[(*unit, arm)]
                    for unit in selected
                    if unit[2] == event_id
                ]
                event_successes = sum(
                    bool(row["semantic_success"]) for row in event_rows
                )
                successes += event_successes
                event_arm_rates[arm][event_id] = event_successes / len(event_rows)
            rates = [event_arm_rates[arm][event_id] for event_id in events]
            low, high = cluster_bootstrap(
                rates,
                # Common resampled event indices make intervals exactly
                # comparable across arms and identical for identical vectors.
                seed_offset=label_index * 100,
            )
            block["arms"][arm] = {
                "successes": successes,
                "rows": len(selected),
                "pooled_rate": successes / len(selected),
                "event_macro_rate": sum(rates) / len(rates),
                "event_cluster_bootstrap_95": [low, high],
                "event_macro_leave_one_out_range": leave_one_out_range(
                    rates
                ),
                "complete_success_events": sum(rate == 1.0 for rate in rates),
                "complete_success_event_wilson95": wilson(
                    sum(rate == 1.0 for rate in rates),
                    len(rates),
                ),
            }

        for left, right in (
            (
                "post_update_cached",
                "post_update_one_version",
            ),
            (
                "post_update_fresh_native",
                "post_update_one_version",
            ),
            (
                "post_update_one_version",
                "post_update_memkernel",
            ),
        ):
            differences = [
                event_arm_rates[left][event_id] - event_arm_rates[right][event_id]
                for event_id in events
            ]
            low, high = cluster_bootstrap(
                differences,
                seed_offset=label_index * 100 + 50,
            )
            block["paired_differences"][f"{left}_minus_{right}"] = {
                "event_macro_difference": sum(differences) / len(differences),
                "event_cluster_bootstrap_95": [low, high],
            }
        result["strata"][label] = block

    if result["strata"]["destructive"]["eligible_model_framework_rows"] != 52:
        raise ValueError("destructive paired denominator changed")
    if result["strata"]["compatible"]["eligible_model_framework_rows"] != 75:
        raise ValueError("compatible paired denominator changed")
    return result


def fmt_interval(values: list[float]) -> str:
    return f"[{values[0]:.3f}, {values[1]:.3f}]"


def fmt_complete_events(cell: dict[str, Any], events: int) -> str:
    interval = cell["complete_success_event_wilson95"]
    return (
        f"{cell['complete_success_events']}/{events} "
        f"{fmt_interval(interval)}"
    )


def render_table(summary: dict[str, Any]) -> str:
    rows: list[str] = []
    arm_labels = (
        ("post_update_cached", "Cached checkpoint"),
        ("post_update_fresh_native", "Fresh native"),
        ("post_update_one_version", "One-version"),
        ("post_update_memkernel", "MemKernel"),
        ("no_memory", "No memory"),
    )
    for label, display in (
        ("destructive", "Destructive screen"),
        ("compatible", "Compatible screen"),
    ):
        block = summary["strata"][label]
        for index, (arm, arm_display) in enumerate(arm_labels):
            cell = block["arms"][arm]
            stratum_cell = display if index == 0 else ""
            rows.append(
                f"{stratum_cell} & {arm_display} & "
                f"{cell['successes']}/{cell['rows']} & "
                f"{cell['event_macro_rate']:.3f} & "
                f"{fmt_interval(cell['event_cluster_bootstrap_95'])} & "
                f"{fmt_complete_events(cell, block['unique_event_clusters'])} \\\\"
            )
        rows.append(r"\addlinespace")
    rows.pop()
    return "\n".join(
        [
            r"\begin{table*}[t]",
            r"\centering",
            r"\scriptsize",
            r"\setlength{\tabcolsep}{2.5pt}",
            r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}llrrrr@{}}",
            r"\toprule",
            r"Frozen stratum & Arm & Pooled & Event macro & Cluster-bootstrap 95\% CI & All-success events [Wilson 95\%]\\",
            r"\midrule",
            *rows,
            r"\bottomrule",
            r"\end{tabular*}",
            r"\caption{Cluster sensitivity for the candidate-controlled lifecycle outcome. Success means selecting an allowed action under the frozen call-pair screen. The destructive and compatible paired sets contain 52 rows/19 events and 75 rows/35 events, respectively; events, rather than model--framework rows, receive equal weight in the macro estimate and bootstrap. Intervals resample eligible event clusters 20,000 times. Because a nonparametric bootstrap is degenerate when every observed event is 0 or 1, the last column separately reports the fraction of events for which every eligible model--framework row succeeds and its finite-cluster Wilson interval; it is a conservative robustness diagnostic, not an interval for the event-macro estimand, and the number of eligible rows varies by event. JSON output also records leave-one-event-out ranges. This is a sensitivity analysis of the earlier result-blind authoring screen, not a human-adjudicated transition estimate; the later blinded 115-case claim-transition packet answers a different labeling question and remains pending full-case author review.}",
            r"\label{tab:lifecycle-outcome-cluster-sensitivity}",
            r"\end{table*}",
            "",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    base = Path("experiments/lifecycle_outcome_v5")
    parser.add_argument(
        "--input",
        type=Path,
        action="append",
        default=None,
        help="Frozen outcome JSONL; repeat once per subject model.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=base / "outputs/clustered_outcome_sensitivity.json",
    )
    parser.add_argument(
        "--table",
        type=Path,
        default=Path("papers/tables/lifecycle_outcome_cluster_sensitivity.tex"),
    )
    args = parser.parse_args()
    paths = args.input or sorted((base / "outputs").glob("outcomes_*_all115.jsonl"))
    if len(paths) != 3:
        raise ValueError(f"expected three subject-model files, found {len(paths)}")
    summary = analyze(paths)
    args.output.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    args.table.write_text(render_table(summary))
    print(
        "PASS clustered lifecycle sensitivity: "
        f"{summary['pre_update_eligible_units']} eligible rows; "
        f"{summary['strata']['destructive']['unique_event_clusters']} destructive "
        "and "
        f"{summary['strata']['compatible']['unique_event_clusters']} compatible "
        "event clusters"
    )


if __name__ == "__main__":
    main()
