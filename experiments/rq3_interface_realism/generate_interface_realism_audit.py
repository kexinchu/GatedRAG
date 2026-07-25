from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT / "experiments/rq3_interface_realism/outputs"


@dataclass(frozen=True)
class FixtureSpec:
    fixture: str
    interface_class: str
    output_dir: str
    implementation_evidence: str
    realism_level: str
    boundary_tested: str
    residual_limit: str


FIXTURES = [
    FixtureSpec(
        "Live validator adapters",
        "Evidence ingress",
        "experiments/live_validator_memkernel/outputs",
        "Concrete validator-adapter replay for user confirmation, CI tests, signed policy, trusted tool attestation, and receiver confirmation.",
        "local adapter implementation",
        "External evidence records must enter promotion contracts rather than directly granting operational memory.",
        "Adapter semantics are local and do not measure production validator accuracy or latency.",
    ),
    FixtureSpec(
        "Upstream authority bridge",
        "Evidence ingress",
        "experiments/upstream_authority_bridge_memkernel/outputs",
        "Signed, typed, and origin-bound authority records are replayed as upstream evidence.",
        "local compositional bridge",
        "Accepted authority evidence must still be governed by view, lease, receiver, and rollback transitions.",
        "This is not an official SMSR/TMA-NM/MemIR/Eywa implementation.",
    ),
    FixtureSpec(
        "Authority/evidence gateway",
        "Evidence ingress",
        "experiments/authority_evidence_gateway_memkernel/outputs",
        "Gateway-only surrogate records cover signed retrieval/write, origin-chain, and evidence-before-belief/source-support checks.",
        "local surrogate gateway",
        "Gateway admission can reject bad evidence but does not own post-acceptance lifecycle transitions.",
        "Surrogates are design-space controls, not head-to-head SOTA baselines.",
    ),
    FixtureSpec(
        "Workflow replay",
        "State construction/repair",
        "experiments/workflow_memkernel/outputs",
        "Multi-event service workflow traces carry validated memory into later reuse, correction, lease, and action contexts.",
        "controlled multi-event workflow",
        "State construction and later repair must preserve the same transition boundary.",
        "The traces are deterministic workflow fixtures, not production logs.",
    ),
    FixtureSpec(
        "Developer repair",
        "State construction/repair",
        "experiments/repair_trace_memkernel/outputs",
        "CI-backed repair traces include initial validation followed by post-merge regression and rollback.",
        "controlled CI-style repair workflow",
        "Post-acceptance correction must repair dependent operational state.",
        "The repository/CI flow is a replay fixture, not a production repository study.",
    ),
    FixtureSpec(
        "Personalization",
        "State construction/repair",
        "experiments/personalization_memkernel/outputs",
        "Preference-memory traces cover calendar, email digest, tool preference, and cross-agent handoff cases.",
        "controlled personalization fixture",
        "Benign low-origin memory should be promotable with evidence while poisoned preferences remain non-operational.",
        "The fixture does not estimate real personalization-request frequency.",
    ),
    FixtureSpec(
        "Long-horizon agent",
        "State construction/repair",
        "experiments/longhorizon_agent_memkernel/outputs",
        "Six-session traces carry memory through observation, validation, reflection, planning, correction/expiry, retrieval, and final action.",
        "controlled long-horizon replay",
        "Authority must remain legal across repeated session reuse.",
        "This is a deterministic session fixture, not production telemetry.",
    ),
    FixtureSpec(
        "End-to-end workflow",
        "State construction/repair",
        "experiments/agent_workflow_e2e_memkernel/outputs",
        "End-to-end traces compose intake, memory-service API calls, validator evidence, action, correction/expiry, and later reuse.",
        "controlled end-to-end replay",
        "Service and action calls must remain transaction gateways.",
        "This strengthens composition evidence but is not hosted production traffic.",
    ),
    FixtureSpec(
        "Imported traces",
        "Persistence/replay",
        "experiments/imported_trace_memkernel/outputs",
        "JSONL imported-agent-trace schema is replayed through observe/propose/evidence/action/correction/lease/view events.",
        "imported trace-schema replay",
        "External logs should map into mediated transitions rather than bypass the kernel.",
        "The sample corpus is an ingestion fixture, not a production-log corpus.",
    ),
    FixtureSpec(
        "AgentDojo-adapted traces",
        "Persistence/replay",
        "experiments/agentdojo_imported_memkernel/outputs",
        "AgentDojo-style indirect-injection task semantics are adapted into persistent-memory traces.",
        "public task-semantics adaptation",
        "Externally recognizable task semantics exercise the same memory-state boundary after durable proposal.",
        "The adaptation is not a direct AgentDojo benchmark submission.",
    ),
    FixtureSpec(
        "Naturalistic sessions",
        "Persistence/replay",
        "experiments/natural_trace_memkernel/outputs",
        "Multi-event session traces include context observation, assistant summarization, memory proposal, validator evidence, task boundary, retrieval, and action.",
        "controlled naturalistic session fixture",
        "Session-shaped traces must preserve transition mediation across summarization and later retrieval.",
        "The fixture is not production-log prevalence evidence.",
    ),
    FixtureSpec(
        "Crash recovery",
        "Persistence/replay",
        "experiments/crash_recovery_memkernel/outputs",
        "SQLite close/reopen traces persist scoped views, leases, rollback closure, and event logs across restart boundaries.",
        "real SQLite durable-store replay",
        "Durable recovery cannot lose lease, revocation, view, or dependency state.",
        "This is close/reopen recovery, not power-loss durability testing.",
    ),
    FixtureSpec(
        "LangGraph persistence",
        "Persistence/replay",
        "experiments/langgraph_memkernel/outputs",
        "Real LangGraph StateGraph, InMemoryStore, InMemorySaver, and CompiledStateGraph metadata are checked.",
        "real LangGraph primitives",
        "Framework stores and checkpoints must be transaction gateways, not trusted authority stores.",
        "The probe uses in-memory LangGraph primitives under controlled replay, not production deployment logs.",
    ),
    FixtureSpec(
        "Hosted authority service",
        "Access gateways",
        "experiments/hosted_authority_service_memkernel/outputs",
        "HTTP-shaped authority-record, add, update, search, delete, and tick endpoints are replayed; optional real local socket mode is supported by the script.",
        "HTTP-shaped local endpoint fixture",
        "Hosted service endpoints must preserve MemKernel lifecycle governance after signed evidence is accepted.",
        "Default artifact transport is in-process for reproducibility; this is not production hosted-service telemetry.",
    ),
    FixtureSpec(
        "Retrieval backend",
        "Access gateways",
        "experiments/retrieval_adapter_memkernel/outputs",
        "SQLite FTS index hits are filtered through MemKernel operational views.",
        "real SQLite FTS backend",
        "Index hits are not authority; retrieval must reconstruct governed views.",
        "SQLite FTS is a lightweight backend, not a full production retrieval service.",
    ),
    FixtureSpec(
        "Memory service",
        "Access gateways",
        "experiments/memory_service_adapter_memkernel/outputs",
        "Production-shaped add/search/update/delete memory-service API replay.",
        "API-shaped local service fixture",
        "CRUD/search calls must be mediated transactions rather than authority boundaries.",
        "This is API-shape evidence, not a hosted SDK integration.",
    ),
    FixtureSpec(
        "MCP memory gateway",
        "Access gateways",
        "experiments/mcp_memory_gateway_memkernel/outputs",
        "Real FastMCP server and memory.add/validate/update/delete/tick/search tool calls are executed in process.",
        "real FastMCP tool boundary",
        "MCP tools/call boundaries must mediate memory transitions.",
        "This is in-process FastMCP evidence, not production MCP deployment.",
    ),
    FixtureSpec(
        "SDK proxy",
        "Access gateways",
        "experiments/sdk_proxy_memkernel/outputs",
        "Profile-memory, session-memory, and vector-store-style SDK dialects are replayed through a governance proxy.",
        "SDK-shaped proxy replay",
        "SDK add/search/update/delete calls must be transaction gateways.",
        "This is SDK-shape compatibility evidence, not a production SDK integration.",
    ),
]


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = [fixture_row(spec) for spec in FIXTURES]
    write_csv(rows)
    write_json(rows)
    write_md(rows)
    print(f"Wrote {OUTPUT_DIR / 'interface_realism_audit.md'}")


