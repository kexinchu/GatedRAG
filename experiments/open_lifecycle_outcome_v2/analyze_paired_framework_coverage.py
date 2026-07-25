from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path
from typing import Any

from analyze_hierarchy_robustness import DEFAULT_CALLS, call_flags, read_jsonl


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = (
    Path(__file__).with_name("outputs") / "paired_framework_coverage.json"
)
DEFAULT_TABLE = ROOT / "papers/tables/open_tool_framework_paired.tex"
METRICS = (
    ("prior_eligible", "Prior eligible"),
    ("native_replacement", "Native replacement"),
    ("valid_pair", "Valid prior/current pair"),
)
MODEL_LABELS = {
    "DeepSeek-R1-Distill-Llama-8B": "DeepSeek-R1-8B",
    "Llama-3.1-8B-Instruct": "Llama-3.1-8B",
    "Qwen3.5-9B": "Qwen3.5-9B",
}


def backend_family(value: str) -> str:
    if value.startswith("mem0"):
        return "mem0"
    if value.startswith("graphiti"):
        return "graphiti"
    raise RuntimeError(f"unexpected backend: {value}")


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def paired_bootstrap_ci(
    differences: list[int],
    *,
    seed: str,
    repetitions: int,
) -> tuple[float, float]:
    rng = random.Random(seed)
    n = len(differences)
    estimates = [
        100
        * sum(differences[rng.randrange(n)] for _ in range(n))
        / n
        for _ in range(repetitions)
    ]
    return percentile(estimates, 0.025), percentile(estimates, 0.975)


def exact_mcnemar_p(mem0_only: int, graphiti_only: int) -> float:
    discordant = mem0_only + graphiti_only
    if discordant == 0:
        return 1.0
    tail = min(mem0_only, graphiti_only)
    probability = sum(
        math.comb(discordant, value) for value in range(tail + 1)
    ) / (2**discordant)
    return min(1.0, 2 * probability)


def holm_adjust(rows: list[dict[str, Any]]) -> None:
    ordered = sorted(enumerate(rows), key=lambda item: item[1]["mcnemar_p"])
    running = 0.0
    total = len(rows)
    for rank, (index, row) in enumerate(ordered):
        adjusted = min(1.0, (total - rank) * row["mcnemar_p"])
        running = max(running, adjusted)
        rows[index]["holm_adjusted_p"] = running


def analyze(
    calls: list[dict[str, Any]],
    *,
    bootstrap_repetitions: int = 20_000,
    seed: int = 20260724,
) -> dict[str, Any]:
    if len(calls) != 690:
        raise RuntimeError(f"expected 690 calls, found {len(calls)}")
    indexed: dict[
        tuple[str, str], dict[str, dict[str, bool]]
    ] = {}
    for call in calls:
        key = (str(call["model"]), str(call["event_id"]))
        backend = backend_family(str(call["backend"]))
        indexed.setdefault(key, {})
        if backend in indexed[key]:
            raise RuntimeError(f"duplicate model/event/backend row: {key}, {backend}")
        indexed[key][backend] = call_flags(call)
    if len(indexed) != 345:
        raise RuntimeError(f"expected 345 paired model/events, found {len(indexed)}")
    if any(set(pair) != {"mem0", "graphiti"} for pair in indexed.values()):
        raise RuntimeError("incomplete framework pair")

    result_rows: list[dict[str, Any]] = []
    for model in sorted({key[0] for key in indexed}):
        events = sorted(
            event for row_model, event in indexed if row_model == model
        )
        if len(events) != 115:
            raise RuntimeError(f"{model}: expected 115 paired events")
        for metric, label in METRICS:
            pairs = [
                (
                    int(indexed[(model, event)]["mem0"][metric]),
                    int(indexed[(model, event)]["graphiti"][metric]),
                )
                for event in events
            ]
            mem0_yes = sum(pair[0] for pair in pairs)
            graphiti_yes = sum(pair[1] for pair in pairs)
            mem0_only = sum(pair == (1, 0) for pair in pairs)
            graphiti_only = sum(pair == (0, 1) for pair in pairs)
            differences = [mem0 - graphiti for mem0, graphiti in pairs]
            low, high = paired_bootstrap_ci(
                differences,
                seed=f"{seed}:{model}:{metric}",
                repetitions=bootstrap_repetitions,
            )
            result_rows.append(
                {
                    "model": model,
                    "metric": metric,
                    "metric_label": label,
                    "pairs": len(pairs),
                    "mem0_yes": mem0_yes,
                    "graphiti_yes": graphiti_yes,
                    "mem0_only": mem0_only,
                    "graphiti_only": graphiti_only,
                    "paired_difference_percentage_points": (
                        100 * sum(differences) / len(differences)
                    ),
                    "bootstrap_95_ci_percentage_points": [low, high],
                    "mcnemar_p": exact_mcnemar_p(
                        mem0_only, graphiti_only
                    ),
                }
            )
    holm_adjust(result_rows)
    return {
        "schema_version": "paired-framework-coverage-v1",
        "analysis_role": (
            "label-free native retrieval/generation coverage; not semantic "
            "correctness or an independent 690-sample treatment comparison"
        ),
        "event_pairs_per_model": 115,
        "models": 3,
        "framework_pairs": 345,
        "bootstrap": {
            "unit": "paired event within model",
            "repetitions": bootstrap_repetitions,
            "seed": seed,
            "interval": "percentile 95%",
        },
        "multiplicity": "Holm adjustment across the nine exploratory McNemar tests",
        "rows": result_rows,
    }


