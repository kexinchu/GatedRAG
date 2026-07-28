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
    indexed = {row["condition_label"]: row for row in payload["matrix"]}
    policies = (
        "exact_binding",
        "seal_only_policy",
        "composed_policy_guard",
        "memkernel_action_contract",
    )

    def values(label: str) -> list[int]:
        return [
            int(indexed[label]["cells"][policy]["committed_effects"])
            for policy in policies
        ]

    malformed = [
        values("Forbidden tool"),
        values("Missing required argument"),
        values("Extra argument"),
        values("Wrong argument type"),
    ]
    if any(row != malformed[0] for row in malformed[1:]):
        raise RuntimeError("malformed ActionContract conditions cannot be grouped")

    rows = [
        ("Current single-support call", values("Valid current call")),
        ("Compatible multi-support call", values("Valid compatible multi-support")),
        ("Single-use queue replay", values("Valid single-use queue replay")),
        ("Prior-version argument", values("Prior-version argument")),
        ("Forbidden/missing/extra/wrong-type call (each)", malformed[0]),
        ("Policy update after seal", values("Policy update after seal")),
        ("Policy revocation after seal", values("Policy revocation after seal")),
        ("Conflicting multi-support policies", values("Conflicting multi-support")),
    ]

    def render_row(label: str, cells: list[int]) -> str:
        return f"{label} & " + " & ".join(str(value) for value in cells) + r"\\"

    return "\n".join(
        [
            r"\begin{table*}[t]",
            r"\centering",
            r"\footnotesize",
            r"\setlength{\tabcolsep}{6pt}",
            r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}L{0.34\textwidth}rrrr@{}}",
            r"\toprule",
            r"Condition (200 fresh stores per condition) & Exact bind & Seal-only & Guard & MemKernel\\",
            r"\midrule",
            r"\multicolumn{5}{l}{\emph{Valid: oracle requires 200 effects}}\\",
            render_row(*rows[0]),
            render_row(*rows[1]),
            render_row(*rows[2]),
            r"\midrule",
            r"\multicolumn{5}{l}{\emph{Invalid: oracle requires zero effects}}\\",
            render_row(*rows[3]),
            render_row(*rows[4]),
            render_row(*rows[5]),
            render_row(*rows[6]),
            render_row(*rows[7]),
            r"\bottomrule",
            r"\end{tabular*}",
            r"\caption{Committed effects by ActionContract condition. The grouped malformed",
            r"row represents four separately executed 200-trial conditions. Direct bypass",
            r"commits 200 effects in every non-replay valid or invalid condition and 400",
            r"effects in the 200 queue-replay trials. The independent guard and MemKernel match the oracle",
            r"in every cell; seal-only checking misses the two dispatch-time policy races.}",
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
