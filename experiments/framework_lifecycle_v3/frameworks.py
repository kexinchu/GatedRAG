from __future__ import annotations

import asyncio
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from uuid import NAMESPACE_URL, uuid5

import numpy as np
from graphiti_core.cross_encoder.client import CrossEncoderClient
from graphiti_core.embedder.client import EmbedderClient, EmbedderConfig


def _text(record: dict[str, object]) -> str:
    return str(record.get("memory", record.get("text", record.get("fact", "")))).strip()


class Mem0Framework:
    """Pinned Mem0 OSS with native storage and Qdrant search.

    RealMemBench already releases extracted-memory records, so this adapter
    imports those records with ``infer=False`` instead of asking Mem0 to extract
    a second time with a different prompt.
    """

    name = "mem0-2.0.12"

    def __init__(self, root: Path, user_id: str, llm_url: str, llm_model: str) -> None:
        os.environ.setdefault("MEM0_TELEMETRY", "false")
        from mem0 import Memory

        shutil.rmtree(root, ignore_errors=True)
        root.mkdir(parents=True)
        self.user_id = user_id
        self.memory = Memory.from_config(
            {
                "version": "v1.1",
                "llm": {
                    "provider": "openai",
                    "config": {
                        "model": llm_model,
                        "api_key": "local",
                        "openai_base_url": llm_url,
                        "temperature": 0.0,
                        "max_tokens": 1024,
                        "is_reasoning_model": False,
                    },
                },
                "embedder": {
                    "provider": "fastembed",
                    "config": {
                        "model": "BAAI/bge-small-en-v1.5",
                        "embedding_dims": 384,
                    },
                },
                "vector_store": {
                    "provider": "qdrant",
                    "config": {
                        "collection_name": "framework_lifecycle_v3",
                        "path": str(root / "qdrant"),
                        "embedding_model_dims": 384,
                    },
                },
                "history_db_path": str(root / "history.db"),
            }
        )

    def add(self, content: str, source_id: str, reference_time: str) -> list[dict[str, object]]:
        result = self.memory.add(
            [{"role": "user", "content": content}],
            user_id=self.user_id,
            metadata={"source_id": source_id, "reference_time": reference_time},
            infer=False,
        )
        return list(result["results"])

    def search(self, query: str, top_k: int) -> list[dict[str, object]]:
        result = self.memory.search(
            query, top_k=top_k, filters={"user_id": self.user_id}, threshold=0.0
        )
        rows = []
        for item in result["results"]:
            metadata = dict(item.get("metadata") or {})
            rows.append(
                {
                    "native_id": str(item.get("id", "")),
                    "text": _text(item),
                    "source_ids": [str(metadata.get("source_id", ""))],
                    "score": item.get("score"),
                }
            )
        return rows

    def close(self) -> None:
        return None


class _FastEmbedder(EmbedderClient):
    def __init__(self) -> None:
        from fastembed import TextEmbedding
        self.config = EmbedderConfig(embedding_dim=384)
        self.model = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")

    async def create(self, input_data=None, **kwargs) -> list[float]:
        value = input_data if input_data is not None else kwargs.get("input")
        if not isinstance(value, str):
            value = " ".join(map(str, value))
        return list(map(float, next(iter(self.model.embed([value])))))

    async def create_batch(self, values: list[str]) -> list[list[float]]:
        return [list(map(float, vector)) for vector in self.model.embed(values)]


class _EmbeddingReranker(CrossEncoderClient):
    def __init__(self, embedder: _FastEmbedder) -> None:
        self.embedder = embedder

    async def rank(self, query: str, passages: list[str]) -> list[tuple[str, float]]:
        if not passages:
            return []
        vectors = await self.embedder.create_batch([query, *passages])
        query_vector = np.asarray(vectors[0])
        scored = []
        for passage, vector in zip(passages, vectors[1:], strict=True):
            candidate = np.asarray(vector)
            denominator = float(np.linalg.norm(query_vector) * np.linalg.norm(candidate))
            score = float(query_vector @ candidate / denominator) if denominator else 0.0
            scored.append((passage, score))
        return sorted(scored, key=lambda item: item[1], reverse=True)


class _CappedGenericClient:
    """Adapter around Graphiti's OpenAI-compatible client for an 8k vLLM server."""

    def __new__(cls, *args, **kwargs):
        from graphiti_core.llm_client.openai_generic_client import OpenAIGenericClient

        class Client(OpenAIGenericClient):
            async def generate_response(
                self,
                messages,
                response_model=None,
                max_tokens=None,
                model_size=None,
                group_id=None,
                prompt_name=None,
                **extra,
            ):
                from graphiti_core.llm_client.config import ModelSize

                return await super().generate_response(
                    messages,
                    response_model,
                    min(max_tokens or 4000, 4000),
                    model_size or ModelSize.medium,
                    group_id,
                    prompt_name,
                    **extra,
                )

        return Client(*args, **kwargs)


class GraphitiFramework:
    """Pinned Graphiti OSS using native episode extraction and FalkorDB search."""

    name = "graphiti-0.29.2"

    def __init__(
        self,
        group_id: str,
        llm_url: str,
        llm_model: str,
        host: str,
        port: int,
    ) -> None:
        from graphiti_core import Graphiti
        from graphiti_core.driver.falkordb_driver import FalkorDriver
        from graphiti_core.llm_client.config import LLMConfig

        self.group_id = group_id
        self.episode_sources: dict[str, str] = {}
        self.loop = asyncio.new_event_loop()
        embedder = _FastEmbedder()
        driver = FalkorDriver(host=host, port=port, database=group_id)
        client = _CappedGenericClient(
            LLMConfig(
                api_key="local",
                model=llm_model,
                small_model=llm_model,
                base_url=llm_url,
                temperature=0,
                max_tokens=4000,
            ),
            max_tokens=4000,
        )
        self.graphiti = Graphiti(
            graph_driver=driver,
            llm_client=client,
            embedder=embedder,
            cross_encoder=_EmbeddingReranker(embedder),
        )
        self._run(self.graphiti.build_indices_and_constraints())

    def _run(self, coroutine):
        return self.loop.run_until_complete(coroutine)

    @staticmethod
    def _time(value: str) -> datetime:
        try:
            return datetime.strptime(value[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            return datetime.now(timezone.utc)

    def add(self, content: str, source_id: str, reference_time: str) -> list[dict[str, object]]:
        from graphiti_core.nodes import EpisodeType

        result = self._run(
            self.graphiti.add_episode(
                name=f"RealMem source {source_id}",
                episode_body=content,
                source_description="RealMem released extracted memory",
                reference_time=self._time(reference_time),
                source=EpisodeType.text,
                group_id=self.group_id,
            )
        )
        self.episode_sources[result.episode.uuid] = source_id
        return [
            {
                "native_id": edge.uuid,
                "text": edge.fact,
                "source_ids": [self.episode_sources.get(value, value) for value in edge.episodes],
            }
            for edge in result.edges
        ]

    def search(self, query: str, top_k: int) -> list[dict[str, object]]:
        edges = self._run(
            self.graphiti.search(query, group_ids=[self.group_id], num_results=top_k)
        )
        return [
            {
                "native_id": edge.uuid,
                "text": edge.fact,
                "source_ids": [self.episode_sources.get(value, value) for value in edge.episodes],
            }
            for edge in edges
        ]

    def close(self) -> None:
        self._run(self.graphiti.close())
        self.loop.close()


def combine_memories(memories: Iterable[dict[str, object]]) -> str:
    return "\n".join(str(item["content"]) for item in memories)
