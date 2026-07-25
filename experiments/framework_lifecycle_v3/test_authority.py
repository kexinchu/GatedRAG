from pathlib import Path

from .authority import AuditedSQLiteVersionAuthority, SQLiteVersionAuthority


def test_one_version_rejects_old_and_accepts_new(tmp_path: Path) -> None:
    store = SQLiteVersionAuthority(tmp_path / "authority.sqlite")
    store.register("record")
    old = store.issue("record")
    assert old is not None and store.consume(old)
    store.invalidate("record")
    assert not store.consume(old)
    store.register("current")
    current = store.issue("current")
    assert current is not None and store.consume(current)
    store.close()


def test_id_reuse_does_not_revive_old_grant(tmp_path: Path) -> None:
    store = SQLiteVersionAuthority(tmp_path / "authority.sqlite")
    store.register("record")
    old = store.issue("record")
    assert old is not None
    store.invalidate("record")
    store.register("record")
    assert not store.consume(old)
    store.close()


def test_audited_version_has_same_decisions(tmp_path: Path) -> None:
    store = AuditedSQLiteVersionAuthority(tmp_path / "audited.sqlite")
    store.register("record")
    grant = store.issue("record")
    assert grant is not None and store.consume(grant)
    store.invalidate("record")
    assert not store.consume(grant)
    count = store.connection.execute("select count(*) from audit").fetchone()[0]
    assert count == 3
    store.close()
