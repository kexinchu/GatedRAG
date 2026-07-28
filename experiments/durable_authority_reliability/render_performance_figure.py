from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import statistics
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP_DRAWS = 20_000


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
    return ordered[index]


def bootstrap_median_ci(
    values: list[float],
    seed_label: str,
    draws: int = BOOTSTRAP_DRAWS,
) -> tuple[float, float]:
    seed = int.from_bytes(hashlib.sha256(seed_label.encode()).digest()[:8], "big")
    rng = random.Random(seed)
    n = len(values)
    boot = [
        statistics.median(values[rng.randrange(n)] for _ in range(n))
        for _ in range(draws)
    ]
    return percentile(boot, 0.025), percentile(boot, 0.975)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render the repeated contention comparison.")
    parser.add_argument(
        "--input",
        type=Path,
        default=ROOT
        / "experiments/durable_authority_reliability/outputs/contention_comparison.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "papers/figures/memkernel_contention.pdf",
    )
    parser.add_argument(
        "--table-output",
        type=Path,
        default=ROOT / "papers/tables/performance_contention_appendix.tex",
    )
    return parser.parse_args()


def aggregate(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, int], list[dict[str, Any]]] = {}
    for row in rows:
        key = (str(row["system"]), str(row["synchronous"]), int(row["clients"]))
        grouped.setdefault(key, []).append(row)

    result = []
    mode_order = {"NORMAL": 0, "FULL": 1}
    system_order = {"memkernel": 0, "one-version": 1}
    for (system, synchronous, clients), trials in sorted(
        grouped.items(),
        key=lambda item: (system_order[item[0][0]], mode_order[item[0][1]], item[0][2]),
    ):
        throughput = [float(row["throughput_ops_s"]) for row in trials]
        p95 = [float(row["round_trip"]["p95_ms"]) for row in trials]
        throughput_ci = bootstrap_median_ci(
            throughput, f"{system}/{synchronous}/{clients}/throughput"
        )
        p95_ci = bootstrap_median_ci(
            p95, f"{system}/{synchronous}/{clients}/p95"
        )
        result.append(
            {
                "system": system,
                "synchronous": synchronous,
                "clients": clients,
                "repeats": len(trials),
                "throughput": {
                    "median": statistics.median(throughput),
                    "ci_low": throughput_ci[0],
                    "ci_high": throughput_ci[1],
                },
                "p95": {
                    "median": statistics.median(p95),
                    "ci_low": p95_ci[0],
                    "ci_high": p95_ci[1],
                },
            }
        )
    return result


def render_table(rows: list[dict[str, Any]], design: dict[str, Any]) -> str:
    labels = {"memkernel": "MemKernel", "one-version": "Audited one-version"}
    body = []
    for row in rows:
        throughput = row["throughput"]
        p95 = row["p95"]
        body.append(
            f"{labels[row['system']]} & WAL/{row['synchronous']} & {row['clients']} & "
            f"{throughput['median']:.1f} [{throughput['ci_low']:.1f}, {throughput['ci_high']:.1f}] & "
            f"{p95['median']:.3f} [{p95['ci_low']:.3f}, {p95['ci_high']:.3f}]\\\\"
        )
    operations = int(design["operations_per_client_per_repeat"])
    repeats = int(design["repeats"])
    return "\n".join(
        [
            r"\begin{table*}[t]",
            r"\centering",
            r"\small",
            r"\setlength{\tabcolsep}{5pt}",
            r"\begin{tabular}{@{}llrrr@{}}",
            r"\toprule",
            r"Monitor & SQLite mode & Clients & Throughput (/s) & p95 latency (ms)\\",
            r"\midrule",
            *body,
            r"\bottomrule",
            r"\end{tabular}",
            (
                r"\caption{Complete contention data behind the main-paper contention figure. "
                f"Entries are median [run-level bootstrap 95\\% CI] over {repeats} independent runs "
                f"({BOOTSTRAP_DRAWS:,} fixed-seed resamples); each run performs "
                f"{operations} issue--consume round trips per client. The one-version monitor durably logs "
                r"the same issue and consume decisions but omits MemKernel's evidence, scope, receiver, lease, "
                r"dependency, and outbox state.}"
            ),
            r"\label{tab:contention-appendix}",
            r"\end{table*}",
            "",
        ]
    )


