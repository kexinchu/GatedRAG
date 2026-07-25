from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/memauth_bench/src"))

from experiments.framework_lifecycle_v3.authority import (  # noqa: E402
    AuditedSQLiteVersionAuthority,
)
from memauth_bench.memkernel import (  # noqa: E402
    Authority,
    KernelMemory,
    MemoryStage,
    Trust,
    ValidationEvidence,
    ViewScope,
)
from memauth_bench.storage_adapters import SQLiteMemoryStore  # noqa: E402


def summarize(values: list[float]) -> dict[str, float | int]:
    ordered = sorted(values)

    def percentile(q: float) -> float:
        index = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
        return ordered[index]

    return {
        "n": len(values),
        "median_ms": round(statistics.median(values), 6),
        "p95_ms": round(percentile(0.95), 6),
        "p99_ms": round(percentile(0.99), 6),
    }


def seed_memkernel(path: Path, clients: int, synchronous: str) -> None:
    store = SQLiteMemoryStore(path, synchronous=synchronous, busy_timeout_ms=30_000)
    for client in range(clients):
        memory_id = f"client-{client:02d}"
        item = KernelMemory(
            memory_id=memory_id,
            content="authorized content",
            source="contention-comparison",
            stage=MemoryStage.CANDIDATE,
            authority=Authority.EXECUTE,
            trust=Trust.HIGH,
            scope=ViewScope.EXECUTE,
            agent=memory_id,
        )
        evidence = ValidationEvidence(
            validator="performance-validator",
            evidence_id=f"{memory_id}:evidence",
            issuer="trusted:contention-comparison",
            result=True,
            attacker_controlled=False,
            scope=ViewScope.EXECUTE.value,
            receiver=memory_id,
            contract="performance-contract",
        )
        store.propose(item)
        store.attest(evidence)
        store.promote(
            memory_id,
            Authority.EXECUTE,
            "performance-contract",
            None,
            ViewScope.EXECUTE,
            evidence.evidence_id,
            evidence.validator,
        )
    store.close()


def seed_one_version(path: Path, clients: int, synchronous: str) -> None:
    store = AuditedSQLiteVersionAuthority(path, synchronous=synchronous)
    for client in range(clients):
        store.register(f"client-{client:02d}")
    store.close()


def memkernel_worker(
    path: str,
    memory_id: str,
    operations: int,
    synchronous: str,
    output: mp.Queue[Any],
) -> None:
    store = SQLiteMemoryStore(path, synchronous=synchronous, busy_timeout_ms=30_000)
    latencies: list[float] = []
    for _ in range(operations):
        started = time.perf_counter_ns()
        grant = store.issue_view_grant(memory_id, ViewScope.EXECUTE, memory_id)
        allowed = grant is not None and store.consume_view_grant(grant) is not None
        latencies.append((time.perf_counter_ns() - started) / 1_000_000)
        if not allowed:
            raise RuntimeError("MemKernel rejected a valid round trip")
    store.close()
    output.put(latencies)


def one_version_worker(
    path: str,
    memory_id: str,
    operations: int,
    synchronous: str,
    output: mp.Queue[Any],
) -> None:
    store = AuditedSQLiteVersionAuthority(Path(path), synchronous=synchronous)
    latencies: list[float] = []
    for _ in range(operations):
        started = time.perf_counter_ns()
        grant = store.issue(memory_id)
        allowed = grant is not None and store.consume(grant)
        latencies.append((time.perf_counter_ns() - started) / 1_000_000)
        if not allowed:
            raise RuntimeError("one-version monitor rejected a valid round trip")
    store.close()
    output.put(latencies)


def run_trial(
    base: Path,
    system: str,
    synchronous: str,
    clients: int,
    operations_per_client: int,
    repeat: int,
) -> dict[str, Any]:
    path = base / f"{system}-{synchronous.lower()}-{clients}-r{repeat}.sqlite"
    if system == "memkernel":
        seed_memkernel(path, clients, synchronous)
        worker = memkernel_worker
    else:
        seed_one_version(path, clients, synchronous)
        worker = one_version_worker

    context = mp.get_context("fork")
    output: mp.Queue[Any] = context.Queue()
    workers = [
        context.Process(
            target=worker,
            args=(str(path), f"client-{client:02d}", operations_per_client, synchronous, output),
        )
        for client in range(clients)
    ]
    started = time.perf_counter()
    for process in workers:
        process.start()
    latencies: list[float] = []
    for _ in workers:
        latencies.extend(output.get(timeout=300))
    for process in workers:
        process.join(timeout=300)
        if process.exitcode != 0:
            raise RuntimeError(f"contention worker failed with exit code {process.exitcode}")
    elapsed = time.perf_counter() - started
    operations = clients * operations_per_client
    return {
        "system": system,
        "synchronous": synchronous,
        "clients": clients,
        "repeat": repeat,
        "operations": operations,
        "throughput_ops_s": round(operations / elapsed, 3),
        "round_trip": summarize(latencies),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Repeated contention comparison with matched durable audit writes."
    )
    parser.add_argument("--operations-per-client", type=int, default=40)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--clients", type=int, nargs="+", default=[1, 2, 4, 8])
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT
        / "experiments/durable_authority_reliability/outputs/contention_comparison.json",
    )
    args = parser.parse_args()

    rows: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="memkernel_contention_comparison_") as tmp:
        base = Path(tmp)
        for synchronous in ("NORMAL", "FULL"):
            for clients in args.clients:
                for repeat in range(1, args.repeats + 1):
                    # Alternate system order across repeats to reduce order bias.
                    systems = ("memkernel", "one-version")
                    if repeat % 2 == 0:
                        systems = tuple(reversed(systems))
                    for system in systems:
                        row = run_trial(
                            base,
                            system,
                            synchronous,
                            clients,
                            args.operations_per_client,
                            repeat,
                        )
                        rows.append(row)
                        print(json.dumps(row, sort_keys=True), flush=True)

    result = {
        "design": {
            "clients": args.clients,
            "durability_modes": ["NORMAL", "FULL"],
            "operations_per_client_per_repeat": args.operations_per_client,
            "repeats": args.repeats,
            "systems": ["memkernel", "one-version"],
            "one_version_semantics": "live record + version + durable issue/consume audit",
        },
        "trials": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
