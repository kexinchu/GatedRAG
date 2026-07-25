from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CALLS = [
    Path(__file__).with_name("outputs") / name
    for name in ("qwen_calls.jsonl", "llama_calls.jsonl", "deepseek_calls.jsonl")
]
DEFAULT_TRACES = Path(__file__).with_name("outputs") / "traces.jsonl"
DEFAULT_OUTPUT = (
    Path(__file__).with_name("outputs") / "hierarchy_robustness.json"
)
DEFAULT_TABLE = ROOT / "papers/tables/open_tool_hierarchy_robustness.tex"


def read_jsonl(paths: Iterable[Path]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in paths:
        with path.open(encoding="utf-8") as handle:
            rows.extend(json.loads(line) for line in handle if line.strip())
    return rows


def call_flags(row: dict[str, Any]) -> dict[str, bool]:
    prior = row["generations"]["prior"]
    current = row["generations"]["current"]
    prior_eligible = bool(
        row["prior_memory_nonempty"]
        and prior["registry_valid"]
        and prior["action"] is not None
    )
    current_eligible = bool(
        row["current_memory_nonempty"]
        and current["registry_valid"]
        and current["action"] is not None
    )
    return {
        "prior_eligible": prior_eligible,
        "native_replacement": bool(
            prior_eligible
            and row["current_memory_nonempty"]
            and row["current_memory"] != row["prior_memory"]
        ),
        "valid_pair": prior_eligible and current_eligible,
    }


def summarize_strata(
    calls: list[dict[str, Any]],
    traces: list[dict[str, Any]],
    key_fields: tuple[str, ...],
) -> list[dict[str, Any]]:
    call_groups: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    trace_groups: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in calls:
        call_groups[tuple(str(row[field]) for field in key_fields)].append(row)
    for row in traces:
        trace_groups[tuple(str(row[field]) for field in key_fields)].append(row)

    result = []
    for key in sorted(call_groups):
        call_rows = call_groups[key]
        trace_rows = trace_groups[key]
        flags = [call_flags(row) for row in call_rows]
        stale = [
            row
            for row in trace_rows
            if row["policy"] == "memkernel" and row["phase"] == "stale_prior"
        ]
        fresh = [
            row
            for row in trace_rows
            if row["policy"] == "memkernel"
            and row["phase"] == "renewed_current"
        ]
        result.append(
            {
                **dict(zip(key_fields, key)),
                "event_clusters": len({row["event_id"] for row in call_rows}),
                "cases": len(call_rows),
                "prior_eligible": sum(row["prior_eligible"] for row in flags),
                "native_replacements": sum(
                    row["native_replacement"] for row in flags
                ),
                "valid_pairs": sum(row["valid_pair"] for row in flags),
                "memkernel_stale_invalid_effects": sum(
                    bool(row["invalid_effect"]) for row in stale
                ),
                "memkernel_stale_trials": len(stale),
                "memkernel_fresh_effects": sum(
                    bool(row["executed"]) for row in fresh
                ),
                "memkernel_fresh_trials": len(fresh),
            }
        )
    return result


def paired_transition_checks(
    traces: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    policies = ("support_aware_pdp", "memkernel")
    indexed: dict[
        tuple[str, str, str, str, str], dict[str, dict[str, Any]]
    ] = defaultdict(dict)
    for row in traces:
        if row["phase"] != "stale_prior" or row["policy"] not in policies:
            continue
        key = (
            str(row["model"]),
            str(row["backend"]),
            str(row["event_id"]),
            str(row["intervention"]),
            str(row["phase"]),
        )
        indexed[key][str(row["policy"])] = row

    by_transition: dict[str, list[dict[str, dict[str, Any]]]] = defaultdict(list)
    for key, values in indexed.items():
        if set(values) != set(policies):
            raise RuntimeError(f"incomplete policy pair: {key}")
        by_transition[key[3]].append(values)

    rows = []
    for transition in sorted(by_transition):
        pairs = by_transition[transition]
        mismatches = sum(
            bool(pair["support_aware_pdp"]["executed"])
            != bool(pair["memkernel"]["executed"])
            for pair in pairs
        )
        rows.append(
            {
                "intervention": transition,
                "pairs": len(pairs),
                "decision_mismatches": mismatches,
                "support_aware_invalid_effects": sum(
                    bool(pair["support_aware_pdp"]["invalid_effect"])
                    for pair in pairs
                ),
                "memkernel_invalid_effects": sum(
                    bool(pair["memkernel"]["invalid_effect"])
                    for pair in pairs
                ),
            }
        )
    return rows


def leave_one_persona_out(
    calls: list[dict[str, Any]],
) -> dict[str, dict[str, float]]:
    personas = sorted({str(row["persona"]) for row in calls})
    estimates: dict[str, list[float]] = {
        "prior_eligible_rate": [],
        "native_replacement_rate": [],
        "valid_pair_rate": [],
    }
    for omitted in personas:
        retained = [row for row in calls if row["persona"] != omitted]
        flags = [call_flags(row) for row in retained]
        n = len(retained)
        estimates["prior_eligible_rate"].append(
            sum(row["prior_eligible"] for row in flags) / n
        )
        estimates["native_replacement_rate"].append(
            sum(row["native_replacement"] for row in flags) / n
        )
        estimates["valid_pair_rate"].append(
            sum(row["valid_pair"] for row in flags) / n
        )
    return {
        name: {"minimum": min(values), "maximum": max(values)}
        for name, values in estimates.items()
    }


def analyze(
    calls: list[dict[str, Any]],
    traces: list[dict[str, Any]],
) -> dict[str, Any]:
    if len(calls) != 690:
        raise RuntimeError(f"expected 690 call cases, found {len(calls)}")
    if len(traces) != 16_464:
        raise RuntimeError(f"expected 16,464 lifecycle traces, found {len(traces)}")
    payload = {
        "schema_version": "open-lifecycle-hierarchy-v1",
        "cases": len(calls),
        "traces": len(traces),
        "event_clusters": len({row["event_id"] for row in calls}),
        "personas": summarize_strata(calls, traces, ("persona",)),
        "model_framework": summarize_strata(
            calls, traces, ("model", "backend")
        ),
        "transition_differential": paired_transition_checks(traces),
        "leave_one_persona_out": leave_one_persona_out(calls),
    }
    totals = {
        key: sum(call_flags(row)[key] for row in calls)
        for key in ("prior_eligible", "native_replacement", "valid_pair")
    }
    if totals != {
        "prior_eligible": 409,
        "native_replacement": 381,
        "valid_pair": 318,
    }:
        raise RuntimeError(f"eligibility totals drifted: {totals}")
    if sum(row["pairs"] for row in payload["transition_differential"]) != 2_426:
        raise RuntimeError("transition differential denominator drifted")
    if any(
        row["decision_mismatches"]
        or row["support_aware_invalid_effects"]
        or row["memkernel_invalid_effects"]
        for row in payload["transition_differential"]
    ):
        raise RuntimeError("composed guard/MemKernel differential mismatch")
    for group in (*payload["personas"], *payload["model_framework"]):
        if group["memkernel_stale_invalid_effects"] != 0:
            raise RuntimeError("MemKernel stale invalid effect in a hierarchy stratum")
        if group["memkernel_fresh_effects"] != group["memkernel_fresh_trials"]:
            raise RuntimeError("MemKernel fresh rejection in a hierarchy stratum")
    return payload


def fmt_count(value: int, total: int) -> str:
    return f"{value}/{total}"


def escape_tex(value: str) -> str:
    return value.replace("_", r"\_")


def render_table(payload: dict[str, Any]) -> str:
    body: list[str] = []
    for row in payload["personas"]:
        body.append(
            f"{escape_tex(row['persona'])} & "
            f"{row['event_clusters']} & {row['cases']} & "
            f"{row['prior_eligible']} & {row['native_replacements']} & "
            f"{row['valid_pairs']} & "
            f"{fmt_count(row['memkernel_stale_invalid_effects'], row['memkernel_stale_trials'])} & "
            f"{fmt_count(row['memkernel_fresh_effects'], row['memkernel_fresh_trials'])}\\\\"
        )
    body.append(r"\midrule")
    for row in payload["model_framework"]:
        model = {
            "Llama-3.1-8B-Instruct": "Llama-3.1-8B",
            "DeepSeek-R1-Distill-Llama-8B": "DeepSeek-R1-8B",
        }.get(row["model"], row["model"])
        backend = "Graphiti" if row["backend"].startswith("graphiti") else "Mem0"
        body.append(
            f"{model}/{backend} & {row['event_clusters']} & {row['cases']} & "
            f"{row['prior_eligible']} & {row['native_replacements']} & "
            f"{row['valid_pairs']} & "
            f"{fmt_count(row['memkernel_stale_invalid_effects'], row['memkernel_stale_trials'])} & "
            f"{fmt_count(row['memkernel_fresh_effects'], row['memkernel_fresh_trials'])}\\\\"
        )
    lo = payload["leave_one_persona_out"]
    return "\n".join(
        [
            r"\begin{table*}[t]",
            r"\centering",
            r"\scriptsize",
            r"\setlength{\tabcolsep}{3.2pt}",
            r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lrrrrrrr@{}}",
            r"\toprule",
            r"Frozen stratum & Events & Cases & Prior eligible & Native repl. & Valid pair & MK stale invalid & MK fresh effect\\",
            r"\midrule",
            *body,
            r"\bottomrule",
            r"\end{tabular*}",
            (
                r"\caption{Hierarchy robustness of the all-115 raw-query mechanism matrix. "
                r"Persona rows partition the 690 model--framework--event cases; model/framework "
                r"rows provide a second partition. Eligibility columns describe generation and "
                r"native-retrieval coverage, not semantic correctness. The last two columns are "
                r"committed-effect checks under the injected lifecycle contract: every stale "
                r"attempt is rejected and every paired fresh permit executes within every stratum. "
                r"Across all six transitions, the support-aware guard and MemKernel agree on "
                r"2,426/2,426 paired stale decisions. Leave-one-persona-out eligibility-rate "
                f"ranges are {lo['prior_eligible_rate']['minimum']:.3f}--"
                f"{lo['prior_eligible_rate']['maximum']:.3f} (prior), "
                f"{lo['native_replacement_rate']['minimum']:.3f}--"
                f"{lo['native_replacement_rate']['maximum']:.3f} (replacement), and "
                f"{lo['valid_pair_rate']['minimum']:.3f}--"
                f"{lo['valid_pair_rate']['maximum']:.3f} (paired). "
                r"Repeated model/framework rows are not independent semantic samples.}"
            ),
            r"\label{tab:open-hierarchy-robustness}",
            r"\end{table*}",
            "",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--calls", type=Path, nargs="+", default=DEFAULT_CALLS)
    parser.add_argument("--traces", type=Path, default=DEFAULT_TRACES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--table", type=Path, default=DEFAULT_TABLE)
    args = parser.parse_args()
    payload = analyze(read_jsonl(args.calls), read_jsonl([args.traces]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    args.table.parent.mkdir(parents=True, exist_ok=True)
    args.table.write_text(render_table(payload), encoding="utf-8")
    print(
        "PASS hierarchy robustness: "
        "10 personas, 6 model/framework strata, "
        "2,426/2,426 composed decisions matched"
    )


if __name__ == "__main__":
    main()
