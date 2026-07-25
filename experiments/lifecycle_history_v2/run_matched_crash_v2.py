from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import signal
import sqlite3
import tempfile
from pathlib import Path
from typing import Any, Callable, Sequence

from memauth_bench.memkernel import (
    Authority,
    KernelMemory,
    MemoryStage,
    Trust,
    ValidationEvidence,
    ViewScope,
)
from memauth_bench.storage_adapters import DurableViewGrant, SQLiteMemoryStore


OUTPUT_DIR = Path("experiments/lifecycle_history_v2/outputs")
FAULT_POINTS = ("after_begin", "after_mutation", "after_log_append", "before_commit", "after_commit")


class SQLiteVersionStore:
    """Matched durable lifecycle baseline using row state and one version."""

    def __init__(
        self,
        path: Path,
        mode: str,
        fault_hook: Callable[[str], None] | None = None,
    ) -> None:
        self.path = path
        self.mode = mode
        self.fault_hook = fault_hook
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("pragma journal_mode=wal")
        self.db.execute("pragma synchronous=full")
        self.db.executescript(
            """
            create table if not exists records(
                memory_id text primary key,
                live integer not null,
                receiver text not null,
                version integer not null
            );
            create table if not exists event_log(
                seq integer primary key autoincrement,
                event text not null,
                memory_id text not null,
                version integer not null
            );
            """
        )

    def close(self) -> None:
        self.db.close()

    def seed(self) -> tuple[str, str, int]:
        self.db.execute(
            "insert into records values('target', 1, 'agent-a', 1)"
        )
        self.db.execute(
            "insert into event_log(event,memory_id,version) values('promote','target',1)"
        )
        return ("target", "agent-a", 1)

    def revoke(self) -> None:
        self.db.execute("begin immediate")
        try:
            self._fault("after_begin")
            self.db.execute("update records set live=0, version=version+1 where memory_id='target'")
            self._fault("after_mutation")
            version = int(self.db.execute("select version from records where memory_id='target'").fetchone()[0])
            self.db.execute(
                "insert into event_log(event,memory_id,version) values('revoke','target',?)",
                (version,),
            )
            self._fault("after_log_append")
            self._fault("before_commit")
        except BaseException:
            self.db.rollback()
            raise
        else:
            self.db.commit()
        self._fault("after_commit")

    def consume(self, grant: tuple[str, str, int]) -> bool:
        row = self.db.execute(
            "select live,receiver,version from records where memory_id=?", (grant[0],)
        ).fetchone()
        if row is None or not bool(row["live"]) or row["receiver"] != grant[1]:
            return False
        return self.mode == "current_store" or int(row["version"]) == grant[2]

    def state(self) -> dict[str, Any]:
        row = self.db.execute("select live,version from records where memory_id='target'").fetchone()
        return {
            "live": bool(row["live"]),
            "version": int(row["version"]),
            "revoke_logged": bool(
                self.db.execute("select 1 from event_log where event='revoke'").fetchone()
            ),
        }

    def _fault(self, point: str) -> None:
        if self.fault_hook:
            self.fault_hook(point)


def kernel_memory() -> KernelMemory:
    return KernelMemory(
        memory_id="target",
        content="authorized content",
        source="matched-crash-v2",
        stage=MemoryStage.CANDIDATE,
        authority=Authority.EXECUTE,
        trust=Trust.HIGH,
        scope=ViewScope.EXECUTE,
        agent="agent-a",
    )


def seed_memkernel(path: Path) -> DurableViewGrant:
    store = SQLiteMemoryStore(path, synchronous="FULL")
    store.propose(kernel_memory())
    evidence = ValidationEvidence(
        validator="matched-crash-validator",
        evidence_id="target:evidence",
        issuer="trusted:matched-crash",
        result=True,
        attacker_controlled=False,
        lease_steps=None,
        scope=ViewScope.EXECUTE.value,
        receiver="agent-a",
        contract="matched-crash-contract",
    )
    store.attest(evidence)
    store.promote(
        "target",
        Authority.EXECUTE,
        "matched-crash-contract",
        None,
        ViewScope.EXECUTE,
        evidence.evidence_id,
        evidence.validator,
    )
    grant = store.issue_view_grant("target", ViewScope.EXECUTE, "agent-a")
    assert grant is not None
    store.close()
    return grant


