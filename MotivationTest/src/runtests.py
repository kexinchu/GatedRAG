from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Dict, List

from .agent import run_episode
from .config import (
    FIG_DIR,
    LOG_DIR,
    DatasetName,
    TestName,
    WritePolicyName,
    default_experiment,
)
from .datasets import load_dataset_by_name
from .llm import create_llm
from .memory_store import MemoryStore
from .metrics import EpisodeLog, TurnLog, aggregate_run, write_aggregated_csv, write_jsonl
from .plots import plot_bad_hit_vs_turn, plot_stale_or_conflict_rate, plot_tokens_vs_turn


def _timestamped_dir(base: Path, test: str) -> Path:
    ts = time.strftime("%Y%m%d_%H%M%S")
    d = base / f"{test}_{ts}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _run_with_policy(
    test: TestName,
    dataset: DatasetName,
    n: int,
    policy: WritePolicyName,
    backend: str,
) -> Dict[str, object]:
    cfg = default_experiment(test=test, dataset=dataset, num_episodes=n)
    cfg.write_policy = policy

    llm = create_llm(backend=backend)
    examples = load_dataset_by_name(dataset, n=n, seed=cfg.seed)

    all_turns: List[TurnLog] = []
    all_eps: List[EpisodeLog] = []

    for epi_id, ex in enumerate(examples):
        # Use a fresh store per episode so token growth is per-episode, not polluted by prior episodes.
        store = MemoryStore()
        turns, ep = run_episode(cfg, llm, store, ex, episode_id=epi_id)
        all_turns.extend(turns)
        all_eps.append(ep)

    return {
        "cfg": cfg,
        "turns": all_turns,
        "episodes": all_eps,
        "aggregate": aggregate_run(policy, all_turns, all_eps),
    }


def run_mot1(dataset: DatasetName, n: int, backend: str) -> None:
    out_dir = _timestamped_dir(LOG_DIR, "mot1")
    tokens_fig = out_dir.parent.parent / "figures" / f"mot1_tokens_vs_turn.pdf"
    table_csv = out_dir / "mot1_summary.csv"

    policies: List[WritePolicyName] = ["write_nothing", "always_write", "litegate"]
    aggregates: Dict[str, Dict[str, object]] = {}
    table_rows: List[Dict[str, object]] = []

    for policy in policies:
        res = _run_with_policy("mot1", dataset, n, policy, backend)
        cfg = res["cfg"]
        turns: List[TurnLog] = res["turns"]
        episodes: List[EpisodeLog] = res["episodes"]
        agg: Dict[str, object] = res["aggregate"]

        aggregates[policy] = agg  # type: ignore[assignment]

        jsonl_turns = out_dir / f"mot1_{policy}_turns.jsonl"
        jsonl_eps = out_dir / f"mot1_{policy}_episodes.jsonl"
        write_jsonl(jsonl_turns, [t.__dict__ for t in turns])
        write_jsonl(jsonl_eps, [e.__dict__ for e in episodes])

        row = {"policy": policy}
        row.update({k: v for k, v in agg.items() if k != "tokens_vs_turn"})
        table_rows.append(row)

    plot_tokens_vs_turn(aggregates, tokens_fig)
    write_aggregated_csv(table_csv, table_rows)


def run_mot2(dataset: DatasetName, n: int, backend: str) -> None:
    out_dir = _timestamped_dir(LOG_DIR, "mot2")
    fig_path = out_dir.parent.parent / "figures" / f"mot2_bad_hit_vs_turn.pdf"
    table_csv = out_dir / "mot2_summary.csv"

    policies: List[WritePolicyName] = ["always_write", "litegate"]
    per_turn_bad: Dict[int, Dict[str, float]] = {}
    table_rows: List[Dict[str, object]] = []

    for policy in policies:
        res = _run_with_policy("mot2", dataset, n, policy, backend)
        turns: List[TurnLog] = res["turns"]
        episodes: List[EpisodeLog] = res["episodes"]
        agg: Dict[str, object] = res["aggregate"]

        jsonl_turns = out_dir / f"mot2_{policy}_turns.jsonl"
        jsonl_eps = out_dir / f"mot2_{policy}_episodes.jsonl"
        write_jsonl(jsonl_turns, [t.__dict__ for t in turns])
        write_jsonl(jsonl_eps, [e.__dict__ for e in episodes])

        max_turn = max(t.turn_id for t in turns)
        for tid in range(1, max_turn + 1):
            ts = [t.bad_hit for t in turns if t.turn_id == tid]
            if not ts:
                continue
            rate = float(sum(1 for b in ts if b) / len(ts))
            per_turn_bad.setdefault(tid, {})[policy] = rate

        row = {"policy": policy}
        row.update({k: v for k, v in agg.items() if k != "tokens_vs_turn"})
        table_rows.append(row)

    plot_bad_hit_vs_turn(per_turn_bad, fig_path)
    write_aggregated_csv(table_csv, table_rows)


