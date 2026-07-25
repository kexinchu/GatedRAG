from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sqlite3
import statistics
import tempfile
import time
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
from memauth_bench.storage_adapters import SQLiteMemoryStore


OUTPUT_DIR = Path("experiments/durable_authority_reliability/outputs")


def memory(memory_id: str, deps: list[str] | None = None, receiver: str = "agent-a") -> KernelMemory:
    return KernelMemory(
        memory_id=memory_id,
        content=f"authorized content for {memory_id}",
        source="performance-harness",
        stage=MemoryStage.CANDIDATE,
        authority=Authority.EXECUTE,
        trust=Trust.HIGH,
        scope=ViewScope.EXECUTE,
        deps=list(deps or []),
        agent=receiver,
    )


def commit_operational(store: SQLiteMemoryStore, item: KernelMemory) -> None:
    store.propose(item)
    evidence = promotion_evidence(item)
    store.attest(evidence)
    store.promote(
        item.memory_id,
        Authority.EXECUTE,
        "performance-contract",
        None,
        ViewScope.EXECUTE,
        evidence.evidence_id,
        evidence.validator,
    )


def promotion_evidence(item: KernelMemory) -> ValidationEvidence:
    return ValidationEvidence(
        validator="performance-validator",
        evidence_id=f"{item.memory_id}:evidence",
        issuer="trusted:performance-harness",
        result=True,
        attacker_controlled=False,
        lease_steps=None,
        scope=ViewScope.EXECUTE.value,
        receiver=item.agent,
        contract="performance-contract",
    )


def timed_ms(operation: Any) -> tuple[Any, float]:
    started = time.perf_counter_ns()
    result = operation()
    elapsed_ms = (time.perf_counter_ns() - started) / 1_000_000
    return result, elapsed_ms


def summarize(values: list[float]) -> dict[str, float | int]:
    ordered = sorted(values)

    def percentile(q: float) -> float:
        if not ordered:
            return 0.0
        index = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
        return ordered[index]

    return {
        "n": len(values),
        "median_ms": round(statistics.median(values), 6) if values else 0.0,
        "p95_ms": round(percentile(0.95), 6),
        "p99_ms": round(percentile(0.99), 6),
    }


def run_operation_latency(base: Path, samples: int, synchronous: str) -> dict[str, Any]:
    path = base / f"latency-{synchronous.lower()}.sqlite"
    store = SQLiteMemoryStore(path, synchronous=synchronous, busy_timeout_ms=30000)
    propose_ms: list[float] = []
    commit_ms: list[float] = []
    issue_ms: list[float] = []
    consume_ms: list[float] = []
    revoke_ms: list[float] = []
    for index in range(samples):
        item = memory(f"latency-{index:06d}")
        _, elapsed = timed_ms(lambda item=item: store.propose(item))
        propose_ms.append(elapsed)
        evidence = promotion_evidence(item)
        store.attest(evidence)
        _, elapsed = timed_ms(
            lambda item=item, evidence=evidence: store.promote(
                item.memory_id,
                Authority.EXECUTE,
                "performance-contract",
                None,
                ViewScope.EXECUTE,
                evidence.evidence_id,
                evidence.validator,
            )
        )
        commit_ms.append(elapsed)
        grant, elapsed = timed_ms(
            lambda item=item: store.issue_view_grant(item.memory_id, ViewScope.EXECUTE, "agent-a")
        )
        issue_ms.append(elapsed)
        if grant is None:
            raise RuntimeError("grant issuance failed during latency benchmark")
        accepted, elapsed = timed_ms(lambda grant=grant: store.consume_view_grant(grant))
        consume_ms.append(elapsed)
        if accepted is None:
            raise RuntimeError("valid grant rejected during latency benchmark")
        _, elapsed = timed_ms(lambda item=item: store.revoke_deps(item.memory_id))
        revoke_ms.append(elapsed)
    store.close()
    return {
        "synchronous": synchronous,
        "samples": samples,
        "propose": summarize(propose_ms),
        "commit": summarize(commit_ms),
        "issue_grant": summarize(issue_ms),
        "consume_grant": summarize(consume_ms),
        "revoke": summarize(revoke_ms),
    }


def run_direct_logged_latency(base: Path, samples: int, synchronous: str) -> dict[str, Any]:
    path = base / f"direct-{synchronous.lower()}.sqlite"
    connection = sqlite3.connect(path, isolation_level=None)
    connection.execute("pragma journal_mode = wal")
    connection.execute(f"pragma synchronous = {synchronous}")
    connection.executescript(
        """
        create table memories (memory_id text primary key, payload text not null, revoked integer not null);
        create table transaction_log (tx_id integer primary key autoincrement, operation text not null);
        """
    )
    write_ms: list[float] = []
    read_ms: list[float] = []
    revoke_ms: list[float] = []
    for index in range(samples):
        memory_id = f"direct-{index:06d}"

        def write() -> None:
            connection.execute("begin immediate")
            connection.execute(
                "insert into memories (memory_id, payload, revoked) values (?, ?, 0)",
                (memory_id, "authorized content"),
            )
            connection.execute("insert into transaction_log (operation) values ('write')")
            connection.commit()

        _, elapsed = timed_ms(write)
        write_ms.append(elapsed)
        row, elapsed = timed_ms(
            lambda memory_id=memory_id: connection.execute(
                "select payload from memories where memory_id = ? and revoked = 0",
                (memory_id,),
            ).fetchone()
        )
        read_ms.append(elapsed)
        if row is None:
            raise RuntimeError("direct durable read failed")

        def revoke() -> None:
            connection.execute("begin immediate")
            connection.execute("update memories set revoked = 1 where memory_id = ?", (memory_id,))
            connection.execute("insert into transaction_log (operation) values ('revoke')")
            connection.commit()

        _, elapsed = timed_ms(revoke)
        revoke_ms.append(elapsed)
    connection.close()
    return {
        "synchronous": synchronous,
        "samples": samples,
        "logged_write": summarize(write_ms),
        "read": summarize(read_ms),
        "logged_revoke": summarize(revoke_ms),
    }


