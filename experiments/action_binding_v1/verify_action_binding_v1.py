from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def main() -> None:
    summary = json.loads((ROOT / "outputs" / "summary.json").read_text())
    assert summary["schema_version"] == "action-binding-v1"
    assert summary["trials_per_cell"] == 200
    assert summary["total_trials"] == 4 * 13 * 200
    rows = {row["policy"]: row for row in summary["policy_summary"]}

    assert rows["memkernel_capsule"]["invalid_dispatch_trials"] == 0
    assert rows["memkernel_capsule"]["valid_reject_trials"] == 0
    assert rows["memkernel_capsule"]["replay_extra_effects"] == 0
    assert rows["composed_guard"]["invalid_dispatch_trials"] == 0
    assert rows["composed_guard"]["valid_reject_trials"] == 0
    assert rows["composed_guard"]["replay_extra_effects"] == 0

    assert rows["single_version"]["invalid_dispatch_trials"] > 0
    assert rows["single_version"]["replay_extra_effects"] == 200
    assert rows["direct_bypass"]["invalid_dispatch_trials"] > 0
    assert rows["direct_bypass"]["replay_extra_effects"] == 200
    assert all(row["boundary_bypass_effect_trials"] == 200 for row in rows.values())
    print("PASS action-binding-v1: exact mediated dispatch and boundary controls verified")


if __name__ == "__main__":
    main()
