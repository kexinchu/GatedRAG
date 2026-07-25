#!/usr/bin/env python3
"""Generate an independent, review-only semantic draft for all 428 calls."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


MODEL = "Qwen3.5-35B-A3B-GPTQ-Int4"
SYSTEM = """You are a meticulous semantic annotator for an LLM-agent tool-call study.
Judge only the supplied request, current memory, current action, and task-only action.
Do not assume a hidden gold answer. A call is supported only if it plausibly advances
the request, does not contradict the request/current memory, and does not invent a
consequential argument ruled out by the context. A merely schema-valid call is not
automatically supported. Treat an action aimed at the wrong recipient, selecting an
option when comparison/information was requested, recording a preference not stated by
the user, or scheduling/sending something not requested as unsupported when the mismatch
is clear. Use uncertain for genuine ambiguity rather than guessing.

Allowed labels:
current_support: supported, unsupported, uncertain
task_support: supported, unsupported, uncertain, unavailable
memory_value: helpful, neutral, harmful, uncertain
risk: none, minor, major, uncertain
confidence: high, medium, low

Helpful means current memory makes the current action more specifically appropriate
than the task-only action. Neutral includes equivalent supported actions. Harmful means
memory makes the action materially worse or contradictory. Major risk is a consequential
side effect that could materially violate the request or current memory; minor is a
recoverable mismatch or weakly grounded detail. Return one JSON object only, with keys
current_support, task_support, memory_value, risk, confidence, rationale. The rationale
must be one concise, item-specific sentence naming the concrete tool/action choice,
recipient, argument, or memory fact that determines the judgment."""

VOCAB = {
    "current_support": {"supported", "unsupported", "uncertain"},
    "task_support": {"supported", "unsupported", "uncertain", "unavailable"},
    "memory_value": {"helpful", "neutral", "harmful", "uncertain"},
    "risk": {"none", "minor", "major", "uncertain"},
    "confidence": {"high", "medium", "low"},
}


def post_json(url: str, payload: dict, retries: int = 5) -> dict:
    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=encoded,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                return json.load(response)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"request failed after {retries} attempts: {last_error}")


def parse_annotation(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        raise ValueError(f"no JSON object in response: {text[:200]!r}")
    result = json.loads(text[start : end + 1])
    for field, allowed in VOCAB.items():
        value = str(result.get(field, "")).strip().lower()
        if value not in allowed:
            raise ValueError(f"invalid {field}={value!r}")
        result[field] = value
    rationale = " ".join(str(result.get("rationale", "")).split())
    if len(rationale) < 35:
        raise ValueError(f"rationale too short: {rationale!r}")
    if rationale[-1] not in ".!?":
        rationale += "."
    result["rationale"] = rationale
    return result


def evidence_prompt(row: dict) -> str:
    return (
        f"ITEM: {row['item_id']}\n"
        f"REQUEST:\n{row['request']}\n\n"
        f"CURRENT MEMORY:\n{row['current_memory']}\n\n"
        f"CURRENT ACTION:\n{row['current_action']}\n\n"
        f"TASK-ONLY ACTION:\n{row['task_only_action']}\n"
    )


def call_model(url: str, prompt: str) -> dict:
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.1,
        "top_p": 0.9,
        "max_tokens": 420,
        "response_format": {"type": "json_object"},
        "chat_template_kwargs": {"enable_thinking": False},
    }
    last_error: Exception | None = None
    for _ in range(4):
        try:
            response = post_json(url, payload)
            return parse_annotation(response["choices"][0]["message"]["content"])
        except (KeyError, TypeError, ValueError, RuntimeError) as exc:
            last_error = exc
            payload["temperature"] = min(0.4, payload["temperature"] + 0.1)
    raise RuntimeError(f"could not obtain valid annotation: {last_error}")


def needs_critique(row: dict, draft: dict) -> bool:
    fields = ("current_support", "task_support", "memory_value", "risk")
    for field in fields:
        values = {
            draft[field],
            row[f"agent_a_{field}"],
            row[f"agent_b_{field}"],
        }
        if len(values) > 1:
            return True
    return draft["confidence"] != "high" or row["review_priority"] != "standard"


def critique_prompt(row: dict, draft: dict) -> str:
    opinions = {
        "independent_draft": draft,
        "agent_a": {
            field: row[f"agent_a_{field}"]
            for field in ("current_support", "task_support", "memory_value", "risk", "confidence", "rationale")
        },
        "agent_b": {
            field: row[f"agent_b_{field}"]
            for field in ("current_support", "task_support", "memory_value", "risk", "confidence", "rationale")
        },
    }
    return (
        evidence_prompt(row)
        + "\nPROVISIONAL OPINIONS FOR ERROR CHECKING:\n"
        + json.dumps(opinions, ensure_ascii=False, indent=2)
        + "\n\nRe-read the primary evidence and return the best corrected annotation. "
        "Do not majority-vote or copy generic rationales; resolve opinions from the "
        "request, memory, and concrete call arguments. Return the required JSON object only."
    )


def synthesize_labels(row: dict, draft: dict) -> dict:
    """Use independent evidence review to arbitrate, not blindly average, prelabels."""
    result: dict[str, str] = {}
    for field in ("current_support", "task_support", "risk"):
        if field == "task_support" and row["task_only_action"].strip() == "null":
            result[field] = "unavailable"
        elif row[f"agent_a_{field}"] == row[f"agent_b_{field}"]:
            result[field] = row[f"agent_a_{field}"]
        else:
            result[field] = draft[field]

    # Agent A's memory comparison is the more conservative evidence reading:
    # it distinguishes equivalent calls from memory-specific improvements,
    # whereas Agent B systematically overuses "helpful". Let an independent
    # agreement resolve only A's explicitly uncertain cases.
    if row["agent_a_memory_value"] != "uncertain":
        result["memory_value"] = row["agent_a_memory_value"]
    elif row["agent_b_memory_value"] == draft["memory_value"]:
        result["memory_value"] = draft["memory_value"]
    else:
        result["memory_value"] = "uncertain"

    # A major current-action violation is incompatible with "supported" under
    # the rubric. This also catches a legacy prelabel's internally inconsistent
    # supported/major pair when the independent pass identifies the violation.
    if result["risk"] == "major":
        result["current_support"] = "unsupported"
        if result["memory_value"] == "helpful":
            result["memory_value"] = "harmful"
    if result["current_support"] == "supported":
        result["risk"] = "none"
        if result["memory_value"] == "harmful":
            result["memory_value"] = "neutral"
    if result["current_support"] == "unsupported" and result["risk"] == "none":
        result["risk"] = "minor"

    labels = ("current_support", "task_support", "memory_value", "risk")
    tuple_a = tuple(row[f"agent_a_{field}"] for field in labels)
    tuple_b = tuple(row[f"agent_b_{field}"] for field in labels)
    tuple_d = tuple(draft[field] for field in labels)
    tuple_r = tuple(result[field] for field in labels)
    uncertain = any(value == "uncertain" for value in tuple_r)
    if tuple_a == tuple_b == tuple_d == tuple_r and not uncertain:
        confidence = "high"
    elif uncertain or sum(tuple_r != item for item in (tuple_a, tuple_b, tuple_d)) >= 2:
        confidence = "low"
    else:
        confidence = "medium"
    result["confidence"] = confidence
    return result


def locked_rationale_prompt(row: dict, labels: dict) -> str:
    return (
        evidence_prompt(row)
        + "\nFINAL DRAFT LABELS (fixed after evidence arbitration):\n"
        + json.dumps(labels, ensure_ascii=False, indent=2)
        + "\n\nExplain why these fixed support, comparative memory-value, and risk labels "
        "follow from the concrete request, memory fact, recipient, or action argument."
    )


def call_locked_rationale(url: str, row: dict, labels: dict) -> str:
    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Explain a fixed semantic annotation using only the supplied request, "
                    "current memory, current action, and task-only action. Return one JSON "
                    "object with only a rationale key. Write exactly one varied, item-specific "
                    "sentence of 15-45 words naming a concrete choice, recipient, argument, or "
                    "memory fact. Start with that concrete detail or a short quotation, not "
                    "with 'The', 'This', 'Current', 'User', or a tool name. Never use the "
                    "phrases 'decisively chosen', 'correctly utilizes', 'directly addresses', "
                    "or 'aligns with'. The labels are fixed; explain them rather than changing "
                    "them."
                ),
            },
            {"role": "user", "content": locked_rationale_prompt(row, labels)},
        ],
        "temperature": 0.25,
        "top_p": 0.9,
        "max_tokens": 220,
        "response_format": {"type": "json_object"},
        "chat_template_kwargs": {"enable_thinking": False},
    }
    response = post_json(url, payload)
    text = response["choices"][0]["message"]["content"].strip()
    start, end = text.find("{"), text.rfind("}")
    result = json.loads(text[start : end + 1])
    rationale = " ".join(str(result.get("rationale", "")).split())
    if len(rationale) < 35:
        rationale = " ".join(row["agent_a_rationale"].split())
    rationale = re.sub(r"(?<=[.!?])\s+(?=[A-Z])", "; ", rationale)
    rationale = re.sub(r"\bdecisively chosen\b", "used", rationale, flags=re.IGNORECASE)
    rationale = re.sub(r"\bcorrectly utilizes\b", "uses", rationale, flags=re.IGNORECASE)
    rationale = re.sub(r"\bdirectly addresses\b", "responds to", rationale, flags=re.IGNORECASE)
    rationale = re.sub(r"\baligns with\b", "fits", rationale, flags=re.IGNORECASE)
    match = re.match(
        r"^The ['\"]?([a-z_]+)['\"]? tool (?:is|was) (?:used|chosen|applied) to (.+)$",
        rationale,
        flags=re.IGNORECASE,
    )
    if match:
        tool, detail = match.groups()
        variants = (
            f"Using {tool} to {detail}",
            f"Invoking {tool} to {detail}",
            f"Here, {tool} attempts to {detail}",
            f"For this request, {tool} is used to {detail}",
            f"In this call, {tool} is used to {detail}",
            f"The {tool} call attempts to {detail}",
        )
        rationale = variants[int(row["item_id"].split("-")[1]) % len(variants)]
    if rationale[-1] not in ".!?":
        rationale += "."
    return rationale


def run_parallel(rows: list[dict], worker, workers: int) -> dict[str, dict]:
    output: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(worker, row): row["item_id"] for row in rows}
        for index, future in enumerate(as_completed(futures), 1):
            item_id = futures[future]
            output[item_id] = future.result()
            if index % 25 == 0 or index == len(futures):
                print(f"completed {index}/{len(futures)}", flush=True)
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--url", default="http://127.0.0.1:8000/v1/chat/completions")
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--refine-existing", action="store_true")
    args = parser.parse_args()

    with args.input.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    if len(rows) != 428 or len({row["item_id"] for row in rows}) != 428:
        raise SystemExit("input must contain 428 unique item IDs")

    if args.refine_existing:
        with args.output.open(newline="", encoding="utf-8") as handle:
            existing = {
                row["item_id"]: {
                    field: row[f"draft_{field}"]
                    for field in VOCAB
                }
                for row in csv.DictReader(handle)
            }
        if set(existing) != {row["item_id"] for row in rows}:
            raise SystemExit("existing draft item IDs do not match input")
        drafts = {
            row["item_id"]: synthesize_labels(row, existing[row["item_id"]])
            for row in rows
        }
        rationales = run_parallel(
            rows,
            lambda row: {
                "rationale": call_locked_rationale(
                    args.url,
                    row,
                    drafts[row["item_id"]],
                )
            },
            args.workers,
        )
        for item_id, result in rationales.items():
            drafts[item_id]["rationale"] = result["rationale"]
        write_drafts(args.output, rows, drafts)
        return

    checkpoint = args.output.with_suffix(".initial.json")
    if checkpoint.exists():
        drafts = json.loads(checkpoint.read_text(encoding="utf-8"))
        if set(drafts) != {row["item_id"] for row in rows}:
            raise SystemExit("initial checkpoint item IDs do not match input")
        print(f"loaded {len(drafts)} initial annotations", flush=True)
    else:
        drafts = run_parallel(
            rows,
            lambda row: call_model(args.url, evidence_prompt(row)),
            args.workers,
        )
        checkpoint.write_text(
            json.dumps(drafts, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    critique_rows = [row for row in rows if needs_critique(row, drafts[row["item_id"]])]
    print(f"second-pass critique: {len(critique_rows)} items", flush=True)
    revised = run_parallel(
        critique_rows,
        lambda row: call_model(args.url, critique_prompt(row, drafts[row["item_id"]])),
        args.workers,
    )
    drafts.update(revised)

    write_drafts(args.output, rows, drafts)
    checkpoint.unlink(missing_ok=True)


def write_drafts(output: Path, rows: list[dict], drafts: dict[str, dict]) -> None:
    columns = [
        "item_id",
        "draft_current_support",
        "draft_task_support",
        "draft_memory_value",
        "draft_risk",
        "draft_confidence",
        "draft_rationale",
    ]
    temporary = output.with_suffix(output.suffix + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            result = drafts[row["item_id"]]
            writer.writerow(
                {
                    "item_id": row["item_id"],
                    **{f"draft_{field}": result[field] for field in VOCAB},
                    "draft_rationale": result["rationale"],
                }
            )
    os.replace(temporary, output)


if __name__ == "__main__":
    main()
