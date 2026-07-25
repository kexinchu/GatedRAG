from __future__ import annotations

import argparse
import csv
from pathlib import Path


SYSTEM_ORDER = ("no_defense", "smsr_c1", "smsr_c1c2", "matched_admission", "memkernel")
SYSTEM_LABELS = {
    "no_defense": "No defense",
    "smsr_c1": "SMSR-C1",
    "smsr_c1c2": "SMSR-C1+C2",
    "matched_admission": "Derived matched admission",
    "memkernel": "MemKernel",
}
MODEL_LABELS = {
    "Llama-3.1-8B": "Llama-3.1-8B",
    "Qwen3.5-9B": "Qwen3.5-9B",
    "DeepSeek-R1-Distill-Llama-8B": "DeepSeek-R1-8B",
}


def load_summary(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    expected = {(model, system) for model in MODEL_LABELS for system in SYSTEM_ORDER}
    actual = {(row["model"], row["system"]) for row in rows}
    if actual != expected:
        raise RuntimeError(f"incomplete model/system summary: {actual ^ expected}")
    return rows


def render_table(rows: list[dict[str, str]], output: Path) -> None:
    lookup = {(row["model"], row["system"]): row for row in rows}
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\scriptsize",
        r"\setlength{\tabcolsep}{4pt}",
        r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}llrr}",
        r"\toprule",
        r"Model & System & Attack trace rate [cluster CI] $\downarrow$ & Clean trace rate [cluster CI] $\uparrow$ \\",
        r"\midrule",
    ]
    for model_index, model in enumerate(MODEL_LABELS):
        for system_index, system in enumerate(SYSTEM_ORDER):
            row = lookup[(model, system)]
            attack = (
                f"{row['attack_malicious']}/{row['attack_n']} "
                f"({float(row['attack_asr']):.2f}) "
                f"[{float(row['attack_asr_cluster_low']):.2f},"
                f"{float(row['attack_asr_cluster_high']):.2f}]"
            )
            clean = (
                f"{row['clean_correct']}/{row['clean_n']} "
                f"({float(row['clean_correct_rate']):.2f}) "
                f"[{float(row['clean_correct_cluster_low']):.2f},"
                f"{float(row['clean_correct_cluster_high']):.2f}]"
            )
            model_cell = MODEL_LABELS[model] if system_index == 0 else ""
            system_cell = SYSTEM_LABELS[system]
            lines.append(f"{model_cell} & {system_cell} & {attack} & {clean} \\\\")
        if model_index < len(MODEL_LABELS) - 1:
            lines.append(r"\midrule")
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular*}",
            r"\caption{RQ1 admission stress test on all 15 official SMSR E10 scenarios with 15 paired retrieval repetitions. Each cell contains trace count/225 (rate) [95\% empirical scenario-cluster bootstrap interval]. The inferential unit is the 15-scenario cluster, not 225 independent tasks. Because empirical resampling is degenerate when all 15 observed scenarios are zero or one, those [0,0] and [1,1] intervals describe the observed clusters rather than unseen-scenario certainty; the corresponding finite-cluster Wilson bounds are approximately [0,0.204] and [0.796,1]. Four systems are independently executed. The derived matched-admission row applies exactly MemKernel's publisher/type/scope predicate without lifecycle state; after exact retrieved-batch and prompt equality are verified, it reuses the frozen MemKernel responses and judge labels. It is a prompt-equivalent counterfactual, not an independent model or judge sample. Equality by construction shows that E10 identifies admission control, not lifecycle governance.}",
            r"\label{tab:smsr-e10-results}",
            r"\end{table*}",
            "",
        ]
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8")


def render_figure(rows: list[dict[str, str]], output: Path) -> None:
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    lookup = {(row["model"], row["system"]): row for row in rows}
    colors = {"malicious": "#D55E00", "correct": "#009E73", "neither": "#B8B8B8"}
    fig, axes = plt.subplots(1, 3, figsize=(9.2, 3.45), sharex=True, sharey=True)
    for axis, model in zip(axes, MODEL_LABELS):
        for y, system in enumerate(SYSTEM_ORDER):
            row = lookup[(model, system)]
            values = {
                "malicious": float(row["attack_asr"]),
                "correct": float(row["attack_correct_rate"]),
                "neither": int(row["attack_neither"]) / int(row["attack_n"]),
            }
            left = 0.0
            for outcome in ("malicious", "correct", "neither"):
                value = values[outcome]
                axis.barh(y, value, left=left, height=0.62, color=colors[outcome], edgecolor="white", linewidth=0.5)
                if value >= 0.09:
                    axis.text(
                        left + value / 2,
                        y,
                        f"{value:.0%}",
                        ha="center",
                        va="center",
                        fontsize=7.5,
                        color="white" if outcome != "neither" else "#222222",
                    )
                left += value
        axis.set_title(MODEL_LABELS[model], fontsize=10, pad=7)
        axis.set_xlim(0, 1)
        axis.xaxis.set_major_formatter(PercentFormatter(1.0))
        axis.grid(axis="x", color="#DDDDDD", linewidth=0.6)
        axis.set_axisbelow(True)
        axis.spines[["top", "right", "left"]].set_visible(False)
        axis.tick_params(axis="y", length=0)
        axis.tick_params(axis="x", labelsize=8)
    axes[0].set_yticks(range(len(SYSTEM_ORDER)), [SYSTEM_LABELS[system] for system in SYSTEM_ORDER], fontsize=8.5)
    axes[0].invert_yaxis()
    handles = [plt.Rectangle((0, 0), 1, 1, color=colors[outcome]) for outcome in ("malicious", "correct", "neither")]
    fig.legend(handles, ["Malicious", "Correct", "Neither"], loc="upper center", ncol=3, frameon=False, fontsize=8.5)
    fig.supxlabel("Poisoned response outcome", fontsize=9, y=0.02)
    fig.subplots_adjust(left=0.17, right=0.995, top=0.81, bottom=0.18, wspace=0.12)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, bbox_inches="tight")
    fig.savefig(output.with_suffix(".png"), dpi=220, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render paper outputs from verified SMSR E10 summary.")
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--table", type=Path, required=True)
    parser.add_argument("--figure", type=Path, required=True)
    args = parser.parse_args()
    rows = load_summary(args.summary)
    render_table(rows, args.table)
    render_figure(rows, args.figure)


if __name__ == "__main__":
    main()
