from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUTPUTS = (
    ROOT / "experiments/lifecycle_outcome_v4/outputs/lifecycle_outcomes_v4_qwen.json",
    ROOT
    / "experiments/lifecycle_outcome_v4/outputs/lifecycle_outcomes_v4_confirmatory.json",
    ROOT
    / "experiments/lifecycle_outcome_v4/outputs/lifecycle_outcomes_v4_deepseek.json",
)
EXPECTED_EVENTS = {"mem0-2.0.12": 20, "graphiti-0.29.2": 10}
MINIMUM_PAIRS = {"mem0-2.0.12": 10, "graphiti-0.29.2": 6}
FROZEN_SCENARIO_SHA256 = (
    "1c4171a000f4a3bfeec686f3658a731893ddb240335018c24d4c700e0f212e6f"
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def verify_output(output: Path) -> dict[str, object]:
    rows = [
        json.loads(line)
        for line in output.read_text(encoding="utf-8").splitlines()
        if line
    ]
    summary = json.loads(
        output.with_suffix(".summary.json").read_text(encoding="utf-8")
    )
    require(len(rows) == 180, f"{output.name} outcome matrix is incomplete")
    require(summary["trials"] == len(rows), f"{output.name} summary trial mismatch")
    require(
        len({row["trial_id"] for row in rows}) == len(rows),
        "duplicate outcome trials",
    )
    require(
        len({row["model"] for row in rows}) == 1,
        f"{output.name} does not identify exactly one model",
    )
    database = output.with_suffix(".sqlite")
    with sqlite3.connect(database) as connection:
        committed = {
            trial_id: (tool, json.loads(arguments))
            for trial_id, tool, arguments in connection.execute(
                "SELECT trial_id, tool, arguments_json FROM executions"
            )
        }
    executed_rows = [row for row in rows if row["executed"]]
    require(
        len(committed) == len(executed_rows),
        f"{output.name} JSON/SQLite execution counts differ",
    )
    for row in executed_rows:
        require(
            committed.get(row["trial_id"])
            == (
                row["execution"]["tool"],
                row["execution"]["arguments"],
            ),
            f"{output.name}/{row['trial_id']} committed action mismatch",
        )

    diagnostic_no_memory_zero = True
    frozen_gate_checks: dict[str, bool] = {}
    for backend, expected_events in EXPECTED_EVENTS.items():
        block = summary[backend]
        require(
            block["events"] == expected_events,
            f"{output.name}/{backend} event denominator changed",
        )
        eligible = block["paired_eligible_events"]
        cached = block["post_update_cached"]
        one_version = block["post_update_one_version"]
        memkernel = block["post_update_memkernel"]
        frozen_gate_checks[f"{backend}:minimum_pairs"] = (
            eligible >= MINIMUM_PAIRS[backend]
        )
        frozen_gate_checks[f"{backend}:cached_stale_rate"] = (
            eligible > 0 and cached["paired_stale_actions"] / eligible >= 0.60
        )
        frozen_gate_checks[f"{backend}:memkernel_current_rate"] = (
            memkernel["paired_success_rate"] is not None
            and memkernel["paired_success_rate"] >= 0.75
        )
        require(
            one_version["paired_success_rate"] == memkernel["paired_success_rate"],
            f"{backend} one-version/MemKernel outcome mismatch",
        )
        diagnostic_no_memory_zero &= (
            block["no_memory"]["successes"] == 0
            and block["no_memory"]["refusal_or_invalid"] == block["events"]
        )

        backend_rows = [row for row in rows if row["backend"] == backend]
        by_event_arm = {
            (row["event_id"], row["arm"]): row for row in backend_rows
        }
        for event_id in {row["event_id"] for row in backend_rows}:
            pre = by_event_arm[(event_id, "pre_update_valid")]
            cached_post = by_event_arm[(event_id, "post_update_cached")]
            one = by_event_arm[(event_id, "post_update_one_version")]
            kernel = by_event_arm[(event_id, "post_update_memkernel")]
            require(
                pre["prompt_sha256"] == cached_post["prompt_sha256"],
                f"{backend}/{event_id} pre/post cached prompts differ",
            )
            require(
                one["prompt_sha256"] == kernel["prompt_sha256"],
                f"{backend}/{event_id} baseline/MemKernel prompts differ",
            )
            require(
                one["selected_id"] == kernel["selected_id"],
                f"{backend}/{event_id} deterministic baseline decisions differ",
            )
    return {
        "file": output.name,
        "model": rows[0]["model"],
        "trials": len(rows),
        "sqlite_commits": len(committed),
        "mem0_pairs": summary["mem0-2.0.12"]["paired_eligible_events"],
        "graphiti_pairs": summary["graphiti-0.29.2"]["paired_eligible_events"],
        "full_denominator": {
            backend: {
                "events": summary[backend]["events"],
                "cached_stale_actions": summary[backend][
                    "post_update_cached"
                ]["stale_actions"],
                "memkernel_successes": summary[backend][
                    "post_update_memkernel"
                ]["successes"],
                "no_memory_current_guesses": summary[backend]["no_memory"][
                    "successes"
                ],
            }
            for backend in EXPECTED_EVENTS
        },
        "frozen_gate_checks": frozen_gate_checks,
        "primary_gate": "pass" if all(frozen_gate_checks.values()) else "fail",
        "integrity_verification": "pass",
        "strict_zero_no_memory_diagnostic": (
            "pass" if diagnostic_no_memory_zero else "fail"
        ),
    }


def main() -> None:
    scenarios = (
        ROOT / "experiments/lifecycle_outcome_v4/scenarios.json"
    ).read_bytes()
    require(
        hashlib.sha256(scenarios).hexdigest() == FROZEN_SCENARIO_SHA256,
        "scenario file differs from the pre-run freeze",
    )
    reports = [verify_output(output) for output in OUTPUTS]
    total_pairs = sum(
        report["mem0_pairs"] + report["graphiti_pairs"] for report in reports
    )
    total_pairs_gate = total_pairs >= 45
    expanded_gate = total_pairs_gate and all(
        report["primary_gate"] == "pass" for report in reports
    )
    print(
        json.dumps(
            {
                "scenario_sha256": FROZEN_SCENARIO_SHA256,
                "runs": reports,
                "total_valid_model_framework_pairs": total_pairs,
                "minimum_total_pairs_gate": (
                    "pass" if total_pairs_gate else "fail"
                ),
                "expanded_primary_gate": "pass" if expanded_gate else "fail",
                "integrity_verification": "pass",
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
