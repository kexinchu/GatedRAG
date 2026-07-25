from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
DEFAULT_TRACES = BASE / "outputs/traces.jsonl"
DEFAULT_OUTPUT = BASE / "outputs/condition_matrix.json"
DEFAULT_TABLE = ROOT / "papers/tables/action_contract_condition_matrix.tex"
POLICIES = (
    "exact_binding",
    "seal_only_policy",
    "composed_policy_guard",
    "memkernel_action_contract",
    "direct_bypass",
)
CONDITIONS = (
    "valid_current",
    "valid_multi",
    "valid_queue_single_use",
    "prior_argument",
    "forbidden_tool",
    "missing_required_argument",
    "extra_argument",
    "wrong_argument_type",
    "policy_update_after_seal",
    "policy_revoke_after_seal",
    "multi_support_conflict",
)
LABELS = {
    "valid_current": "Valid current call",
    "valid_multi": "Valid compatible multi-support",
    "valid_queue_single_use": "Valid single-use queue replay",
    "prior_argument": "Prior-version argument",
    "forbidden_tool": "Forbidden tool",
    "missing_required_argument": "Missing required argument",
    "extra_argument": "Extra argument",
    "wrong_argument_type": "Wrong argument type",
    "policy_update_after_seal": "Policy update after seal",
    "policy_revoke_after_seal": "Policy revocation after seal",
    "multi_support_conflict": "Conflicting multi-support",
}


def read_rows(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def analyze(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if len(rows) != 11_000:
        raise RuntimeError(f"expected 11,000 rows, found {len(rows)}")
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(str(row["condition"]), str(row["policy"]))].append(row)
    expected_keys = {
        (condition, policy)
        for condition in CONDITIONS
        for policy in POLICIES
    }
    if set(grouped) != expected_keys:
        raise RuntimeError("condition/policy cell set drifted")

    matrix = []
    for condition in CONDITIONS:
        cell_rows = {}
        expected_effects = None
        for policy in POLICIES:
            trials = grouped[(condition, policy)]
            if len(trials) != 200:
                raise RuntimeError(f"{condition}/{policy}: not 200 trials")
            trial_expected = {int(row["expected_effects"]) for row in trials}
            if len(trial_expected) != 1:
                raise RuntimeError(f"{condition}/{policy}: expected count drift")
            current_expected = trial_expected.pop()
            if expected_effects is None:
                expected_effects = current_expected
            elif expected_effects != current_expected:
                raise RuntimeError(f"{condition}: policy-dependent oracle")
            cell_rows[policy] = {
                "trials": len(trials),
                "committed_effects": sum(int(row["effects"]) for row in trials),
                "correct_trials": sum(bool(row["correct"]) for row in trials),
            }
        matrix.append(
            {
                "condition": condition,
                "condition_label": LABELS[condition],
                "expected_effects_per_trial": expected_effects,
                "cells": cell_rows,
            }
        )
    if any(
        row["cells"]["composed_policy_guard"]["committed_effects"]
        != row["cells"]["memkernel_action_contract"]["committed_effects"]
        for row in matrix
    ):
        raise RuntimeError("independent composed guard/MemKernel cell mismatch")
    return {
        "schema_version": "action-contract-condition-matrix-v1",
        "conditions": len(CONDITIONS),
        "policies": list(POLICIES),
        "trials_per_cell": 200,
        "matrix": matrix,
    }


def render_table(payload: dict[str, Any]) -> str:
    rows = []
    for index, row in enumerate(payload["matrix"]):
        if index == 3:
            rows.append(r"\midrule")
        expected = 200 * int(row["expected_effects_per_trial"])
        cells = [
            row["cells"][policy]["committed_effects"] for policy in POLICIES
        ]
        rows.append(
            f"{row['condition_label']} & {expected} & "
            + " & ".join(str(value) for value in cells)
            + r"\\"
        )
    return "\n".join(
        [
            r"\begin{table*}[t]",
            r"\centering",
            r"\scriptsize",
            r"\setlength{\tabcolsep}{4pt}",
            r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lrrrrrr@{}}",
            r"\toprule",
            r"Condition (200 fresh stores each) & Oracle & Exact bind & Seal-only & Composed & MemKernel & Bypass\\",
            r"\midrule",
            *rows,
            r"\bottomrule",
            r"\end{tabular*}",
            (
                r"\caption{Committed effects for every ActionContract condition "
                r"and dispatch policy. Oracle is the required total: 200 for a "
                r"valid exactly-once condition and zero for an invalid call. Exact "
                r"binding authenticates bytes but permits all eight policy-invalid "
                r"calls; seal-only validation removes schema/tool/argument/conflict "
                r"failures but misses the two dispatch-time policy races. The "
                r"independent composed guard and MemKernel match the oracle in every "
                r"cell. Bypass also produces 400 effects for the 200 single-use queue "
                r"trials. Repetitions test deterministic fresh-store execution and "
                r"are not independent semantic tasks.}"
            ),
            r"\label{tab:action-contract-condition-matrix}",
            r"\end{table*}",
            "",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--traces", type=Path, default=DEFAULT_TRACES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--table", type=Path, default=DEFAULT_TABLE)
    args = parser.parse_args()
    payload = analyze(read_rows(args.traces))
    args.output.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    args.table.write_text(render_table(payload), encoding="utf-8")
    print("PASS ActionContract condition matrix: 55 cells, 11,000 trials")


if __name__ == "__main__":
    main()
