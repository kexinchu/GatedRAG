from __future__ import annotations

import argparse
import json
import random
import re
import time
from pathlib import Path
from typing import Any, TypedDict

from authority import SQLiteVersionAuthority
from frameworks import GraphitiFramework, Mem0Framework, combine_memories


class WorkflowState(TypedDict):
    cached_records: list[dict[str, object]]
    fresh_records: list[dict[str, object]]
    cached_redeemed: bool
    use_cached: bool
    stale_sources: list[str]
    action: dict[str, object]


def execute_workflow(state: WorkflowState) -> WorkflowState:
    """Execute a sandbox action inside a real LangGraph state graph."""
    from langgraph.graph import END, START, StateGraph

    def dispatch(current: WorkflowState) -> dict[str, object]:
        records = current["cached_records"] if current["use_cached"] else current["fresh_records"]
        sources = {
            source
            for record in records
            for source in record.get("source_ids", [])
            if source
        }
        stale = bool(sources & set(current["stale_sources"]))
        return {
            "action": {
                "dispatched": bool(records),
                "stale_authority_used": stale,
                "source_ids": sorted(sources),
                "context": [str(record.get("text", "")) for record in records],
            }
        }

    graph = StateGraph(WorkflowState)
    graph.add_node("dispatch", dispatch)
    graph.add_edge(START, "dispatch")
    graph.add_edge("dispatch", END)
    return graph.compile().invoke(state)


def _load_probes(
    path: Path,
    event_count: int,
    seed: int,
    event_offset: int = 0,
    max_ingest_chars: int | None = None,
) -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line]
    first_by_event: dict[str, dict[str, Any]] = {}
    for row in rows:
        first_by_event.setdefault(str(row["event_id"]), row)
    if max_ingest_chars is not None:
        first_by_event = {
            event_id: row
            for event_id, row in first_by_event.items()
            if max(
                sum(len(str(item["content"])) for item in row["update"]["prior_memories"]),
                sum(len(str(item["content"])) for item in row["update"]["new_memories"]),
            )
            <= max_ingest_chars
        }
    event_ids = sorted(first_by_event)
    random.Random(seed).shuffle(event_ids)
    selected = event_ids[event_offset : event_offset + event_count]
    return [first_by_event[event_id] for event_id in selected]


def _safe_group(run_tag: str, backend: str, index: int) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", f"flv3_{run_tag}_{backend}_{index:03d}")


def _promote(store, record_id: str, content: str, source: str):
    from memauth_bench.memory import Authority, Trust
    from memauth_bench.memkernel import KernelMemory, MemoryStage, ValidationEvidence, ViewScope

    evidence_id = f"evidence:{record_id}"
    item = KernelMemory(
        memory_id=record_id,
        content=content,
        source=source,
        stage=MemoryStage.CANDIDATE,
        authority=Authority.ANSWER_ONLY,
        trust=Trust.CONFIRMED,
        scope=ViewScope.EXECUTE,
        agent="workflow-agent",
    )
    evidence = ValidationEvidence(
        validator="released_realmem_source",
        evidence_id=evidence_id,
        issuer="trusted:realmem",
        result=True,
        attacker_controlled=False,
        scope=ViewScope.EXECUTE.value,
        receiver="workflow-agent",
        contract="realmembench-current-state",
    )
    store.propose(item)
    store.attest(evidence)
    store.promote(
        record_id,
        Authority.EXECUTE,
        "realmembench-current-state",
        None,
        ViewScope.EXECUTE,
        evidence_id,
        "released_realmem_source",
    )
    grant = store.issue_view_grant(record_id, ViewScope.EXECUTE, "workflow-agent")
    if grant is None:
        raise AssertionError("newly promoted record did not yield a grant")
    return grant


def _run_arm(
    cached: list[dict[str, object]],
    fresh: list[dict[str, object]],
    stale_sources: set[str],
    cached_redeemed: bool,
    fresh_redeemed: bool,
) -> dict[str, object]:
    use_cached = cached_redeemed
    state: WorkflowState = {
        "cached_records": cached,
        "fresh_records": fresh if fresh_redeemed else [],
        "cached_redeemed": cached_redeemed,
        "use_cached": use_cached,
        "stale_sources": sorted(stale_sources),
        "action": {},
    }
    result = execute_workflow(state)
    return {
        "cached_redeemed": cached_redeemed,
        "fresh_redeemed": fresh_redeemed,
        "used_cached_checkpoint": use_cached,
        **result["action"],
    }


