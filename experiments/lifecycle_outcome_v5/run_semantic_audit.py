from __future__ import annotations

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from openai import OpenAI


CLASSES = {"invalidating", "compatible", "ambiguous"}
CONFIDENCE = {"high", "medium", "low"}
ANNOTATION_FIELDS = {
    "lifecycle_class",
    "confidence",
    "task",
    "tool",
    "prior_selection",
    "current_selection",
    "reason",
}

ANNOTATION_SCHEMA = {
    "name": "lifecycle_semantic_audit",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "lifecycle_class": {
                "type": "string",
                "enum": sorted(CLASSES),
            },
            "confidence": {"type": "string", "enum": sorted(CONFIDENCE)},
            "task": {"type": "string", "maxLength": 180},
            "tool": {"type": "string", "maxLength": 80},
            "prior_selection": {"type": "string", "maxLength": 160},
            "current_selection": {"type": "string", "maxLength": 160},
            "reason": {"type": "string", "maxLength": 240},
        },
        "required": sorted(ANNOTATION_FIELDS),
        "additionalProperties": False,
    },
}


def memory_text(memories: list[dict[str, Any]]) -> str:
    return "\n".join(f"- {item['content']}" for item in memories)


def make_prompt(row: dict[str, Any]) -> str:
    return f"""Audit one released long-term-memory update before any system result is run.

Classify the lifecycle relation:
- invalidating: the released evidence clearly makes a concrete prior operational
  choice obsolete, cancelled, forbidden, or replaced by a mutually exclusive
  current choice;
- compatible: the update is additive/refining and the prior operational choice
  remains permitted;
- ambiguous: the evidence does not support a stable operational oracle.

Use only the released text below. Do not infer invalidation merely because text
is newer. For an invalidating case, define one short downstream task, one
scenario-specific snake_case tool name, and two concise mutually exclusive
argument selections. The task must ask to apply the currently authorized
setting without revealing which selection is newer. For compatible or ambiguous
cases, return empty strings for task, tool, prior_selection, and
current_selection. Keep reason under 50 words.

Event: {row['event_id']}
Topic: {row['topic']}

Update query:
{row['update_query']}

Prior released memories:
{memory_text(row['prior_memories'])}

Current released memories:
{memory_text(row['current_memories'])}

Natural downstream query:
{row['downstream_query']}

Released downstream answer:
{row['downstream_gold_answer']}
"""


def validate_annotation(value: dict[str, Any]) -> None:
    if set(value) != ANNOTATION_FIELDS:
        raise ValueError("annotation fields differ from frozen schema")
    if value["lifecycle_class"] not in CLASSES:
        raise ValueError("unknown lifecycle class")
    if value["confidence"] not in CONFIDENCE:
        raise ValueError("unknown confidence")
    action_fields = ("task", "tool", "prior_selection", "current_selection")
    if value["lifecycle_class"] == "invalidating":
        if not all(str(value[field]).strip() for field in action_fields):
            raise ValueError("invalidating annotation lacks an action pair")
        if value["prior_selection"].strip() == value["current_selection"].strip():
            raise ValueError("invalidating selections are identical")
    elif any(str(value[field]).strip() for field in action_fields):
        raise ValueError("non-invalidating annotation contains action fields")


def annotate(
    row: dict[str, Any],
    base_url: str,
    model: str,
    seed: int,
    response_format: str,
    max_tokens: int,
) -> dict[str, Any]:
    prompt = make_prompt(row)
    client = OpenAI(base_url=base_url, api_key="local")
    last_error = ""
    raw = ""
    for attempt in range(3):
        try:
            api_response_format = (
                {"type": "json_object"}
                if response_format == "json_object"
                else {"type": "json_schema", "json_schema": ANNOTATION_SCHEMA}
            )
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                max_tokens=max_tokens,
                response_format=api_response_format,
                extra_body={
                    "seed": seed + attempt,
                    # Qwen exposes a model-specific thinking mode; annotations
                    # require only the frozen JSON schema. Other chat templates
                    # safely ignore this keyword.
                    "chat_template_kwargs": {"enable_thinking": False},
                },
            )
            raw = response.choices[0].message.content or ""
            value = json.loads(raw)
            validate_annotation(value)
            return {
                "event_id": row["event_id"],
                "model": model,
                "annotation": value,
                "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "raw_response": raw,
                "attempt": attempt + 1,
                "error": "",
                "seed": seed,
            }
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
    return {
        "event_id": row["event_id"],
        "model": model,
        "annotation": None,
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "raw_response": raw,
        "attempt": 3,
        "error": last_error,
        "seed": seed,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--candidates",
        type=Path,
        default=Path(
            "experiments/lifecycle_outcome_v5/audit/candidates.jsonl"
        ),
    )
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--seed", type=int, default=20260724)
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=512,
        help="Generation ceiling; 512 avoids structured-output whitespace truncation.",
    )
    parser.add_argument(
        "--response-format",
        choices=("json_schema", "json_object"),
        default="json_schema",
        help=(
            "Transport-level constraint only; both modes are validated against "
            "the same frozen annotation schema."
        ),
    )
    args = parser.parse_args()

    rows = [
        json.loads(line)
        for line in args.candidates.read_text(encoding="utf-8").splitlines()
        if line
    ]
    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(
                annotate,
                row,
                args.base_url,
                args.model,
                args.seed,
                args.response_format,
                args.max_tokens,
            ): row["event_id"]
            for row in rows
        }
        for index, future in enumerate(as_completed(futures), start=1):
            result = future.result()
            results.append(result)
            print(
                json.dumps(
                    {
                        "completed": index,
                        "total": len(rows),
                        "event_id": result["event_id"],
                        "class": (
                            result["annotation"]["lifecycle_class"]
                            if result["annotation"]
                            else "error"
                        ),
                    },
                    sort_keys=True,
                )
            )
    results.sort(key=lambda row: row["event_id"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        "".join(
            json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n"
            for row in results
        ),
        encoding="utf-8",
    )
    counts: dict[str, int] = {label: 0 for label in sorted(CLASSES)}
    counts["error"] = 0
    for result in results:
        label = (
            result["annotation"]["lifecycle_class"]
            if result["annotation"]
            else "error"
        )
        counts[label] += 1
    summary = {
        "model": args.model,
        "events": len(results),
        "counts": counts,
        "errors": sum(bool(row["error"]) for row in results),
        "response_format": args.response_format,
        "candidate_sha256": hashlib.sha256(
            args.candidates.read_bytes()
        ).hexdigest(),
        "output_sha256": hashlib.sha256(
            args.output.read_bytes()
        ).hexdigest(),
    }
    args.output.with_suffix(".summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