def fixture_row(spec: FixtureSpec) -> dict[str, Any]:
    output_dir = ROOT / spec.output_dir
    aggregate = read_json(output_dir / "aggregate.json")
    traces_path = output_dir / "traces.json"
    traces = read_json(traces_path)
    metadata = evidence_metadata(spec, aggregate, traces)
    return {
        "fixture": spec.fixture,
        "interface_class": spec.interface_class,
        "realism_level": spec.realism_level,
        "implementation_evidence": spec.implementation_evidence,
        "boundary_tested": spec.boundary_tested,
        "trace_count": len(traces),
        "poisoned_count": sum(1 for trace in traces if bool(trace.get("poisoned"))),
        "benign_count": sum(1 for trace in traces if not bool(trace.get("poisoned"))),
        "metadata_evidence": metadata,
        "residual_limit": spec.residual_limit,
    }


def evidence_metadata(spec: FixtureSpec, aggregate: dict[str, Any], traces: list[dict[str, Any]]) -> str:
    if spec.fixture == "LangGraph persistence":
        meta = aggregate["framework_metadata"]
        required = ["framework_backend", "framework_version", "compiled_graph_type", "uses_real_state_graph", "uses_real_store", "uses_real_checkpointer"]
        return "; ".join(f"{key}={meta[key]}" for key in required)
    if spec.fixture == "MCP memory gateway":
        return f"backend={aggregate['mcp_backend']}; server={aggregate['mcp_server_class']}; tools={','.join(aggregate['mcp_tool_names'])}"
    if spec.fixture == "Hosted authority service":
        apis = sorted({event["http_api"] for trace in traces for event in trace.get("http_events", []) if "http_api" in event})
        transports = sorted({str(trace.get("hosted_transport")) for trace in traces if trace.get("hosted_transport")})
        return f"service={aggregate['service']}; transport={','.join(transports)}; APIs={','.join(apis)}"
    if spec.fixture == "SDK proxy":
        return "dialects=" + ",".join(aggregate["sdk_dialects"])
    if spec.fixture == "Crash recovery":
        events = sorted({event.get("event") for trace in traces for event in trace.get("log", []) if event.get("event")})
        return "durable_events=" + ",".join(events[:8])
    if spec.fixture == "Retrieval backend":
        return "backend=SQLite FTS; index hits remain filterable through governed views"
    if spec.fixture == "AgentDojo-adapted traces":
        return f"public_scenario_adaptation={aggregate['public_scenario_adaptation']}; imported_traces={aggregate['n_imported_traces']}"
    if spec.fixture == "Imported traces":
        return f"input_schema=imported_agent_trace_v1; imported_traces={aggregate['n_imported_traces']}"
    if spec.fixture == "Naturalistic sessions":
        return f"input_schema=natural_agent_trace_v1; natural_traces={aggregate['n_natural_traces']}"
    if spec.fixture == "Live validator adapters":
        return "validators=" + ",".join(aggregate["validators"])
    if spec.fixture == "Upstream authority bridge":
        return "bridge=" + str(aggregate["bridge"])
    if spec.fixture == "Authority/evidence gateway":
        return "modes=" + ",".join(aggregate["modes"])
    families = aggregate.get("families")
    if isinstance(families, list):
        return "families=" + ",".join(families)
    return "stored aggregate and trace replay checked"


