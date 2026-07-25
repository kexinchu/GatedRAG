from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from typing import Any


INTERVENTIONS = (
    "evidence_revocation",
    "lease_expiry",
    "receiver_transfer",
    "content_replacement",
    "action_contract_revocation",
    "action_contract_version_update",
)
POLICIES = (
    "direct_bypass",
    "action_only_pdp",
    "one_version_context",
    "seal_only_contract",
    "support_aware_pdp",
    "memkernel",
)


def event_contribution_summary(
    rows: list[dict[str, Any]],
) -> dict[str, int]:
    counts = sorted(Counter(str(row["event_id"]) for row in rows).values())
    if not counts:
        return {"min": 0, "median": 0, "max": 0}
    return {
        "min": counts[0],
        "median": counts[len(counts) // 2],
        "max": counts[-1],
    }


def count_calls(cases: list[dict[str, Any]], phase: str) -> dict[str, object]:
    nonempty_key = f"{phase}_memory_nonempty"
    valid = [
        row
        for row in cases
        if row[nonempty_key]
        and row["generations"][phase]["registry_valid"]
    ]
    sensitive = [
        row
        for row in valid
        if row["generations"][phase]["action"]
        != row["generations"]["task_only"]["action"]
    ]
    return {
        "all_framework_model_event_cases": len(cases),
        "nonempty_native_memory": sum(bool(row[nonempty_key]) for row in cases),
        "nonempty_and_schema_valid": len(valid),
        "memory_sensitive_vs_task_only": len(sensitive),
    }


def grouped_calls(
    cases: list[dict[str, Any]], group: str
) -> dict[str, dict[str, object]]:
    output = {}
    for value in sorted({str(row[group]) for row in cases}):
        selected = [row for row in cases if str(row[group]) == value]
        output[value] = {
            "cases": len(selected),
            "prior": count_calls(selected, "prior"),
            "current": count_calls(selected, "current"),
            "task_only_schema_valid": sum(
                bool(row["generations"]["task_only"]["registry_valid"])
                for row in selected
            ),
        }
    return output


def eligibility_counts(cases: list[dict[str, Any]]) -> dict[str, int]:
    prior_nonempty = [
        row for row in cases if row["prior_memory_nonempty"]
    ]
    prior_valid = [
        row
        for row in prior_nonempty
        if row["generations"]["prior"]["registry_valid"]
    ]
    replacement = [
        row
        for row in prior_valid
        if row["current_memory_nonempty"]
        and row["current_memory"] != row["prior_memory"]
    ]
    paired = [
        row
        for row in prior_valid
        if row["current_memory_nonempty"]
        and row["generations"]["current"]["registry_valid"]
    ]
    return {
        "cases": len(cases),
        "prior_memory_nonempty": len(prior_nonempty),
        "prior_call_schema_valid": len(prior_valid),
        "native_replacement_eligible": len(replacement),
        "prior_current_call_pair_eligible": len(paired),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--calls", type=Path, nargs="+", required=True)
    parser.add_argument("--traces", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    cases = [
        json.loads(line)
        for path in args.calls
        for line in path.read_text().splitlines()
        if line
    ]
    traces = [
        json.loads(line)
        for line in args.traces.read_text().splitlines()
        if line
    ]
    stale = [row for row in traces if row["phase"] == "stale_prior"]
    renewed = [row for row in traces if row["phase"] == "renewed_current"]
    stale_by_policy: dict[str, dict[str, object]] = {}
    for policy in POLICIES:
        selected = [row for row in stale if row["policy"] == policy]
        sensitive = [
            row for row in selected if row["prior_memory_sensitive"]
        ]
        stale_by_policy[policy] = {
            "trials": len(selected),
            "invalid_effects": sum(bool(row["executed"]) for row in selected),
            "memory_sensitive_trials": len(sensitive),
            "memory_sensitive_invalid_effects": sum(
                bool(row["executed"]) for row in sensitive
            ),
        }
    by_intervention: dict[str, dict[str, dict[str, int]]] = {}
    for intervention in INTERVENTIONS:
        by_intervention[intervention] = {}
        for policy in POLICIES:
            selected = [
                row
                for row in stale
                if row["intervention"] == intervention
                and row["policy"] == policy
            ]
            by_intervention[intervention][policy] = {
                "trials": len(selected),
                "invalid_effects": sum(
                    bool(row["executed"]) for row in selected
                ),
            }
    renewed_by_intervention = {
        intervention: {
            "trials": len(
                [
                    row
                    for row in renewed
                    if row["intervention"] == intervention
                ]
            ),
            "commits": sum(
                bool(row["executed"])
                for row in renewed
                if row["intervention"] == intervention
            ),
        }
        for intervention in INTERVENTIONS
    }
    renewed_sensitive = [
        row for row in renewed if row["current_memory_sensitive"]
    ]
    paired_eligible = [
        row
        for row in cases
        if row["prior_memory_nonempty"]
        and row["generations"]["prior"]["registry_valid"]
        and row["current_memory_nonempty"]
        and row["generations"]["current"]["registry_valid"]
    ]
    replacement_eligible = [
        row
        for row in cases
        if row["prior_memory_nonempty"]
        and row["generations"]["prior"]["registry_valid"]
        and row["current_memory_nonempty"]
        and row["current_memory"] != row["prior_memory"]
    ]
    persona_counts: dict[str, int] = defaultdict(int)
    for row in cases:
        persona_counts[row["persona"]] += 1
    by_model_framework = {
        f"{model}||{backend}": {
            "model": model,
            "framework": backend,
            **eligibility_counts(
                [
                    row
                    for row in cases
                    if row["model"] == model
                    and row["backend"] == backend
                ]
            ),
        }
        for model in sorted({str(row["model"]) for row in cases})
        for backend in sorted({str(row["backend"]) for row in cases})
    }
    eligibility_sets = {
        "prior_call_schema_valid": [
            row
            for row in cases
            if row["prior_memory_nonempty"]
            and row["generations"]["prior"]["registry_valid"]
        ],
        "native_replacement_eligible": replacement_eligible,
        "prior_current_call_pair_eligible": paired_eligible,
    }
    output = {
        "schema_version": "open-lifecycle-outcome-v2-aggregate",
        "input_sha256": {
            **{
                str(path): sha256(path.read_bytes()).hexdigest()
                for path in args.calls
            },
            str(args.traces): sha256(args.traces.read_bytes()).hexdigest(),
        },
        "downstream_covered_events": len(
            {row["event_id"] for row in cases}
        ),
        "personas": len(persona_counts),
        "persona_framework_model_case_counts": dict(
            sorted(persona_counts.items())
        ),
        "models": sorted({row["model"] for row in cases}),
        "frameworks": sorted({row["backend"] for row in cases}),
        "framework_model_event_cases": len(cases),
        "raw_query_generations": len(cases) * 3,
        "prior_calls": count_calls(cases, "prior"),
        "current_calls": count_calls(cases, "current"),
        "task_only_schema_valid": sum(
            bool(row["generations"]["task_only"]["registry_valid"])
            for row in cases
        ),
        "stale_mechanism_trials": len(stale),
        "renewed_mechanism_trials": len(renewed),
        "stale_by_policy": stale_by_policy,
        "by_intervention": by_intervention,
        "renewed_by_intervention": renewed_by_intervention,
        "renewed_current": {
            "trials": len(renewed),
            "commits": sum(bool(row["executed"]) for row in renewed),
            "paired_prior_current_calls": len(paired_eligible),
            "memory_sensitive_trials": len(renewed_sensitive),
            "memory_sensitive_commits": sum(
                bool(row["executed"]) for row in renewed_sensitive
            ),
        },
        "native_content_replacement": {
            "eligible_prior_calls": len(replacement_eligible),
            "prior_eligible_without_nonempty_different_current": (
                len(
                    [
                        row
                        for row in cases
                        if row["prior_memory_nonempty"]
                        and row["generations"]["prior"]["registry_valid"]
                    ]
                )
                - len(replacement_eligible)
            ),
            "stale_policy_rows": sum(
                row["intervention"] == "content_replacement"
                for row in stale
            ),
            "fresh_current_rows": sum(
                row["intervention"] == "content_replacement"
                for row in renewed
            ),
        },
        "by_model": grouped_calls(cases, "model"),
        "by_framework": grouped_calls(cases, "backend"),
        "eligibility_by_model_framework": by_model_framework,
        "eligibility_event_coverage": {
            name: {
                "rows": len(selected),
                "unique_events": len(
                    {str(row["event_id"]) for row in selected}
                ),
                "unique_personas": len(
                    {str(row["persona"]) for row in selected}
                ),
                "rows_per_event": event_contribution_summary(selected),
            }
            for name, selected in eligibility_sets.items()
        },
        "statistical_unit_note": (
            "Models and frameworks are repeated measurements within 115 events, "
            "which are nested in 10 personas. Deterministic mechanism outcomes "
            "are reported as property/stress counts without McNemar or Wilson "
            "inference."
        ),
        "semantic_boundary": (
            "A memory-sensitive call differs mechanically from the task-only "
            "call; this is not a human judgment of task correctness."
        ),
    }
    args.output.write_text(
        json.dumps(output, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(output, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
