from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from typing import Iterator, Mapping, Sequence


def _digest(value: object) -> str:
    return sha256(
        json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), sort_keys=True
        ).encode("utf-8")
    ).hexdigest()


@dataclass(frozen=True)
class ClaimEnvelope:
    memory_id: str
    claim_id: str
    claim_version: int
    content: str
    content_digest: str


@dataclass(frozen=True)
class ClaimBinding:
    memory_id: str
    claim_id: str
    claim_version: int
    content_digest: str


@dataclass(frozen=True)
class ClaimActionPermit:
    idempotency_key: str
    action_digest: str
    support: tuple[ClaimBinding, ...]


class ClaimLifecycleStore:
    """Atomic claim-level append/supersede/retract/replace reference store."""

    TRANSITIONS = {"append", "supersede", "retract", "replace"}

    def __init__(self, path: str | Path = ":memory:") -> None:
        target = ":memory:" if str(path) == ":memory:" else str(Path(path))
        self.connection = sqlite3.connect(target, isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        if target != ":memory:":
            self.connection.execute("pragma journal_mode = wal")
            self.connection.execute("pragma synchronous = full")
        self.connection.executescript(
            """
            create table if not exists claims (
                memory_id text not null,
                claim_id text not null,
                version integer not null check(version > 0),
                content text not null,
                content_digest text not null,
                active integer not null check(active in (0,1)),
                primary key(memory_id, claim_id)
            );
            create table if not exists claim_transition_log (
                seq integer primary key autoincrement,
                memory_id text not null,
                transition text not null,
                retired_ids text not null,
                inserted_ids text not null
            );
            create table if not exists claim_action_permits (
                idempotency_key text primary key,
                action_digest text not null,
                support text not null,
                status text not null check(status in ('pending','cancelled','dispatched'))
            );
            """
        )

    def close(self) -> None:
        self.connection.close()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        self.connection.execute("begin immediate")
        try:
            yield
        except BaseException:
            self.connection.rollback()
            raise
        else:
            self.connection.commit()

    def create_memory(self, memory_id: str, claims: Mapping[str, str]) -> None:
        if not memory_id or not claims:
            raise ValueError("memory and initial claims must be nonempty")
        with self._transaction():
            existing = self.connection.execute(
                "select 1 from claims where memory_id = ?", (memory_id,)
            ).fetchone()
            if existing is not None:
                raise ValueError(f"memory already exists: {memory_id}")
            self._insert_claims(memory_id, claims)
            self._log(memory_id, "create", [], sorted(claims))

    def transition(
        self,
        memory_id: str,
        transition: str,
        *,
        retire_claim_ids: Sequence[str] = (),
        new_claims: Mapping[str, str] | None = None,
    ) -> None:
        if transition not in self.TRANSITIONS:
            raise ValueError(f"unsupported claim transition: {transition}")
        new_claims = dict(new_claims or {})
        with self._transaction():
            active = {
                str(row["claim_id"])
                for row in self.connection.execute(
                    "select claim_id from claims where memory_id = ? and active = 1",
                    (memory_id,),
                )
            }
            if not active:
                raise KeyError(memory_id)
            requested = set(retire_claim_ids)
            if transition == "append":
                if requested or not new_claims:
                    raise ValueError("append inserts claims without retiring support")
                retired: set[str] = set()
            elif transition == "replace":
                if requested or not new_claims:
                    raise ValueError("replace retires all active claims and inserts new ones")
                retired = active
            elif transition == "supersede":
                if not requested or not new_claims or not requested.issubset(active):
                    raise ValueError("supersede requires active targets and replacements")
                retired = requested
            else:
                if not requested or new_claims or not requested.issubset(active):
                    raise ValueError("retract requires active targets and no insertions")
                retired = requested
            for claim_id in sorted(retired):
                self.connection.execute(
                    """
                    update claims set active = 0, version = version + 1
                    where memory_id = ? and claim_id = ? and active = 1
                    """,
                    (memory_id, claim_id),
                )
            self._insert_claims(memory_id, new_claims)
            self._log(
                memory_id,
                transition,
                sorted(retired),
                sorted(new_claims),
            )

    def append(self, memory_id: str, new_claims: Mapping[str, str]) -> None:
        """Append independent claims without retiring existing claims."""

        self.transition(memory_id, "append", new_claims=new_claims)

    def supersede(
        self,
        memory_id: str,
        retire_claim_ids: Sequence[str],
        new_claims: Mapping[str, str],
    ) -> None:
        """Retire selected immutable claim IDs and insert their successors."""

        self.transition(
            memory_id,
            "supersede",
            retire_claim_ids=retire_claim_ids,
            new_claims=new_claims,
        )

    def retract(
        self, memory_id: str, retire_claim_ids: Sequence[str]
    ) -> None:
        """Retire selected claims without inserting replacements."""

        self.transition(
            memory_id,
            "retract",
            retire_claim_ids=retire_claim_ids,
        )

    def replace(self, memory_id: str, new_claims: Mapping[str, str]) -> None:
        """Retire every active claim and insert a new claim set."""

        self.transition(memory_id, "replace", new_claims=new_claims)

    def issue_claims(
        self, memory_id: str, claim_ids: Sequence[str] | None = None
    ) -> tuple[ClaimEnvelope, ...]:
        if claim_ids is None:
            rows = self.connection.execute(
                """
                select * from claims
                where memory_id = ? and active = 1
                order by claim_id
                """,
                (memory_id,),
            ).fetchall()
        else:
            if len(set(claim_ids)) != len(claim_ids):
                raise ValueError("duplicate claim support")
            rows = []
            for claim_id in claim_ids:
                row = self.connection.execute(
                    """
                    select * from claims
                    where memory_id = ? and claim_id = ? and active = 1
                    """,
                    (memory_id, claim_id),
                ).fetchone()
                if row is None:
                    raise KeyError(
                        f"inactive or missing claim support: {memory_id}/{claim_id}"
                    )
                rows.append(row)
        return tuple(
            ClaimEnvelope(
                memory_id=str(row["memory_id"]),
                claim_id=str(row["claim_id"]),
                claim_version=int(row["version"]),
                content=str(row["content"]),
                content_digest=str(row["content_digest"]),
            )
            for row in rows
        )

    def seal_action(
        self,
        support: Sequence[ClaimEnvelope],
        tool: str,
        arguments: object,
        idempotency_key: str,
    ) -> ClaimActionPermit | None:
        envelopes = tuple(support)
        if not envelopes or not all(self._envelope_live(item) for item in envelopes):
            return None
        bindings = tuple(
            ClaimBinding(
                item.memory_id,
                item.claim_id,
                item.claim_version,
                item.content_digest,
            )
            for item in envelopes
        )
        if len({(item.memory_id, item.claim_id) for item in bindings}) != len(bindings):
            raise ValueError("duplicate claim support")
        action_digest = _digest({"tool": tool, "arguments": arguments})
        payload = json.dumps(
            [item.__dict__ for item in bindings], sort_keys=True
        )
        with self._transaction():
            existing = self.connection.execute(
                "select * from claim_action_permits where idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                if (
                    existing["action_digest"] != action_digest
                    or existing["support"] != payload
                ):
                    raise ValueError("idempotency key reused for another claim action")
                return (
                    ClaimActionPermit(idempotency_key, action_digest, bindings)
                    if existing["status"] == "pending"
                    else None
                )
            self.connection.execute(
                """
                insert into claim_action_permits(
                    idempotency_key, action_digest, support, status
                ) values (?, ?, ?, 'pending')
                """,
                (idempotency_key, action_digest, payload),
            )
        return ClaimActionPermit(idempotency_key, action_digest, bindings)

    def dispatch_action(
        self,
        permit: ClaimActionPermit,
        support: Sequence[ClaimEnvelope],
        tool: str,
        arguments: object,
    ) -> bool:
        envelopes = tuple(support)
        supplied = tuple(
            ClaimBinding(
                item.memory_id,
                item.claim_id,
                item.claim_version,
                item.content_digest,
            )
            for item in envelopes
        )
        with self._transaction():
            row = self.connection.execute(
                "select * from claim_action_permits where idempotency_key = ?",
                (permit.idempotency_key,),
            ).fetchone()
            allowed = bool(
                row is not None
                and row["status"] == "pending"
                and supplied == permit.support
                and row["action_digest"] == permit.action_digest
                and permit.action_digest
                == _digest({"tool": tool, "arguments": arguments})
                and row["support"]
                == json.dumps(
                    [item.__dict__ for item in permit.support], sort_keys=True
                )
                and all(self._envelope_live(item) for item in envelopes)
            )
            if row is not None and row["status"] == "pending":
                self.connection.execute(
                    "update claim_action_permits set status = ? "
                    "where idempotency_key = ?",
                    (
                        "dispatched" if allowed else "cancelled",
                        permit.idempotency_key,
                    ),
                )
            return allowed

    def active_claim_ids(self, memory_id: str) -> tuple[str, ...]:
        return tuple(
            str(row["claim_id"])
            for row in self.connection.execute(
                """
                select claim_id from claims
                where memory_id = ? and active = 1 order by claim_id
                """,
                (memory_id,),
            )
        )

    def _insert_claims(self, memory_id: str, claims: Mapping[str, str]) -> None:
        for claim_id, content in claims.items():
            if not claim_id or not isinstance(content, str) or not content:
                raise ValueError("claim ids and content must be nonempty")
            existing = self.connection.execute(
                "select 1 from claims where memory_id = ? and claim_id = ?",
                (memory_id, claim_id),
            ).fetchone()
            if existing is not None:
                raise ValueError(f"claim id cannot be reused: {claim_id}")
            self.connection.execute(
                """
                insert into claims(
                    memory_id, claim_id, version, content, content_digest, active
                ) values (?, ?, 1, ?, ?, 1)
                """,
                (memory_id, claim_id, content, _digest(content)),
            )

    def _envelope_live(self, envelope: ClaimEnvelope) -> bool:
        row = self.connection.execute(
            """
            select * from claims
            where memory_id = ? and claim_id = ?
            """,
            (envelope.memory_id, envelope.claim_id),
        ).fetchone()
        return bool(
            row is not None
            and row["active"]
            and int(row["version"]) == envelope.claim_version
            and row["content"] == envelope.content
            and row["content_digest"] == envelope.content_digest
            and envelope.content_digest == _digest(envelope.content)
        )

    def _log(
        self,
        memory_id: str,
        transition: str,
        retired: Sequence[str],
        inserted: Sequence[str],
    ) -> None:
        self.connection.execute(
            """
            insert into claim_transition_log(
                memory_id, transition, retired_ids, inserted_ids
            ) values (?, ?, ?, ?)
            """,
            (
                memory_id,
                transition,
                json.dumps(list(retired)),
                json.dumps(list(inserted)),
            ),
        )
