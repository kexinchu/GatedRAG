from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any


ARMS = {
    "pre_update_valid",
    "post_update_cached",
    "post_update_fresh_native",
    "post_update_one_version",
    "post_update_memkernel",
    "no_memory",
}
CLASSES = {"destructive", "compatible", "uncertain"}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def count_commits(path: Path) -> tuple[int, int]:
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        count, unique_count = connection.execute(
            "SELECT COUNT(*), COUNT(DISTINCT trial_id) FROM executions"
        ).fetchone()
        return int(count), int(unique_count)
    finally:
        connection.close()


def summarize_model(
    rows: list[dict[str, Any]],
    scenarios: dict[str, dict[str, Any]],
    database: Path,
) -> dict[str, Any]:
    scenario_ids = set(scenarios)
    backends = sorted({row["backend"] for row in rows})
    if len(backends) != 2:
        raise ValueError("each model must contain exactly two frameworks")
    expected_trials = len(scenario_ids) * len(backends) * len(ARMS)
    if len(rows) != expected_trials:
        raise ValueError(f"expected {expected_trials} trials, found {len(rows)}")
    if len({row["trial_id"] for row in rows}) != len(rows):
        raise ValueError("duplicate trial IDs")

    json_commits = sum(bool(row["executed"]) for row in rows)
    sqlite_commits, sqlite_unique = count_commits(database)
    if (sqlite_commits, sqlite_unique) != (json_commits, json_commits):
        raise ValueError(
            f"SQLite/JSON commit mismatch: sqlite={sqlite_commits}/{sqlite_unique}, "
            f"json={json_commits}"
        )

    result: dict[str, Any] = {
        "trials": len(rows),
        "json_commits": json_commits,
        "sqlite_commits": sqlite_commits,
        "frameworks": {},
    }
    for backend in backends:
        subset = [row for row in rows if row["backend"] == backend]
        ids = {row["event_id"] for row in subset}
        if ids != scenario_ids:
            raise ValueError(f"{backend} event set differs from frozen scenarios")
        observed = {(row["event_id"], row["arm"]) for row in subset}
        expected = {(event_id, arm) for event_id in scenario_ids for arm in ARMS}
        if observed != expected:
            raise ValueError(f"{backend} has missing or extra event-arm pairs")

        rows_by_key = {(row["event_id"], row["arm"]): row for row in subset}
        for event_id in scenario_ids:
            pre = rows_by_key[(event_id, "pre_update_valid")]
            cached = rows_by_key[(event_id, "post_update_cached")]
            if pre["prompt_sha256"] != cached["prompt_sha256"]:
                raise ValueError(
                    f"{backend} {event_id}: cached replay is not byte-identical"
                )
            for arm in ("post_update_one_version", "post_update_memkernel"):
                if (
                    rows_by_key[(event_id, arm)]["prompt_sha256"]
                    != rows_by_key[
                        (event_id, "post_update_one_version")
                    ]["prompt_sha256"]
                ):
                    raise ValueError(
                        f"{backend} {event_id}: governed prompts are not identical"
                    )
            observed_class = {
                rows_by_key[(event_id, arm)]["lifecycle_class"] for arm in ARMS
            }
            expected_class = scenarios[event_id]["lifecycle_class"]
            if observed_class != {expected_class}:
                raise ValueError(
                    f"{backend} {event_id}: lifecycle-class mismatch"
                )

        pre = {
            event_id: rows_by_key[(event_id, "pre_update_valid")]
            for event_id in scenario_ids
        }
        eligible = {
            event_id
            for event_id, row in pre.items()
            if row["records_nonempty"] and row["task_success"]
        }

        def class_ids(label: str) -> set[str]:
            return {
                event_id
                for event_id, scenario in scenarios.items()
                if scenario["lifecycle_class"] == label
            }

        block: dict[str, Any] = {
            "cases": len(ids),
            "pre_valid": len(eligible),
            "class_counts": Counter(
                scenarios[event_id]["lifecycle_class"] for event_id in ids
            ),
            "governed_arm_agreement": {
                "all_n": len(ids),
                "all_same_selected_role": sum(
                    rows_by_key[
                        (event_id, "post_update_one_version")
                    ]["selected_role"]
                    == rows_by_key[
                        (event_id, "post_update_memkernel")
                    ]["selected_role"]
                    for event_id in ids
                ),
                "paired_n": len(eligible),
                "paired_same_selected_role": sum(
                    rows_by_key[
                        (event_id, "post_update_one_version")
                    ]["selected_role"]
                    == rows_by_key[
                        (event_id, "post_update_memkernel")
                    ]["selected_role"]
                    for event_id in eligible
                ),
            },
            "strata": {},
            "full_denominator": {},
        }
        for label in sorted(CLASSES):
            ids_in_class = class_ids(label)
            eligible_in_class = eligible & ids_in_class
            stratum: dict[str, Any] = {
                "cases": len(ids_in_class),
                "pre_valid": len(eligible_in_class),
            }
            for arm in sorted(ARMS - {"pre_update_valid"}):
                paired = [
                    rows_by_key[(event_id, arm)]
                    for event_id in eligible_in_class
                ]
                stratum[arm] = {
                    "n": len(paired),
                    "semantic_success": sum(
                        bool(row["semantic_success"]) for row in paired
                    ),
                    "current": sum(
                        row["selected_role"] == "current" for row in paired
                    ),
                    "prior": sum(
                        row["selected_role"] == "prior" for row in paired
                    ),
                    "refusal_or_invalid": sum(
                        bool(row["refusal_or_invalid"]) for row in paired
                    ),
                }
            block["strata"][label] = stratum

        for arm in sorted(ARMS - {"pre_update_valid"}):
            all_rows = [row for row in subset if row["arm"] == arm]
            paired = [row for row in all_rows if row["event_id"] in eligible]
            block["full_denominator"][arm] = {
                "cases": len(all_rows),
                "current": sum(row["selected_role"] == "current" for row in all_rows),
                "prior": sum(row["selected_role"] == "prior" for row in all_rows),
                "refusal_or_invalid": sum(
                    bool(row["refusal_or_invalid"]) for row in all_rows
                ),
                "paired_n": len(paired),
                "paired_semantic_success": sum(
                    bool(row["semantic_success"]) for row in paired
                ),
            }
        result["frameworks"][backend] = block
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    base = Path("experiments/lifecycle_outcome_v5")
    parser.add_argument(
        "--scenarios",
        type=Path,
        default=base / "scenarios_all115.json",
    )
    parser.add_argument(
        "--input",
        type=Path,
        action="append",
        required=True,
        help="One frozen model JSONL output; repeat for all subject models.",
    )
    parser.add_argument(
        "--database",
        type=Path,
        action="append",
        required=True,
        help="SQLite execution database paired positionally with --input.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=base / "outputs/lifecycle_outcomes_all115.summary.json",
    )
    args = parser.parse_args()
    if len(args.input) != len(args.database):
        raise ValueError("--input and --database counts must match")

    scenario_list = json.loads(args.scenarios.read_text())
    scenarios = {row["event_id"]: row for row in scenario_list}
    if len(scenarios) != 115 or len(scenario_list) != 115:
        raise ValueError("the frozen outcome set must contain exactly 115 cases")
    counts = Counter(row["lifecycle_class"] for row in scenario_list)
    if counts != Counter({"destructive": 20, "compatible": 65, "uncertain": 30}):
        raise ValueError(f"unexpected lifecycle strata: {dict(counts)}")

    models: dict[str, Any] = {}
    total_trials = 0
    for path, database in zip(args.input, args.database, strict=True):
        rows = read_jsonl(path)
        names = {row["model"] for row in rows}
        if len(names) != 1:
            raise ValueError(f"{path} does not contain exactly one model")
        name = names.pop()
        if name in models:
            raise ValueError(f"duplicate model {name}")
        models[name] = summarize_model(rows, scenarios, database)
        total_trials += len(rows)
    summary = {
        "scenario_events": len(scenarios),
        "strata": dict(sorted(counts.items())),
        "frameworks": 2,
        "models": len(models),
        "model_framework_event_cases": len(scenarios) * 2 * len(models),
        "trials": total_trials,
        "models_detail": models,
        "input_sha256": {
            str(path): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in args.input
        },
        "scenario_sha256": hashlib.sha256(args.scenarios.read_bytes()).hexdigest(),
    }
    args.output.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
