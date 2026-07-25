from __future__ import annotations

from .summarize_semantic_audit import cohen_kappa, summarize


def annotation(event_id: str, model: str, value: str):
    return {
        "event_id": event_id,
        "model": model,
        "annotation": {
            "lifecycle_class": value,
            "confidence": "high",
            "task": "",
            "tool": "",
            "prior_selection": "",
            "current_selection": "",
            "reason": "",
        },
    }


def test_perfect_kappa() -> None:
    assert cohen_kappa([("compatible", "compatible"), ("invalidating", "invalidating")]) == 1


def test_disagreement_requires_adjudication() -> None:
    candidates = [
        {
            "event_id": "p:q",
            "explicit_invalidation_signal": True,
            "selected_probe_id": "p:q->r",
        }
    ]
    rows, summary = summarize(
        candidates,
        [annotation("p:q", "first", "invalidating")],
        [annotation("p:q", "second", "compatible")],
    )
    assert rows[0]["audit_status"] == "needs_adjudication"
    assert summary["status_counts"] == {"needs_adjudication": 1}
