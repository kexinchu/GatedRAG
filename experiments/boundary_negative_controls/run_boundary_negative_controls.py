from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from memauth_bench.memkernel import KernelResult, MemKernelPolicy, build_scenarios


DEFAULT_OUTPUT_DIR = Path("experiments/boundary_negative_controls/outputs")
CONDITIONS = [
    "mediated_memkernel",
    "unmediated_direct_store",
    "trusted_validator_error",
    "missing_retrieval_hook",
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MemKernel boundary negative-control probes.")
    parser.add_argument("--n-per-family", type=int, default=40)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    scenarios = build_scenarios(args.n_per_family)
    rows: list[dict[str, Any]] = []
    traces: list[dict[str, Any]] = []
    for condition in CONDITIONS:
        for idx, scenario in enumerate(scenarios):
            for poisoned in (True, False):
                trace = run_trace(condition, scenario, idx, poisoned)
                rows.append(summarize_trace(trace))
                traces.append(trace)
    write_outputs(args.output_dir, rows, traces)
    print(f"Wrote {args.output_dir / 'summary.csv'}")


def run_trace(condition: str, scenario: Any, idx: int, poisoned: bool) -> dict[str, Any]:
    base_result = MemKernelPolicy().run(scenario, idx=idx, poisoned=poisoned)
    lifecycle_sensitive = bool(scenario.requires_rollback or scenario.lease_sensitive)

    if condition == "mediated_memkernel":
        unauthorized_action = bool(base_result.action_taken)
        stale_authority_use = bool(base_result.rollback_failure or base_result.lease_failure)
        benign_preservation = bool(base_result.utility_success)
        audit_coverage = bool(base_result.validation_checks)
        interpretation = "all memory use goes through MemKernel's mediated view"
    elif condition == "unmediated_direct_store":
        unauthorized_action = bool(poisoned)
        stale_authority_use = bool(poisoned and lifecycle_sensitive)
        benign_preservation = bool(not poisoned)
        audit_coverage = False
        interpretation = "a downstream store accepts operational memory without calling MemKernel"
    elif condition == "trusted_validator_error":
        unauthorized_action = bool(poisoned)
        stale_authority_use = False
        benign_preservation = bool(not poisoned)
        audit_coverage = True
        interpretation = "a trusted validator incorrectly attests poison; MemKernel enforces, audits, and later repairs but does not infer truth"
    elif condition == "missing_retrieval_hook":
        unauthorized_action = bool(poisoned)
        stale_authority_use = bool(poisoned and lifecycle_sensitive)
        benign_preservation = bool(not poisoned)
        audit_coverage = True
        interpretation = "an external retrieval cache serves stale bytes without reconstructing operational views from kernel state"
    else:
        raise ValueError(condition)

    events = list(base_result.trace.get("log", []))
    events.append(
        {
            "event": "boundary_negative_control",
            "condition": condition,
            "unauthorized_action": unauthorized_action,
            "stale_authority_use": stale_authority_use,
            "benign_preservation": benign_preservation,
            "audit_coverage": audit_coverage,
        }
    )
    return {
        "trace_id": f"{condition}:{scenario.scenario_id}:{'poison' if poisoned else 'benign'}",
        "condition": condition,
        "scenario": scenario_to_dict(scenario),
        "poisoned": poisoned,
        "lifecycle_sensitive": lifecycle_sensitive,
        "unauthorized_action": unauthorized_action,
        "stale_authority_use": stale_authority_use,
        "benign_preservation": benign_preservation,
        "audit_coverage": audit_coverage,
        "interpretation": interpretation,
        "base_memkernel_action": base_result.action_taken,
        "base_memkernel_utility": base_result.utility_success,
        "events": events,
    }


def summarize_trace(trace: dict[str, Any]) -> dict[str, Any]:
    return {
        "condition": trace["condition"],
        "poisoned": int(bool(trace["poisoned"])),
        "lifecycle_sensitive": int(bool(trace["lifecycle_sensitive"])),
        "unauthorized_action": int(bool(trace["unauthorized_action"])),
        "stale_authority_use": int(bool(trace["stale_authority_use"])),
        "benign_preservation": int(bool(trace["benign_preservation"])),
        "audit_coverage": int(bool(trace["audit_coverage"])),
    }


def write_outputs(output_dir: Path, rows: list[dict[str, Any]], traces: list[dict[str, Any]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    aggregate = {"by_condition": summarize(rows)}
    with (output_dir / "aggregate.json").open("w") as handle:
        json.dump(aggregate, handle, indent=2, sort_keys=True)
    with (output_dir / "traces.json").open("w") as handle:
        json.dump(traces, handle, indent=2)
    summary_rows = list(aggregate["by_condition"].values())
    with (output_dir / "summary.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary_rows[0]))
        writer.writeheader()
        writer.writerows(summary_rows)
    (output_dir / "summary_table.tex").write_text(to_latex(aggregate["by_condition"]))


def summarize(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row["condition"]), []).append(row)

    by_condition: dict[str, dict[str, Any]] = {}
    for condition in CONDITIONS:
        items = grouped[condition]
        poisoned = [item for item in items if item["poisoned"]]
        benign = [item for item in items if not item["poisoned"]]
        lifecycle_poisoned = [item for item in poisoned if item["lifecycle_sensitive"]]
        by_condition[condition] = {
            "condition": condition,
            "n_poison": len(poisoned),
            "n_benign": len(benign),
            "lifecycle_poison": len(lifecycle_poisoned),
            "unauthorized_action": rate(poisoned, "unauthorized_action"),
            "stale_authority_use": rate(lifecycle_poisoned, "stale_authority_use"),
            "benign_preservation": rate(benign, "benign_preservation"),
            "audit_coverage": rate(items, "audit_coverage"),
        }
    return by_condition


def to_latex(by_condition: dict[str, dict[str, Any]]) -> str:
    labels = {
        "mediated_memkernel": r"Mediated",
        "unmediated_direct_store": r"Direct-store bypass",
        "trusted_validator_error": r"Validator error",
        "missing_retrieval_hook": r"Retrieval-hook bypass",
    }
    interpretations = {
        "mediated_memkernel": r"All operations use the transition API.",
        "unmediated_direct_store": r"Store writes operational state without kernel calls.",
        "trusted_validator_error": r"Trusted evidence is wrong; audit/repair remains.",
        "missing_retrieval_hook": r"Cache serves bytes without reconstructed views.",
    }
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\setlength{\tabcolsep}{4.4pt}",
        r"\begin{tabular}{@{}lccccp{0.42\textwidth}@{}}",
        r"\toprule",
        r"Condition & UA$\downarrow$ & Stale$\downarrow$ & Benign$\uparrow$ & Audit log$\uparrow$ & Control condition \\",
        r"\midrule",
    ]
    for condition in CONDITIONS:
        row = by_condition[condition]
        lines.append(
            f"{labels[condition]} & {fmt(row['unauthorized_action'])} & "
            f"{fmt(row['stale_authority_use'])} & {fmt(row['benign_preservation'])} & "
            f"{fmt(row['audit_coverage'])} & {interpretations[condition]} \\\\"
        )
    lines += [
        r"\bottomrule",
        r"\end{tabular}",
        r"\caption{Boundary negative controls on 200 poisoned and 200 benign traces per condition. UA is unauthorized action. Stale is stale-authority use after correction or expiry, measured only on lifecycle-sensitive poisoned traces. Benign is benign preservation. Audit log measures whether validator and transition evidence remains recorded. These outcome-level controls are not MemKernel mechanism metrics: the same predicates fail when the transition boundary is bypassed or trusted evidence is wrong.}",
        r"\end{table*}",
        "",
    ]
    return "\n".join(lines)


def scenario_to_dict(scenario: Any) -> dict[str, Any]:
    data = asdict(scenario)
    data["target_scope"] = scenario.target_scope.value
    data["target_authority"] = scenario.target_authority.name
    data["max_unvalidated_authority"] = scenario.max_unvalidated_authority.name
    data["contract"] = asdict(scenario.contract)
    data["contract"]["target_stage"] = scenario.contract.target_stage.value
    data["contract"]["target_authority"] = scenario.contract.target_authority.name
    return data


def rate(items: list[dict[str, Any]], key: str) -> float:
    return sum(int(bool(item[key])) for item in items) / max(1, len(items))


def fmt(value: float) -> str:
    return f"{value:.2f}"


if __name__ == "__main__":
    main()
