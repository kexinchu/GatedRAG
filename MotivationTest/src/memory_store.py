from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np

try:
    from sentence_transformers import SentenceTransformer
except Exception:  # pragma: no cover - optional dependency
    SentenceTransformer = None  # type: ignore

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
except Exception:  # pragma: no cover
    TfidfVectorizer = None  # type: ignore
    cosine_similarity = None  # type: ignore

# Set MEMORY_USE_TFIDF=1 to use TF-IDF only (fast, no GPU); otherwise use sentence-transformers when available.
_USE_TFIDF = os.environ.get("MEMORY_USE_TFIDF", "").strip().lower() in ("1", "true", "yes")


@dataclass
class MemoryItem:
    id: str
    text: str
    ts: int
    source: str
    tags: List[str] = field(default_factory=list)
    is_bad: bool = False
    version_group: Optional[str] = None
    ttl: Optional[int] = None
    expired: bool = False


class MemoryStore:
    def __init__(self) -> None:
        self._items: List[MemoryItem] = []
        self._id_counter: int = 0
        self._index_dirty: bool = True
        self._use_st: bool = SentenceTransformer is not None and not _USE_TFIDF
        self._st_model: Optional[SentenceTransformer] = None
        self._embeddings: Optional[np.ndarray] = None
        self._tfidf: Optional[TfidfVectorizer] = None
        self._tfidf_matrix = None

    # ------------------------------------------------------------------
    # Basic CRUD
    # ------------------------------------------------------------------
    @property
    def items(self) -> List[MemoryItem]:
        return self._items

    def add(
        self,
        text: str,
        ts: int,
        source: str,
        tags: Optional[List[str]] = None,
        is_bad: bool = False,
        version_group: Optional[str] = None,
        ttl: Optional[int] = None,
    ) -> MemoryItem:
        self._id_counter += 1
        item = MemoryItem(
            id=str(self._id_counter),
            text=text,
            ts=ts,
            source=source,
            tags=list(tags or []),
            is_bad=is_bad,
            version_group=version_group,
            ttl=ttl,
        )
        self._items.append(item)
        self._index_dirty = True
        return item

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------
    def _ensure_index(self) -> None:
        active_texts = [it.text for it in self._items if not it.expired]
        if not active_texts:
            self._embeddings = None
            self._tfidf = None
            self._tfidf_matrix = None
            return

        if self._use_st:
            if self._st_model is None:
                # Use CPU to avoid GPU OOM when other processes use the GPU.
                self._st_model = SentenceTransformer(
                    "sentence-transformers/all-MiniLM-L6-v2", device="cpu"
                )
            self._embeddings = np.asarray(
                self._st_model.encode(active_texts, convert_to_numpy=True)
            )
        else:
            if TfidfVectorizer is None:
                raise RuntimeError("Neither sentence-transformers nor scikit-learn is available.")
            self._tfidf = TfidfVectorizer()
            self._tfidf_matrix = self._tfidf.fit_transform(active_texts)

        self._index_dirty = False

    def retrieve(self, query: str, k: int = 5) -> List[Tuple[MemoryItem, float]]:
        if not self._items:
            return []
        if self._index_dirty:
            self._ensure_index()
        active_items = [it for it in self._items if not it.expired]
        if not active_items:
            return []

        if self._use_st and self._embeddings is not None and SentenceTransformer is not None:
            assert self._st_model is not None
            q_emb = np.asarray(self._st_model.encode([query], convert_to_numpy=True))[0]
            scores = self._embeddings @ q_emb / (
                np.linalg.norm(self._embeddings, axis=1) * np.linalg.norm(q_emb) + 1e-8
            )
            top_idx = np.argsort(scores)[-k:][::-1]
            return [(active_items[int(i)], float(scores[int(i)])) for i in top_idx]

        if self._tfidf is not None and self._tfidf_matrix is not None and cosine_similarity is not None:
            q_vec = self._tfidf.transform([query])
            scores_vec = cosine_similarity(q_vec, self._tfidf_matrix).flatten()
            top_idx = scores_vec.argsort()[-k:][::-1]
            return [(active_items[int(i)], float(scores_vec[int(i)])) for i in top_idx]

        return [(it, 0.0) for it in active_items[:k]]

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------
    def consolidate_near_duplicates(self, threshold: float = 0.9) -> None:
        """
        Simple near-duplicate consolidation based on cosine similarity
        over embeddings / TF-IDF.
        """
        if len(self._items) < 2:
            return
        _ = self.retrieve("dummy")  # builds index
        active_items = [it for it in self._items if not it.expired]

        kept: List[MemoryItem] = []
        for item in active_items:
            if any(self._is_similar(item.text, k.text, threshold) for k in kept):
                continue
            kept.append(item)

        self._items = kept
        self._index_dirty = True

    def _is_similar(self, a: str, b: str, threshold: float) -> bool:
        a_tokens = set(a.lower().split())
        b_tokens = set(b.lower().split())
        if not a_tokens or not b_tokens:
            return False
        overlap = len(a_tokens & b_tokens) / len(a_tokens | b_tokens)
        return overlap >= threshold

    def mark_expired(self, now_ts: int) -> None:
        for it in self._items:
            if it.ttl is not None and not it.expired and it.ts + it.ttl <= now_ts:
                it.expired = True
                if "expired" not in it.tags:
                    it.tags.append("expired")
        self._index_dirty = True


def simple_conflict_check(new_text: str, old_texts: Iterable[str]) -> str:
    """
    Heuristic conflict check used when no LLM classifier is available.

    Returns one of {"entails", "contradicts", "unrelated"}.
    """
    new_low = new_text.lower()
    olds_low = [t.lower() for t in old_texts]
    # If the same number appears with different context, treat as contradiction.
    import re

    num_pattern = re.compile(r"\d+")
    new_nums = set(num_pattern.findall(new_low))
    old_nums = set().union(*(num_pattern.findall(t) for t in olds_low))

    if new_nums and old_nums and new_nums != old_nums:
        return "contradicts"

    # Otherwise check token overlap.
    new_tokens = set(new_low.split())
    for t in olds_low:
        toks = set(t.split())
        if not toks:
            continue
        overlap = len(new_tokens & toks) / len(new_tokens | toks)
        if overlap > 0.6:
            return "entails"
    return "unrelated"


