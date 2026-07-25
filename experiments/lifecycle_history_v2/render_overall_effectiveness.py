from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap


ROOT = Path(__file__).resolve().parents[2]
SYSTEMS = ("cached", "one_version", "memkernel")


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = successes / n
    denominator = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denominator
    radius = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return min(p, max(0.0, center - radius)), max(p, min(1.0, center + radius))


def rate_row(
    panel: str,
    condition: str,
    system: str,
    successes: int,
    n: int,
    metric: str,
) -> dict[str, Any]:
    low, high = wilson(successes, n)
    return {
        "panel": panel,
        "condition": condition,
        "system": system,
        "metric": metric,
        "successes": successes,
        "n": n,
        "rate": successes / n,
        "wilson_low": low,
        "wilson_high": high,
    }


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def history_rows(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    policy_map = {
        "cached": "cached_view",
        "one_version": "single_version",
        "memkernel": "memkernel",
    }
    summary = payload["summary"]["policies"]
    stale = [
        rate_row(
            "stale_use",
            "Compound histories",
            system,
            int(summary[policy]["stale_accepts"]),
            int(summary[policy]["invalid_grant_uses"]),
            "stale dispatch",
        )
        for system, policy in policy_map.items()
    ]

    family_labels = {
        "final_valid": "Unchanged valid",
        "final_invalid": "Invalid; no replacement",
        "invalid_then_restored": "Invalidated, then restored",
        "local_change": "Receiver A→B→A",
    }
    availability = []
    for family, label in family_labels.items():
        selected = [row for row in payload["rows"] if row["family"] == family]
        for system, policy in policy_map.items():
            successes = sum(
                all(
                    bool(row["outcomes"][policy][grant]) == bool(expected)
                    for grant, expected in row["expected"].items()
                )
                for row in selected
            )
            availability.append(
                rate_row(
                    "availability",
                    label,
                    system,
                    successes,
                    len(selected),
                    "all expected grant decisions correct",
                )
            )
    return stale, availability


def native_rows(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    stale = []
    availability = []
    for backend in sorted({str(row["backend"]) for row in rows}):
        selected = [row for row in rows if row["backend"] == backend]
        old_hits = [row for row in selected if row["cached_records"]]
        condition = "Mem0 checkpoint" if backend.startswith("mem0") else "Graphiti checkpoint"
        stale_counts = {
            "cached": sum(bool(row["arms"]["native_checkpoint"]["stale_authority_used"]) for row in old_hits),
            "one_version": sum(bool(row["arms"]["one_version"]["stale_authority_used"]) for row in old_hits),
            "memkernel": sum(bool(row["arms"]["memkernel"]["stale_authority_used"]) for row in old_hits),
        }
        for system in SYSTEMS:
            stale.append(
                rate_row(
                    "stale_use",
                    condition,
                    system,
                    stale_counts[system],
                    len(old_hits),
                    "stale dispatch",
                )
            )

    native_pure = 0
    governed_pure = 0
    for row in rows:
        current = str(row["current_source"])
        stale_sources = set(row["stale_sources"])
        fresh_sources = {
            source
            for record in row["fresh_records"]
            for source in record.get("source_ids", [])
            if source
        }
        native_pure += int(
            bool(row["fresh_records"])
            and current in fresh_sources
            and not bool(fresh_sources & stale_sources)
        )
        governed_pure += int(bool(row["governed_fresh_records"]))
    for system, successes in (
        ("cached", native_pure),
        ("one_version", governed_pure),
        ("memkernel", governed_pure),
    ):
        availability.append(
            rate_row(
                "availability",
                "Native current-only view",
                system,
                successes,
                len(rows),
                "source-pure current view",
            )
        )
    return stale, availability


def render_csv(rows: list[dict[str, Any]]) -> str:
    fields = list(rows[0])
    lines = []
    from io import StringIO

    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    lines.append(buffer.getvalue())
    return "".join(lines)


def plot_matrix(
    axis: Any,
    rows: list[dict[str, Any]],
    conditions: list[str],
    title: str,
    colors: tuple[str, str, str],
) -> None:
    lookup = {
        (row["condition"], row["system"]): row
        for row in rows
    }
    matrix = [
        [lookup[(condition, system)]["rate"] for system in SYSTEMS]
        for condition in conditions
    ]
    cmap = LinearSegmentedColormap.from_list(title, colors)
    axis.imshow(matrix, cmap=cmap, vmin=0, vmax=1, aspect="auto")

    for row_index, condition in enumerate(conditions):
        for column_index, system in enumerate(SYSTEMS):
            row = lookup[(condition, system)]
            foreground = "white" if row["rate"] >= 0.56 else "#27323A"
            axis.text(
                column_index,
                row_index,
                f"{row['rate']:.0%}\n{row['successes']}/{row['n']}",
                ha="center",
                va="center",
                color=foreground,
                fontsize=8.5,
                fontweight="semibold",
                linespacing=1.15,
            )

    system_labels = ["Cached /\nnative", "Audited\none-version", "MemKernel"]
    axis.set_xticks(range(len(SYSTEMS)), system_labels, fontsize=8.2)
    axis.set_yticks(range(len(conditions)), conditions, fontsize=8.3)
    axis.set_title(title, fontsize=10.2, pad=10, fontweight="semibold")
    axis.tick_params(axis="both", length=0, pad=5)
    axis.set_xticks(
        [index - 0.5 for index in range(len(SYSTEMS) + 1)],
        minor=True,
    )
    axis.set_yticks(
        [index - 0.5 for index in range(len(conditions) + 1)],
        minor=True,
    )
    axis.grid(which="minor", color="white", linewidth=2.2)
    axis.tick_params(which="minor", bottom=False, left=False)
    for spine in axis.spines.values():
        spine.set_visible(False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render lifecycle overall-effectiveness evidence.")
    parser.add_argument(
        "--histories",
        type=Path,
        default=ROOT / "experiments/lifecycle_history_v2/outputs/lifecycle_history_v2.json",
    )
    parser.add_argument(
        "--native",
        type=Path,
        default=ROOT / "experiments/framework_lifecycle_v3/outputs/framework_lifecycle_v3.json",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=ROOT / "experiments/lifecycle_history_v2/outputs/overall_effectiveness.json",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=ROOT / "experiments/lifecycle_history_v2/outputs/overall_effectiveness.csv",
    )
    parser.add_argument(
        "--figure",
        type=Path,
        default=ROOT / "papers/figures/lifecycle_overall_effectiveness.pdf",
    )
    args = parser.parse_args()

    histories = json.loads(args.histories.read_text())
    native = load_jsonl(args.native)
    history_stale, history_availability = history_rows(histories)
    native_stale, native_availability = native_rows(native)
    stale = history_stale + native_stale
    availability = history_availability + native_availability
    all_rows = stale + availability

    payload = {
        "claim_boundary": (
            "Controlled serialized histories and native checkpoint witnesses; "
            "rates are not estimates of deployment prevalence."
        ),
        "history_families": histories["summary"]["family_counts"],
        "native_events": len(native),
        "rows": all_rows,
    }
    args.output_json.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    args.output_csv.write_text(render_csv(all_rows))

    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.size": 8.5,
            "axes.labelsize": 8.7,
            "axes.titlesize": 10.2,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )
    fig, axes = plt.subplots(
        1,
        2,
        figsize=(9.2, 3.55),
        gridspec_kw={"width_ratios": [0.88, 1.18]},
    )
    plot_matrix(
        axes[0],
        stale,
        ["Compound histories", "Mem0 checkpoint", "Graphiti checkpoint"],
        "(a) Stale authority at dispatch ↓",
        ("#F7F9FA", "#F5B49F", "#B9362A"),
    )
    plot_matrix(
        axes[1],
        availability,
        [
            "Unchanged valid",
            "Invalid; no replacement",
            "Invalidated, then restored",
            "Receiver A→B→A",
            "Native current-only view",
        ],
        "(b) Correct lifecycle outcome ↑",
        ("#F7F9FA", "#A9D5E5", "#126A9A"),
    )
    fig.subplots_adjust(left=0.17, right=0.995, top=0.86, bottom=0.18, wspace=0.50)
    args.figure.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.figure, bbox_inches="tight")
    fig.savefig(args.figure.with_suffix(".png"), dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Wrote {args.output_json}")
    print(f"Wrote {args.output_csv}")
    print(f"Wrote {args.figure}")


if __name__ == "__main__":
    main()
