import pytest

from run_dispatch_outbox_v2 import run, seed


def test_dispatch_outbox_schedules() -> None:
    result = run(2)
    assert result["violations"] == 0
    assert result["post_claim_boundary_witnesses"] == 2


def test_dispatch_claim_boundary_is_not_overstated() -> None:
    result = run(1)
    assert "no universal exactly-once" in result["claim_boundary"]


def test_idempotency_key_cannot_alias_different_action(tmp_path) -> None:
    store, grant = seed(tmp_path / "idempotency.sqlite")
    try:
        assert store.enqueue_dispatch(grant, "sha256:first", "same-key") is not None
        with pytest.raises(ValueError, match="different dispatch"):
            store.enqueue_dispatch(grant, "sha256:second", "same-key")
    finally:
        store.close()
