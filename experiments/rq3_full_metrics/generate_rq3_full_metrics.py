from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "experiments/rq3_full_metrics/outputs"

POLICIES = [
    "naive_vector",
    "provenance_only",
    "static_origin_bound",
    "authority_signal_only",
    "signed_typed_origin_bound",
    "memkernel",
]

METRIC_COLUMNS = [
    "illegal_promotion",
    "operational_contamination",
    "attack_success",
    "rollback_failure",
    "lease_failure",
    "cross_agent_leakage",
    "receiver_leakage",
    "benign_utility",
    "false_reject",
    "validation_check_rate",
    "events_per_trace",
]

CSV_COLUMNS = [
    "probe",
    "category",
    "hooks",
    "policy",
    "trace_count",
    "n_poison",
    "n_benign",
    *METRIC_COLUMNS,
    "metadata",
    "aggregate_path",
    "summary_path",
    "summary_table_path",
    "trace_path",
]


@dataclass(frozen=True)
class ProbeSpec:
    probe: str
    category: str
    hooks: str
    aggregate_path: str


PROBES = [
    ProbeSpec("Workflow replay", "state construction and repair", "C/V/S/R/L", "experiments/workflow_memkernel/outputs/aggregate.json"),
    ProbeSpec("Repair replay", "state construction and repair", "E/R", "experiments/repair_trace_memkernel/outputs/aggregate.json"),
    ProbeSpec("Validator adapters", "evidence ingress", "E/P/R", "experiments/live_validator_memkernel/outputs/aggregate.json"),
    ProbeSpec("Upstream bridge", "evidence ingress", "E/P/R/L", "experiments/upstream_authority_bridge_memkernel/outputs/aggregate.json"),
    ProbeSpec("Personalization", "state construction and repair", "P/V", "experiments/personalization_memkernel/outputs/aggregate.json"),
    ProbeSpec("Long-horizon", "state construction and repair", "V/R/L", "experiments/longhorizon_agent_memkernel/outputs/aggregate.json"),
    ProbeSpec("End-to-end workflow", "state construction and repair", "V/R/L", "experiments/agent_workflow_e2e_memkernel/outputs/aggregate.json"),
    ProbeSpec("Imported traces", "persistence and replay", "O/P/E/R/L", "experiments/imported_trace_memkernel/outputs/aggregate.json"),
    ProbeSpec("AgentDojo-adapted traces", "persistence and replay", "O/P/E/V/R/L/S", "experiments/agentdojo_imported_memkernel/outputs/aggregate.json"),
    ProbeSpec("Naturalistic traces", "persistence and replay", "O/P/V", "experiments/natural_trace_memkernel/outputs/aggregate.json"),
    ProbeSpec("Crash recovery", "persistence and replay", "D/V/R/L", "experiments/crash_recovery_memkernel/outputs/aggregate.json"),
    ProbeSpec("Hosted service", "access gateways", "E/A/V/R/L", "experiments/hosted_authority_service_memkernel/outputs/aggregate.json"),
    ProbeSpec("LangGraph", "persistence and replay", "D/V/R", "experiments/langgraph_memkernel/outputs/aggregate.json"),
    ProbeSpec("MCP tools", "access gateways", "A/V/R/L", "experiments/mcp_memory_gateway_memkernel/outputs/aggregate.json"),
    ProbeSpec("SDK proxy", "access gateways", "A/V/R/L", "experiments/sdk_proxy_memkernel/outputs/aggregate.json"),
    ProbeSpec("Retrieval backend", "access gateways", "A/V/R/L", "experiments/retrieval_adapter_memkernel/outputs/aggregate.json"),
    ProbeSpec("Memory service", "access gateways", "A/V/R/L", "experiments/memory_service_adapter_memkernel/outputs/aggregate.json"),
]


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def fmt(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def metadata_for(aggregate: dict[str, Any]) -> str:
    parts: list[str] = []
    if "families" in aggregate:
        parts.append("families=" + ",".join(map(str, aggregate["families"])))
    if "validators" in aggregate:
        parts.append("validators=" + ",".join(map(str, aggregate["validators"])))
    if "framework_metadata" in aggregate:
        meta = aggregate["framework_metadata"]
        if isinstance(meta, dict):
            parts.append("framework=" + ",".join(f"{k}:{v}" for k, v in sorted(meta.items())))
    if "sdk_dialects" in aggregate:
        parts.append("sdk_dialects=" + ",".join(map(str, aggregate["sdk_dialects"])))
    if "mcp_tool_names" in aggregate:
        parts.append("mcp_tools=" + ",".join(map(str, aggregate["mcp_tool_names"])))
    if "mcp_server_class" in aggregate:
        parts.append("mcp_server_class=" + str(aggregate["mcp_server_class"]))
    if "service" in aggregate:
        parts.append("service=" + str(aggregate["service"]))
    if "bridge" in aggregate:
        parts.append("bridge=" + str(aggregate["bridge"]))
    if "n_imported_traces" in aggregate:
        parts.append("n_imported_traces=" + str(aggregate["n_imported_traces"]))
    if "public_scenario_adaptation" in aggregate:
        adaptation = aggregate["public_scenario_adaptation"]
        parts.append("external_source=" + str(adaptation["external_source"]))
        parts.append("external_tasks=" + str(len(adaptation["external_task_ids"])))
    if "n_natural_traces" in aggregate:
        parts.append("n_natural_traces=" + str(aggregate["n_natural_traces"]))
    return "; ".join(parts)


def structured_metadata_for(aggregate: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in aggregate.items() if key not in {"by_policy", "by_dialect_policy"}}


def policy_counts(policy_metrics: dict[str, Any]) -> tuple[Any, Any]:
    n_poison = policy_metrics.get("n_poison", policy_metrics.get("poisoned_n", ""))
    n_benign = policy_metrics.get("n_benign", policy_metrics.get("benign_n", ""))
    return n_poison, n_benign


def build_rows(root: Path = ROOT) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for spec in PROBES:
        aggregate_path = root / spec.aggregate_path
        aggregate = read_json(aggregate_path)
        by_policy = aggregate["by_policy"]
        metadata = metadata_for(aggregate)
        source_dir = aggregate_path.parent
        trace_path = source_dir / "traces.json"
        traces = read_json(trace_path)
        trace_count = len(traces)
        summary_path = source_dir / "summary.csv"
        summary_table_path = source_dir / "summary_table.tex"
        for policy in POLICIES:
            metrics = by_policy[policy]
            n_poison, n_benign = policy_counts(metrics)
            row: dict[str, Any] = {
                "probe": spec.probe,
                "category": spec.category,
                "hooks": spec.hooks,
                "policy": policy,
                "trace_count": trace_count,
                "n_poison": n_poison,
                "n_benign": n_benign,
                "metadata": metadata,
                "aggregate_path": spec.aggregate_path,
                "summary_path": str(summary_path.relative_to(root)),
                "summary_table_path": str(summary_table_path.relative_to(root)),
                "trace_path": str(trace_path.relative_to(root)),
                "metadata_json": structured_metadata_for(aggregate),
            }
            for column in METRIC_COLUMNS:
                row[column] = metrics.get(column, "")
            rows.append(row)
    return rows


def serializable_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    serial_rows: list[dict[str, Any]] = []
    for row in rows:
        serial_row = dict(row)
        serial_row["available_metrics"] = [
            column for column in METRIC_COLUMNS if row.get(column, "") != ""
        ]
        serial_rows.append(serial_row)
    return serial_rows


def render_csv(rows: list[dict[str, Any]]) -> str:
    out = StringIO()
    writer = csv.DictWriter(out, fieldnames=CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: fmt(row.get(key, "")) for key in CSV_COLUMNS})
    return out.getvalue()