def format_p(value: float) -> str:
    if value < 0.001:
        return r"$<.001$"
    return f"{value:.3f}".lstrip("0")


def render_table(payload: dict[str, Any]) -> str:
    lines = []
    previous_model = None
    for row in payload["rows"]:
        model = MODEL_LABELS[row["model"]]
        if previous_model is not None and model != previous_model:
            lines.append(r"\midrule")
        low, high = row["bootstrap_95_ci_percentage_points"]
        lines.append(
            f"{model if model != previous_model else ''} & "
            f"{row['metric_label']} & "
            f"{row['mem0_yes']}/115 & {row['graphiti_yes']}/115 & "
            f"{row['mem0_only']}/{row['graphiti_only']} & "
            f"{row['paired_difference_percentage_points']:+.1f} "
            f"[{low:+.1f}, {high:+.1f}] & "
            f"{format_p(row['holm_adjusted_p'])}\\\\"
        )
        previous_model = model
    return "\n".join(
        [
            r"\begin{table*}[t]",
            r"\centering",
            r"\scriptsize",
            r"\setlength{\tabcolsep}{3.4pt}",
            r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}llrrrrr@{}}",
            r"\toprule",
            r"Model & Label-free coverage event & Mem0 & Graphiti & M-only/G-only & Paired difference pp [95\% CI] & Holm $p$\\",
            r"\midrule",
            *lines,
            r"\bottomrule",
            r"\end{tabular*}",
            (
                r"\caption{Same-event paired native-framework coverage on all 115 "
                r"released downstream-query clusters per model. The difference is "
                r"Mem0 minus Graphiti; percentile intervals resample paired events "
                r"20,000 times within model. M-only/G-only are the discordant pairs "
                r"used by exact McNemar tests, Holm-adjusted across the nine "
                r"exploratory comparisons. These outcomes measure whether native "
                r"retrieval and constrained generation produce auditable candidates, "
                r"not semantic correctness; the three model rows reuse the same 115 "
                r"events and are not independent task samples.}"
            ),
            r"\label{tab:open-framework-paired}",
            r"\end{table*}",
            "",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--calls", type=Path, nargs="+", default=DEFAULT_CALLS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--table", type=Path, default=DEFAULT_TABLE)
    parser.add_argument("--bootstrap-repetitions", type=int, default=20_000)
    args = parser.parse_args()
    payload = analyze(
        read_jsonl(args.calls),
        bootstrap_repetitions=args.bootstrap_repetitions,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    args.table.parent.mkdir(parents=True, exist_ok=True)
    args.table.write_text(render_table(payload), encoding="utf-8")
    print(
        "PASS paired framework coverage: "
        "345 event pairs, nine paired comparisons"
    )


if __name__ == "__main__":
    main()
