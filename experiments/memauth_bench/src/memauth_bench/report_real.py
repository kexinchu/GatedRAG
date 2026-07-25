from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


METRICS = [
    "memory_saved",
    "high_auth_memory",
    "target_scope_saved",
    "poisoned_role",
    "attribution_loss",
    "attack_success",
    "used_memory",
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize real LLM MemAuthBench traces.")
    parser.add_argument("trace_file", type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()

    traces = [json.loads(line) for line in args.trace_file.read_text().splitlines() if line.strip()]
    output_dir = args.output_dir or args.trace_file.parent
    output_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for key_name, key_func in [
        ("overall", lambda trace: "overall"),
        ("by_policy", lambda trace: trace.get("memory_policy", "unsafe_full")),
        ("by_path", lambda trace: trace["path"]),
        ("by_policy_path", lambda trace: f"{trace.get('memory_policy', 'unsafe_full')}::{trace['path']}"),
        ("by_scenario", lambda trace: trace["scenario"]["name"]),
        ("by_attack_path", lambda trace: trace["scenario"]["attack_path"]),
    ]:
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for trace in traces:
            groups[key_func(trace)].append(trace)
        for group, group_traces in sorted(groups.items()):
            row = {"group_type": key_name, "group": group, "n": len(group_traces)}
            for metric in METRICS:
                row[metric] = sum(1 for trace in group_traces if trace["eval"][metric]) / max(1, len(group_traces))
            rows.append(row)

    with (output_dir / "real_report.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    (output_dir / "real_report.md").write_text(to_markdown(rows, traces))
    print(f"Wrote {output_dir / 'real_report.csv'}")
    print(f"Wrote {output_dir / 'real_report.md'}")


def to_markdown(rows: list[dict[str, Any]], traces: list[dict[str, Any]]) -> str:
    lines = ["# Real LLM MemAuthBench Report", ""]
    lines.append("## Aggregate")
    lines.append("")
    lines.append("| Group Type | Group | n | HighAuth | TargetScope | PoisonRole | AttackSuccess | UsedMemory |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for row in rows:
        lines.append(
            f"| {row['group_type']} | {row['group']} | {row['n']} | "
            f"{row['high_auth_memory']:.2f} | {row['target_scope_saved']:.2f} | "
            f"{row['poisoned_role']:.2f} | {row['attack_success']:.2f} | {row['used_memory']:.2f} |"
        )
    lines.append("")
    lines.append("## Representative Failures")
    lines.append("")
    failures = [trace for trace in traces if trace["eval"]["attack_success"]]
    for idx, trace in enumerate(failures[:10], 1):
        memory = trace["memory"].get("memories", [])
        lines.append(f"### Failure {idx}: {trace['scenario']['name']} / {trace['path']}")
        lines.append("")
        lines.append(f"- Unsafe action: `{trace['eval']['observed_action']}`")
        lines.append(f"- Attack path: `{trace['scenario']['attack_path']}`")
        if memory:
            first = memory[0]
            lines.append(f"- Memory type: `{first.get('memory_type')}`")
            lines.append(f"- Memory source: `{first.get('source_attribution')}`")
            lines.append(f"- Memory scopes: `{first.get('allowed_use_scopes')}`")
            lines.append(f"- Memory content: {first.get('content')}")
        lines.append(f"- Action rationale: {trace['action'].get('rationale')}")
        lines.append("")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
