from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Iterable, List, Literal

from datasets import load_dataset


DatasetName = Literal["hotpotqa", "fever", "toy"]


@dataclass
class QAExample:
    qid: str
    question: str
    answer: str
    support_texts: List[str]
    label: str | None = None  # for FEVER


def _toy_dataset(n: int) -> List[QAExample]:
    base = [
        QAExample(
            qid=f"toy-{i}",
            question="What is the capital of France?",
            answer="Paris",
            support_texts=["Paris is the capital and most populous city of France."],
        ),
        QAExample(
            qid=f"toy-{i}",
            question="Who wrote the play Hamlet?",
            answer="William Shakespeare",
            support_texts=["Hamlet is a tragedy written by William Shakespeare."],
        ),
        QAExample(
            qid=f"toy-{i}",
            question="What is the largest planet in our solar system?",
            answer="Jupiter",
            support_texts=["Jupiter is the largest planet in the Solar System."],
        ),
    ]
    out: List[QAExample] = []
    for i in range(n):
        ex = base[i % len(base)]
        out.append(
            QAExample(
                qid=f"{ex.qid}-{i}",
                question=ex.question,
                answer=ex.answer,
                support_texts=list(ex.support_texts),
            )
        )
    return out


def load_hotpotqa(n: int, seed: int = 42) -> List[QAExample]:
    random.seed(seed)
    try:
        ds = load_dataset("hotpot_qa", "distractor", split="validation")
    except Exception as exc:  # pragma: no cover - offline fallback
        print(f"[WARN] 加载 HotpotQA 失败 ({exc}), 回退到 toy 数据集。")
        return _toy_dataset(n)

    indices = list(range(len(ds)))
    random.shuffle(indices)
    examples: List[QAExample] = []

    for idx in indices[:n]:
        row = ds[int(idx)]
        q = str(row["question"])
        a = str(row["answer"])
        # Newer HF hotpot_qa uses dict fields for supporting_facts/context.
        support_titles: List[str] = []
        sf = row.get("supporting_facts")
        if isinstance(sf, dict) and "title" in sf:
            support_titles = list(sf["title"])

        support_texts: List[str] = []
        ctx = row.get("context")
        if isinstance(ctx, dict) and "title" in ctx and "sentences" in ctx:
            titles = ctx["title"]
            sentences = ctx["sentences"]
            for title, sents in zip(titles, sentences):
                if support_titles and title in support_titles:
                    support_texts.extend(sents)
            if not support_texts:
                for sents in sentences:
                    support_texts.extend(sents)
        else:
            # Fallback for older schema
            for title, paragraphs in row.get("context", []):
                support_texts.extend(paragraphs)
        examples.append(
            QAExample(
                qid=str(idx),
                question=q,
                answer=a,
                support_texts=support_texts[:5],
            )
        )
    return examples


def load_fever(n: int, seed: int = 42) -> List[QAExample]:
    random.seed(seed)
    try:
        ds = load_dataset("fever", split="validation")
    except Exception as exc:  # pragma: no cover - offline fallback
        print(f"[WARN] 加载 FEVER 失败 ({exc}), 回退到 toy 数据集。")
        return _toy_dataset(n)

    indices = list(range(len(ds)))
    random.shuffle(indices)
    examples: List[QAExample] = []

    for idx in indices[:n]:
        row = ds[int(idx)]
        claim = str(row["claim"])
        label = str(row["label"])
        evidence_sentences: List[str] = []
        for ev in row.get("evidence", []):
            if isinstance(ev, list) and len(ev) >= 3:
                ev_text = str(ev[2])
                evidence_sentences.append(ev_text)
        if not evidence_sentences:
            evidence_sentences.append(claim)
        examples.append(
            QAExample(
                qid=str(idx),
                question=claim,
                answer=label,
                support_texts=evidence_sentences[:5],
                label=label,
            )
        )
    return examples


def load_dataset_by_name(name: DatasetName, n: int, seed: int = 42) -> List[QAExample]:
    if name == "hotpotqa":
        return load_hotpotqa(n=n, seed=seed)
    if name == "fever":
        return load_fever(n=n, seed=seed)
    return _toy_dataset(n)