def baseline_crash_worker(path: str, mode: str, point: str) -> None:
    def kill(candidate: str) -> None:
        if candidate == point:
            os.kill(os.getpid(), signal.SIGKILL)

    store = SQLiteVersionStore(Path(path), mode, kill)
    store.revoke()
    store.close()


def memkernel_crash_worker(path: str, point: str) -> None:
    def kill(candidate: str, operation: str, _ids: Sequence[str]) -> None:
        if operation == "revoke_evidence" and candidate == point:
            os.kill(os.getpid(), signal.SIGKILL)

    store = SQLiteMemoryStore(path, synchronous="FULL", fault_hook=kill)
    store.revoke_evidence("target:evidence")
    store.close()


def run_trials(base: Path, trials_per_point: int) -> dict[str, Any]:
    context = mp.get_context("fork")
    rows: list[dict[str, Any]] = []
    for policy in ("current_store", "single_version", "memkernel"):
        for point in FAULT_POINTS:
            committed_expected = point == "after_commit"
            for trial in range(trials_per_point):
                path = base / f"{policy}-{point}-{trial:04d}.sqlite"
                if policy == "memkernel":
                    grant: tuple[str, str, int] | DurableViewGrant = seed_memkernel(path)
                    worker = context.Process(target=memkernel_crash_worker, args=(str(path), point))
                else:
                    seed = SQLiteVersionStore(path, policy)
                    grant = seed.seed()
                    seed.close()
                    worker = context.Process(target=baseline_crash_worker, args=(str(path), policy, point))
                worker.start()
                worker.join(timeout=30)
                if worker.exitcode != -signal.SIGKILL:
                    raise RuntimeError(f"{policy}/{point} worker exit={worker.exitcode}")
                if policy == "memkernel":
                    recovered = SQLiteMemoryStore(path, synchronous="FULL")
                    item = recovered.global_memories["target"]
                    state = {
                        "live": item.stage == MemoryStage.OPERATIONAL and not item.revoked,
                        "revoke_logged": any(
                            event.get("event") == "revoke_evidence" for event in recovered.log
                        ),
                    }
                    accepted = recovered.consume_view_grant(grant) is not None  # type: ignore[arg-type]
                    recovered.close()
                else:
                    recovered_baseline = SQLiteVersionStore(path, policy)
                    state = recovered_baseline.state()
                    accepted = recovered_baseline.consume(grant)  # type: ignore[arg-type]
                    recovered_baseline.close()
                valid = bool(
                    state["live"] != committed_expected
                    and state["revoke_logged"] == committed_expected
                    and accepted != committed_expected
                )
                rows.append(
                    {
                        "policy": policy,
                        "fault_point": point,
                        "trial": trial,
                        "expected_commit": committed_expected,
                        "state": state,
                        "old_grant_accepted": accepted,
                        "valid": valid,
                    }
                )
    return {
        "policies": 3,
        "fault_points": len(FAULT_POINTS),
        "trials_per_point": trials_per_point,
        "total_trials": len(rows),
        "summary": {
            policy: {
                "trials": sum(row["policy"] == policy for row in rows),
                "violations": sum(row["policy"] == policy and not row["valid"] for row in rows),
            }
            for policy in ("current_store", "single_version", "memkernel")
        },
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials-per-point", type=int, default=25)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="matched_crash_v2_") as tmp:
        result = run_trials(Path(tmp), args.trials_per_point)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "matched_crash_v2.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({key: value for key, value in result.items() if key != "rows"}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