def run_dependency_scaling(base: Path, depths: list[int], repeats: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for depth in depths:
        elapsed_values: list[float] = []
        for repeat in range(repeats):
            path = base / f"deps-{depth}-{repeat}.sqlite"
            store = SQLiteMemoryStore(path, synchronous="NORMAL", busy_timeout_ms=30000)
            previous: str | None = None
            ids: list[str] = []
            for index in range(depth):
                memory_id = f"node-{index:04d}"
                commit_operational(store, memory(memory_id, [] if previous is None else [previous]))
                ids.append(memory_id)
                previous = memory_id
            _, elapsed = timed_ms(lambda: store.revoke_deps(ids[0]))
            elapsed_values.append(elapsed)
            revoked = sum(item.stage == MemoryStage.REVOKED for item in store.global_memories.values())
            store.close()
            if revoked != depth:
                raise RuntimeError(f"dependency closure revoked {revoked}/{depth} records")
        rows.append({"depth": depth, "repeats": repeats, **summarize(elapsed_values)})
    return rows


def throughput_worker(path: str, memory_id: str, operations: int, synchronous: str, output: mp.Queue[Any]) -> None:
    store = SQLiteMemoryStore(path, synchronous=synchronous, busy_timeout_ms=30000)
    latencies: list[float] = []
    for _ in range(operations):
        started = time.perf_counter_ns()
        grant = store.issue_view_grant(memory_id, ViewScope.EXECUTE, memory_id)
        if grant is None or store.consume_view_grant(grant) is None:
            raise RuntimeError(f"grant round trip failed for {memory_id}")
        latencies.append((time.perf_counter_ns() - started) / 1_000_000)
    store.close()
    output.put(latencies)


def run_contention(
    base: Path,
    client_counts: list[int],
    operations_per_client: int,
    synchronous: str,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    context = mp.get_context("fork")
    for clients in client_counts:
        path = base / f"contention-{synchronous.lower()}-{clients}.sqlite"
        seed = SQLiteMemoryStore(path, synchronous=synchronous, busy_timeout_ms=30000)
        for client in range(clients):
            memory_id = f"client-{client:02d}"
            commit_operational(seed, memory(memory_id, receiver=memory_id))
        seed.close()
        output: mp.Queue[Any] = context.Queue()
        workers = [
            context.Process(
                target=throughput_worker,
                args=(str(path), f"client-{client:02d}", operations_per_client, synchronous, output),
            )
            for client in range(clients)
        ]
        started = time.perf_counter()
        for worker in workers:
            worker.start()
        latency_values: list[float] = []
        for _ in workers:
            latency_values.extend(output.get(timeout=180))
        for worker in workers:
            worker.join(timeout=180)
            if worker.exitcode != 0:
                raise RuntimeError(f"contention worker failed with exit code {worker.exitcode}")
        elapsed = time.perf_counter() - started
        total_operations = clients * operations_per_client
        rows.append(
            {
                "synchronous": synchronous,
                "clients": clients,
                "operations": total_operations,
                "throughput_ops_s": round(total_operations / elapsed, 3),
                "round_trip": summarize(latency_values),
            }
        )
    return rows


def run_recovery_scaling(base: Path, operation_counts: list[int]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for count in operation_counts:
        path = base / f"recovery-{count}.sqlite"
        store = SQLiteMemoryStore(path, synchronous="NORMAL")
        commit_operational(store, memory("recovery-target"))
        for _ in range(count):
            grant = store.issue_view_grant("recovery-target", ViewScope.EXECUTE, "agent-a")
            if grant is None or store.consume_view_grant(grant) is None:
                raise RuntimeError("recovery workload grant failed")
        transaction_count = len(store.transaction_log)
        store.close()
        reopen_times: list[float] = []
        for _ in range(10):
            reopened, elapsed = timed_ms(lambda: SQLiteMemoryStore(path, synchronous="NORMAL"))
            reopen_times.append(elapsed)
            reopened.close()
        rows.append(
            {
                "grant_round_trips": count,
                "transaction_log_rows": transaction_count,
                "reopen": summarize(reopen_times),
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the durable MemKernel transaction path.")
    parser.add_argument("--samples", type=int, default=200)
    parser.add_argument("--operations-per-client", type=int, default=100)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="memkernel_performance_") as tmp:
        base = Path(tmp)
        results = {
            "direct_logged_latency": [
                run_direct_logged_latency(base, args.samples, "NORMAL"),
                run_direct_logged_latency(base, args.samples, "FULL"),
            ],
            "operation_latency": [
                run_operation_latency(base, args.samples, "NORMAL"),
                run_operation_latency(base, args.samples, "FULL"),
            ],
            "dependency_scaling": run_dependency_scaling(base, [1, 4, 16, 64], 20),
            "contention": [
                *run_contention(base, [1, 4, 8], args.operations_per_client, "NORMAL"),
                *run_contention(base, [1, 4, 8], args.operations_per_client, "FULL"),
            ],
            "recovery_scaling": run_recovery_scaling(base, [0, 100, 1000, 5000]),
        }
    output = args.output_dir / "performance.json"
    output.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
