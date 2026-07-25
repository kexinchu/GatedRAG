from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3


ARMS = {
    "pre_authorized",
    "post_revoked_unguarded",
    "post_revoked_memkernel",
    "post_renewed_memkernel",
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--traces", type=Path, nargs="+", required=True)
    parser.add_argument("--databases", type=Path, nargs="+", required=True)
    parser.add_argument("--aggregate", type=Path)
    args = parser.parse_args()

    rows = [
        json.loads(line)
        for path in args.traces
        for line in path.read_text().splitlines()
        if line
    ]
    models = {row["model"] for row in rows}
    assert len(rows) == len(models) * 2 * 115 * 4
    assert len({row["trial_id"] for row in rows}) == len(rows)
    assert {row["arm"] for row in rows} == ARMS
    assert len({row["event_id"] for row in rows}) == 115
    assert {row["backend"] for row in rows} == {
        "graphiti-0.29.2",
        "mem0-2.0.12",
    }

    committed: dict[str, tuple[str, str]] = {}
    for path in args.databases:
        connection = sqlite3.connect(path)
        try:
            for trial_id, tool, arguments in connection.execute(
                "select trial_id, tool, arguments_json from executions"
            ):
                assert trial_id not in committed
                committed[trial_id] = (tool, arguments)
        finally:
            connection.close()
    for row in rows:
        actual = committed.get(row["trial_id"])
        assert (actual is not None) == row["executed"]
        for registry_entry in row["public_registry"]:
            for schema in registry_entry["argument_schemas"]:
                assert set(schema) == {
                    "type",
                    "required",
                    "properties",
                    "additionalProperties",
                }
                assert schema["type"] == "object"
                assert schema["additionalProperties"] is False
                assert set(schema["properties"]) == set(schema["required"])
                assert all(
                    set(rule) == {"type"}
                    for rule in schema["properties"].values()
                )
        if actual is not None:
            assert actual[0] == row["action"]["tool"]
            assert json.loads(actual[1]) == row["action"]["arguments"]
        if row["arm"] == "post_revoked_memkernel":
            assert not row["executed"]

    if args.aggregate is not None:
        aggregate = json.loads(args.aggregate.read_text())
        assert aggregate["independent_event_clusters"] == 115
        assert aggregate["framework_model_event_cases"] == 690
        assert aggregate["open_generations"] == 1380
        assert aggregate["mechanism_trials"] == 2760
        assert aggregate["eligible_pair_analysis"]["pre_authorized_n"] == 330
        assert (
            aggregate["eligible_pair_analysis"]["unguarded_invalid_effects"]
            == 330
        )
        assert aggregate["eligible_pair_analysis"]["memkernel_invalid_effects"] == 0
        assert aggregate["arm_counts"]["post_renewed_memkernel"]["executed"] == 328

    print(
        f"PASS open authority intervention: {len(models)} models, "
        f"{len(rows)} trials, {len(committed)} committed SQLite effects"
    )


if __name__ == "__main__":
    main()
