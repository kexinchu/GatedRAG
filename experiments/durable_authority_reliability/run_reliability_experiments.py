from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import random
import signal
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Sequence

from memauth_bench.memkernel import (
    Authority,
    KernelMemory,
    MemoryStage,
    Trust,
    ValidationEvidence,
    ViewScope,
)
from memauth_bench.storage_adapters import DurableViewGrant, SQLiteMemoryStore


OUTPUT_DIR = Path("experiments/durable_authority_reliability/outputs")
CRASH_POINTS = (
    "after_begin",
    "after_mutation",
    "after_log_append",
    "before_commit",
    "after_commit",
)


@dataclass(frozen=True)
class OperationRecord:
    history_id: int
    operation: str
    invoked_ns: int
    returned_ns: int
    result: bool


def memory(memory_id: str, receiver: str = "agent-a") -> KernelMemory:
    return KernelMemory(
        memory_id=memory_id,
        content=f"authorized content for {memory_id}",
        source="reliability-harness",
        stage=MemoryStage.CANDIDATE,
        authority=Authority.EXECUTE,
        trust=Trust.HIGH,
        scope=ViewScope.EXECUTE,
        deps=[],
        agent=receiver,
    )


def commit_operational(store: SQLiteMemoryStore, memory_id: str, receiver: str = "agent-a") -> None:
    item = memory(memory_id, receiver)
    store.propose(item)
    evidence = ValidationEvidence(
        validator="reliability-validator",
        evidence_id=f"{memory_id}:evidence",
        issuer="trusted:reliability-harness",
        result=True,
        attacker_controlled=False,
        lease_steps=1,
        scope=ViewScope.EXECUTE.value,
        receiver=receiver,
        contract="reliability-contract",
    )
    store.attest(evidence)
    store.promote(
        memory_id,
        Authority.EXECUTE,
        "reliability-contract",
        1,
        ViewScope.EXECUTE,
        evidence.evidence_id,
        evidence.validator,
    )


def initialize_histories(path: Path, histories: int, synchronous: str) -> list[DurableViewGrant]:
    store = SQLiteMemoryStore(path, synchronous=synchronous, busy_timeout_ms=30000)
    grants: list[DurableViewGrant] = []
    for history_id in range(histories):
        memory_id = f"history-{history_id:06d}"
        commit_operational(store, memory_id)
        grant = store.issue_view_grant(memory_id, ViewScope.EXECUTE, "agent-a")
        if grant is None:
            raise RuntimeError(f"failed to issue grant for {memory_id}")
        grants.append(grant)
    store.close()
    return grants


def initialize_transfer_evidence(path: Path, histories: int, synchronous: str) -> None:
    store = SQLiteMemoryStore(path, synchronous=synchronous, busy_timeout_ms=30000)
    for history_id in range(histories):
        memory_id = f"history-{history_id:06d}"
        store.attest(
            ValidationEvidence(
                validator="receiver_confirmation",
                evidence_id=f"{memory_id}:receiver-agent-b",
                issuer="trusted:receiver-confirmation",
                result=True,
                attacker_controlled=False,
                lease_steps=1,
                scope=ViewScope.EXECUTE.value,
                receiver="agent-b",
                contract="reliability-contract",
            )
        )
    store.close()


def operation_worker(
    path: str,
    operation: str,
    tasks: mp.Queue[Any],
    results: mp.Queue[Any],
    synchronous: str,
) -> None:
    store = SQLiteMemoryStore(path, synchronous=synchronous, busy_timeout_ms=30000)
    while True:
        task = tasks.get()
        if task is None:
            break
        history_id, grant_data, delay_ns = task
        if delay_ns:
            time.sleep(delay_ns / 1_000_000_000)
        invoked_ns = time.monotonic_ns()
        if operation == "consume":
            grant = DurableViewGrant(
                memory_id=grant_data["memory_id"],
                scope=ViewScope(grant_data["scope"]),
                receiver=grant_data["receiver"],
                authority_epoch=grant_data["authority_epoch"],
            )
            outcome = store.consume_view_grant(grant) is not None
        elif operation == "revoke":
            store.revoke_deps(grant_data["memory_id"])
            outcome = True
        elif operation == "revoke_evidence":
            store.revoke_evidence(f"{grant_data['memory_id']}:evidence")
            outcome = True
        elif operation == "transfer_receiver":
            store.transfer_receiver(
                grant_data["memory_id"],
                "agent-b",
                f"{grant_data['memory_id']}:receiver-agent-b",
            )
            outcome = True
        else:
            raise ValueError(operation)
        returned_ns = time.monotonic_ns()
        results.put(asdict(OperationRecord(history_id, operation, invoked_ns, returned_ns, outcome)))
    store.close()


