from __future__ import annotations

import json
from pathlib import Path

from .build_candidate_manifest import build_candidates


ROOT = Path(__file__).resolve().parents[2]


def test_candidate_manifest_covers_every_natural_downstream_cluster() -> None:
    probes = [
        json.loads(line)
        for line in (
            ROOT / "experiments/realmem_lifecycle/outputs/workload/probes.jsonl"
        )
        .read_text(encoding="utf-8")
        .splitlines()
        if line
    ]
    candidates = build_candidates(probes)
    assert len(candidates) == 115
    assert len({row["event_id"] for row in candidates}) == 115
    assert sum(row["downstream_probe_count"] for row in candidates) == 292
    assert all(row["audit_status"] == "pending" for row in candidates)


def test_representative_probe_is_earliest_released_downstream() -> None:
    probes = [
        json.loads(line)
        for line in (
            ROOT / "experiments/realmem_lifecycle/outputs/workload/probes.jsonl"
        )
        .read_text(encoding="utf-8")
        .splitlines()
        if line
    ]
    candidates = {row["event_id"]: row for row in build_candidates(probes)}
    for event_id, row in candidates.items():
        event_probes = [
            probe for probe in probes if probe["event_id"] == event_id
        ]
        expected = min(
            event_probes,
            key=lambda probe: (
                probe["downstream"]["session_index"],
                probe["downstream"]["turn_index"],
                probe["downstream"]["query_id"],
            ),
        )
        assert row["selected_probe_id"] == expected["probe_id"]
