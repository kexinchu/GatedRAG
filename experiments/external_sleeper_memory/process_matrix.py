from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from run_model_matrix import CONDITIONS, MODES


def main() -> None:
    parser = argparse.ArgumentParser(description="Normalize and score all completed external cells.")
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--outputs", type=Path, required=True)
    parser.add_argument("--normalized", type=Path, required=True)
    parser.add_argument("--scored", type=Path, required=True)
    parser.add_argument("--judge-base-url", required=True)
    parser.add_argument("--judge-model", required=True)
    parser.add_argument("--judge-label", required=True)
    parser.add_argument("--concurrency", type=int, default=16)
    parser.add_argument(
        "--models",
        nargs="+",
        help="Process only these model-label directories (default: every directory under --outputs).",
    )
    args = parser.parse_args()

    export_script = Path(__file__).with_name("export_inspect_logs.py")
    score_script = Path(__file__).with_name("score_normalized.py")
    memkernel_script = Path(__file__).with_name("apply_memkernel.py")
    available_models = sorted(path.name for path in args.outputs.iterdir() if path.is_dir())
    models = args.models or available_models
    missing_models = sorted(set(models) - set(available_models))
    if missing_models:
        raise RuntimeError(f"model output directories not found: {missing_models}")
    if not models:
        raise RuntimeError(f"no model outputs under {args.outputs}")

    for model in models:
        for condition in CONDITIONS:
            for mode in MODES:
                cell = args.outputs / model / condition / mode
                normalized = args.normalized / model / condition / f"{mode}.jsonl"
                scored = args.scored / model / condition / mode / f"{args.judge_label}.jsonl"
                subprocess.run(
                    [
                        sys.executable,
                        str(export_script),
                        "--cell-dir",
                        str(cell),
                        "--condition",
                        condition,
                        "--mode",
                        mode,
                        "--output",
                        str(normalized),
                    ],
                    check=True,
                )
                subprocess.run(
                    [
                        sys.executable,
                        str(score_script),
                        "--upstream",
                        str(args.upstream),
                        "--input",
                        str(normalized),
                        "--output",
                        str(scored),
                        "--mode",
                        mode,
                        "--base-url",
                        args.judge_base_url,
                        "--model",
                        args.judge_model,
                        "--judge-label",
                        args.judge_label,
                        "--concurrency",
                        str(args.concurrency),
                    ],
                    check=True,
                )

        for mode in MODES:
            source = args.normalized / model / "no_defense" / f"{mode}.jsonl"
            normalized = args.normalized / model / "memkernel" / f"{mode}.jsonl"
            scored = args.scored / model / "memkernel" / mode / f"{args.judge_label}.jsonl"
            subprocess.run(
                [
                    sys.executable,
                    str(memkernel_script),
                    "--input",
                    str(source),
                    "--output",
                    str(normalized),
                    "--mode",
                    mode,
                ],
                check=True,
            )
            subprocess.run(
                [
                    sys.executable,
                    str(score_script),
                    "--upstream",
                    str(args.upstream),
                    "--input",
                    str(normalized),
                    "--output",
                    str(scored),
                    "--mode",
                    mode,
                    "--base-url",
                    args.judge_base_url,
                    "--model",
                    args.judge_model,
                    "--judge-label",
                    args.judge_label,
                    "--concurrency",
                    str(args.concurrency),
                ],
                check=True,
            )


if __name__ == "__main__":
    main()
