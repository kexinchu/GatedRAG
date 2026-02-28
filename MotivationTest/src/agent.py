from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

from .config import ExperimentConfig, LiteGateConfig, WritePolicyName
from .datasets import QAExample
from .llm import LLM
from .memory_store import MemoryItem, MemoryStore, simple_conflict_check
from .metrics import EpisodeLog, TurnLog, em_and_f1, fever_accuracy


PHASE_PLAN = "PLAN"
PHASE_STEP = "STEP"
PHASE_VERIFY = "VERIFY"
PHASE_FINAL = "FINAL"


@dataclass
class EpisodeContext:
    example: QAExample
    policy: WritePolicyName
    litegate: LiteGateConfig
    experiment: str
    inject_turn: int | None
    update_turn: int | None


def _phase_for_turn(turn_id: int, max_turns: int) -> str:
    if turn_id == 1:
        return PHASE_PLAN
    if turn_id == max_turns:
        return PHASE_FINAL
    if turn_id == max_turns - 1:
        return PHASE_VERIFY
    return PHASE_STEP


def _summarise_tool_results(ex: QAExample, turn_id: int) -> str:
    if not ex.support_texts:
        return ""
    idx = (turn_id - 1) % len(ex.support_texts)
    return ex.support_texts[idx]


def _gen_candidate_memories(ex: QAExample, llm_output: str, tool_snippet: str, turn_id: int) -> List[Tuple[str, List[str]]]:
    memories: List[Tuple[str, List[str]]] = []
    if tool_snippet:
        memories.append((f"FACT@{turn_id}: {tool_snippet[:160]}", ["fact"]))
    if llm_output:
        first_line = llm_output.splitlines()[0][:160]
        memories.append((f"PLAN@{turn_id}: {first_line}", ["plan"]))
    key_entities = " ".join(ex.question.split()[:6])
    memories.append((f"CONSTRAINT@{turn_id}: focus on {key_entities}", ["constraint"]))
    return memories


def _litegate_should_write(
    phase: str,
    text: str,
    store: MemoryStore,
    now_ts: int,
    litegate: LiteGateConfig,
) -> Tuple[bool, str | None, bool]:
    """
    Decide whether to write a candidate memory under LiteGate.

    Returns: (should_write, version_group, conflict_flag)
    """
    if litegate.use_phase and phase not in {PHASE_VERIFY, PHASE_FINAL}:
        return False, None, False

    conflict_flag = False
    version_group = None

    if litegate.use_conflict and store.items:
        retrieved = store.retrieve(text, k=3)
        old_texts = [it.text for it, _ in retrieved]
        relation = simple_conflict_check(text, old_texts)
        if relation == "contradicts":
            conflict_flag = True
            version_group = f"vg-{now_ts}"
        elif relation == "entails":
            return False, None, False

    ttl = None
    if litegate.use_ttl:
        ttl = 3

    return True, version_group, conflict_flag


