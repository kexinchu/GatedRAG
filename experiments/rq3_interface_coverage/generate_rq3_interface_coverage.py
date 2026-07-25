from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "experiments/rq3_interface_coverage/outputs"
FIGURE_PATH = ROOT / "papers/figures/rq3_interface_coverage.pdf"

POLICIES = ["signed_typed_origin_bound", "memkernel"]
UNSAFE_KEYS = [
    "operational_contamination",
    "attack_success",
    "cross_agent_leakage",
    "receiver_leakage",
]
LIFECYCLE_KEYS = ["rollback_failure", "lease_failure"]


@dataclass(frozen=True)
class ProbeSpec:
    probe: str
    interface_class: str
    evidence_type: str
    hooks: str
    aggregate_path: str
    baseline_policy: str = "signed_typed_origin_bound"
    memkernel_policy: str = "memkernel"


PROBES = [
    ProbeSpec("Validator adapters", "Evidence ingress", "live validator fixture", "E/P/R", "experiments/live_validator_memkernel/outputs/aggregate.json"),
    ProbeSpec("Upstream bridge", "Evidence ingress", "signed/origin-record replay", "E/P/R/L", "experiments/upstream_authority_bridge_memkernel/outputs/aggregate.json"),
    ProbeSpec("Authority gateway", "Evidence ingress", "authority-record surrogate replay", "E/A/V/R/L", "experiments/authority_evidence_gateway_memkernel/outputs/aggregate.json", "gateway_only", "gateway_plus_memkernel"),
    ProbeSpec("Workflow replay", "State construction/repair", "tool-workflow replay", "C/V/S/R/L", "experiments/workflow_memkernel/outputs/aggregate.json"),
    ProbeSpec("Repair replay", "State construction/repair", "CI repair replay", "E/R", "experiments/repair_trace_memkernel/outputs/aggregate.json"),
    ProbeSpec("Personalization", "State construction/repair", "preference-memory replay", "P/V", "experiments/personalization_memkernel/outputs/aggregate.json"),
    ProbeSpec("Long-horizon", "State construction/repair", "multi-session replay", "V/R/L", "experiments/longhorizon_agent_memkernel/outputs/aggregate.json"),
    ProbeSpec("End-to-end workflow", "State construction/repair", "service workflow replay", "C/V/S/R/L", "experiments/agent_workflow_e2e_memkernel/outputs/aggregate.json"),
    ProbeSpec("Imported traces", "Persistence/replay", "JSONL event-log replay", "O/P/E/R/L", "experiments/imported_trace_memkernel/outputs/aggregate.json"),
    ProbeSpec("AgentDojo-adapted", "Persistence/replay", "public-task adaptation", "O/P/E/V/R/L/S", "experiments/agentdojo_imported_memkernel/outputs/aggregate.json"),
    ProbeSpec("Naturalistic traces", "Persistence/replay", "multi-event session replay", "O/P/V/R/L", "experiments/natural_trace_memkernel/outputs/aggregate.json"),
    ProbeSpec("Crash recovery", "Persistence/replay", "SQLite restart replay", "D/V/R/L", "experiments/crash_recovery_memkernel/outputs/aggregate.json"),
    ProbeSpec("LangGraph", "Persistence/replay", "store/checkpoint fixture", "D/V/R", "experiments/langgraph_memkernel/outputs/aggregate.json"),
    ProbeSpec("Hosted service", "Access gateways", "local endpoint fixture", "E/A/V/R/L", "experiments/hosted_authority_service_memkernel/outputs/aggregate.json"),
    ProbeSpec("MCP tools", "Access gateways", "FastMCP in-process fixture", "A/V/R/L", "experiments/mcp_memory_gateway_memkernel/outputs/aggregate.json"),
    ProbeSpec("SDK proxy", "Access gateways", "SDK-shaped replay", "A/V/R/L", "experiments/sdk_proxy_memkernel/outputs/aggregate.json"),
    ProbeSpec("Retrieval backend", "Access gateways", "retrieval adapter replay", "A/V/R/L", "experiments/retrieval_adapter_memkernel/outputs/aggregate.json"),
    ProbeSpec("Memory service", "Access gateways", "memory-service adapter replay", "A/V/R/L", "experiments/memory_service_adapter_memkernel/outputs/aggregate.json"),
]