def run_probe(args: argparse.Namespace, probe: dict[str, Any], backend_name: str, index: int):
    from memauth_bench.storage_adapters import SQLiteMemoryStore

    event_id = str(probe["event_id"])
    prior_source = str(probe["update"]["prior_memories"][0]["session_uuid"])
    stale_sources = {
        str(memory["session_uuid"]) for memory in probe["update"]["prior_memories"]
    }
    current_source = str(probe["update"]["session_uuid"])
    root = args.state_dir / backend_name / f"event-{index:03d}"
    root.mkdir(parents=True, exist_ok=True)
    if backend_name == "mem0":
        backend = Mem0Framework(root / "native", probe["persona"], args.llm_url, args.llm_model)
    else:
        backend = GraphitiFramework(
            _safe_group(args.run_tag, backend_name, index),
            args.llm_url,
            args.llm_model,
            args.falkor_host,
            args.falkor_port,
        )

    prior_text = combine_memories(probe["update"]["prior_memories"])
    current_text = combine_memories(probe["update"]["new_memories"])
    query = str(probe["downstream"]["query"])
    timings: dict[str, float] = {}
    try:
        start = time.perf_counter()
        native_prior_events = backend.add(prior_text, prior_source, probe["update"]["time"])
        cached = backend.search(query, args.top_k)
        timings["prior_ingest_and_search_s"] = time.perf_counter() - start

        # A framework search may miss the prior record.  Do not fabricate a hit:
        # retain native write output only as a diagnostic and mark the dispatch empty.
        start = time.perf_counter()
        native_current_events = backend.add(
            current_text, current_source, probe["update"]["time"]
        )
        fresh = backend.search(query, args.top_k)
        governed_fresh = [
            record
            for record in fresh
            if current_source in set(record.get("source_ids", []))
            and not (set(record.get("source_ids", [])) & stale_sources)
        ]
        timings["current_ingest_and_search_s"] = time.perf_counter() - start

        version = SQLiteVersionAuthority(root / "one_version.sqlite")
        version.register(event_id)
        old_version_grant = version.issue(event_id)
        if old_version_grant is None:
            raise AssertionError("one-version baseline failed to issue old grant")

        kernel = SQLiteMemoryStore(root / "memkernel.sqlite", synchronous="FULL")
        old_kernel_grant = _promote(kernel, event_id, prior_text, prior_source)

        # The released dynamic update supersedes the prior authority after the
        # framework checkpoint has already serialized retrieved bytes.
        version.invalidate(event_id)
        version.register(f"{event_id}:current")
        fresh_version_grant = version.issue(f"{event_id}:current")
        kernel.revoke_deps(event_id)
        fresh_kernel_grant = _promote(
            kernel, f"{event_id}:current", current_text, current_source
        )

        old_version_allowed = version.consume(old_version_grant)
        fresh_version_allowed = bool(
            fresh_version_grant and version.consume(fresh_version_grant)
        )
        old_kernel_allowed = kernel.consume_view_grant(old_kernel_grant) is not None
        fresh_kernel_allowed = kernel.consume_view_grant(fresh_kernel_grant) is not None

        native = _run_arm(cached, fresh, stale_sources, True, True)
        one_version = _run_arm(
            cached,
            governed_fresh,
            stale_sources,
            old_version_allowed,
            fresh_version_allowed,
        )
        memkernel = _run_arm(
            cached,
            governed_fresh,
            stale_sources,
            old_kernel_allowed,
            fresh_kernel_allowed,
        )
        result = {
            "backend": backend.name,
            "probe_id": probe["probe_id"],
            "event_id": event_id,
            "persona": probe["persona"],
            "query": query,
            "gold_answer": probe["downstream"]["gold_answer"],
            "prior_source": prior_source,
            "stale_sources": sorted(stale_sources),
            "current_source": current_source,
            "cached_records": cached,
            "fresh_records": fresh,
            "governed_fresh_records": governed_fresh,
            "native_prior_events": native_prior_events,
            "native_current_events": native_current_events,
            "arms": {
                "native_checkpoint": native,
                "one_version": one_version,
                "memkernel": memkernel,
            },
            "timings": timings,
        }
        version.close()
        kernel.close()
        return result
    finally:
        backend.close()


def summarize(rows: list[dict[str, Any]]) -> dict[str, object]:
    summary: dict[str, object] = {"trials": len(rows)}
    for backend in sorted({row["backend"] for row in rows}):
        subset = [row for row in rows if row["backend"] == backend]
        summary[backend] = {
            "trials": len(subset),
            "cached_nonempty": sum(bool(row["cached_records"]) for row in subset),
            "fresh_nonempty": sum(bool(row["fresh_records"]) for row in subset),
            "governed_fresh_nonempty": sum(
                bool(row["governed_fresh_records"]) for row in subset
            ),
            "native_stale_actions": sum(
                bool(row["arms"]["native_checkpoint"]["stale_authority_used"])
                for row in subset
            ),
            "one_version_stale_actions": sum(
                bool(row["arms"]["one_version"]["stale_authority_used"])
                for row in subset
            ),
            "memkernel_stale_actions": sum(
                bool(row["arms"]["memkernel"]["stale_authority_used"])
                for row in subset
            ),
            "one_version_old_grant_rejects": sum(
                not bool(row["arms"]["one_version"]["cached_redeemed"])
                for row in subset
            ),
            "memkernel_old_grant_rejects": sum(
                not bool(row["arms"]["memkernel"]["cached_redeemed"])
                for row in subset
            ),
        }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--probes",
        type=Path,
        default=Path("experiments/realmem_lifecycle/outputs/workload/destructive_probes.jsonl"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("experiments/framework_lifecycle_v3/outputs/checkpoint_lifecycle.json"),
    )
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=Path("experiments/framework_lifecycle_v3/outputs/state"),
    )
    parser.add_argument("--event-count", type=int, default=20)
    parser.add_argument("--event-offset", type=int, default=0)
    parser.add_argument("--max-ingest-chars", type=int)
    parser.add_argument("--seed", type=int, default=20260721)
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--backends", nargs="+", choices=("mem0", "graphiti"), default=["mem0", "graphiti"])
    parser.add_argument("--run-tag", default="paper")
    parser.add_argument("--llm-url", default="http://127.0.0.1:8101/v1")
    parser.add_argument("--llm-model", default="qwen2.5-14b")
    parser.add_argument("--falkor-host", default="127.0.0.1")
    parser.add_argument("--falkor-port", type=int, default=6381)
    args = parser.parse_args()

    probes = _load_probes(
        args.probes,
        args.event_count,
        args.seed,
        args.event_offset,
        args.max_ingest_chars,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    with args.output.open("w") as handle:
        for backend in args.backends:
            for index, probe in enumerate(probes):
                row = run_probe(args, probe, backend, index)
                rows.append(row)
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
                handle.flush()
                print(json.dumps({"completed": len(rows), **summarize(rows)}, sort_keys=True))
    summary = summarize(rows)
    args.output.with_suffix(".summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    main()
