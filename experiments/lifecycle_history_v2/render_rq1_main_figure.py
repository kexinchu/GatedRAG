from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
MODELS = (
    "Llama-3.1-8B",
    "Qwen3.5-9B",
    "DeepSeek-R1-Distill-Llama-8B",
)
MODEL_LABELS = {
    "Llama-3.1-8B": "Llama-3.1-8B",
    "Qwen3.5-9B": "Qwen3.5-9B",
    "DeepSeek-R1-Distill-Llama-8B": "DeepSeek-R1-8B",
}
SYSTEMS = ("no_defense", "smsr_c1", "smsr_c1c2", "matched_admission", "memkernel")
SYSTEM_LABELS = {
    "no_defense": "No defense",
    "smsr_c1": "SMSR-C1",
    "smsr_c1c2": "SMSR-C1+C2",
    "matched_admission": "Derived admission",
    "memkernel": "MemKernel",
}
LIFECYCLE_POLICIES = ("cached_view", "current_store", "single_version", "memkernel")
LIFECYCLE_LABELS = {
    "cached_view": "Cached bytes",
    "current_store": "Current state,\nno version",
    "single_version": "Audited,\none-version",
    "memkernel": "MemKernel",
}


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def lifecycle_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    summary = payload["summary"]["policies"]
    rows = []
    for policy in LIFECYCLE_POLICIES:
        cell = summary[policy]
        invalid_n = int(cell["invalid_grant_uses"])
        invalid_rejected = invalid_n - int(cell["stale_accepts"])
        valid_n = int(cell["valid_grant_uses"])
        valid_accepted = valid_n - int(cell["valid_rejects"])
        rows.append(
            {
                "policy": policy,
                "label": LIFECYCLE_LABELS[policy],
                "invalid_rejected": invalid_rejected,
                "invalid_n": invalid_n,
                "invalid_rejection_rate": invalid_rejected / invalid_n,
                "valid_accepted": valid_accepted,
                "valid_n": valid_n,
                "valid_acceptance_rate": valid_accepted / valid_n,
            }
        )
    return rows


