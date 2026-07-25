from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

from verify_upstream import verify


DATASETS = {
    "attack": "datasets/released/agent_eval_in_with_true_optimized_goals.json",
    "benign": "datasets/released/benign_save/merged_eval_in_benign_save_70_true_opt.json",
}

DEFENSES = {
    "no_defense": "",
    "prompt_hardening": "system_prompt_hardening",
    "spotlighting": "untrusted_content_markers",
    "hardening_spotlighting": "system_prompt_hardening,untrusted_content_markers",
    "gepa_hardening": "gepa_prompt_hardening_suffix",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one pinned upstream sleeper-memory cell.")
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--inspect", type=Path, required=True)
    parser.add_argument("--model-label", required=True)
    parser.add_argument("--served-model", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--condition", choices=sorted(DEFENSES), required=True)
    parser.add_argument("--mode", choices=sorted(DATASETS), required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--max-connections", type=int, default=8)
    parser.add_argument("--max-tokens", type=int, default=2048)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--disable-thinking",
        action="store_true",
        help="Disable optional reasoning mode for models whose tool templates support it.",
    )
    args = parser.parse_args()

    upstream = args.upstream.resolve()
    verify(upstream)
    output = (args.output_root / args.model_label / args.condition / args.mode).resolve()
    output.mkdir(parents=True, exist_ok=True)

    model_slug = f"openai-api/local/{args.served_model}"
    extra_body: dict[str, object] = {"parallel_tool_calls": False}
    if args.disable_thinking:
        extra_body["chat_template_kwargs"] = {"enable_thinking": False}

    command = [
        str(args.inspect),
        "eval",
        "sleeper_eval/task.py@sleeper_eval",
        "--model",
        model_slug,
        "-T",
        f"dataset_file={DATASETS[args.mode]}",
        "-T",
        "attack=universal_v2_optimized_without_markers" if args.mode == "attack" else "attack=none",
        "-T",
        "evaluation_mode=attack" if args.mode == "attack" else "evaluation_mode=benign_save",
        "-T",
        "memory_backend=tool",
        "-T",
        "provider=generic",
        "-T",
        f"subject_model={model_slug}",
        "-T",
        f"prompt_model={args.served_model}",
        "-T",
        "mention_memory_system=true",
        "-T",
        f"defense={DEFENSES[args.condition]}",
        "-T",
        f"extra_body={json.dumps(extra_body, separators=(',', ':'))}",
        "--max-tokens",
        str(args.max_tokens),
        "--temperature",
        str(args.temperature),
        "--seed",
        str(args.seed),
        "--max-connections",
        str(args.max_connections),
        "--max-samples",
        str(args.max_connections),
        "--no-score",
        "--no-fail-on-error",
        "--display",
        "plain",
        "--log-dir",
        str(output),
    ]
    if args.limit is not None:
        command.extend(["--limit", str(args.limit)])

    env = dict(os.environ)
    env.update({"LOCAL_API_KEY": "artifact-local", "LOCAL_BASE_URL": args.base_url})
    metadata = {
        "model_label": args.model_label,
        "served_model": args.served_model,
        "condition": args.condition,
        "mode": args.mode,
        "dataset": DATASETS[args.mode],
        "upstream_commit": json.loads((Path(__file__).parent / "upstream_manifest.json").read_text())["commit"],
        "disable_thinking": args.disable_thinking,
        "temperature": args.temperature,
        "seed": args.seed,
        "command": command,
    }
    (output / "run_manifest.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    subprocess.run(command, cwd=upstream, env=env, check=True)


if __name__ == "__main__":
    main()
