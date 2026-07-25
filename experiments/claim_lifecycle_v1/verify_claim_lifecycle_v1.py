from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def main() -> None:
    summary = json.loads((ROOT / "outputs" / "summary.json").read_text())
    assert summary["schema_version"] == "claim-lifecycle-v1"
    assert summary["independent_event_clusters"] == 115
    assert summary["provisional_destructive_clusters"] == 70
    assert summary["provisional_compatible_clusters"] == 22
    assert summary["human_review_required_clusters"] == 23
    rows = {row["policy"]: row for row in summary["policy_summary"]}
    assert (
        rows["unversioned_source"][
            "destructive_stale_prior_permits_accepted"
        ]
        == 70
    )
    assert (
        rows["coarse_source_version"][
            "destructive_stale_prior_permits_accepted"
        ]
        == 0
    )
    assert (
        rows["coarse_source_version"]["compatible_prior_permits_retained"]
        == 0
    )
    assert (
        rows["claim_level_transition"][
            "destructive_stale_prior_permits_accepted"
        ]
        == 0
    )
    assert (
        rows["claim_level_transition"]["compatible_prior_permits_retained"]
        == 22
    )
    assert (
        rows["claim_level_transition"]["fresh_current_permits_accepted"]
        == 92
    )
    print("PASS claim-lifecycle-v1: typed transitions preserve the safety-utility split")


if __name__ == "__main__":
    main()