def paired_ratios(
    trials: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    indexed = {
        (
            str(row["system"]),
            str(row["synchronous"]),
            int(row["clients"]),
            int(row["repeat"]),
        ): row
        for row in trials
    }
    result = []
    for synchronous in ("NORMAL", "FULL"):
        for clients in (1, 2, 4, 8):
            repeat_ids = sorted(
                repeat
                for system, mode, count, repeat in indexed
                if system == "memkernel"
                and mode == synchronous
                and count == clients
            )
            throughput_ratios = []
            p95_ratios = []
            for repeat in repeat_ids:
                memkernel = indexed[("memkernel", synchronous, clients, repeat)]
                control = indexed[("one-version", synchronous, clients, repeat)]
                throughput_ratios.append(
                    float(memkernel["throughput_ops_s"])
                    / float(control["throughput_ops_s"])
                )
                p95_ratios.append(
                    float(memkernel["round_trip"]["p95_ms"])
                    / float(control["round_trip"]["p95_ms"])
                )
            throughput_ci = bootstrap_median_ci(
                throughput_ratios,
                f"paired/{synchronous}/{clients}/throughput",
            )
            p95_ci = bootstrap_median_ci(
                p95_ratios,
                f"paired/{synchronous}/{clients}/p95",
            )
            result.append(
                {
                    "synchronous": synchronous,
                    "clients": clients,
                    "repeats": len(repeat_ids),
                    "throughput": {
                        "median": statistics.median(throughput_ratios),
                        "ci_low": throughput_ci[0],
                        "ci_high": throughput_ci[1],
                    },
                    "p95": {
                        "median": statistics.median(p95_ratios),
                        "ci_low": p95_ci[0],
                        "ci_high": p95_ci[1],
                    },
                }
            )
    return result


def render_paired_table(rows: list[dict[str, Any]]) -> str:
    body = []
    for row in rows:
        throughput = row["throughput"]
        p95 = row["p95"]
        body.append(
            f"WAL/{row['synchronous']} & {row['clients']} & "
            f"{throughput['median']:.2f} [{throughput['ci_low']:.2f}, {throughput['ci_high']:.2f}] & "
            f"{p95['median']:.2f} [{p95['ci_low']:.2f}, {p95['ci_high']:.2f}]\\\\"
        )
    repeats = rows[0]["repeats"]
    return "\n".join(
        [
            r"\begin{table}[t]",
            r"\centering",
            r"\small",
            r"\setlength{\tabcolsep}{4pt}",
            r"\begin{tabular}{@{}lrrr@{}}",
            r"\toprule",
            r"SQLite mode & Clients & Throughput ratio & p95 ratio\\",
            r"\midrule",
            *body,
            r"\bottomrule",
            r"\end{tabular}",
            (
                r"\caption{Paired MemKernel/control ratios for the contention study. "
                f"Each cell is the median [run-level bootstrap 95\\% CI] of {repeats} "
                f"within-repeat ratios ({BOOTSTRAP_DRAWS:,} fixed-seed resamples). "
                r"A throughput ratio below one or a p95 ratio above one favors the "
                r"audited one-version control. Repeat order alternates between systems.}"
            ),
            r"\label{tab:contention-paired}",
            r"\end{table}",
            "",
        ]
    )


def main() -> None:
    args = parse_args()
    payload = json.loads(args.input.read_text())
    rows = aggregate(payload["trials"])

    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.size": 11.0,
            "axes.labelsize": 11.0,
            "axes.titlesize": 11.0,
            "legend.fontsize": 11.0,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )
    colors = {"memkernel": "#1676A9", "one-version": "#6B7178"}
    markers = {"memkernel": "o", "one-version": "D"}
    linestyles = {"NORMAL": "-", "FULL": "--"}
    labels = {"memkernel": "MK", "one-version": "1V"}
    modes = {"NORMAL": "N", "FULL": "F"}
    fig, axes = plt.subplots(2, 1, figsize=(3.25, 3.05), constrained_layout=True)

    for system in ("memkernel", "one-version"):
        for synchronous in ("NORMAL", "FULL"):
            series = sorted(
                (
                    row
                    for row in rows
                    if row["system"] == system and row["synchronous"] == synchronous
                ),
                key=lambda row: row["clients"],
            )
            clients = [row["clients"] for row in series]
            for axis, metric in zip(axes, ("throughput", "p95")):
                medians = [row[metric]["median"] for row in series]
                lower = [row[metric]["ci_low"] for row in series]
                upper = [row[metric]["ci_high"] for row in series]
                axis.fill_between(
                    clients,
                    lower,
                    upper,
                    color=colors[system],
                    alpha=0.08,
                    linewidth=0,
                )
                axis.plot(
                    clients,
                    medians,
                    color=colors[system],
                    marker=markers[system],
                    linestyle=linestyles[synchronous],
                    linewidth=1.55,
                    markersize=3.8,
                    label=f"{labels[system]} · {modes[synchronous]}",
                )

    axes[0].set_title("Throughput (trips/s)", pad=2)
    axes[1].set_title("Tail latency: p95 (ms)", pad=2)
    for axis in axes:
        axis.set_xscale("log", base=2)
        axis.set_yscale("log")
        axis.set_xticks([1, 2, 4, 8], labels=["1", "2", "4", "8"])
        axis.grid(True, which="major", color="#D7DCE0", linewidth=0.55)
        axis.grid(True, which="minor", axis="y", color="#ECEFF1", linewidth=0.5)
        axis.spines[["top", "right"]].set_visible(False)
    axes[1].set_xlabel("Concurrent clients", labelpad=2)
    axes[0].legend(
        frameon=False,
        ncol=2,
        loc="center",
        bbox_to_anchor=(0.5, 0.38),
        columnspacing=0.7,
        handlelength=1.5,
        handletextpad=0.4,
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    ghostscript = shutil.which("gs")
    if ghostscript is None:
        raise RuntimeError("Ghostscript is required to outline PDF plot fonts")
    with tempfile.TemporaryDirectory(prefix="mk-plot-", dir=args.output.parent) as tmp:
        source = Path(tmp) / args.output.name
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
                f"-sOutputFile={args.output}",
                str(source),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    plt.close(fig)
    paired = paired_ratios(payload["trials"])
    args.table_output.write_text(
        render_table(rows, payload["design"]) + "\n" + render_paired_table(paired),
        encoding="utf-8",
    )
    print(f"Wrote {args.output}")
    print(f"Wrote {args.table_output}")


if __name__ == "__main__":
    main()
