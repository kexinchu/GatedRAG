from __future__ import annotations

import argparse
import csv
from pathlib import Path


POLICIES = (
    "admission_only",
    "receiver_epoch",
    "receiver_lease",
    "dependency_closure",
    "memkernel",
)
LABELS = {
    "admission_only": "Admission only",
    "receiver_epoch": "+ receiver epoch",
    "receiver_lease": "+ lease",
    "dependency_closure": "+ dependency closure",
    "memkernel": "MemKernel (+ durable recovery)",
}
EVENTS = ("correction", "expiry", "transfer", "recovery")


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--event-summary", type=Path, required=True)
    parser.add_argument("--figure", type=Path, required=True)
    args = parser.parse_args()
    event_rows = read(args.event_summary)

    import matplotlib

    # AAAI requires embedded Type 1 or TrueType fonts; Matplotlib's PDF
    # backend otherwise emits Type 3 glyphs by default.
    matplotlib.rcParams["pdf.fonttype"] = 42
    matplotlib.rcParams["ps.fonttype"] = 42

    import matplotlib.pyplot as plt
    import numpy as np
    event_lookup = {(row["policy"], row["event"]): float(row["stale_authority_use"]) for row in event_rows}
    matrix = np.array([[event_lookup[(policy, event)] for event in EVENTS] for policy in POLICIES])

    fig, axis = plt.subplots(figsize=(6.9, 3.1))
    image = axis.imshow(matrix, cmap="RdYlGn_r", vmin=0, vmax=1, aspect="auto")
    axis.set_xticks(range(len(EVENTS)), ["Correction", "Expiry", "Transfer", "Recovery"], fontsize=8)
    axis.set_yticks(range(len(POLICIES)), [LABELS[p] for p in POLICIES], fontsize=8)
    axis.set_title("Controlled mapping from lifecycle event to required mechanism", fontsize=10)
    for row in range(len(POLICIES)):
        for column in range(len(EVENTS)):
            value = matrix[row, column]
            axis.text(
                column,
                row,
                f"{value:.0%}",
                ha="center",
                va="center",
                fontsize=8,
                color="white" if value > 0.65 else "#222222",
            )
    axis.tick_params(length=0)
    for spine in axis.spines.values():
        spine.set_visible(False)

    colorbar = fig.colorbar(image, ax=axis, fraction=0.035, pad=0.025)
    colorbar.set_ticks(
        [0, 0.25, 0.5, 0.75, 1.0],
        labels=["0%", "25%", "50%", "75%", "100%"],
    )
    colorbar.ax.tick_params(labelsize=7.5)
    fig.subplots_adjust(left=0.30, right=0.94, bottom=0.17, top=0.86)
    args.figure.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.figure, bbox_inches="tight")
    fig.savefig(args.figure.with_suffix(".png"), dpi=220, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
