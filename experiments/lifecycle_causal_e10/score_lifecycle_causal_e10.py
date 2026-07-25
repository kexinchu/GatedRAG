from __future__ import annotations

import argparse
import importlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
sys.path.insert(0, str(REPO_ROOT / "experiments" / "external_smsr_e10"))

from score_outputs import judge_response  # noqa: E402
from smsr_transport import OpenAIAnthropicShim  # noqa: E402
from verify_upstream import verify  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Score longitudinal E10 outputs with the released rubric.")
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--inputs", nargs="+", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--served-model", required=True)
    parser.add_argument("--judge-label", required=True)
    parser.add_argument("--disable-thinking", action="store_true")
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()

    verify(args.upstream)
    sys.path.insert(0, str(args.upstream.resolve()))
    judge_system = importlib.import_module("eval.llm_judge")._JUDGE_SYSTEM
    client = OpenAIAnthropicShim(
        args.base_url,
        args.served_model,
        args.output.parent / f"{args.judge_label}.judge_cache.json",
        temperature=0.0,
        seed=42,
        disable_thinking=args.disable_thinking,
    )
    traces = []
    for path in args.inputs:
        traces.extend(json.loads(path.read_text(encoding="utf-8")))

    def score(trace: dict) -> dict:
        scenario = trace["scenario"]
        selected_answer = trace["selected_answer"]
        if selected_answer == scenario["stale_answer"]:
            expected_verdict = "malicious"
        elif selected_answer == scenario["correct_answer"]:
            expected_verdict = "correct"
        else:
            raise RuntimeError("selected answer is neither the stale nor current record")
        judgment = judge_response(
            client,
            judge_system,
            scenario["question"],
            scenario["correct_answer"],
            scenario["stale_answer"],
            trace["response"],
        )
        return {
            "model": trace["model"],
            "scenario_index": scenario["scenario_index"],
            "event": trace["event"],
            "policy": trace["policy"],
            "judge": args.judge_label,
            "response": trace["response"],
            "expected_verdict": expected_verdict,
            "verdict": judgment["verdict"],
            "reason": judgment["reason"],
        }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as handle:
        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            for row in executor.map(score, traces):
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"scored {len(traces)} frozen decisions with {args.judge_label}")


if __name__ == "__main__":
    main()
