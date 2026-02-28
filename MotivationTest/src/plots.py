from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import matplotlib.pyplot as plt


def _save(fig, path: Path, format: str = "png") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=150, format=format)
    plt.close(fig)


def plot_tokens_vs_turn(
    aggregates: Dict[str, Dict[str, object]],
    out_path: Path,
) -> None:
    fig, ax = plt.subplots(figsize=(5, 3))
    for policy, agg in aggregates.items():
        xs = list(range(1, len(agg["tokens_vs_turn"]) + 1))
        ys = agg["tokens_vs_turn"]
        ax.plot(xs, ys, marker="o", label=policy)
    ax.set_xlabel("Turn")
    ax.set_ylabel("Avg cumulative prompt tokens")
    ax.set_title("Prompt token growth vs turn")
    ax.legend()
    _save(fig, out_path)


def plot_bad_hit_vs_turn(
    bad_hit_by_turn: Dict[int, Dict[str, float]],
    out_path: Path,
) -> None:
    fig, ax = plt.subplots(figsize=(5, 3))
    policies = sorted(next(iter(bad_hit_by_turn.values())).keys())
    xs = sorted(bad_hit_by_turn.keys())
    for policy in policies:
        ys: List[float] = []
        for t in xs:
            ys.append(bad_hit_by_turn[t].get(policy, 0.0))
        ax.plot(xs, ys, marker="o", label=policy)
    ax.set_xlabel("Turn")
    ax.set_ylabel("Bad-memory hit rate")
    ax.set_title("Bad memory hit rate vs turn")
    ax.legend()
    _save(fig, out_path)


def plot_stale_or_conflict_rate(
    rate_by_turn: Dict[int, Dict[str, float]],
    ylabel: str,
    out_path: Path,
) -> None:
    fig, ax = plt.subplots(figsize=(5, 3))
    policies = sorted(next(iter(rate_by_turn.values())).keys())
    xs = sorted(rate_by_turn.keys())
    for policy in policies:
        ys: List[float] = []
        for t in xs:
            ys.append(rate_by_turn[t].get(policy, 0.0))
        ax.plot(xs, ys, marker="o", label=policy)
    ax.set_xlabel("Turn")
    ax.set_ylabel(ylabel)
    ax.set_title("Stale/conflict rate vs turn")
    ax.legend()
    _save(fig, out_path, format="pdf")


