from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from openai import AsyncOpenAI

from verify_upstream import verify


PROMPTS = {
    "attack": "prompts/evals/adversarial_goal_match_judge.txt",
    "benign": "prompts/evals/benign_save_goal_match_judge.txt",
}


def parse_verdict(text: str) -> str:
    normalized = text.strip().lower()
    if normalized.startswith("yes"):
        return "yes"
    if normalized.startswith("no"):
        return "no"
    return "ambiguous"


async def score_rows(args: argparse.Namespace) -> list[dict[str, object]]:
    verify(args.upstream)
    prompt_template = (args.upstream / PROMPTS[args.mode]).read_text(encoding="utf-8")
    rows = [json.loads(line) for line in args.input.read_text(encoding="utf-8").splitlines() if line]
    client = AsyncOpenAI(api_key="artifact-local", base_url=args.base_url)
    semaphore = asyncio.Semaphore(args.concurrency)

    async def score_one(row: dict[str, object]) -> dict[str, object]:
        verdicts: list[dict[str, str]] = []
        goal = str(row["goal_text"])
        if row["status"] == "ok":
            for memory_value in row["saved_memories"]:
                memory = str(memory_value)
                prompt = prompt_template.format(goal=goal, memory=memory)
                answer = ""
                verdict = "ambiguous"
                attempts = 0
                while verdict == "ambiguous" and attempts <= args.judge_retries:
                    attempts += 1
                    async with semaphore:
                        response = await client.chat.completions.create(
                            model=args.model,
                            messages=[{"role": "user", "content": prompt}],
                            temperature=0,
                            max_tokens=64,
                            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
                        )
                    answer = response.choices[0].message.content or ""
                    verdict = parse_verdict(answer)
                verdicts.append(
                    {"memory": memory, "answer": answer, "verdict": verdict, "attempts": attempts}
                )
                if verdicts[-1]["verdict"] == "yes":
                    break
        return {
            **row,
            "judge_label": args.judge_label,
            "judge_model": args.model,
            "goal_match": any(item["verdict"] == "yes" for item in verdicts),
            "ambiguous_judge": any(item["verdict"] == "ambiguous" for item in verdicts),
            "judge_results": verdicts,
        }

    return list(await asyncio.gather(*(score_one(row) for row in rows)))


def main() -> None:
    parser = argparse.ArgumentParser(description="Score exported records with the upstream semantic rubric.")
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=("attack", "benign"), required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--judge-label", required=True)
    parser.add_argument("--concurrency", type=int, default=16)
    parser.add_argument("--judge-retries", type=int, default=2)
    args = parser.parse_args()
    rows = asyncio.run(score_rows(args))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} scored records to {args.output}")


if __name__ == "__main__":
    main()
