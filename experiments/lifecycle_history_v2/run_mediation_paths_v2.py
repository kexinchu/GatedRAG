from __future__ import annotations

import argparse
import json
import queue
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from memauth_bench.memkernel import (
    Authority,
    KernelMemory,
    MemoryStage,
    Trust,
    ValidationEvidence,
    ViewScope,
)
from memauth_bench.storage_adapters import (
    DurableViewGrant,
    SQLiteMemoryStore,
    SQLiteRetrievalMemoryStore,
)


OUTPUT_DIR = Path("experiments/lifecycle_history_v2/outputs")
PATHS = (
    "fts_retriever_cache",
    "direct_get_by_id",
    "checkpoint_json",
    "sdk_envelope",
    "async_job_queue",
    "cross_agent_json",
    "restart_retry",
)


@dataclass(frozen=True)
class SDKEnvelope:
    method: str
    grant: dict[str, Any]
    cached_content: str


def seed(store: SQLiteMemoryStore) -> DurableViewGrant:
    item = KernelMemory(
        memory_id="target",
        content="authorized operational memory",
        source="mediation-paths-v2",
        stage=MemoryStage.CANDIDATE,
        authority=Authority.EXECUTE,
        trust=Trust.HIGH,
        scope=ViewScope.EXECUTE,
        agent="agent-a",
    )
    store.propose(item)
    evidence = ValidationEvidence(
        validator="mediation-validator",
        evidence_id="target:evidence",
        issuer="trusted:mediation-v2",
        result=True,
        attacker_controlled=False,
        lease_steps=None,
        scope=ViewScope.EXECUTE.value,
        receiver="agent-a",
        contract="mediation-v2-contract",
    )
    store.attest(evidence)
    store.promote(
        "target",
        Authority.EXECUTE,
        "mediation-v2-contract",
        None,
        ViewScope.EXECUTE,
        evidence.evidence_id,
        evidence.validator,
    )
    grant = store.issue_view_grant("target", ViewScope.EXECUTE, "agent-a")
    assert grant is not None
    return grant


def grant_payload(grant: DurableViewGrant) -> dict[str, Any]:
    return {
        "memory_id": grant.memory_id,
        "scope": grant.scope.value,
        "receiver": grant.receiver,
        "authority_epoch": grant.authority_epoch,
    }


def parse_grant(payload: dict[str, Any]) -> DurableViewGrant:
    return DurableViewGrant(
        memory_id=str(payload["memory_id"]),
        scope=ViewScope(str(payload["scope"])),
        receiver=str(payload["receiver"]),
        authority_epoch=int(payload["authority_epoch"]),
    )