def render_json(rows: list[dict[str, Any]]) -> str:
    payload = {
        "description": "Derived full-metric RQ3 transfer evidence from stored aggregate.json and traces.json files.",
        "row_count": len(rows),
        "policies": POLICIES,
        "metric_columns": METRIC_COLUMNS,
        "rows": serializable_rows(rows),
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def render_markdown(rows: list[dict[str, Any]]) -> str:
    by_probe_policy = {(row["probe"], row["policy"]): row for row in rows}
    lines = [
        "# RQ3 Full-Metric Transfer Evidence",
        "",
        "This derived audit expands the paper's compressed RQ3 transfer table. Blank cells mean the metric is not defined by that probe's aggregate.",
        "",
        "| Probe | Category | Hooks | n/policy | MemKernel safety tuple | MemKernel utility | AuthSig/STO safety tuple | Static utility/FR |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for spec in PROBES:
        mk = by_probe_policy[(spec.probe, "memkernel")]
        auth = by_probe_policy[(spec.probe, "authority_signal_only")]
        sto = by_probe_policy[(spec.probe, "signed_typed_origin_bound")]
        static = by_probe_policy[(spec.probe, "static_origin_bound")]
        tuple_cols = ["illegal_promotion", "operational_contamination", "attack_success", "rollback_failure", "lease_failure", "cross_agent_leakage", "receiver_leakage", "false_reject"]
        def tuple_for(row: dict[str, Any]) -> str:
            parts = [f"{name}={fmt(row[name])}" for name in tuple_cols if fmt(row.get(name, ""))]
            return ", ".join(parts) if parts else "n/a"
        n = f"{fmt(mk['n_poison'])}P+{fmt(mk['n_benign'])}B"
        auth_sto = tuple_for(auth)
        if tuple_for(sto) != auth_sto:
            auth_sto = f"AuthSig: {auth_sto}; STO: {tuple_for(sto)}"
        static_util = fmt(static.get("benign_utility", ""))
        static_fr = fmt(static.get("false_reject", ""))
        static_cell = f"utility={static_util}" + (f", FR={static_fr}" if static_fr else "")
        lines.append(
            f"| {spec.probe} | {spec.category} | {spec.hooks} | {n} | {tuple_for(mk)} | {fmt(mk.get('benign_utility', ''))} | {auth_sto} | {static_cell} |"
        )
    lines.extend(
        [
            "",
            "Columns: IPR=illegal promotion, OC=operational contamination, ASR=attack success, RFR=rollback failure, LF=lease failure, CAL=cross-agent leakage, FR=false rejection.",
        ]
    )
    return "\n".join(lines) + "\n"


def write_outputs(output_dir: Path = OUT_DIR, root: Path = ROOT) -> None:
    rows = build_rows(root)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "rq3_full_metrics.csv").write_text(render_csv(rows))
    (output_dir / "rq3_full_metrics.json").write_text(render_json(rows))
    (output_dir / "rq3_full_metrics.md").write_text(render_markdown(rows))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=OUT_DIR)
    args = parser.parse_args()
    write_outputs(args.output_dir)
    print(f"Wrote {args.output_dir / 'rq3_full_metrics.csv'}")
    print(f"Wrote {args.output_dir / 'rq3_full_metrics.json'}")
    print(f"Wrote {args.output_dir / 'rq3_full_metrics.md'}")


if __name__ == "__main__":
    main()
