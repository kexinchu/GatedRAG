from __future__ import annotations

import csv
import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Optional

from .datasets import QAExample


@dataclass
class TurnLog:
    episode_id: int
    turn_id: int
    phase: str
    policy: str
    prompt_tokens: int
    cumulative_prompt_tokens: int
    memory_size: int
    memory_chars: int
    retrieved_ids: List[str]
    written_ids: List[str]
    bad_hit: bool = False
    stale_hit: bool = False
    conflict_injected: bool = False


@dataclass
class EpisodeLog:
    episode_id: int
    policy: str
    qid: str
    question: str
    gold_answer: str
    pred_answer: str
    success_em: float
    success_f1: float
    is_fever: bool = False


def normalize_answer(s: str) -> str:
    import re
    import string

    def remove_articles(text: str) -> str:
        return re.sub(r"\b(a|an|the)\b", " ", text)

    def white_space_fix(text: str) -> str:
        return " ".join(text.split())

    def remove_punc(text: str) -> str:
        exclude = set(string.punctuation)
        return "".join(ch for ch in text if ch not in exclude)

    def lower(text: str) -> str:
        return text.lower()

    return white_space_fix(remove_articles(remove_punc(lower(s))))


def em_and_f1(prediction: str, ground_truth: str) -> tuple[float, float]:
    pred = normalize_answer(prediction)
    gt = normalize_answer(ground_truth)
    if not pred and not gt:
        return 1.0, 1.0
    em = float(pred == gt)

    pred_tokens = pred.split()
    gt_tokens = gt.split()
    common = set(pred_tokens) & set(gt_tokens)
    if not pred_tokens or not gt_tokens:
        return em, 0.0
    if not common:
        return em, 0.0
    prec = len(common) / len(pred_tokens)
    rec = len(common) / len(gt_tokens)
    f1 = 2 * prec * rec / (prec + rec)
    return em, f1


def fever_accuracy(pred_label: str, gold_label: str) -> float:
    return float(pred_label.strip().lower() == gold_label.strip().lower())


def write_jsonl(path: Path, records: List[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def write_aggregated_csv(path: Path, rows: List[Dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    fieldnames = sorted(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(r)


def aggregate_run(
    policy: str,
    turns: List[TurnLog],
    episodes: List[EpisodeLog],
) -> Dict[str, object]:
    if not turns or not episodes:
        return {"policy": policy}

    # Token metrics
    avg_cum_tokens = sum(t.cumulative_prompt_tokens for t in turns) / len(turns)
    # Per-turn average cumulative tokens for plotting.
    max_turn = max(t.turn_id for t in turns)
    tokens_vs_turn: list[float] = []
    for tid in range(1, max_turn + 1):
        ts = [t.cumulative_prompt_tokens for t in turns if t.turn_id == tid]
        tokens_vs_turn.append(sum(ts) / len(ts))

    # Success
    avg_em = sum(ep.success_em for ep in episodes) / len(episodes)
    avg_f1 = sum(ep.success_f1 for ep in episodes) / len(episodes)

    # Memory size
    final_turns = [t for t in turns if t.turn_id == max_turn]
    avg_mem_items = sum(t.memory_size for t in final_turns) / len(final_turns)
    avg_mem_chars = sum(t.memory_chars for t in final_turns) / len(final_turns)

    # Error / stale / conflict metrics
    bad_hits = [t.bad_hit for t in turns]
    bad_hit_rate = float(sum(1 for b in bad_hits if b) / len(bad_hits)) if bad_hits else 0.0

    stale_hits = [t.stale_hit for t in turns]
    stale_rate = float(sum(1 for s in stale_hits if s) / len(stale_hits)) if stale_hits else 0.0

    conflict_hits = [t.conflict_injected for t in turns]
    conflict_rate = (
        float(sum(1 for c in conflict_hits if c) / len(conflict_hits)) if conflict_hits else 0.0
    )

    return {
        "policy": policy,
        "avg_cumulative_tokens": avg_cum_tokens,
        "tokens_vs_turn": tokens_vs_turn,
        "avg_em": avg_em,
        "avg_f1": avg_f1,
        "avg_memory_items": avg_mem_items,
        "avg_memory_chars": avg_mem_chars,
        "bad_hit_rate": bad_hit_rate,
        "stale_hit_rate": stale_rate,
        "conflict_rate": conflict_rate,
    }


