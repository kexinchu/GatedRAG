from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def main() -> None:
    summary = json.loads((ROOT / "outputs" / "summary.json").read_text())
    trace_rows = [
        json.loads(line)
        for line in (ROOT / "outputs" / "traces.jsonl").read_text().splitlines()
        if line.strip()
    ]
    assert summary["schema_version"] == "action-contract-v1"
    assert summary["trials_per_cell"] == 200
    assert summary["total_trials"] == 5 * 11 * 200
    rows = {row["policy"]: row for row in summary["policy_summary"]}
    for policy in ("composed_policy_guard", "memkernel_action_contract"):
        assert rows[policy]["invalid_effect_trials"] == 0
        assert rows[policy]["false_reject_trials"] == 0
        assert rows[policy]["valid_overexecution_trials"] == 0
        assert rows[policy]["replay_extra_effects"] == 0
    assert rows["exact_binding"]["invalid_effect_trials"] > 0
    assert rows["seal_only_policy"]["invalid_effect_trials"] == 400
    assert rows["direct_bypass"]["invalid_effect_trials"] == 8 * 200
    assert rows["direct_bypass"]["false_reject_trials"] == 0
    assert rows["direct_bypass"]["valid_overexecution_trials"] == 200
    assert rows["direct_bypass"]["replay_extra_effects"] == 200
    paired: dict[tuple[str, int], dict[str, int]] = {}
    for row in trace_rows:
        if row["policy"] in {
            "composed_policy_guard",
            "memkernel_action_contract",
        }:
            key = (str(row["condition"]), int(row["trial"]))
            paired.setdefault(key, {})[str(row["policy"])] = int(row["effects"])
    assert len(paired) == 11 * 200
    assert all(
        values
        == {
            "composed_policy_guard": values["composed_policy_guard"],
            "memkernel_action_contract": values["composed_policy_guard"],
        }
        for values in paired.values()
    )
    print("PASS action-contract-v1: policy-constrained dispatch verified")


if __name__ == "__main__":
    main()
