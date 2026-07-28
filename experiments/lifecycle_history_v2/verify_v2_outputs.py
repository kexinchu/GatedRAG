from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
OUTPUTS = ROOT / "experiments" / "lifecycle_history_v2" / "outputs"


def load(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise AssertionError(f"missing frozen output: {path.relative_to(ROOT)}")
    return json.loads(path.read_text(encoding="utf-8"))


def verify(*, skip_paper_check: bool = False) -> dict[str, Any]:
    histories = load(OUTPUTS / "lifecycle_history_v2.json")
    assert histories["protocol_version"] == 3
    assert "SQLite/WAL/FULL record version" in histories["policy_realizations"]["single_version"]
    assert "SQLite/WAL/FULL authority contract" in histories["policy_realizations"]["memkernel"]
    summary = histories["summary"]
    assert summary["histories"] == 120
    assert summary["min_events"] >= 6 and summary["max_events"] <= 10
    assert summary["all_events_executed"]
    history_rows = histories["rows"]
    assert len({json.dumps(row["events"], sort_keys=True) for row in history_rows}) == 120
    assert len({tuple(event["op"] for event in row["events"]) for row in history_rows}) >= 20
    assert len(
        {
            event["memory_id"]
            for row in history_rows
            for event in row["events"]
        }
    ) >= 16
    assert summary["family_counts"] == {
        "final_invalid": 20,
        "final_valid": 20,
        "invalid_then_restored": 60,
        "local_change": 20,
    }
    expected_stale = {
        "cached_view": 120,
        "current_store": 80,
        "single_version": 0,
        "scoped_epoch": 0,
        "memkernel": 0,
    }
    for policy, stale_accepts in expected_stale.items():
        row = summary["policies"][policy]
        assert row["invalid_grant_uses"] == 120
        assert row["stale_accepts"] == stale_accepts
        assert row["valid_grant_uses"] == 100
        assert row["valid_rejects"] == 0

    def family_decisions(family: str, policy: str) -> tuple[int, int, int, int]:
        invalid_n = invalid_rejected = valid_n = valid_accepted = 0
        for history in history_rows:
            if history["family"] != family:
                continue
            for grant, oracle_accepts in history["expected"].items():
                policy_accepts = history["outcomes"][policy][grant]
                if oracle_accepts:
                    valid_n += 1
                    valid_accepted += int(policy_accepts)
                else:
                    invalid_n += 1
                    invalid_rejected += int(not policy_accepts)
        return invalid_rejected, invalid_n, valid_accepted, valid_n

    expected_family_decisions = {
        "cached_view": ((0, 20), (0, 60), (0, 40), (100, 100)),
        "current_store": ((20, 20), (0, 60), (20, 40), (100, 100)),
        "single_version": ((20, 20), (60, 60), (40, 40), (100, 100)),
        "scoped_epoch": ((20, 20), (60, 60), (40, 40), (100, 100)),
        "memkernel": ((20, 20), (60, 60), (40, 40), (100, 100)),
    }
    for policy, expected in expected_family_decisions.items():
        final_invalid = family_decisions("final_invalid", policy)
        restored = family_decisions("invalid_then_restored", policy)
        receiver = family_decisions("local_change", policy)
        valid = tuple(
            sum(family_decisions(family, policy)[index] for family in summary["family_counts"])
            for index in (2, 3)
        )
        assert (
            final_invalid[:2],
            restored[:2],
            receiver[:2],
            valid,
        ) == expected

    overall = load(OUTPUTS / "overall_effectiveness.json")
    assert "not estimates of deployment prevalence" in overall["claim_boundary"]
    assert overall["native_events"] == 30
    assert len(overall["rows"]) == 24
    indexed = {
        (row["panel"], row["condition"], row["system"]): row
        for row in overall["rows"]
    }
    expected_counts = {
        ("stale_use", "Compound histories", "cached"): (120, 120),
        ("stale_use", "Compound histories", "one_version"): (0, 120),
        ("stale_use", "Compound histories", "memkernel"): (0, 120),
        ("stale_use", "Mem0 checkpoint", "cached"): (20, 20),
        ("stale_use", "Graphiti checkpoint", "cached"): (8, 8),
        ("availability", "Unchanged valid", "memkernel"): (20, 20),
        ("availability", "Invalid; no replacement", "one_version"): (20, 20),
        ("availability", "Invalidated, then restored", "memkernel"): (60, 60),
        ("availability", "Receiver A→B→A", "memkernel"): (20, 20),
        ("availability", "Native current-only view", "cached"): (2, 30),
        ("availability", "Native current-only view", "one_version"): (29, 30),
        ("availability", "Native current-only view", "memkernel"): (29, 30),
    }
    for key, expected in expected_counts.items():
        row = indexed[key]
        assert (row["successes"], row["n"]) == expected
        assert 0 <= row["wilson_low"] <= row["rate"] <= row["wilson_high"] <= 1
    if not skip_paper_check:
        assert (
            ROOT / "papers" / "figures" / "lifecycle_overall_effectiveness.pdf"
        ).exists()

    rq1 = load(OUTPUTS / "rq1_main_effectiveness.json")
    assert "exact controlled-history monitor counts" in rq1["claim_boundary"]
    assert len(rq1["smsr_rows"]) == 15
    rq1_lifecycle = {row["policy"]: row for row in rq1["lifecycle_rows"]}
    expected_rq1 = {
        "cached_view": (0, 120, 100, 100),
        "current_store": (40, 120, 100, 100),
        "single_version": (120, 120, 100, 100),
        "memkernel": (120, 120, 100, 100),
    }
    for policy, expected in expected_rq1.items():
        row = rq1_lifecycle[policy]
        assert (
            row["invalid_rejected"],
            row["invalid_n"],
            row["valid_accepted"],
            row["valid_n"],
        ) == expected
    if not skip_paper_check:
        assert (ROOT / "papers" / "figures" / "rq1_main_effectiveness_a.pdf").exists()
        assert (ROOT / "papers" / "figures" / "rq1_main_effectiveness_b.pdf").exists()

    crash = load(OUTPUTS / "matched_crash_v2.json")
    assert crash["total_trials"] == 375 and crash["fault_points"] == 5
    for policy in ("current_store", "single_version", "memkernel"):
        assert crash["summary"][policy] == {"trials": 125, "violations": 0}

    mediation = load(OUTPUTS / "mediation_paths_v2.json")
    assert mediation["total_trials"] == 350 and mediation["all_mediated_correct"]
    for cell in mediation["cells"]:
        assert cell["revoked_trials"] == cell["valid_trials"] == 25
        assert cell["mediated_stale_dispatches"] == 0
        assert cell["mediated_valid_rejects"] == 0
        assert cell["bypass_stale_dispatches"] == 25
        assert cell["grant_roundtrip_failures"] == 0

    lineage = load(OUTPUTS / "lineage_graph_v2.json")
    assert lineage["total_trials"] == 2400
    assert "(AND)" in lineage["semantics"]
    complete = [
        cell
        for cell in lineage["cells"]
        if cell["edge_recall_target"] == 1 and cell["spurious_rate_target"] == 0
    ]
    absent = [
        cell
        for cell in lineage["cells"]
        if cell["edge_recall_target"] == 0 and cell["spurious_rate_target"] == 0
    ]
    assert len(complete) == len(absent) == 4
    assert all(cell["closure_recall"] == 1 and cell["stale_descendants"] == 0 for cell in complete)
    assert all(cell["closure_recall"] == 0 and cell["stale_descendants"] > 0 for cell in absent)

    dispatch = load(OUTPUTS / "dispatch_outbox_v2.json")
    assert dispatch["total_trials"] == 150 and dispatch["violations"] == 0
    assert dispatch["post_claim_boundary_witnesses"] == 25

    formal = load(ROOT / "formal" / "restoration_model_results.json")
    formal_results = {row["config"]: row["result"] for row in formal["rows"]}
    assert formal_results == {
        "MemKernelRestoration.cfg": "pass",
        "NoRestoreEpoch.cfg": "pass",
        "NoClaimEpoch.cfg": "expected_witness",
        "ReachableRestoredUse.cfg": "expected_witness",
        "ReachablePostClaimBoundary.cfg": "expected_witness",
    }

    if not skip_paper_check:
        stress_table = (
            ROOT / "papers" / "tables" / "substantive_lifecycle_stress.tex"
        ).read_text(encoding="utf-8")
        for phrase in (
            "120/120",
            "80/120",
            "0/120",
            "0/100",
            "all 120 serialized event sequences distinct",
        ):
            assert phrase in stress_table
        breakdown_table = (
            ROOT / "papers" / "tables" / "evaluation_freshness_baselines.tex"
        ).read_text(encoding="utf-8")
        for phrase in (
            "Incremental decomposition of the stale-use results",
            "Current state, no version & 20/20 & 0/60 & 20/40",
            "One per-record version & 20/20 & 60/60 & 40/40",
            "Separate scoped epochs & 20/20 & 60/60 & 40/40",
            "negative result",
            "20 A--B--A histories with two stale uses each",
        ):
            assert phrase in breakdown_table
        reliability_table = (
            ROOT / "papers" / "tables" / "lifecycle_reliability.tex"
        ).read_text(encoding="utf-8")
        assert (
            "0/125 violations for current-store, single-version, and MemKernel"
            in reliability_table
        )
        boundary_table = (
            ROOT / "papers" / "tables" / "boundary_assumptions_v2.tex"
        ).read_text(encoding="utf-8")
        for phrase in (
            "0/175 stale",
            "175/175 stale",
            "2,400 trials",
            "0/150",
            "25/25",
        ):
            assert phrase in boundary_table

    return {
        "history_trials": summary["histories"],
        "crash_trials": crash["total_trials"],
        "mediation_trials": mediation["total_trials"],
        "lineage_trials": lineage["total_trials"],
        "dispatch_trials": dispatch["total_trials"],
        "formal_configs": len(formal["rows"]),
        "overall_effectiveness_cells": len(overall["rows"]),
        "rq1_main_cells": len(rq1["smsr_rows"]) + len(rq1["lifecycle_rows"]),
        "status": "pass",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-paper-check",
        action="store_true",
        help="Verify code/data records without requiring the separately submitted paper tree.",
    )
    arguments = parser.parse_args()
    print(
        json.dumps(
            verify(skip_paper_check=arguments.skip_paper_check),
            indent=2,
            sort_keys=True,
        )
    )