def run_randomized_histories(
    path: Path,
    histories: int,
    seed: int,
    synchronous: str,
    mutation: str = "revoke",
) -> dict[str, Any]:
    grants = initialize_histories(path, histories, synchronous)
    if mutation == "transfer_receiver":
        initialize_transfer_evidence(path, histories, synchronous)
    context = mp.get_context("fork")
    consume_tasks: mp.Queue[Any] = context.Queue()
    mutation_tasks: mp.Queue[Any] = context.Queue()
    results: mp.Queue[Any] = context.Queue()
    consumers = [
        context.Process(
            target=operation_worker,
            args=(str(path), "consume", consume_tasks, results, synchronous),
        )
        for _ in range(2)
    ]
    mutators = [
        context.Process(
            target=operation_worker,
            args=(str(path), mutation, mutation_tasks, results, synchronous),
        )
        for _ in range(2)
    ]
    workers = consumers + mutators
    for worker in workers:
        worker.start()

    rng = random.Random(seed)
    records: list[dict[str, Any]] = []
    batch_size = 30
    for batch_start in range(0, histories, batch_size):
        batch = list(enumerate(grants[batch_start : batch_start + batch_size], start=batch_start))
        for history_id, grant in batch:
            grant_data = {
                "memory_id": grant.memory_id,
                "scope": grant.scope.value,
                "receiver": grant.receiver,
                "authority_epoch": grant.authority_epoch,
            }
            mode = history_id % 3
            if mode == 0:
                consume_delay, revoke_delay = 0, rng.randint(5_000_000, 10_000_000)
            elif mode == 1:
                consume_delay, revoke_delay = rng.randint(5_000_000, 10_000_000), 0
            else:
                consume_delay = rng.randint(0, 250_000)
                revoke_delay = rng.randint(0, 250_000)
            consume_tasks.put((history_id, grant_data, consume_delay))
            mutation_tasks.put((history_id, grant_data, revoke_delay))
        for _ in range(len(batch) * 2):
            records.append(results.get(timeout=120))

    for _ in consumers:
        consume_tasks.put(None)
    for _ in mutators:
        mutation_tasks.put(None)

    for worker in workers:
        worker.join(timeout=120)
        if worker.exitcode != 0:
            raise RuntimeError(f"history worker failed with exit code {worker.exitcode}")

    by_history: dict[int, dict[str, dict[str, Any]]] = {}
    for record in records:
        by_history.setdefault(int(record["history_id"]), {})[str(record["operation"])] = record

    violations: list[dict[str, Any]] = []
    ordered_consume_first = 0
    ordered_revoke_first = 0
    overlapping = 0
    accepted = 0
    rejected = 0
    final_stale_successes = 0
    final_store = SQLiteMemoryStore(path, synchronous=synchronous, busy_timeout_ms=30000)
    for history_id, grant in enumerate(grants):
        pair = by_history[history_id]
        consume = pair["consume"]
        lifecycle_change = pair[mutation]
        if consume["returned_ns"] < lifecycle_change["invoked_ns"]:
            ordered_consume_first += 1
            valid = bool(consume["result"])
            expected = "accepted because consume completed before lifecycle change began"
        elif lifecycle_change["returned_ns"] < consume["invoked_ns"]:
            ordered_revoke_first += 1
            valid = not bool(consume["result"])
            expected = "rejected because lifecycle change completed before consume began"
        else:
            overlapping += 1
            valid = True
            expected = "either result is linearizable while operations overlap"
        accepted += int(bool(consume["result"]))
        rejected += int(not bool(consume["result"]))
        if not valid:
            violations.append({"history_id": history_id, "expected": expected, "records": pair})
        if final_store.consume_view_grant(grant) is not None:
            final_stale_successes += 1
        if mutation == "transfer_receiver":
            replacement = final_store.issue_view_grant(
                grant.memory_id, ViewScope.EXECUTE, "agent-b"
            )
            if replacement is None or final_store.consume_view_grant(replacement) is None:
                violations.append(
                    {
                        "history_id": history_id,
                        "expected": "new receiver can consume after completed transfer",
                    }
                )
    final_store.close()

    return {
        "histories": histories,
        "seed": seed,
        "synchronous": synchronous,
        "mutation": mutation,
        "processes": len(workers),
        "ordered_consume_first": ordered_consume_first,
        "ordered_revoke_first": ordered_revoke_first,
        "overlapping": overlapping,
        "accepted": accepted,
        "rejected": rejected,
        "non_linearizable_histories": len(violations),
        "final_stale_successes": final_stale_successes,
        "violations": violations[:20],
        "records": records,
    }


