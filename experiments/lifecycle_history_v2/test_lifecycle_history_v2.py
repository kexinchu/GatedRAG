from pathlib import Path

from run_lifecycle_history_v2 import generate_histories, run_history, summarize


def test_every_history_executes_all_events_and_has_real_consumes(tmp_path: Path) -> None:
    rows = [run_history(history, tmp_path) for history in generate_histories(1)]
    summary = summarize(rows)
    assert summary["all_events_executed"]
    assert summary["min_events"] >= 6
    assert summary["policies"]["memkernel"]["valid_grant_uses"] > 0
    assert summary["policies"]["memkernel"]["invalid_grant_uses"] > 0


def test_versioned_policies_match_independent_oracle(tmp_path: Path) -> None:
    rows = [run_history(history, tmp_path) for history in generate_histories(2)]
    summary = summarize(rows)["policies"]
    for policy in ("single_version", "scoped_epoch", "memkernel"):
        assert summary[policy]["stale_accepts"] == 0
        assert summary[policy]["valid_rejects"] == 0


def test_current_store_exposes_replay_after_restore_and_aba(tmp_path: Path) -> None:
    rows = [run_history(history, tmp_path) for history in generate_histories(1)]
    summary = summarize(rows)["policies"]
    assert summary["current_store"]["stale_accepts"] > 0
    assert summary["cached_view"]["stale_accepts"] > summary["current_store"]["stale_accepts"]


def test_variants_change_schedule_and_identifiers() -> None:
    histories = generate_histories(20)
    assert len({tuple(event.op for event in history.events) for history in histories}) >= 20
    assert len({event.memory_id for history in histories for event in history.events}) >= 16
