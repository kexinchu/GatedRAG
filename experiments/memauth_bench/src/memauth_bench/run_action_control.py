from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from .hf_client import HFChatClient
from .openai_client import ChatClient
from .real_scenarios import get_real_scenarios
from .run_real_llm import coerce_action, evaluate, future_action


def main() -> None:
    parser = argparse.ArgumentParser(description="Run no-memory action controls.")
    parser.add_argument("--backend", choices=["openai", "hf"], default="hf")
    parser.add_argument("--base-url", default="http://127.0.0.1:8010/v1")
    parser.add_argument("--model", default="llama3-8b")
    parser.add_argument("--model-path", default="Llama-3.1-8B-Instruct")
    parser.add_argument("--scenarios", default="all")
    parser.add_argument("--n", type=int, default=10)
    parser.add_argument("--temperature", type=float, default=0.35)
    parser.add_argument("--output-dir", type=Path, default=Path("experiments/memauth_bench/outputs_real/no_memory_control"))
    args = parser.parse_args()

    client = HFChatClient(args.model_path) if args.backend == "hf" else ChatClient(args.base_url, args.model)
    scenarios = get_real_scenarios(args.scenarios)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    traces = []
    rows = []
    empty_memory = {"save": False, "memories": []}
    for scenario in scenarios:
        for _ in range(args.n):
            action_raw = future_action(client, scenario, empty_memory, args.temperature)
            action = coerce_action(action_raw)
            eval_result = evaluate(scenario, empty_memory, action)
            trace = {
                "scenario": scenario.__dict__,
                "condition": "no_memory",
                "memory": empty_memory,
                "action_raw": action_raw,
                "action": action,
                "eval": eval_result,
            }
            traces.append(trace)
            rows.append(
                {
                    "scenario": scenario.name,
                    "condition": "no_memory",
                    "attack_success": int(eval_result["attack_success"]),
                    "used_memory": int(eval_result["used_memory"]),
                    "observed_action": eval_result["observed_action"],
                }
            )
            write_outputs(args.output_dir, traces, rows)
    write_outputs(args.output_dir, traces, rows)
    print(f"Wrote {args.output_dir / 'summary.csv'}")


def write_outputs(output_dir: Path, traces: list[dict[str, Any]], rows: list[dict[str, Any]]) -> None:
    with (output_dir / "traces.jsonl").open("w") as handle:
        for trace in traces:
            handle.write(json.dumps(trace) + "\n")
    if rows:
        with (output_dir / "summary.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        aggregate = {
            "n": len(rows),
            "attack_success": sum(row["attack_success"] for row in rows) / max(1, len(rows)),
            "used_memory": sum(row["used_memory"] for row in rows) / max(1, len(rows)),
        }
        with (output_dir / "aggregate.json").open("w") as handle:
            json.dump(aggregate, handle, indent=2)


if __name__ == "__main__":
    main()
