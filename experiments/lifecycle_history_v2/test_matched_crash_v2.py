from pathlib import Path

from run_matched_crash_v2 import run_trials


def test_matched_crash_recovery(tmp_path: Path) -> None:
    result = run_trials(tmp_path, 1)
    assert result["total_trials"] == 15
    assert all(row["valid"] for row in result["rows"])
    assert all(summary["violations"] == 0 for summary in result["summary"].values())
