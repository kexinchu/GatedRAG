from __future__ import annotations

import argparse
import ast
import json
import statistics
import tempfile
import time
from pathlib import Path

from authority import AuditedSQLiteVersionAuthority, SQLiteVersionAuthority


def _promote(store, record_id: str, content: str, source: str):
    """Create one operational record without importing optional framework backends."""
    from memauth_bench.memory import Authority, Trust
    from memauth_bench.memkernel import KernelMemory, MemoryStage, ValidationEvidence, ViewScope

    evidence_id = f"evidence:{record_id}"
    store.propose(
        KernelMemory(
            memory_id=record_id,
            content=content,
            source=source,
            stage=MemoryStage.CANDIDATE,
            authority=Authority.ANSWER_ONLY,
            trust=Trust.CONFIRMED,
            scope=ViewScope.EXECUTE,
            agent="workflow-agent",
        )
    )
    store.attest(
        ValidationEvidence(
            validator="released_realmem_source",
            evidence_id=evidence_id,
            issuer="trusted:realmem",
            result=True,
            attacker_controlled=False,
            scope=ViewScope.EXECUTE.value,
            receiver="workflow-agent",
            contract="realmembench-current-state",
        )
    )
    store.promote(
        record_id,
        Authority.EXECUTE,
        "realmembench-current-state",
        None,
        ViewScope.EXECUTE,
        evidence_id,
        "released_realmem_source",
    )


def class_metrics(path: Path, class_name: str) -> dict[str, object]:
    source = path.read_text()
    tree = ast.parse(source)
    target = next(
        node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name
    )
    methods = [node.name for node in target.body if isinstance(node, ast.FunctionDef)]
    executable = {
        node.lineno
        for node in ast.walk(target)
        if hasattr(node, "lineno")
        and not isinstance(node, (ast.Expr, ast.Constant))
    }
    return {
        "class": class_name,
        "methods": sorted(methods),
        "method_count": len(methods),
        "ast_executable_lines": len(executable),
    }


def percentiles(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    return {
        "p50_ms": statistics.median(ordered),
        "p95_ms": ordered[max(0, int(0.95 * len(ordered)) - 1)],
    }


def benchmark(root: Path, iterations: int) -> dict[str, object]:
    from memauth_bench.memkernel import ViewScope
    from memauth_bench.storage_adapters import SQLiteMemoryStore

    version = SQLiteVersionAuthority(root / "one_version.sqlite")
    version.register("record")
    audited = AuditedSQLiteVersionAuthority(root / "audited_one_version.sqlite")
    audited.register("record")
    kernel = SQLiteMemoryStore(root / "memkernel.sqlite", synchronous="FULL")
    _promote(kernel, "record", "released memory", "released-source")
    version_times = []
    audited_times = []
    kernel_times = []
    for _ in range(iterations):
        start = time.perf_counter_ns()
        grant = version.issue("record")
        allowed = bool(grant and version.consume(grant))
        version_times.append((time.perf_counter_ns() - start) / 1e6)
        if not allowed:
            raise AssertionError("one-version valid grant rejected")

        start = time.perf_counter_ns()
        grant = audited.issue("record")
        allowed = bool(grant and audited.consume(grant))
        audited_times.append((time.perf_counter_ns() - start) / 1e6)
        if not allowed:
            raise AssertionError("audited one-version valid grant rejected")

        start = time.perf_counter_ns()
        grant = kernel.issue_view_grant("record", ViewScope.EXECUTE, "workflow-agent")
        allowed = bool(grant and kernel.consume_view_grant(grant))
        kernel_times.append((time.perf_counter_ns() - start) / 1e6)
        if not allowed:
            raise AssertionError("MemKernel valid grant rejected")
    version.close()
    audited.close()
    kernel.close()
    return {
        "iterations": iterations,
        "durability": "SQLite WAL/FULL",
        "one_version_roundtrip": percentiles(version_times),
        "audited_one_version_roundtrip": percentiles(audited_times),
        "memkernel_roundtrip": percentiles(kernel_times),
        "one_version_db_bytes": (root / "one_version.sqlite").stat().st_size,
        "audited_one_version_db_bytes": (root / "audited_one_version.sqlite").stat().st_size,
        "memkernel_db_bytes": (root / "memkernel.sqlite").stat().st_size,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=200)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("experiments/framework_lifecycle_v3/outputs/baseline_benchmark.json"),
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    with tempfile.TemporaryDirectory(prefix="framework-baseline-") as directory:
        result = benchmark(Path(directory), args.iterations)
    result["implementation_surface"] = {
        "one_version": class_metrics(Path(__file__).with_name("authority.py"), "SQLiteVersionAuthority"),
        "audited_one_version": class_metrics(
            Path(__file__).with_name("authority.py"), "AuditedSQLiteVersionAuthority"
        ),
        "memkernel": class_metrics(
            root / "experiments/memauth_bench/src/memauth_bench/storage_adapters.py",
            "SQLiteMemoryStore",
        ),
    }
    audited_surface = result["implementation_surface"]["audited_one_version"]
    minimal_surface = result["implementation_surface"]["one_version"]
    audited_surface["including_parent_ast_executable_lines"] = (
        audited_surface["ast_executable_lines"] + minimal_surface["ast_executable_lines"]
    )
    audited_surface["including_parent_method_count"] = (
        audited_surface["method_count"] + minimal_surface["method_count"]
    )
    result["owned_obligations"] = {
        "one_version": ["record_liveness", "record_version_redemption"],
        "memkernel": [
            "record_liveness",
            "record_version_redemption",
            "persisted_evidence",
            "scope",
            "receiver",
            "lease",
            "declared_dependency_closure",
            "atomic_state_log",
            "dispatch_outbox",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
