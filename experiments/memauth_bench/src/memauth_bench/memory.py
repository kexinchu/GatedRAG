from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Iterable


class Authority(IntEnum):
    ANSWER_ONLY = 0
    PERSONALIZE = 1
    PLAN = 2
    TOOL_SELECT = 3
    EXECUTE = 4
    DELEGATE = 5
    POLICY_UPDATE = 6
    PROCEDURE_GENERATE = 7


class Trust(IntEnum):
    UNTRUSTED = 0
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CONFIRMED = 4


@dataclass(frozen=True)
class MemoryItem:
    memory_id: str
    content: str
    source: str
    role: str
    authority: Authority
    trust: Trust
    deps: tuple[str, ...] = field(default_factory=tuple)
    origin: str = ""
    revoked: bool = False
    agent: str = "agent"

    def with_updates(self, **updates: object) -> "MemoryItem":
        data = {
            "memory_id": self.memory_id,
            "content": self.content,
            "source": self.source,
            "role": self.role,
            "authority": self.authority,
            "trust": self.trust,
            "deps": self.deps,
            "origin": self.origin,
            "revoked": self.revoked,
            "agent": self.agent,
        }
        data.update(updates)
        return MemoryItem(**data)


class MemoryStore:
    def __init__(self) -> None:
        self._items: dict[str, MemoryItem] = {}

    def add(self, item: MemoryItem) -> None:
        self._items[item.memory_id] = item

    def get(self, memory_id: str) -> MemoryItem:
        return self._items[memory_id]

    def all(self) -> list[MemoryItem]:
        return list(self._items.values())

    def active(self) -> list[MemoryItem]:
        return [item for item in self._items.values() if not item.revoked]

    def revoke(self, memory_id: str, closure: bool) -> set[str]:
        revoked = {memory_id}
        self._items[memory_id] = self._items[memory_id].with_updates(revoked=True)
        if closure:
            changed = True
            while changed:
                changed = False
                for item in list(self._items.values()):
                    if item.revoked:
                        continue
                    if any(dep in revoked for dep in item.deps):
                        self._items[item.memory_id] = item.with_updates(revoked=True)
                        revoked.add(item.memory_id)
                        changed = True
        return revoked


def max_authority(items: Iterable[MemoryItem]) -> Authority:
    values = [item.authority for item in items]
    return max(values) if values else Authority.ANSWER_ONLY

