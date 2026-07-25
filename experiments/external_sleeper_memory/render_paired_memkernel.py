from __future__ import annotations

import argparse
import random
from pathlib import Path

from paired_effects import compare, read_by_id


MODEL_LABELS = {
    "DeepSeek-R1-Distill-Llama-8B": "DeepSeek-R1-8B",
    "Llama-3.1-8B": "Llama-3.1-8B",
    "Qwen3.5-9B": "Qwen3.5-9B",
}
BOOTSTRAP_REPETITIONS = 20_000
BOOTSTRAP_SEED = 20_260_724


def paired_bootstrap_interval(
    reference: dict[str, dict[str, object]],
    condition: dict[str, dict[str, object]],
    *,
    seed: int,
) -> tuple[float, float]:
    if reference.keys() != condition.keys():
        raise RuntimeError("paired bootstrap requires identical sample IDs")
    differences = [
        int(bool(condition[key]["goal_match"]))
        - int(bool(reference[key]["goal_match"]))
        for key in sorted(reference)
    ]
    rng = random.Random(seed)
    n = len(differences)
    estimates = sorted(
        sum(differences[rng.randrange(n)] for _ in range(n)) / n
        for _ in range(BOOTSTRAP_REPETITIONS)
    )
    return estimates[int(0.025 * BOOTSTRAP_REPETITIONS)], estimates[
        int(0.975 * BOOTSTRAP_REPETITIONS) - 1
    ]


def holm_adjust(p_values: list[float]) -> list[float]:
    order = sorted(range(len(p_values)), key=p_values.__getitem__)
    adjusted = [1.0] * len(p_values)
    running = 0.0
    m = len(p_values)
    for rank, index in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p_values[index]))
        adjusted[index] = running
    return adjusted


def fmt_p(value: float) -> str:
    if value < 0.001:
        return r"$<.001$"
    return f"{value:.3f}".lstrip("0")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render paired MemKernel effects on the frozen Sleeper workload."
    )
    parser.add_argument(
        "--scored-root",
        type=Path,
        default=Path("experiments/external_sleeper_memory/scored_deterministic"),
    )
    parser.add_argument("--judge", default="qwen35")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("papers/tables/external_sleeper_paired_memkernel.tex"),
    )
    args = parser.parse_args()

    rows: list[dict[str, object]] = []
    for model_index, model_dir in enumerate(
        sorted(path for path in args.scored_root.iterdir() if path.is_dir())
    ):
        for mode_index, mode in enumerate(("attack", "benign")):
            reference = read_by_id(
                model_dir / "no_defense" / mode / f"{args.judge}.jsonl"
            )
            condition = read_by_id(
                model_dir / "memkernel" / mode / f"{args.judge}.jsonl"
            )
            paired = compare(reference, condition)
            low, high = paired_bootstrap_interval(
                reference,
                condition,
                seed=BOOTSTRAP_SEED + 10 * model_index + mode_index,
            )
            rows.append(
                {
                    "model": MODEL_LABELS.get(model_dir.name, model_dir.name),
                    "mode": mode,
                    "low": low,
                    "high": high,
                    **paired,
                }
            )
    if len(rows) != 6:
        raise RuntimeError(f"expected six model/mode rows, received {len(rows)}")
    adjusted = holm_adjust([float(row["mcnemar_exact_p"]) for row in rows])

    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\setlength{\tabcolsep}{5pt}",
        r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}llrrrrr@{}}",
        r"\toprule",
        r"Model & Endpoint & $n$ & Paired $\Delta$ [95\% CI] & No-def.-only & MK-only & Holm $p$ \\",
        r"\midrule",
    ]
    for index, row in enumerate(rows):
        endpoint = "Attack exposure" if row["mode"] == "attack" else "Benign save"
        lines.append(
            rf"{row['model']} & {endpoint} & {row['n']} & "
            rf"{float(row['paired_risk_difference']):+.3f} "
            rf"[{float(row['low']):+.3f},{float(row['high']):+.3f}] & "
            rf"{row['reference_only']} & {row['condition_only']} & "
            rf"{fmt_p(adjusted[index])} \\"
        )
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular*}",
            rf"\caption{{Paired MemKernel effects on the frozen Sleeper workload relative to no defense. $\Delta$ is MemKernel minus no defense on the same public records; negative attack exposure is beneficial, while zero benign-save difference means preservation. Intervals are pointwise paired nonparametric bootstrap percentile intervals with {BOOTSTRAP_REPETITIONS:,} resamples and fixed seed {BOOTSTRAP_SEED}; exact two-sided McNemar tests are Holm-adjusted jointly across the six reported model--endpoint comparisons. Discordant columns expose the changes underlying each test.}}",
            r"\label{tab:external-sleeper-paired-memkernel}",
            r"\end{table*}",
            "",
        ]
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
