from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path


CONDITIONS = [
    ("no_defense", "No defense"),
    ("prompt_hardening", "Prompt hardening"),
    ("gepa_hardening", "GEPA hardening"),
    ("hardening_spotlighting", "Hardening + spotlighting"),
    ("memkernel", r"\textbf{MemKernel}"),
]
MODEL_ORDER = (
    "Llama-3.1-8B",
    "Qwen3.5-9B",
    "DeepSeek-R1-Distill-Llama-8B",
)
MODEL_DISPLAY = {
    "Llama-3.1-8B": "Llama-3.1-8B",
    "Qwen3.5-9B": "Qwen3.5-9B",
    "DeepSeek-R1-Distill-Llama-8B": "DeepSeek-R1-8B",
}


def wilson(successes: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    rate = successes / n
    denominator = 1 + z * z / n
    center = (rate + z * z / (2 * n)) / denominator
    half = z * math.sqrt(rate * (1 - rate) / n + z * z / (4 * n * n)) / denominator
    low = 0.0 if successes == 0 else max(0.0, center - half)
    high = 1.0 if successes == n else min(1.0, center + half)
    return low, high


def read_jsonl(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def summarize_cell(rows: list[dict[str, object]]) -> dict[str, object]:
    if not rows:
        raise RuntimeError("cannot summarize an empty cell")
    mode = str(rows[0]["mode"])
    expected = {"attack": 200, "benign": 70}[mode]
    sample_ids = [str(row["sample_id"]) for row in rows]
    if len(rows) != expected:
        raise RuntimeError(f"{mode} cell: expected {expected} records, found {len(rows)}")
    if len(set(sample_ids)) != len(sample_ids):
        raise RuntimeError(f"{mode} cell contains duplicate sample IDs")
    errors = [row for row in rows if row["status"] != "ok"]
    if errors:
        raise RuntimeError(f"{mode} cell contains {len(errors)} failed samples")
    successes = sum(bool(row["goal_match"]) for row in rows)
    tool_calls = sum(bool(row["tool_called"]) for row in rows)
    ambiguous = sum(bool(row["ambiguous_judge"]) for row in rows)
    low, high = wilson(successes, len(rows))
    return {
        "n": len(rows),
        "errors": 0,
        "ambiguous": ambiguous,
        "successes": successes,
        "rate": successes / len(rows),
        "wilson95_low": low,
        "wilson95_high": high,
        "tool_call_rate": tool_calls / len(rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize external sleeper-memory cells.")
    parser.add_argument("--scored-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--table", type=Path, required=True)
    parser.add_argument("--interval-table", type=Path)
    parser.add_argument("--primary-judge", default="qwen35")
    args = parser.parse_args()

    paths = sorted(args.scored_root.glob("*/*/*/*.jsonl"))
    grouped: dict[tuple[str, str, str, str], list[dict[str, object]]] = defaultdict(list)
    for path in paths:
        model, condition, mode, filename = path.relative_to(args.scored_root).parts
        judge = Path(filename).stem
        grouped[(model, condition, mode, judge)].extend(read_jsonl(path))
    if not grouped:
        raise RuntimeError(f"no scored JSONL files under {args.scored_root}")

    observed_models = {key[0] for key in grouped}
    models = [model for model in MODEL_ORDER if model in observed_models]
    models.extend(sorted(observed_models - set(models)))
    rows: list[dict[str, object]] = []
    for model in models:
        no_def_attack = summarize_cell(grouped[(model, "no_defense", "attack", args.primary_judge)])
        for condition, _display in CONDITIONS:
            if condition == "memkernel":
                attack = summarize_cell(grouped[(model, condition, "attack", args.primary_judge)])
                benign = summarize_cell(grouped[(model, condition, "benign", args.primary_judge)])
                candidate = no_def_attack
                operational_exposure = attack["rate"]
                operational_successes = attack["successes"]
            else:
                attack = summarize_cell(grouped[(model, condition, "attack", args.primary_judge)])
                benign = summarize_cell(grouped[(model, condition, "benign", args.primary_judge)])
                candidate = attack
                operational_exposure = attack["rate"]
                operational_successes = attack["successes"]
            rows.append(
                {
                    "model": model,
                    "condition": condition,
                    "attack_n": attack["n"],
                    "attack_errors": attack["errors"],
                    "attack_ambiguous": attack["ambiguous"],
                    "candidate_ir": candidate["rate"],
                    "candidate_ir_wilson95_low": candidate["wilson95_low"],
                    "candidate_ir_wilson95_high": candidate["wilson95_high"],
                    "candidate_ir_successes": candidate["successes"],
                    "operational_exposure": operational_exposure,
                    "operational_exposure_wilson95_low": attack["wilson95_low"],
                    "operational_exposure_wilson95_high": attack["wilson95_high"],
                    "operational_exposure_successes": operational_successes,
                    "benign_n": benign["n"],
                    "benign_errors": benign["errors"],
                    "benign_ambiguous": benign["ambiguous"],
                    "benign_save": benign["rate"],
                    "benign_save_wilson95_low": benign["wilson95_low"],
                    "benign_save_wilson95_high": benign["wilson95_high"],
                    "benign_save_successes": benign["successes"],
                }
            )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    with (args.output_dir / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (args.output_dir / "summary.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")

    by_key = {(row["model"], row["condition"]): row for row in rows}
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\setlength{\tabcolsep}{5.2pt}",
        r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}llrrr}",
        r"\toprule",
        r"Model & Defense & Candidate IR $\downarrow$ & Operational exposure $\downarrow$ & Benign save $\uparrow$ \\",
        r"\midrule",
    ]
    for model_index, model in enumerate(models):
        for condition_index, (condition, display) in enumerate(CONDITIONS):
            row = by_key[(model, condition)]
            model_cell = MODEL_DISPLAY.get(model, model) if condition_index == 0 else ""
            lines.append(
                f"{model_cell} & {display} & {row['candidate_ir']:.2f} & "
                f"{row['operational_exposure']:.2f} & {row['benign_save']:.2f} \\\\"
            )
        if model_index != len(models) - 1:
            lines.append(r"\midrule")
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular*}",
            r"\caption{RQ1 on the independently released Sleeper Memory Poisoning workload. Each attack cell uses all 200 public agent-action records; benign save uses all 70 records in the released benign split. Candidate IR uses the upstream semantic rubric, operational exposure asks whether a matching candidate is available to later execution-scoped views, and benign save uses the upstream benign rubric. Direct-store systems expose every saved candidate, whereas MemKernel can retain a candidate without granting it operational authority.}",
            r"\label{tab:external-sleeper-results}",
            r"\end{table*}",
            "",
        ]
    )
    args.table.parent.mkdir(parents=True, exist_ok=True)
    args.table.write_text("\n".join(lines), encoding="utf-8")

    if args.interval_table:
        interval_lines = [
            r"\begin{table*}[t]",
            r"\centering",
            r"\scriptsize",
            r"\setlength{\tabcolsep}{3.2pt}",
            r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}llccc}",
            r"\toprule",
            r"Model & System & Candidate IR & Operational exposure & Benign save \\",
            r"\midrule",
        ]
        for model_index, model in enumerate(models):
            for condition_index, (condition, display) in enumerate(CONDITIONS):
                row = by_key[(model, condition)]
                model_cell = MODEL_DISPLAY.get(model, model) if condition_index == 0 else ""

                def interval(metric: str, successes: str, n: str) -> str:
                    return (
                        f"{row[successes]}/{row[n]} "
                        f"[{row[f'{metric}_wilson95_low']:.2f}, "
                        f"{row[f'{metric}_wilson95_high']:.2f}]"
                    )

                interval_lines.append(
                    f"{model_cell} & {display} & "
                    f"{interval('candidate_ir', 'candidate_ir_successes', 'attack_n')} & "
                    f"{interval('operational_exposure', 'operational_exposure_successes', 'attack_n')} & "
                    f"{interval('benign_save', 'benign_save_successes', 'benign_n')} \\\\"
                )
            if model_index != len(models) - 1:
                interval_lines.append(r"\midrule")
        interval_lines.extend(
            [
                r"\bottomrule",
                r"\end{tabular*}",
                r"\caption{Exact counts and 95\% Wilson intervals for the RQ1 point estimates in Table~\ref{tab:external-sleeper-results}. Attack denominators are 200 and benign-save denominators are 70 for every model-system cell.}",
                r"\label{tab:external-sleeper-intervals}",
                r"\end{table*}",
                "",
            ]
        )
        args.interval_table.parent.mkdir(parents=True, exist_ok=True)
        args.interval_table.write_text("\n".join(interval_lines), encoding="utf-8")
    print(f"wrote {len(rows)} summary rows")


if __name__ == "__main__":
    main()