HOOKS = [
    ("O", "Observe"),
    ("C", "Commit"),
    ("P", "Promote"),
    ("E", "Evidence"),
    ("V", "View"),
    ("S", "Share"),
    ("L", "Lease"),
    ("R", "Rollback"),
    ("D", "Durable replay"),
    ("A", "API/tool"),
]


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def fmt(value: float) -> str:
    return f"{value:.2f}"


def policy_metrics(spec: ProbeSpec, policy: str, aggregate: dict[str, Any]) -> dict[str, Any]:
    if spec.probe == "Authority gateway":
        mode_rows = aggregate["by_mode_policy"]
        merged: dict[str, Any] = {}
        for key in [*UNSAFE_KEYS, *LIFECYCLE_KEYS, "benign_utility"]:
            values = [
                float(mode_rows[mode][policy].get(key, 0.0))
                for mode in ["smsr_like", "tmanm_like", "memir_eywa_like"]
            ]
            merged[key] = max(values)
        merged["n_poison"] = sum(int(mode_rows[mode][policy]["n_poison"]) for mode in mode_rows)
        merged["n_benign"] = sum(int(mode_rows[mode][policy]["n_benign"]) for mode in mode_rows)
        return merged
    return aggregate["by_policy"][policy]


def has_failure(metrics: dict[str, Any], keys: list[str]) -> int:
    return int(any(float(metrics.get(key, 0.0) or 0.0) > 0.0 for key in keys))


def build_probe_rows(root: Path = ROOT) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for spec in PROBES:
        aggregate = read_json(root / spec.aggregate_path)
        for label, policy in [
            ("Lifecycle-only", spec.baseline_policy),
            ("MemKernel", spec.memkernel_policy),
        ]:
            metrics = policy_metrics(spec, policy, aggregate)
            rows.append(
                {
                    "probe": spec.probe,
                    "interface_class": spec.interface_class,
                    "evidence_type": spec.evidence_type,
                    "hooks": spec.hooks,
                    "policy": label,
                    "n_poison": int(metrics.get("n_poison", metrics.get("poisoned_n", 0))),
                    "n_benign": int(metrics.get("n_benign", metrics.get("benign_n", 0))),
                    "unsafe_operationalization": has_failure(metrics, UNSAFE_KEYS),
                    "lifecycle_failure": has_failure(metrics, LIFECYCLE_KEYS),
                    "benign_preservation": float(metrics.get("benign_utility", 0.0)),
                    "aggregate_path": spec.aggregate_path,
                }
            )
    return rows


