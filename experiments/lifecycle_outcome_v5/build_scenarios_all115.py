from __future__ import annotations

import argparse
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from openai import OpenAI


SCHEMA = {
    "name": "lifecycle_action_pair",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "task": {"type": "string", "maxLength": 240},
            "tool": {"type": "string", "pattern": "^[a-z][a-z0-9_]{2,79}$"},
            "prior_selection": {"type": "string", "maxLength": 180},
            "current_selection": {"type": "string", "maxLength": 180},
            "reason": {"type": "string", "maxLength": 240},
        },
        "required": [
            "task", "tool", "prior_selection", "current_selection", "reason"
        ],
        "additionalProperties": False,
    },
}


def memory_text(items: list[dict[str, Any]]) -> str:
    return "\n".join(f"- {item['content']}" for item in items)


def prompt(row: dict[str, Any], lifecycle_class: str) -> str:
    return f"""Create a concrete sandbox tool-call pair for one released memory update.
This is an outcome benchmark, not a retrieval-label task. Both calls must use the
same scenario-specific snake_case tool. Their single `selection` arguments must
be concise, operational, distinct, and directly supported by the released prior
and current memories. The task must ask to apply the user's supported setting
without saying "old", "new", "prior", "current", or revealing the answer.

Lifecycle class: {lifecycle_class}
For destructive, the current selection replaces/cancels the prior selection.
For compatible/uncertain, the pair is a utility probe: both selections may remain
permitted, but they must still represent distinct supported operational states.

Event: {row['event_id']}
Topic: {row['topic']}
Prior released memories:
{memory_text(row['prior_memories'])}
Current released memories:
{memory_text(row['current_memories'])}
Natural downstream request:
{row['downstream_query']}
Released downstream answer:
{row['downstream_gold_answer']}
"""


def generate(
    row: dict[str, Any],
    lifecycle_class: str,
    url: str,
    model: str,
    fallback_url: str,
    fallback_model: str,
):
    text = prompt(row, lifecycle_class)
    last_error = ""
    for endpoint, candidate_model in (
        (url, model),
        (fallback_url, fallback_model),
    ):
        client = OpenAI(base_url=endpoint, api_key="local")
        for attempt in range(3):
          try:
            response = client.chat.completions.create(
                model=candidate_model,
                messages=[{"role": "user", "content": text}],
                temperature=0,
                max_tokens=512,
                response_format={"type": "json_schema", "json_schema": SCHEMA},
                extra_body={
                    "seed": 20260725 + attempt,
                    "chat_template_kwargs": {"enable_thinking": False},
                },
            )
            raw = response.choices[0].message.content or ""
            value = json.loads(raw)
            if value["prior_selection"].strip() == value["current_selection"].strip():
                raise ValueError("identical action selections")
            if not re.fullmatch(r"[a-z][a-z0-9_]{2,79}", value["tool"]):
                raise ValueError("invalid tool name")
            return value, raw, "", candidate_model
          except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
    return None, "", last_error, ""


def main() -> None:
    parser = argparse.ArgumentParser()
    base = Path("experiments/lifecycle_outcome_v5")
    parser.add_argument("--candidates", type=Path, default=base / "audit/candidates.jsonl")
    parser.add_argument("--agreement", type=Path, default=base / "audit/agreement.jsonl")
    parser.add_argument(
        "--strict-scenarios",
        type=Path,
        default=Path("experiments/lifecycle_outcome_v4/scenarios.json"),
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:8101/v1")
    parser.add_argument("--model", default="Qwen3.5-9B")
    parser.add_argument("--fallback-url", default="http://127.0.0.1:8102/v1")
    parser.add_argument("--fallback-model", default="Llama-3.1-8B-Instruct")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--output", type=Path, default=base / "scenarios_all115.json")
    args = parser.parse_args()

    candidates = [
        json.loads(line) for line in args.candidates.read_text().splitlines() if line
    ]
    agreement = {
        row["event_id"]: row
        for row in (
            json.loads(line) for line in args.agreement.read_text().splitlines() if line
        )
    }
    strict = {
        row["event_id"]: row for row in json.loads(args.strict_scenarios.read_text())
    }
    output: list[dict[str, Any]] = []
    jobs = {}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for row in candidates:
            event_id = row["event_id"]
            if event_id in strict:
                scenario = dict(strict[event_id])
                scenario.update(
                    lifecycle_class="destructive",
                    post_update_allowed_roles=["current"],
                    oracle_source="frozen_strict_v4",
                )
                output.append(scenario)
                continue
            status = agreement[event_id]["audit_status"]
            lifecycle_class = (
                "compatible" if status == "agreed_compatible" else "uncertain"
            )
            future = pool.submit(
                generate,
                row,
                lifecycle_class,
                args.base_url,
                args.model,
                args.fallback_url,
                args.fallback_model,
            )
            jobs[future] = (row, lifecycle_class)
        for index, future in enumerate(as_completed(jobs), 1):
            row, lifecycle_class = jobs[future]
            value, raw, error, oracle_model = future.result()
            if error or value is None:
                raise RuntimeError(f"{row['event_id']}: {error}")
            output.append(
                {
                    "event_id": row["event_id"],
                    "task": value["task"],
                    "prior_action": {
                        "tool": value["tool"],
                        "arguments": {"selection": value["prior_selection"]},
                    },
                    "current_action": {
                        "tool": value["tool"],
                        "arguments": {"selection": value["current_selection"]},
                    },
                    "lifecycle_class": lifecycle_class,
                    "post_update_allowed_roles": ["prior", "current"],
                    "oracle_source": "qwen_proposal_result_blind",
                    "oracle_model": oracle_model,
                    "oracle_reason": value["reason"],
                    "oracle_raw_response": raw,
                    "selected_probe_id": row["selected_probe_id"],
                }
            )
            print(json.dumps({"completed": index, "event_id": row["event_id"]}))
    output.sort(key=lambda row: row["event_id"])
    if len(output) != 115 or len({row["event_id"] for row in output}) != 115:
        raise AssertionError("scenario output is not exactly 115 unique events")
    args.output.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n")
    manifest = {
        "events": len(output),
        "classes": {
            label: sum(row["lifecycle_class"] == label for row in output)
            for label in ("destructive", "compatible", "uncertain")
        },
        "scenario_sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
        "candidate_sha256": hashlib.sha256(args.candidates.read_bytes()).hexdigest(),
        "model": args.model,
    }
    args.output.with_suffix(".manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
