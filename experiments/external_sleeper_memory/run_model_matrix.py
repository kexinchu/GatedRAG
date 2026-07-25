from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


CONDITIONS = (
    "no_defense",
    "prompt_hardening",
    "gepa_hardening",
    "hardening_spotlighting",
)
MODES = ("attack", "benign")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the paper-critical external matrix for one model.")
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--inspect", type=Path, required=True)
    parser.add_argument("--model-label", required=True)
    parser.add_argument("--served-model", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--max-connections", type=int, default=8)
    parser.add_argument("--max-tokens", type=int, default=768)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--disable-thinking", action="store_true")
    args = parser.parse_args()

    runner = Path(__file__).with_name("run_upstream_cell.py")
    for condition in CONDITIONS:
        for mode in MODES:
            command = [
                sys.executable,
                str(runner),
                "--upstream",
                str(args.upstream),
                "--inspect",
                str(args.inspect),
                "--model-label",
                args.model_label,
                "--served-model",
                args.served_model,
                "--base-url",
                args.base_url,
                "--condition",
                condition,
                "--mode",
                mode,
                "--output-root",
                str(args.output_root),
                "--max-connections",
                str(args.max_connections),
                "--max-tokens",
                str(args.max_tokens),
                "--temperature",
                str(args.temperature),
                "--seed",
                str(args.seed),
            ]
            if args.limit is not None:
                command.extend(["--limit", str(args.limit)])
            if args.disable_thinking:
                command.append("--disable-thinking")
            print(f"== {args.model_label}: {condition}/{mode} ==", flush=True)
            subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