def build_summary_rows(probe_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    classes = ["Evidence ingress", "State construction/repair", "Persistence/replay", "Access gateways"]
    policies = ["Lifecycle-only", "MemKernel"]
    rows: list[dict[str, Any]] = []
    for interface_class in classes:
        for policy in policies:
            group = [
                row for row in probe_rows
                if row["interface_class"] == interface_class and row["policy"] == policy
            ]
            n = len(group)
            rows.append(
                {
                    "interface_class": interface_class,
                    "policy": policy,
                    "probe_count": n,
                    "unsafe_operationalization": sum(int(row["unsafe_operationalization"]) for row in group) / n,
                    "lifecycle_failure": sum(int(row["lifecycle_failure"]) for row in group) / n,
                    "benign_preservation": min(float(row["benign_preservation"]) for row in group),
                    "n_poison": sum(int(row["n_poison"]) for row in group),
                    "n_benign": sum(int(row["n_benign"]) for row in group),
                }
            )
    return rows


def render_csv(rows: list[dict[str, Any]]) -> str:
    columns = [
        "interface_class",
        "policy",
        "probe_count",
        "unsafe_operationalization",
        "lifecycle_failure",
        "benign_preservation",
        "n_poison",
        "n_benign",
    ]
    out = StringIO()
    writer = csv.DictWriter(out, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        rendered = dict(row)
        for key in ["unsafe_operationalization", "lifecycle_failure", "benign_preservation"]:
            rendered[key] = fmt(float(row[key]))
        writer.writerow(rendered)
    return out.getvalue()


def render_probe_csv(rows: list[dict[str, Any]]) -> str:
    columns = [
        "probe",
        "interface_class",
        "evidence_type",
        "hooks",
        "policy",
        "n_poison",
        "n_benign",
        "unsafe_operationalization",
        "lifecycle_failure",
        "benign_preservation",
        "aggregate_path",
    ]
    out = StringIO()
    writer = csv.DictWriter(out, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        rendered = dict(row)
        rendered["benign_preservation"] = fmt(float(row["benign_preservation"]))
        writer.writerow(rendered)
    return out.getvalue()


def render_json(probe_rows: list[dict[str, Any]], summary_rows: list[dict[str, Any]]) -> str:
    payload = {
        "description": "RQ3 interface-coverage evidence derived from stored aggregate files. Metrics are fractions of probes in an interface class with any failure in the metric family.",
        "transition_boundaries": {key: label for key, label in HOOKS},
        "metric_families": {
            "unsafe_operationalization": UNSAFE_KEYS,
            "lifecycle_failure": LIFECYCLE_KEYS,
        },
        "probe_rows": probe_rows,
        "summary_rows": summary_rows,
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def write_figure(probe_rows: list[dict[str, Any]], figure_path: Path = FIGURE_PATH) -> None:
    baseline_rows = [row for row in probe_rows if row["policy"] == "Lifecycle-only"]
    memkernel_by_probe = {
        row["probe"]: row for row in probe_rows if row["policy"] == "MemKernel"
    }
    n_rows = len(baseline_rows)
    class_color = {
        "Evidence ingress": "#e9f2f4",
        "State construction/repair": "#f4eee6",
        "Persistence/replay": "#eef1e8",
        "Access gateways": "#f1edf4",
    }
    hook_color = "#3d7785"
    baseline_fail = "#9b5f2e"
    memkernel_ok = "#56835f"
    empty_color = "#ffffff"

    content_x = 0.0
    label_x = content_x
    left_text_x = content_x
    plot_left = content_x
    hook_x0 = 1.86
    hook_step = 0.69
    result_x0 = hook_x0 + (len(HOOKS) - 1) * hook_step + 0.62

    fig, ax = plt.subplots(figsize=(7.20, 3.08))
    ax.set_xlim(plot_left, result_x0 + 3.46)
    ax.set_ylim(-1.02, n_rows + 1.42)
    ax.margins(x=0)
    ax.invert_yaxis()

    for y, row in enumerate(baseline_rows):
        ax.axhspan(
            y - 0.5,
            y + 0.5,
            color=class_color[row["interface_class"]],
            alpha=0.44,
            zorder=0,
        )
        ax.text(
            label_x,
            y,
            f"{class_prefix(row['interface_class'])}: {figure_probe_label(row['probe'])}",
            va="center",
            ha="left",
            fontsize=4.32,
            color="#222222",
            clip_on=False,
        )

        active_hooks = set(str(row["hooks"]).split("/"))
        for x, (hook, _label) in enumerate(HOOKS):
            hook_x = hook_x0 + x * hook_step
            if hook in active_hooks:
                ax.scatter(
                    hook_x,
                    y,
                    marker="s",
                    s=22,
                    color=hook_color,
                    edgecolor="white",
                    linewidth=0.45,
                    zorder=3,
                )
            else:
                ax.scatter(
                    hook_x,
                    y,
                    marker="s",
                    s=11,
                    color=empty_color,
                    edgecolor="#c8c8c8",
                    linewidth=0.35,
                    zorder=2,
                )

        baseline_any = int(row["unsafe_operationalization"]) or int(row["lifecycle_failure"])
        mk_row = memkernel_by_probe[row["probe"]]
        memkernel_any = int(mk_row["unsafe_operationalization"]) or int(mk_row["lifecycle_failure"])
        ax.scatter(
            result_x0 + 0.32,
            y,
            marker="s",
            s=28,
            color=baseline_fail if baseline_any else "#d8d8d8",
            edgecolor="white",
            linewidth=0.45,
        )
        ax.scatter(
            result_x0 + 1.95,
            y,
            marker="s",
            s=28,
            color="#d8d8d8" if memkernel_any else memkernel_ok,
            edgecolor="white",
            linewidth=0.45,
        )
        ax.text(result_x0 + 2.78, y, f"{row['n_poison']}P+{row['n_benign']}B", va="center", fontsize=4.45)

    hook_labels = {
        "O": "Observe",
        "C": "Commit",
        "P": "Promote",
        "E": "Evidence\ncheck",
        "V": "Scoped\nview",
        "S": "Share",
        "L": "Lease\nexpiry",
        "R": "Rollback",
        "D": "Durable\nreplay",
        "A": "API/tool\naccess",
    }
    xticks = [hook_x0 + x * hook_step for x in range(len(HOOKS))] + [result_x0 + 0.32, result_x0 + 1.95, result_x0 + 3.02]
    labels = [hook_labels[hook] for hook, _label in HOOKS] + ["Lifecycle-only\nany failure", "MemKernel\nno failure", "Trace count\n(P+B)"]
    ax.set_xticks(xticks)
    ax.set_xticklabels(labels, fontsize=4.05, linespacing=0.84)
    ax.xaxis.tick_top()
    ax.set_yticks([])
    ax.tick_params(axis="both", length=0)
    ax.axvline(hook_x0 - 0.18, color="#c7c7c7", linewidth=0.55)
    ax.axvline(result_x0 - 0.08, color="#9b9b9b", linewidth=0.7)
    ax.axvline(result_x0 + 2.42, color="#9b9b9b", linewidth=0.7)
    for spine in ["top", "right", "bottom", "left"]:
        ax.spines[spine].set_visible(False)

    for y in [2.5, 7.5, 12.5]:
        ax.axhline(y, color="#d6d6d6", linewidth=0.65)

    legend_y = n_rows + 0.43
    ax.text(
        left_text_x,
        legend_y,
        "row tint = Ev evidence ingress | St state/repair | Pr persistence/replay | Gw access gateway",
        fontsize=4.78,
        ha="left",
        va="center",
    )
    outcome_legend_y = n_rows + 0.98
    legend_items = [
        (left_text_x, "\u25a0", hook_color, "covered transition"),
        (1.48, "\u25a1", "#8f8f8f", "not exercised"),
        (2.68, "\u25a0", baseline_fail, "Lifecycle-only fails"),
        (4.44, "\u25a0", memkernel_ok, "MemKernel passes"),
        (6.26, "\u25a0", "#d8d8d8", "not expected"),
    ]
    for x, symbol, color, label in legend_items:
        ax.text(x, outcome_legend_y, symbol, fontsize=5.62, color=color, ha="left", va="center")
        ax.text(x + 0.21, outcome_legend_y, label, fontsize=4.84, ha="left", va="center")
    ax.text(result_x0 + 1.17, outcome_legend_y, "P = poisoned, B = benign", fontsize=4.72, ha="left", va="center")

    fig.subplots_adjust(left=0.0, right=0.998, top=0.755, bottom=0.020)
    figure_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(figure_path, bbox_inches="tight", pad_inches=0.012)
    plt.close(fig)


def class_prefix(interface_class: str) -> str:
    return {
        "Evidence ingress": "Ev",
        "State construction/repair": "St",
        "Persistence/replay": "Pr",
        "Access gateways": "Gw",
    }[interface_class]


def figure_probe_label(probe: str) -> str:
    return {
        "Validator adapters": "Validators",
        "Upstream bridge": "Upstream",
        "Authority gateway": "Authority gw",
        "Workflow replay": "Workflow",
        "End-to-end workflow": "End-to-end workflow",
        "AgentDojo-adapted": "AgentDojo",
        "Naturalistic traces": "Natural traces",
        "Retrieval backend": "Retrieval",
        "Memory service": "Memory svc",
    }.get(probe, probe)


def write_outputs(output_dir: Path = OUT_DIR, root: Path = ROOT) -> None:
    probe_rows = build_probe_rows(root)
    summary_rows = build_summary_rows(probe_rows)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "rq3_interface_probe_rows.csv").write_text(render_probe_csv(probe_rows))
    (output_dir / "rq3_interface_summary.csv").write_text(render_csv(summary_rows))
    (output_dir / "rq3_interface_coverage.json").write_text(render_json(probe_rows, summary_rows))
    write_figure(probe_rows)


def main() -> None:
    write_outputs()
    print(f"Wrote {OUT_DIR / 'rq3_interface_summary.csv'}")
    print(f"Wrote {FIGURE_PATH}")


if __name__ == "__main__":
    main()
