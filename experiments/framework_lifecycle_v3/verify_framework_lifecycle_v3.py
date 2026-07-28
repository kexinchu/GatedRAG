from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "experiments/framework_lifecycle_v3/outputs/framework_lifecycle_v3.json"
SUMMARY = OUTPUT.with_suffix(".summary.json")
BENCHMARK = ROOT / "experiments/framework_lifecycle_v3/outputs/baseline_benchmark.json"
FRAMEWORK_TABLE = ROOT / "papers/tables/framework_lifecycle_v3.tex"
BASELINE_TABLE = ROOT / "papers/tables/one_version_baseline_v3.tex"
EXPERIMENTS_SECTION = ROOT / "papers/sections/07_experiments.tex"
INTEGRATION_TABLE = ROOT / "papers/tables/evaluation_integration_cost.tex"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-paper-check",
        action="store_true",
        help="Verify code/data records without requiring the separately submitted paper tree.",
    )
    args = parser.parse_args()
    rows = [json.loads(line) for line in OUTPUT.read_text().splitlines() if line]
    summary = json.loads(SUMMARY.read_text())
    benchmark = json.loads(BENCHMARK.read_text())
    require(len(rows) == 30, "expected 30 external-framework trials")
    require(len({(row["backend"], row["event_id"]) for row in rows}) == 30, "duplicate trials")
    mem0 = summary["mem0-2.0.12"]
    graphiti = summary["graphiti-0.29.2"]
    require(mem0["trials"] == 20 and mem0["cached_nonempty"] == 20, "Mem0 coverage drift")
    require(mem0["native_stale_actions"] == 20, "Mem0 native witness drift")
    require(mem0["governed_fresh_nonempty"] == 20, "Mem0 fresh utility drift")
    require(graphiti["trials"] == 10 and graphiti["cached_nonempty"] == 8, "Graphiti coverage drift")
    require(graphiti["native_stale_actions"] == 8, "Graphiti native witness drift")
    require(graphiti["governed_fresh_nonempty"] == 9, "Graphiti fresh utility drift")
    for backend in (mem0, graphiti):
        require(backend["one_version_stale_actions"] == 0, "one-version stale dispatch")
        require(backend["memkernel_stale_actions"] == 0, "MemKernel stale dispatch")
        require(
            backend["one_version_old_grant_rejects"] == backend["trials"],
            "one-version accepted an old grant",
        )
        require(
            backend["memkernel_old_grant_rejects"] == backend["trials"],
            "MemKernel accepted an old grant",
        )
    require(benchmark["iterations"] == 200, "baseline benchmark sample drift")
    require(
        benchmark["audited_one_version_roundtrip"]["p50_ms"] > 10,
        "audited baseline unexpectedly omitted durable writes",
    )
    require(
        abs(
            benchmark["audited_one_version_roundtrip"]["p50_ms"]
            - benchmark["memkernel_roundtrip"]["p50_ms"]
        )
        < 15,
        "audited baseline and MemKernel no longer have comparable FULL-mode cost",
    )
    if not args.skip_paper_check:
        framework_table = FRAMEWORK_TABLE.read_text()
        baseline_table = BASELINE_TABLE.read_text()
        experiments_section = EXPERIMENTS_SECTION.read_text()
        integration_table = INTEGRATION_TABLE.read_text()
        for token in ("20/20", "8/10", "8/8", "0/20", "0/8", "9/10"):
            require(
                token in framework_table,
                f"framework paper table lost frozen value {token}",
            )
        for token in ("0.075 ms", "75.22 ms", "75.67 ms", "29", "51", "549"):
            require(
                token in baseline_table,
                f"baseline paper table lost frozen value {token}",
            )
        for token in (
            "one-version/MemKernel",
            "Governed",
            "Current",
            "Mixed",
            "115/115",
            "67/115",
            "67/67",
            "0/115",
            "0/67",
            "85/115",
            "15/115",
        ):
            require(
                token in integration_table,
                f"main integration table lost value or boundary {token}",
            )
        normalized_experiments = " ".join(experiments_section.split())
        for claim in (
            "both integrations replay old sources, whereas one-version redemption and MemKernel reject them",
            "This result establishes integration and freshness, not that every old source is semantically unsafe",
            "storage synchronization and contention, rather than predicate evaluation, dominate the SQLite prototype",
        ):
            require(
                claim in normalized_experiments,
                f"paper lost claim boundary: {claim}",
            )
    print(json.dumps({"framework_trials": 30, "benchmark_iterations": 200, "status": "pass"}))


if __name__ == "__main__":
    main()