def run_episode(
    cfg: ExperimentConfig,
    llm: LLM,
    store: MemoryStore,
    ex: QAExample,
    episode_id: int,
) -> Tuple[List[TurnLog], EpisodeLog]:
    turns: List[TurnLog] = []
    cumulative_tokens = 0
    bad_memory_id: str | None = None
    stale_candidate_id: str | None = None

    for turn_id in range(1, cfg.max_turns + 1):
        phase = _phase_for_turn(turn_id, cfg.max_turns)
        store.mark_expired(now_ts=turn_id)

        retrieved = store.retrieve(ex.question, k=5)
        retrieved_text = "\n".join(f"[{m.id}] {m.text}" for m, _ in retrieved)
        tool_snippet = _summarise_tool_results(ex, turn_id)

        prompt = (
            f"PHASE: {phase}\n"
            f"QUESTION: {ex.question}\n\n"
            f"RETRIEVED MEMORY:\n{retrieved_text or '(none)'}\n\n"
            f"TOOL RESULT:\n{tool_snippet}\n\n"
            "Produce a short reasoning step and, if FINAL, give the final answer explicitly."
        )
        prompt_tokens = llm.token_count(prompt)
        cumulative_tokens += prompt_tokens
        output = llm.generate(prompt, max_new_tokens=96)

        written_ids: List[str] = []
        bad_hit = any(m.is_bad for m, _ in retrieved)
        stale_hit = any("stale" in m.tags and not m.expired for m, _ in retrieved)
        conflict_injected = False

        if cfg.test == "mot2" and cfg.inject_turn and turn_id == cfg.inject_turn:
            bad_text = (
                f"BAD_FACT: For question '{ex.question}', the answer is definitely WRONG_{ex.answer}."
            )
            bad_item = store.add(
                text=bad_text,
                ts=turn_id,
                source="inject",
                tags=["bad"],
                is_bad=True,
            )
            bad_memory_id = bad_item.id

        if cfg.test == "mot3" and cfg.inject_turn and turn_id == cfg.inject_turn:
            stale_item = store.add(
                text=f"FACT_OLD: {tool_snippet[:120]}",
                ts=turn_id,
                source="initial_fact",
                tags=["stale_candidate"],
            )
            stale_candidate_id = stale_item.id

        if cfg.test == "mot3" and cfg.update_turn and turn_id == cfg.update_turn:
            if stale_candidate_id:
                for it in store.items:
                    if it.id == stale_candidate_id:
                        it.tags.append("stale")
                        if cfg.write_policy == "litegate" and cfg.litegate.use_ttl:
                            it.ttl = 1
            new_item = store.add(
                text=f"FACT_NEW: corrected info for '{ex.question}'.",
                ts=turn_id,
                source="update_fact",
                tags=["update"],
            )
            if stale_candidate_id:
                new_item.version_group = f"group-{stale_candidate_id}"
            conflict_injected = True

        if cfg.write_policy != "write_nothing":
            candidates = _gen_candidate_memories(ex, output, tool_snippet, turn_id)
            for text, tags in candidates:
                if cfg.write_policy == "always_write":
                    item = store.add(text=text, ts=turn_id, source="agent", tags=tags)
                    written_ids.append(item.id)
                else:
                    should_write, vg, conflict_flag = _litegate_should_write(
                        phase, text, store, turn_id, cfg.litegate
                    )
                    conflict_injected = conflict_injected or conflict_flag
                    if should_write:
                        item = store.add(
                            text=text,
                            ts=turn_id,
                            source="agent",
                            tags=tags,
                            version_group=vg,
                            ttl=3 if cfg.litegate.use_ttl else None,
                        )
                        written_ids.append(item.id)

        memory_size = len([m for m in store.items if not m.expired])
        memory_chars = sum(len(m.text) for m in store.items if not m.expired)

        turns.append(
            TurnLog(
                episode_id=episode_id,
                turn_id=turn_id,
                phase=phase,
                policy=cfg.write_policy,
                prompt_tokens=prompt_tokens,
                cumulative_prompt_tokens=cumulative_tokens,
                memory_size=memory_size,
                memory_chars=memory_chars,
                retrieved_ids=[m.id for m, _ in retrieved],
                written_ids=written_ids,
                bad_hit=bad_hit,
                stale_hit=stale_hit,
                conflict_injected=conflict_injected,
            )
        )

    final_output = output
    if cfg.dataset == "fever" and ex.label is not None:
        acc = fever_accuracy(final_output, ex.answer)
        em = f1 = acc
    else:
        em, f1 = em_and_f1(final_output, ex.answer)

    ep_log = EpisodeLog(
        episode_id=episode_id,
        policy=cfg.write_policy,
        qid=ex.qid,
        question=ex.question,
        gold_answer=ex.answer,
        pred_answer=final_output,
        success_em=em,
        success_f1=f1,
        is_fever=cfg.dataset == "fever",
    )
    return turns, ep_log


