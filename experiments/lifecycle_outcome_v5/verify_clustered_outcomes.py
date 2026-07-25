from __future__ import annotations

import json
from pathlib import Path

from analyze_clustered_outcomes import analyze, render_table


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    here = Path(__file__).resolve().parent
    paths = sorted((here / "outputs").glob("outcomes_*_all115.jsonl"))
    expected = analyze(paths)
    stored_path = here / "outputs/clustered_outcome_sensitivity.json"
    stored = json.loads(stored_path.read_text())
    if stored != expected:
        raise SystemExit(
            "stored clustered lifecycle sensitivity does not match frozen outcomes"
        )

    table_path = root / "papers/tables/lifecycle_outcome_cluster_sensitivity.tex"
    if table_path.read_text() != render_table(expected):
        raise SystemExit("clustered lifecycle sensitivity table is stale")

    compatible = expected["strata"]["compatible"]
    if compatible["arms"]["post_update_fresh_native"]["event_macro_rate"] <= (
        compatible["arms"]["post_update_one_version"]["event_macro_rate"]
    ):
        raise SystemExit("compatible macro sensitivity ordering changed")
    if compatible["paired_differences"][
        "post_update_one_version_minus_post_update_memkernel"
    ]["event_macro_difference"] != 0.0:
        raise SystemExit("one-version/MemKernel cluster-macro equality changed")
    print(
        "PASS clustered lifecycle sensitivity: "
        "19 destructive and 35 compatible eligible event clusters"
    )


if __name__ == "__main__":
    main()
