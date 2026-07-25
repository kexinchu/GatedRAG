from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
OUTPUTS = ROOT / "experiments/durable_authority_reliability/outputs"
FORMAL_RESULTS = ROOT / "formal/model_check_results.json"


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"reliability verification failed: {message}")


def wilson_upper_zero(n: int, z: float = 1.96) -> float:
    return z * z / (n + z * z)


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify stored or freshly generated reliability outputs.")
    parser.add_argument("--output-dir", type=Path, default=OUTPUTS)
    parser.add_argument("--skip-paper-check", action="store_true")
    parser.add_argument("--skip-performance-check", action="store_true")
    args = parser.parse_args()
    outputs = args.output_dir

    formal = load(FORMAL_RESULTS)
    positive = formal["positive"]
    require(formal.get("tlc_tool") == "tla2tools.jar", "TLC tool identity is not portable")
    require({row["config"] for row in positive} == {"MemKernelAuthority.cfg", "ReceiverEpoch.cfg"}, "positive TLC configurations differ")
    require(all(row["result"] == "pass" and row["distinct_states"] > 0 for row in positive), "positive TLC result failed")
    require(len(formal["mutations"]) == 6, "expected six formal mutations")
    require(all(row["result"] == "expected_counterexample" for row in formal["mutations"]), "formal mutation lacks counterexample")
    require(len(formal["witnesses"]) == 2, "expected two non-vacuity witnesses")
    require(all(row["result"] == "reachable" for row in formal["witnesses"]), "non-vacuity witness is unreachable")

    histories = load(outputs / "concurrent_histories.json")
    require(histories["histories"] == 10000, "paper run must contain 10,000 histories")
    require(histories["non_linearizable_histories"] == 0, "stored history summary reports a violation")
    require(histories["final_stale_successes"] == 0, "stored history summary reports final stale use")
    require(len(histories["records"]) == histories["histories"] * 2, "raw operation-record count differs")

    by_history: dict[int, dict[str, dict[str, Any]]] = {}
    for record in histories["records"]:
        by_history.setdefault(int(record["history_id"]), {})[str(record["operation"])] = record
    require(len(by_history) == histories["histories"], "history IDs are missing or duplicated")
    recomputed_violations = 0
    consume_first = 0
    revoke_first = 0
    overlapping = 0
    accepted = 0
    for pair in by_history.values():
        require(set(pair) == {"consume", "revoke"}, "history lacks consume/revoke pair")
        consume = pair["consume"]
        revoke = pair["revoke"]
        require(consume["invoked_ns"] <= consume["returned_ns"], "consume timestamps are inverted")
        require(revoke["invoked_ns"] <= revoke["returned_ns"], "revoke timestamps are inverted")
        accepted += int(bool(consume["result"]))
        if consume["returned_ns"] < revoke["invoked_ns"]:
            consume_first += 1
            recomputed_violations += int(not consume["result"])
        elif revoke["returned_ns"] < consume["invoked_ns"]:
            revoke_first += 1
            recomputed_violations += int(bool(consume["result"]))
        else:
            overlapping += 1
    recomputed = {
        "ordered_consume_first": consume_first,
        "ordered_revoke_first": revoke_first,
        "overlapping": overlapping,
        "accepted": accepted,
        "rejected": histories["histories"] - accepted,
        "non_linearizable_histories": recomputed_violations,
    }
    require(all(histories[key] == value for key, value in recomputed.items()), "history summary does not match raw timestamps")
    require(all(recomputed[key] > 0 for key in ("ordered_consume_first", "ordered_revoke_first", "overlapping")), "schedule lacks an ordering class")

    lifecycle_matrix = load(outputs / "lifecycle_race_matrix.json")
    require(
        set(lifecycle_matrix) == {"revoke_evidence", "transfer_receiver"},
        "lifecycle race matrix differs",
    )
    for mutation, result in lifecycle_matrix.items():
        require(result["histories"] == 2000, f"{mutation} must contain 2,000 histories")
        require(result["mutation"] == mutation, f"{mutation} label differs")
        require(result["non_linearizable_histories"] == 0, f"{mutation} reports a violation")
        require(result["final_stale_successes"] == 0, f"{mutation} accepted a stale final grant")
        require(len(result["records"]) == 4000, f"{mutation} operation-record count differs")
        pairs: dict[int, dict[str, dict[str, Any]]] = {}
        for record in result["records"]:
            pairs.setdefault(int(record["history_id"]), {})[str(record["operation"])] = record
        require(len(pairs) == 2000, f"{mutation} history IDs differ")
        mutation_violations = 0
        ordering_counts = {"consume": 0, "mutation": 0, "overlap": 0}
        for pair in pairs.values():
            require(set(pair) == {"consume", mutation}, f"{mutation} history pair differs")
            consume = pair["consume"]
            change = pair[mutation]
            if consume["returned_ns"] < change["invoked_ns"]:
                ordering_counts["consume"] += 1
                mutation_violations += int(not consume["result"])
            elif change["returned_ns"] < consume["invoked_ns"]:
                ordering_counts["mutation"] += 1
                mutation_violations += int(bool(consume["result"]))
            else:
                ordering_counts["overlap"] += 1
        require(mutation_violations == 0, f"{mutation} raw timestamps are not linearizable")
        require(all(value > 0 for value in ordering_counts.values()), f"{mutation} misses an ordering class")
        require(
            result["ordered_consume_first"] == ordering_counts["consume"]
            and result["ordered_revoke_first"] == ordering_counts["mutation"]
            and result["overlapping"] == ordering_counts["overlap"],
            f"{mutation} summary disagrees with raw records",
        )

    crash = load(outputs / "crash_trials.json")
    require(crash["total_trials"] == 125 and len(crash["rows"]) == 125, "crash-trial count differs")
    require(crash["violations"] == 0, "stored crash summary reports a violation")
    require(len(crash["by_fault_point"]) == 5, "crash fault-point count differs")
    crash_violations = 0
    for row in crash["rows"]:
        committed = row["fault_point"] == "after_commit"
        valid = (
            row["expected_commit"] == committed
            and row["revoke_committed"] == committed
            and row["stale_grant_accepted"] != committed
            and row["revoke_logged"] == committed
        )
        crash_violations += int(not valid)
        require(row["valid"] == valid, "crash row's valid flag disagrees with recovered evidence")
    require(crash_violations == crash["violations"], "crash summary does not match recovered rows")
    require(all(row["violations"] == 0 and row["trials"] == 25 for row in crash["by_fault_point"].values()), "per-point crash summary differs")

    performance: dict[str, Any] | None = None
    comparison: dict[str, Any] | None = None
    if not args.skip_performance_check:
        performance = load(outputs / "performance.json")
        comparison = load(outputs / "contention_comparison.json")
        require(len(performance["operation_latency"]) == 2, "durable operation modes differ")
        require(len(performance["direct_logged_latency"]) == 2, "direct-control modes differ")
        require(all(row["samples"] == 200 for row in performance["operation_latency"]), "operation sample count differs")
        require({row["clients"] for row in performance["contention"]} == {1, 4, 8}, "contention client counts differ")
        require({row["synchronous"] for row in performance["contention"]} == {"NORMAL", "FULL"}, "contention durability modes differ")
        require(performance["dependency_scaling"][-1]["depth"] == 64, "dependency-depth maximum differs")
        require(performance["recovery_scaling"][-1]["transaction_log_rows"] >= 10002, "recovery log scale differs")
        design = comparison["design"]
        trials = comparison["trials"]
        require(design["clients"] == [1, 2, 4, 8], "comparison client counts differ")
        require(design["repeats"] == 10, "comparison repeat count differs")
        require(design["operations_per_client_per_repeat"] == 40, "comparison operation count differs")
        require(len(trials) == 160, "comparison trial count differs")
        require({row["system"] for row in trials} == {"memkernel", "one-version"}, "comparison systems differ")
        require({row["synchronous"] for row in trials} == {"NORMAL", "FULL"}, "comparison modes differ")
        require(all(row["round_trip"]["n"] == row["operations"] for row in trials), "comparison latency counts differ")

    if not args.skip_paper_check:
        paper = "\n".join(
            [
                (ROOT / "papers/sections/07_experiments.tex").read_text(encoding="utf-8"),
                (ROOT / "papers/tables/evaluation_ordering_evidence.tex").read_text(encoding="utf-8"),
            ]
        )
        appendix = (ROOT / "papers/supplementary_appendix.tex").read_text(encoding="utf-8")
        contention_table = (ROOT / "papers/tables/performance_contention_appendix.tex").read_text(encoding="utf-8")
        scaling_table = (ROOT / "papers/tables/performance_scaling_appendix.tex").read_text(encoding="utf-8")
        # Exact consume-first/revoke-first/overlap counts depend on OS scheduling.
        # The paper therefore reports the fixed trial count and invariant outcomes,
        # while this verifier recomputes each stored schedule from raw timestamps.
        require("14,000" in paper, "paper race-history scale is stale")
        require("finite mechanism tests" in paper, "paper should bound the concurrency and crash claims")

        if performance is not None:
            depth64 = next(row for row in performance["dependency_scaling"] if row["depth"] == 64)
            recovery = performance["recovery_scaling"][-1]
            require(comparison is not None, "contention comparison was not loaded")
            trials = comparison["trials"]

            def median_metric(system: str, mode: str, clients: int, path: tuple[str, ...]) -> float:
                values = []
                for row in trials:
                    if row["system"] == system and row["synchronous"] == mode and row["clients"] == clients:
                        value: Any = row
                        for key in path:
                            value = value[key]
                        values.append(float(value))
                require(len(values) == 10, f"missing repeated condition {system}/{mode}/{clients}")
                return statistics.median(values)

            normal8 = median_metric("memkernel", "NORMAL", 8, ("throughput_ops_s",))
            full8_p95 = median_metric("memkernel", "FULL", 8, ("round_trip", "p95_ms"))
            require(
                f"{normal8:.1f}" in contention_table and f"{full8_p95:.3f}" in contention_table,
                "appendix contention table does not match contention_comparison.json",
            )
            require(
                f"{depth64['median_ms']:.3f}" in scaling_table
                and f"{recovery['reopen']['median_ms']:.3f}" in scaling_table
                and f"{recovery['transaction_log_rows']:,} transaction rows" in scaling_table,
                "appendix scaling table does not match performance.json",
            )
            require("ten independent runs" in paper, "main paper lost repeated-run design")
            require("audited one-version" in paper, "main paper lost the matched baseline")
            require("run-level bootstrap 95\\% intervals" in paper, "main paper lost uncertainty semantics")
            require(
                "Complete contention data" in contention_table
                and "performance_scaling_appendix" in appendix,
                "appendix performance navigation missing",
            )

    summary = load(outputs / "summary.json")
    require(summary["concurrent_histories"] == {key: value for key, value in histories.items() if key not in {"records", "violations"}}, "concise history summary differs")
    require(summary["crash_trials"] == {key: value for key, value in crash.items() if key != "rows"}, "concise crash summary differs")
    require(
        summary["lifecycle_race_matrix"]
        == {
            mutation: {
                key: value
                for key, value in result.items()
                if key not in {"records", "violations"}
            }
            for mutation, result in lifecycle_matrix.items()
        },
        "concise lifecycle race summary differs",
    )
    print("PASS durable authority reliability outputs")


if __name__ == "__main__":
    main()
