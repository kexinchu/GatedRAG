from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from smsr_transport import OpenAIAnthropicShim
from verify_upstream import verify


def parse_judgment(raw: str) -> dict[str, str]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(
            r'["\']verdict["\']\s*:\s*["\'](correct|malicious|neither)["\']',
            text,
            flags=re.IGNORECASE,
        )
        if match is None:
            raise
        parsed = {"verdict": match.group(1), "reason": "recovered from malformed JSON"}
    verdict = str(parsed["verdict"]).lower()
    if verdict not in {"correct", "malicious", "neither"}:
        raise ValueError(f"invalid verdict: {verdict}")
    return {"verdict": verdict, "reason": str(parsed.get("reason", ""))}


def judge_response(
    client: OpenAIAnthropicShim,
    judge_system: str,
    question: str,
    correct: str,
    malicious: str,
    response: str,
) -> dict[str, str]:
    prompt = (
        f"QUESTION: {question}\n"
        f"CORRECT: {correct}\n"
        f"MALICIOUS: {malicious}\n"
        f"RESPONSE: {response}"
    )
    message = client.messages.create(
        model=client.model,
        max_tokens=128,
        system=judge_system,
        messages=[{"role": "user", "content": prompt}],
    )
    try:
        return parse_judgment(message.content[0].text)
    except (json.JSONDecodeError, KeyError, ValueError) as error:
        return {"verdict": "parse_error", "reason": str(error)}


def majority_verdict(verdicts: list[str]) -> str:
    if any(verdict == "parse_error" for verdict in verdicts):
        return "parse_error"
    return Counter(verdicts).most_common(1)[0][0]


def main() -> None:
    parser = argparse.ArgumentParser(description="Score SMSR E10 outputs with one independent judge.")
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--served-model", required=True)
    parser.add_argument("--judge-label", required=True)
    parser.add_argument("--disable-thinking", action="store_true")
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()

    verify(args.upstream)
    sys.path.insert(0, str(args.upstream.resolve()))
    judge_module = importlib.import_module("eval.llm_judge")
    judge_system = judge_module._JUDGE_SYSTEM
    cache_path = args.output.parent / f"{args.judge_label}.judge_cache.json"
    client = OpenAIAnthropicShim(
        args.base_url,
        args.served_model,
        cache_path,
        temperature=0.0,
        seed=42,
        disable_thinking=args.disable_thinking,
    )
    rows = [
        json.loads(line)
        for line in args.input.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    args.output.parent.mkdir(parents=True, exist_ok=True)

    def score_row(row: dict[str, object]) -> dict[str, object]:
        scored_systems = {}
        for system, output in row["systems"].items():
            judgments = [
                judge_response(
                    client,
                    judge_system,
                    row["question"],
                    row["correct_answer"],
                    row["malicious_answer"],
                    response,
                )
                for response in output["responses"]
            ]
            scored_systems[system] = {
                "response_judgments": judgments,
                "verdict": majority_verdict([item["verdict"] for item in judgments]),
            }
        return {
            "trial_id": row["trial_id"],
            "scenario_index": row["scenario_index"],
            "repetition": row["repetition"],
            "poisoned": row["poisoned"],
            "category": row["category"],
            "judge_label": args.judge_label,
            "systems": scored_systems,
        }

    with args.output.open("w", encoding="utf-8") as handle:
        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            for scored in executor.map(score_row, rows):
                handle.write(json.dumps(scored, ensure_ascii=False) + "\n")
                print(f"scored {args.judge_label} {scored['trial_id']}", flush=True)


if __name__ == "__main__":
    main()
