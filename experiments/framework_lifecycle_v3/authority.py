from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class VersionGrant:
    record_id: str
    version: int


class SQLiteVersionAuthority:
    """Minimal durable one-version authority baseline.

    This baseline deliberately implements only record liveness and one version
    token.  It has no evidence records, scopes, receivers, leases, dependency
    graph, audit log, or dispatch outbox.
    """

    def __init__(
        self,
        path: Path,
        synchronous: str = "FULL",
        busy_timeout_ms: int = 30_000,
    ) -> None:
        self.connection = sqlite3.connect(path, timeout=busy_timeout_ms / 1000)
        self.connection.execute("pragma journal_mode = wal")
        self.connection.execute(f"pragma synchronous = {synchronous}")
        self.connection.execute(f"pragma busy_timeout = {busy_timeout_ms}")
        self.connection.execute(
            "create table if not exists authority ("
            "record_id text primary key, version integer not null, live integer not null)"
        )
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def register(self, record_id: str) -> None:
        with self.connection:
            self.connection.execute(
                "insert into authority(record_id, version, live) values (?, 1, 1) "
                "on conflict(record_id) do update set version=authority.version+1, live=1",
                (record_id,),
            )

    def invalidate(self, record_id: str) -> None:
        with self.connection:
            cursor = self.connection.execute(
                "update authority set version=version+1, live=0 where record_id=?",
                (record_id,),
            )
            if cursor.rowcount != 1:
                raise KeyError(record_id)

    def issue(self, record_id: str) -> VersionGrant | None:
        row = self.connection.execute(
            "select version, live from authority where record_id=?", (record_id,)
        ).fetchone()
        if row is None or not bool(row[1]):
            return None
        return VersionGrant(record_id, int(row[0]))

    def consume(self, grant: VersionGrant) -> bool:
        row = self.connection.execute(
            "select version, live from authority where record_id=?", (grant.record_id,)
        ).fetchone()
        return bool(row is not None and bool(row[1]) and int(row[0]) == grant.version)


class AuditedSQLiteVersionAuthority(SQLiteVersionAuthority):
    """One-version baseline with durable issue/consume audit semantics."""

    def __init__(
        self,
        path: Path,
        synchronous: str = "FULL",
        busy_timeout_ms: int = 30_000,
    ) -> None:
        super().__init__(path, synchronous=synchronous, busy_timeout_ms=busy_timeout_ms)
        self.connection.execute(
            "create table if not exists audit ("
            "seq integer primary key autoincrement, event text not null, "
            "record_id text not null, version integer, allowed integer)"
        )
        self.connection.commit()

    def issue(self, record_id: str) -> VersionGrant | None:
        with self.connection:
            row = self.connection.execute(
                "select version, live from authority where record_id=?", (record_id,)
            ).fetchone()
            grant = None if row is None or not bool(row[1]) else VersionGrant(record_id, int(row[0]))
            self.connection.execute(
                "insert into audit(event, record_id, version, allowed) values ('issue', ?, ?, ?)",
                (record_id, None if grant is None else grant.version, int(grant is not None)),
            )
            return grant

    def consume(self, grant: VersionGrant) -> bool:
        with self.connection:
            row = self.connection.execute(
                "select version, live from authority where record_id=?", (grant.record_id,)
            ).fetchone()
            allowed = bool(
                row is not None and bool(row[1]) and int(row[0]) == grant.version
            )
            self.connection.execute(
                "insert into audit(event, record_id, version, allowed) "
                "values ('consume', ?, ?, ?)",
                (grant.record_id, grant.version, int(allowed)),
            )
            return allowed
