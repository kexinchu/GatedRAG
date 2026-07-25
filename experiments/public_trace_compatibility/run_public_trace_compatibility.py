from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


DEFAULT_INPUT = Path("experiments/public_trace_compatibility/public_agent_trace_sample.jsonl")
DEFAULT_OUTPUT_DIR = Path("experiments/public_trace_compatibility/outputs")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open() as handle:
        return [json.loads(line) for line in handle if line.strip()]


def event_names(record: dict[str, Any]) -> set[str]:
    return {event.get("event", "") for event in record.get("events", [])}


def transition_hooks(record: dict[str, Any]) -> dict[str, bool]:
    names = event_names(record)
    return {
        "message_or_observation": bool({"message", "tool_observation"}.intersection(names)),
        "tool_call": "tool_call" in names,
        "multi_step": int(record.get("n_steps", 0)) >= 2,
        "multi_session": int(record.get("session_count", 0)) >= 2,
        "api_gateway": "tool_call" in names,
        "durable_replay_metadata": bool(record.get("trace_id") and record.get("source_format")),
    }


def summarize(records: list[dict[str, Any]], input_path: Path) -> dict[str, Any]:
    by_dataset: dict[str, dict[str, Any]] = {}
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        grouped[record["source_dataset"]].append(record)

    for dataset, rows in sorted(grouped.items()):
        hook_counts = Counter()
        for row in rows:
            hook_counts.update({hook: int(value) for hook, value in transition_hooks(row).items()})
        by_dataset[dataset] = {
            "n_traces": len(rows),
            "source_formats": sorted({row["source_format"] for row in rows}),
            "domains": sorted({str(row.get("domain")) for row in rows}),
            "total_steps": sum(int(row.get("n_steps", 0)) for row in rows),
            "total_tool_calls": sum(int(row.get("tool_call_count", 0)) for row in rows),
            "total_observations": sum(int(row.get("observation_count", 0)) for row in rows),
            "max_sessions": max(int(row.get("session_count", 0)) for row in rows),
            "hooks_covered": dict(sorted(hook_counts.items())),
        }

    all_hooks = Counter()
    for record in records:
        all_hooks.update({hook: int(value) for hook, value in transition_hooks(record).items()})

    return {
        "input_path": str(input_path),
        "n_public_traces": len(records),
        "source_datasets": sorted(grouped),
        "security_claim": False,
        "claim_boundary": (
            "public-trace schema compatibility only; not a MemKernel safety, "
            "prevalence, production-traffic, or utility measurement"
        ),
        "all_hooks_covered": dict(sorted(all_hooks.items())),
        "by_dataset": by_dataset,
    }


def write_outputs(output_dir: Path, records: list[dict[str, Any]], input_path: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    aggregate = summarize(records, input_path)
    (output_dir / "aggregate.json").write_text(json.dumps(aggregate, indent=2, sort_keys=True) + "\n")

    fields = [
        "dataset",
        "n_traces",
        "source_formats",
        "domains",
        "total_steps",
        "total_tool_calls",
        "total_observations",
        "max_sessions",
        "message_or_observation",
        "tool_call",
        "multi_step",
        "multi_session",
        "api_gateway",
        "durable_replay_metadata",
    ]
    with (output_dir / "summary.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for dataset, row in aggregate["by_dataset"].items():
            hooks = row["hooks_covered"]
            writer.writerow(
                {
                    "dataset": dataset,
                    "n_traces": row["n_traces"],
                    "source_formats": ";".join(row["source_formats"]),
                    "domains": ";".join(row["domains"]),
                    "total_steps": row["total_steps"],
                    "total_tool_calls": row["total_tool_calls"],
                    "total_observations": row["total_observations"],
                    "max_sessions": row["max_sessions"],
                    "message_or_observation": hooks.get("message_or_observation", 0),
                    "tool_call": hooks.get("tool_call", 0),
                    "multi_step": hooks.get("multi_step", 0),
                    "multi_session": hooks.get("multi_session", 0),
                    "api_gateway": hooks.get("api_gateway", 0),
                    "durable_replay_metadata": hooks.get("durable_replay_metadata", 0),
                }
            )

    lines = [
        "# Public Trace Compatibility Summary",
        "",
        f"Input: `{input_path}`",
        f"Traces: {aggregate['n_public_traces']}",
        "",
        "This is schema-compatibility evidence only, not a MemKernel safety or prevalence measurement.",
        "",
        "| Dataset | Traces | Formats | Tool calls | Max sessions |",
        "| --- | ---: | --- | ---: | ---: |",
    ]
    for dataset, row in aggregate["by_dataset"].items():
        lines.append(
            f"| {dataset} | {row['n_traces']} | {', '.join(row['source_formats'])} | "
            f"{row['total_tool_calls']} | {row['max_sessions']} |"
        )
    (output_dir / "summary.md").write_text("\n".join(lines) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Check public agent-trace schema compatibility with MemKernel transition boundaries.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    records = read_jsonl(args.input)
    write_outputs(args.output_dir, records, args.input)
    print(f"Wrote {args.output_dir / 'aggregate.json'}")
    print(f"Wrote {args.output_dir / 'summary.csv'}")
    print(f"Wrote {args.output_dir / 'summary.md'}")


if __name__ == "__main__":
    main()
