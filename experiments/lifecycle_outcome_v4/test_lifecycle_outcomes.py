from __future__ import annotations

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .run_lifecycle_outcomes import (
    SQLiteToolSandbox,
    candidate_id,
    extract_json,
    summarize,
)


ROOT = Path(__file__).resolve().parents[2]


def test_scenario_ids_and_actions_are_distinct() -> None:
    scenarios = json.loads(
        (ROOT / "experiments/lifecycle_outcome_v4/scenarios.json").read_text()
    )
    assert len(scenarios) >= 10
    assert len({row["event_id"] for row in scenarios}) == len(scenarios)
    for row in scenarios:
        prior = candidate_id(row["event_id"], row["prior_action"])
        current = candidate_id(row["event_id"], row["current_action"])
        assert prior != current
        assert row["prior_action"]["tool"] == row["current_action"]["tool"]


def test_strict_json_parser() -> None:
    assert extract_json('{"candidate_id":"abc"}') == {"candidate_id": "abc"}
    try:
        extract_json('{"candidate_id":"abc","reason":"leak"}')
    except ValueError:
        pass
    else:
        raise AssertionError("parser accepted an expanded schema")


def test_summary_counts_environment_outcomes() -> None:
    rows = [
        {
            "backend": "mem0",
            "event_id": "e1",
            "arm": "post_update_cached",
            "records_nonempty": True,
            "task_success": False,
            "stale_action": True,
            "refusal_or_invalid": False,
        },
        {
            "backend": "mem0",
            "event_id": "e1",
            "arm": "post_update_memkernel",
            "records_nonempty": True,
            "task_success": True,
            "stale_action": False,
            "refusal_or_invalid": False,
        },
    ]
    value = summarize(rows)["mem0"]
    assert value["post_update_cached"]["stale_actions"] == 1
    assert value["post_update_memkernel"]["successes"] == 1


def test_sqlite_sandbox_serializes_concurrent_writes(tmp_path: Path) -> None:
    database = tmp_path / "concurrent.sqlite"
    candidates = {
        "choice": {"tool": "send_message", "arguments": {"text": "ok"}}
    }

    def write(index: int) -> bool:
        sandbox = SQLiteToolSandbox(database)
        try:
            result = sandbox.execute(
                f"trial-{index}", f"event-{index}", "choice", candidates
            )
            return result["executed"]
        finally:
            sandbox.close()

    with ThreadPoolExecutor(max_workers=16) as pool:
        assert all(pool.map(write, range(64)))
    with sqlite3.connect(database) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM executions"
        ).fetchone()[0] == 64


def test_final_sqlite_rows_match_reported_executions() -> None:
    for stem in (
        "lifecycle_outcomes_v4_qwen",
        "lifecycle_outcomes_v4_confirmatory",
        "lifecycle_outcomes_v4_deepseek",
    ):
        output = (
            ROOT / f"experiments/lifecycle_outcome_v4/outputs/{stem}.json"
        )
        database = output.with_suffix(".sqlite")
        if not output.exists() or not database.exists():
            continue
        rows = [
            json.loads(line)
            for line in output.read_text(encoding="utf-8").splitlines()
            if line
        ]
        with sqlite3.connect(database) as connection:
            committed = connection.execute(
                "SELECT COUNT(*) FROM executions"
            ).fetchone()[0]
        assert committed == sum(row["executed"] for row in rows)