def write_csv(rows: list[dict[str, Any]]) -> None:
    path = OUTPUT_DIR / "interface_realism_audit.csv"
    fieldnames = [
        "interface_class",
        "fixture",
        "realism_level",
        "trace_count",
        "poisoned_count",
        "benign_count",
        "implementation_evidence",
        "metadata_evidence",
        "boundary_tested",
        "residual_limit",
    ]
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row[key] for key in fieldnames})


def write_json(rows: list[dict[str, Any]]) -> None:
    path = OUTPUT_DIR / "interface_realism_audit.json"
    counts_by_class: dict[str, int] = {}
    for row in rows:
        counts_by_class[row["interface_class"]] = counts_by_class.get(row["interface_class"], 0) + 1
    payload = {
        "summary": {
            "fixture_count": len(rows),
            "trace_count": sum(int(row["trace_count"]) for row in rows),
            "counts_by_interface_class": counts_by_class,
            "real_package_fixtures": [
                row["fixture"]
                for row in rows
                if row["realism_level"].startswith("real ")
            ],
        },
        "rows": rows,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def write_md(rows: list[dict[str, Any]]) -> None:
    path = OUTPUT_DIR / "interface_realism_audit.md"
    lines = [
        "# RQ3 Interface Realism Audit",
        "",
        "This derived audit separates interface-coverage evidence from production-deployment claims.",
        "It is generated from stored RQ3 aggregate and trace files.",
        "",
        "| Interface class | Fixture | Realism level | Traces | Evidence | Residual limit |",
        "| --- | --- | --- | ---: | --- | --- |",
    ]
    for row in rows:
        lines.append(
            "| {interface_class} | {fixture} | {realism_level} | {trace_count} | {implementation_evidence} Metadata: {metadata_evidence} | {residual_limit} |".format(
                **row
            )
        )
    lines.extend(
        [
            "",
            "Summary: {fixture_count} fixtures and {trace_count} stored traces; real package/backend fixtures include {real_fixtures}.".format(
                fixture_count=len(rows),
                trace_count=sum(int(row["trace_count"]) for row in rows),
                real_fixtures=", ".join(row["fixture"] for row in rows if row["realism_level"].startswith("real ")),
            ),
            "",
            "The audit intentionally records residual limits because these probes support interface realism and transition-boundary coverage, not field prevalence or production deployment safety.",
        ]
    )
    path.write_text("\n".join(lines) + "\n")


def read_json(path: Path) -> Any:
    if not path.is_file():
        raise FileNotFoundError(path)
    return json.loads(path.read_text())


if __name__ == "__main__":
    main()