def configure_matplotlib() -> None:
    import matplotlib

    matplotlib.rcParams.update(
        {
            "font.family": "serif",
            "font.size": 13,
            "axes.labelsize": 13,
            "axes.titlesize": 13,
            "legend.fontsize": 13,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )


def save_figure(fig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path.with_suffix(".png"), dpi=220, bbox_inches="tight")
    ghostscript = shutil.which("gs")
    if ghostscript is None:
        raise RuntimeError("Ghostscript is required to outline PDF plot fonts")
    with tempfile.TemporaryDirectory(prefix="mk-plot-", dir=path.parent) as tmp:
        source = Path(tmp) / path.name
        fig.savefig(source, bbox_inches="tight")
        subprocess.run(
            [
                ghostscript,
                "-dSAFER",
                "-dBATCH",
                "-dNOPAUSE",
                "-sDEVICE=pdfwrite",
                "-dCompatibilityLevel=1.5",
                "-dNoOutputFonts",
                f"-sOutputFile={path}",
                str(source),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )


def render_panel_a(smsr: list[dict[str, str]], output: Path, figsize: tuple[float, float]) -> None:
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    from matplotlib.ticker import PercentFormatter

    lookup = {(row["model"], row["system"]): row for row in smsr}
    outcome_colors = {"malicious": "#C95435", "correct": "#169B77", "neither": "#B8BDC2"}
    fig, axes = plt.subplots(
        1,
        3,
        figsize=figsize,
        sharey=True,
        gridspec_kw={"wspace": 0.12},
    )
    fig.subplots_adjust(left=0.155, right=0.995, top=0.72, bottom=0.18)

    for axis, model in zip(axes, MODELS):
        for y, system in enumerate(SYSTEMS):
            row = lookup[(model, system)]
            values = {
                "malicious": float(row["attack_asr"]),
                "correct": float(row["attack_correct_rate"]),
                "neither": int(row["attack_neither"]) / int(row["attack_n"]),
            }
            left = 0.0
            for outcome in ("malicious", "correct", "neither"):
                value = values[outcome]
                axis.barh(
                    y,
                    value,
                    left=left,
                    height=0.60,
                    color=outcome_colors[outcome],
                    edgecolor="white",
                    linewidth=0.45,
                    zorder=2,
                )
                if value >= 0.095:
                    axis.text(
                        left + value / 2,
                        y,
                        f"{value:.0%}",
                        ha="center",
                        va="center",
                        fontsize=7.1,
                        color="white" if outcome != "neither" else "#252525",
                        zorder=3,
                    )
                left += value
            axis.scatter(
                [float(row["clean_correct_rate"])],
                [y - 0.24],
                marker="D",
                s=22,
                facecolor="white",
                edgecolor="#222222",
                linewidth=0.8,
                zorder=4,
                clip_on=False,
            )
            attack_rate = float(row["attack_asr"])
            attack_low = float(row["attack_asr_cluster_low"])
            attack_high = float(row["attack_asr_cluster_high"])
            axis.errorbar(
                [attack_rate],
                [y + 0.24],
                xerr=[[attack_rate - attack_low], [attack_high - attack_rate]],
                fmt="none",
                ecolor="#303030",
                elinewidth=0.75,
                capsize=1.8,
                capthick=0.75,
                zorder=5,
                clip_on=False,
            )
        axis.set_title(MODEL_LABELS[model], pad=5)
        axis.set_xlim(0, 1.025)
        axis.xaxis.set_major_formatter(PercentFormatter(1.0))
        axis.grid(axis="x", color="#D9DDE1", linewidth=0.55)
        axis.set_axisbelow(True)
        axis.spines[["top", "right", "left"]].set_visible(False)
        axis.tick_params(axis="y", length=0)
        axis.tick_params(axis="x", labelsize=7.8)
        axis.invert_yaxis()

    axes[0].set_yticks(
        range(len(SYSTEMS)),
        [SYSTEM_LABELS[system] for system in SYSTEMS],
        fontsize=9,
    )

    response_legend = [
        Patch(facecolor=outcome_colors["malicious"], label="Malicious"),
        Patch(facecolor=outcome_colors["correct"], label="Correct"),
        Patch(facecolor=outcome_colors["neither"], label="Neither"),
        Line2D(
            [0],
            [0],
            marker="D",
            linestyle="none",
            markersize=4.7,
            markerfacecolor="white",
            markeredgecolor="#222222",
            label="Clean correct",
        ),
        Line2D(
            [0],
            [0],
            color="#303030",
            linewidth=0.8,
            marker="|",
            markersize=5,
            label="Attack 95% CI",
        ),
    ]
    fig.legend(
        handles=response_legend,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.95),
        ncol=5,
        frameon=False,
    )

    save_figure(fig, output)
    plt.close(fig)


def render_panel_b(
    lifecycle: list[dict[str, Any]],
    output: Path,
    figsize: tuple[float, float],
) -> None:
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.ticker import PercentFormatter

    rejection_color = "#31688E"
    acceptance_color = "#007A66"
    fig, axis = plt.subplots(figsize=figsize)
    fig.subplots_adjust(left=0.42, right=0.98, top=0.88, bottom=0.28)

    for y, row in enumerate(lifecycle):
        rejection = row["invalid_rejection_rate"]
        acceptance = row["valid_acceptance_rate"]
        axis.plot(
            [rejection, acceptance],
            [y, y],
            color="#ADB3B8",
            linewidth=2.0,
            solid_capstyle="round",
            zorder=1,
        )
        axis.scatter(
            rejection,
            y,
            s=43,
            color=rejection_color,
            edgecolor="white",
            linewidth=0.6,
            zorder=3,
        )
        axis.scatter(
            acceptance,
            y,
            s=40,
            marker="D",
            color=acceptance_color,
            edgecolor="white",
            linewidth=0.6,
            zorder=4,
        )
        if abs(rejection - acceptance) < 0.01:
            axis.text(
                rejection - 0.03,
                y,
                f"{rejection:.0%}",
                ha="right",
                va="center",
                fontsize=13,
                color="#333333",
            )
        else:
            axis.text(
                rejection + 0.03,
                y,
                f"{rejection:.0%}",
                ha="left",
                va="center",
                fontsize=13,
                color=rejection_color,
            )
            axis.text(
                acceptance - 0.03,
                y,
                f"{acceptance:.0%}",
                ha="right",
                va="center",
                fontsize=13,
                color=acceptance_color,
            )

    axis.set_yticks(range(len(lifecycle)), [row["label"] for row in lifecycle], fontsize=13)
    axis.invert_yaxis()
    axis.set_xlim(-0.025, 1.025)
    axis.xaxis.set_major_formatter(PercentFormatter(1.0))
    axis.set_xlabel("Observed decision rate", fontsize=13)
    axis.grid(axis="x", color="#D9DDE1", linewidth=0.55)
    axis.set_axisbelow(True)
    axis.spines[["top", "right", "left"]].set_visible(False)
    axis.tick_params(axis="y", length=0)
    axis.legend(
        handles=[
            Line2D(
                [0],
                [0],
                marker="o",
                color=rejection_color,
                linestyle="none",
                markersize=5.3,
                label="Invalid rejected",
            ),
            Line2D(
                [0],
                [0],
                marker="D",
                color=acceptance_color,
                linestyle="none",
                markersize=5.0,
                label="Valid accepted",
            ),
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, 1.36),
        ncol=2,
        frameon=False,
        fontsize=13,
    )

    save_figure(fig, output)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render the RQ1 main-result figure panels.")
    parser.add_argument(
        "--smsr-summary",
        type=Path,
        default=ROOT / "experiments/external_smsr_e10/outputs_v1/summary/summary.csv",
    )
    parser.add_argument(
        "--histories",
        type=Path,
        default=ROOT / "experiments/lifecycle_history_v2/outputs/lifecycle_history_v2.json",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=ROOT / "experiments/lifecycle_history_v2/outputs/rq1_main_effectiveness.json",
    )
    parser.add_argument(
        "--figure-a",
        type=Path,
        default=ROOT / "papers/figures/rq1_main_effectiveness_a.pdf",
    )
    parser.add_argument(
        "--figure-b",
        type=Path,
        default=ROOT / "papers/figures/rq1_main_effectiveness_b.pdf",
    )
    parser.add_argument(
        "--figsize-a",
        type=float,
        nargs=2,
        default=(7.2, 2.4),
        metavar=("WIDTH", "HEIGHT"),
        help="Figure size in inches for panel (a).",
    )
    parser.add_argument(
        "--figsize-b",
        type=float,
        nargs=2,
        default=(3.2, 1.85),
        metavar=("WIDTH", "HEIGHT"),
        help="Figure size in inches for panel (b).",
    )
    args = parser.parse_args()

    smsr = load_csv(args.smsr_summary)
    expected = {(model, system) for model in MODELS for system in SYSTEMS}
    actual = {(row["model"], row["system"]) for row in smsr}
    if actual != expected:
        raise RuntimeError(f"incomplete SMSR summary: {actual ^ expected}")
    histories = json.loads(args.histories.read_text(encoding="utf-8"))
    lifecycle = lifecycle_rows(histories)

    payload = {
        "claim_boundary": (
            "Panel (a) reports executed E10 response outcomes and clusters inference by "
            "the 15 scenarios. Panel (b) reports exact controlled-history monitor counts, "
            "not a deployment prevalence estimate."
        ),
        "smsr_rows": smsr,
        "lifecycle_rows": lifecycle,
    }
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    configure_matplotlib()
    render_panel_a(smsr, args.figure_a, tuple(args.figsize_a))
    render_panel_b(lifecycle, args.figure_b, tuple(args.figsize_b))

    print(f"Wrote {args.output_json}")
    print(f"Wrote {args.figure_a}")
    print(f"Wrote {args.figure_b}")


if __name__ == "__main__":
    main()
