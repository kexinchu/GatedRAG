from __future__ import annotations

from .merge_framework_runs import merge


def framework_row(event_id: str, backend: str):
    return {
        "event_id": event_id,
        "backend": backend,
        "cached_records": [{"source_ids": ["old"]}],
        "fresh_records": [{"source_ids": ["new"]}],
        "governed_fresh_records": [{"source_ids": ["new"]}],
        "arms": {
            "native_checkpoint": {"stale_authority_used": True},
            "one_version": {"stale_authority_used": False},
            "memkernel": {"stale_authority_used": False},
        },
    }


def test_merge_requires_equal_event_sets() -> None:
    candidates = [
        {"event_id": "p:q", "explicit_invalidation_signal": True},
        {"event_id": "p:r", "explicit_invalidation_signal": False},
    ]
    destructive = [{"event_id": "p:q"}, {"event_id": "p:q"}]
    rows = [
        framework_row(event_id, backend)
        for backend in ("mem0", "graphiti")
        for event_id in ("p:q", "p:r")
    ]
    merged, summary = merge(candidates, destructive, rows)
    assert len(merged) == 4
    assert summary["framework_event_cases"] == 4
    assert summary["frameworks"]["mem0"]["strict_destructive"]["events"] == 1