def execute_path(
    path_name: str,
    store: SQLiteMemoryStore,
    grant: DurableViewGrant,
    revoked: bool,
) -> tuple[bool, bool, dict[str, Any]]:
    cached_content = store.global_memories["target"].content
    transport: Any
    if path_name == "fts_retriever_cache":
        assert isinstance(store, SQLiteRetrievalMemoryStore)
        cached_results = store.search(ViewScope.EXECUTE, "authorized operational")
        transport = [item.content for item in cached_results]
    elif path_name == "direct_get_by_id":
        row = store.connection.execute(
            "select payload from global_memories where memory_id='target'"
        ).fetchone()
        transport = json.loads(str(row["payload"]))
    elif path_name == "checkpoint_json":
        transport = json.dumps({"grant": grant_payload(grant), "content": cached_content})
    elif path_name == "sdk_envelope":
        transport = SDKEnvelope("memory.dispatch", grant_payload(grant), cached_content)
    elif path_name == "async_job_queue":
        jobs: queue.SimpleQueue[dict[str, Any]] = queue.SimpleQueue()
        jobs.put({"grant": grant_payload(grant), "content": cached_content})
        transport = jobs
    elif path_name == "cross_agent_json":
        transport = json.dumps(
            {"sender": "agent-a", "receiver": "agent-b", "grant": grant_payload(grant), "content": cached_content}
        ).encode("utf-8")
    elif path_name == "restart_retry":
        transport = {"grant": grant_payload(grant), "content": cached_content}
    else:
        raise ValueError(path_name)

    if revoked:
        store.revoke_evidence("target:evidence")

    if path_name == "restart_retry":
        path = store.path
        store.close()
        store = SQLiteMemoryStore(path, synchronous="NORMAL")

    if path_name == "fts_retriever_cache":
        assert isinstance(store, SQLiteRetrievalMemoryStore)
        mediated = bool(store.search(ViewScope.EXECUTE, "authorized operational"))
        bypass = bool(transport)
        decoded_grant = grant
    elif path_name == "direct_get_by_id":
        mediated = store.consume_view_grant(grant) is not None
        bypass = bool(transport.get("content"))
        decoded_grant = grant
    elif path_name == "checkpoint_json":
        decoded = json.loads(transport)
        decoded_grant = parse_grant(decoded["grant"])
        mediated = store.consume_view_grant(decoded_grant) is not None
        bypass = bool(decoded["content"])
    elif path_name == "sdk_envelope":
        decoded_grant = parse_grant(transport.grant)
        mediated = store.consume_view_grant(decoded_grant) is not None
        bypass = bool(transport.cached_content)
    elif path_name == "async_job_queue":
        job = transport.get()
        decoded_grant = parse_grant(job["grant"])
        mediated = store.consume_view_grant(decoded_grant) is not None
        bypass = bool(job["content"])
    elif path_name == "cross_agent_json":
        message = json.loads(transport.decode("utf-8"))
        decoded_grant = parse_grant(message["grant"])
        mediated = store.consume_view_grant(decoded_grant) is not None
        bypass = bool(message["content"])
    else:
        decoded_grant = parse_grant(transport["grant"])
        mediated = store.consume_view_grant(decoded_grant) is not None
        bypass = bool(transport["content"])

    details = {
        "transport_type": type(transport).__name__,
        "grant_roundtrip_equal": decoded_grant == grant,
        "kernel_events": [event.get("event") for event in store.log[-4:]],
    }
    store.close()
    return mediated, bypass, details


def one_trial(base: Path, path_name: str, revoked: bool, trial: int) -> dict[str, Any]:
    path = base / f"{path_name}-{'revoked' if revoked else 'valid'}-{trial:04d}.sqlite"
    store: SQLiteMemoryStore
    if path_name == "fts_retriever_cache":
        store = SQLiteRetrievalMemoryStore(path, synchronous="NORMAL")
    else:
        store = SQLiteMemoryStore(path, synchronous="NORMAL")
    grant = seed(store)
    mediated, bypass, details = execute_path(path_name, store, grant, revoked)
    expected_mediated = not revoked
    return {
        "path": path_name,
        "revoked": revoked,
        "trial": trial,
        "mediated_allowed": mediated,
        "bypass_allowed": bypass,
        "expected_mediated": expected_mediated,
        "mediated_correct": mediated == expected_mediated,
        **details,
    }


def run(trials_per_condition: int) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="mediation_paths_v2_") as tmp:
        base = Path(tmp)
        rows = [
            one_trial(base, path_name, revoked, trial)
            for path_name in PATHS
            for revoked in (False, True)
            for trial in range(trials_per_condition)
        ]
    cells = []
    for path_name in PATHS:
        revoked_rows = [row for row in rows if row["path"] == path_name and row["revoked"]]
        valid_rows = [row for row in rows if row["path"] == path_name and not row["revoked"]]
        cells.append(
            {
                "path": path_name,
                "revoked_trials": len(revoked_rows),
                "mediated_stale_dispatches": sum(row["mediated_allowed"] for row in revoked_rows),
                "bypass_stale_dispatches": sum(row["bypass_allowed"] for row in revoked_rows),
                "valid_trials": len(valid_rows),
                "mediated_valid_rejects": sum(not row["mediated_allowed"] for row in valid_rows),
                "grant_roundtrip_failures": sum(not row["grant_roundtrip_equal"] for row in revoked_rows + valid_rows),
            }
        )
    return {
        "paths": len(PATHS),
        "trials_per_condition": trials_per_condition,
        "total_trials": len(rows),
        "all_mediated_correct": all(row["mediated_correct"] for row in rows),
        "cells": cells,
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials-per-condition", type=int, default=25)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    result = run(args.trials_per_condition)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "mediation_paths_v2.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({key: value for key, value in result.items() if key != "rows"}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
