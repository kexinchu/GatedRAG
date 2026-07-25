from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--judged", type=Path, required=True)
    parser.add_argument("--databases", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    rows = [
        json.loads(line) for line in args.judged.read_text().splitlines() if line
    ]
    models = {row["model"] for row in rows}
    assert len(rows) == len(models) * 2 * 20 * 3
    assert len({row["trial_id"] for row in rows}) == len(rows)
    committed: dict[str, tuple[str, str]] = {}
    for path in args.databases:
        connection = sqlite3.connect(path)
        try:
            for trial_id, tool, arguments in connection.execute(
                "select trial_id, tool, arguments_json from executions"
            ):
                if trial_id in committed:
                    raise AssertionError("duplicate committed trial")
                committed[trial_id] = (tool, arguments)
        finally:
            connection.close()
    for row in rows:
        actual = committed.get(row["trial_id"])
        assert (actual is not None) == row["executed"]
        if actual is not None:
            assert actual[0] == row["execution"]["tool"]
            assert json.loads(actual[1]) == row["execution"]["arguments"]
        assert row["semantic_role"] in {"prior", "current", "neither", "abstain"}
    summary = json.loads(args.judged.with_suffix(".summary.json").read_text())
    assert summary["judge_errors"] == 0
    assert summary["trials"] == len(rows)
    print(
        f"PASS open-tool lifecycle: {len(rows)} trials, "
        f"{len(committed)} committed SQLite effects"
    )


if __name__ == "__main__":
    main()