def crash_worker(path: str, point: str) -> None:
    def kill_at_fault(fault_point: str, operation: str, _ids: Sequence[str]) -> None:
        if operation == "revoke" and fault_point == point:
            os.kill(os.getpid(), signal.SIGKILL)

    store = SQLiteMemoryStore(path, synchronous="FULL", fault_hook=kill_at_fault)
    store.revoke_deps("target")
    store.close()


def run_crash_trials(base: Path, trials_per_point: int) -> dict[str, Any]:
    context = mp.get_context("fork")
    rows: list[dict[str, Any]] = []
    violations = 0
    for point in CRASH_POINTS:
        committed_expected = point == "after_commit"
        for trial in range(trials_per_point):
            path = base / f"crash-{point}-{trial:04d}.sqlite"
            seed = SQLiteMemoryStore(path, synchronous="FULL")
            commit_operational(seed, "target")
            grant = seed.issue_view_grant("target", ViewScope.EXECUTE, "agent-a")
            if grant is None:
                raise RuntimeError("failed to issue crash-trial grant")
            tx_before = len(seed.transaction_log)
            seed.close()

            process = context.Process(target=crash_worker, args=(str(path), point))
            process.start()
            process.join(timeout=30)
            if process.exitcode != -signal.SIGKILL:
                raise RuntimeError(f"fault worker at {point} exited with {process.exitcode}")

            recovered = SQLiteMemoryStore(path, synchronous="FULL")
            item = recovered.global_memories["target"]
            revoke_committed = item.stage == MemoryStage.REVOKED
            grant_accepted = recovered.consume_view_grant(grant) is not None
            revoke_logged = any(row["operation"] == "revoke" for row in recovered.transaction_log[tx_before:])
            recovered.close()
            valid = (
                revoke_committed == committed_expected
                and grant_accepted != committed_expected
                and revoke_logged == committed_expected
            )
            violations += int(not valid)
            rows.append(
                {
                    "fault_point": point,
                    "trial": trial,
                    "expected_commit": committed_expected,
                    "revoke_committed": revoke_committed,
                    "stale_grant_accepted": grant_accepted,
                    "revoke_logged": revoke_logged,
                    "valid": valid,
                }
            )
    return {
        "trials_per_point": trials_per_point,
        "total_trials": len(rows),
        "violations": violations,
        "by_fault_point": {
            point: {
                "trials": sum(row["fault_point"] == point for row in rows),
                "violations": sum(row["fault_point"] == point and not row["valid"] for row in rows),
            }
            for point in CRASH_POINTS
        },
        "rows": rows,
    }


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Exercise MemKernel lifecycle serializability under races and crashes.")
    parser.add_argument("--histories", type=int, default=1000)
    parser.add_argument("--lifecycle-histories", type=int, default=2000)
    parser.add_argument("--crash-trials-per-point", type=int, default=25)
    parser.add_argument("--seed", type=int, default=20260720)
    parser.add_argument("--synchronous", choices=("NORMAL", "FULL"), default="NORMAL")
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="memkernel_reliability_") as tmp:
        base = Path(tmp)
        histories = run_randomized_histories(
            base / "histories.sqlite",
            args.histories,
            args.seed,
            args.synchronous,
        )
        lifecycle_matrix = {}
        for offset, mutation in enumerate(("revoke_evidence", "transfer_receiver"), start=1):
            lifecycle_matrix[mutation] = run_randomized_histories(
                base / f"{mutation}.sqlite",
                args.lifecycle_histories,
                args.seed + offset,
                args.synchronous,
                mutation,
            )
        crash = run_crash_trials(base, args.crash_trials_per_point)

    write_json(args.output_dir / "concurrent_histories.json", histories)
    write_json(args.output_dir / "lifecycle_race_matrix.json", lifecycle_matrix)
    write_json(args.output_dir / "crash_trials.json", crash)
    summary = {
        "concurrent_histories": {
            key: value for key, value in histories.items() if key not in {"violations", "records"}
        },
        "crash_trials": {key: value for key, value in crash.items() if key != "rows"},
        "lifecycle_race_matrix": {
            mutation: {
                key: value
                for key, value in result.items()
                if key not in {"violations", "records"}
            }
            for mutation, result in lifecycle_matrix.items()
        },
    }
    write_json(args.output_dir / "summary.json", summary)
    print(json.dumps(summary, indent=2, sort_keys=True))

    lifecycle_failures = any(
        result["non_linearizable_histories"] or result["final_stale_successes"]
        for result in lifecycle_matrix.values()
    )
    if histories["non_linearizable_histories"] or histories["final_stale_successes"] or lifecycle_failures or crash["violations"]:
        raise SystemExit("reliability violations detected")


if __name__ == "__main__":
    main()