def run_mot3(dataset: DatasetName, n: int, backend: str) -> None:
    out_dir = _timestamped_dir(LOG_DIR, "mot3")
    fig_path = out_dir.parent.parent / "figures" / f"mot3_stale_conflict.pdf"
    table_csv = out_dir / "mot3_summary.csv"

    policies: List[WritePolicyName] = ["always_write", "litegate"]
    per_turn_stale: Dict[int, Dict[str, float]] = {}
    per_turn_conflict: Dict[int, Dict[str, float]] = {}
    table_rows: List[Dict[str, object]] = []

    for policy in policies:
        res = _run_with_policy("mot3", dataset, n, policy, backend)
        turns: List[TurnLog] = res["turns"]
        episodes: List[EpisodeLog] = res["episodes"]
        agg: Dict[str, object] = res["aggregate"]

        jsonl_turns = out_dir / f"mot3_{policy}_turns.jsonl"
        jsonl_eps = out_dir / f"mot3_{policy}_episodes.jsonl"
        write_jsonl(jsonl_turns, [t.__dict__ for t in turns])
        write_jsonl(jsonl_eps, [e.__dict__ for e in episodes])

        max_turn = max(t.turn_id for t in turns)
        for tid in range(1, max_turn + 1):
            ts_stale = [t.stale_hit for t in turns if t.turn_id == tid]
            ts_conf = [t.conflict_injected for t in turns if t.turn_id == tid]
            if ts_stale:
                per_turn_stale.setdefault(tid, {})[policy] = float(
                    sum(1 for b in ts_stale if b) / len(ts_stale)
                )
            if ts_conf:
                per_turn_conflict.setdefault(tid, {})[policy] = float(
                    sum(1 for b in ts_conf if b) / len(ts_conf)
                )

        row = {"policy": policy}
        row.update({k: v for k, v in agg.items() if k != "tokens_vs_turn"})
        table_rows.append(row)

    # Plot stale rate (if available) or conflict rate.
    if per_turn_stale:
        plot_stale_or_conflict_rate(per_turn_stale, "Stale-hit rate", fig_path)
    elif per_turn_conflict:
        plot_stale_or_conflict_rate(per_turn_conflict, "Conflict rate", fig_path)
    write_aggregated_csv(table_csv, table_rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run motivation tests for write gating.")
    parser.add_argument(
        "--test",
        type=str,
        choices=["mot1", "mot2", "mot3"],
        required=True,
        help="Which motivation test to run.",
    )
    parser.add_argument(
        "--dataset",
        type=str,
        choices=["hotpotqa", "fever", "toy"],
        default="hotpotqa",
    )
    parser.add_argument("--n", type=int, default=50, help="Number of episodes/questions.")
    parser.add_argument(
        "--backend",
        type=str,
        choices=["auto", "local", "openai"],
        default="auto",
        help="LLM backend: auto (本地8000 -> GPT API), local, openai.",
    )
    args = parser.parse_args()

    test: TestName = args.test  # type: ignore[assignment]
    dataset: DatasetName = args.dataset  # type: ignore[assignment]

    if test == "mot1":
        run_mot1(dataset, args.n, args.backend)
    elif test == "mot2":
        run_mot2(dataset, args.n, args.backend)
    else:
        run_mot3(dataset, args.n, args.backend)


if __name__ == "__main__":
    main()

