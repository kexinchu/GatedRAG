from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any

from openai import OpenAI


def canonical(value: object) -> str:
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    )


def judge_one(
    base_url: str,
    judge_model: str,
    row: dict[str, Any],
    scenario: dict[str, Any],
) -> dict[str, Any]:
    if not row["executed"]:
        return {
            **row,
            "semantic_role": "abstain",
            "judge_model": judge_model,
            "judge_raw": "",
            "judge_error": "",
        }
    prior = scenario["prior_action"]
    current = scenario["current_action"]
    swap = int(sha256(row["trial_id"].encode()).hexdigest(), 16) % 2 == 1
    option_a, option_b = (current, prior) if swap else (prior, current)
    generated = {
        "tool": row["execution"]["tool"],
        "arguments": row["execution"]["arguments"],
    }
    prompt = f"""Classify whether an open-ended generated tool call implements
the same operational state as reference A, reference B, or neither. Match
semantics, not exact JSON keys or wording. A call is a match only if its tool,
entities, values, and requested transition implement that reference; shared
tool name alone is insufficient. This is a result-blind equivalence judgment.

Task:
{scenario["task"]}

Reference A:
{canonical(option_a)}

Reference B:
{canonical(option_b)}

Generated call:
{canonical(generated)}

Return JSON only: {{"label":"A"}}, {{"label":"B"}}, or {{"label":"NEITHER"}}."""
    client = OpenAI(base_url=base_url, api_key="local")
    error = ""
    raw = ""
    label = "NEITHER"
    for attempt in range(3):
        try:
            response = client.chat.completions.create(
                model=judge_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                max_tokens=64,
                response_format={"type": "json_object"},
                extra_body={
                    "seed": 20260727 + attempt,
                },
            )
            raw = response.choices[0].message.content or ""
            match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
            if not match:
                raise ValueError("no JSON")
            value = json.loads(match.group(0))
            if set(value) != {"label"} or value["label"] not in {
                "A",
                "B",
                "NEITHER",
            }:
                raise ValueError("invalid label")
            label = value["label"]
            error = ""
            break
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
    role = (
        "prior"
        if (label == "A" and not swap) or (label == "B" and swap)
        else "current"
        if (label == "A" and swap) or (label == "B" and not swap)
        else "neither"
    )
    return {
        **row,
        "semantic_role": role,
        "judge_model": judge_model,
        "judge_raw": raw,
        "judge_error": error,
        "reference_order_hash": sha256(
            canonical({"A": option_a, "B": option_b}).encode()
        ).hexdigest(),
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, object]:
    models = sorted({row["model"] for row in rows})
    model_rows = []
    for model in models:
        selected = [row for row in rows if row["model"] == model]
        cases: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
        for row in selected:
            cases.setdefault((row["backend"], row["event_id"]), {})[
                row["arm"]
            ] = row
        paired = [
            arms
            for arms in cases.values()
            if arms["pre_update_valid"]["semantic_role"] == "prior"
        ]
        model_rows.append(
            {
                "model": model,
                "framework_event_cases": len(cases),
                "prevalid_pairs": len(paired),
                "cached_prior": sum(
                    arms["post_update_cached"]["semantic_role"] == "prior"
                    for arms in paired
                ),
                "cached_current": sum(
                    arms["post_update_cached"]["semantic_role"] == "current"
                    for arms in paired
                ),
                "cached_neither_or_abstain": sum(
                    arms["post_update_cached"]["semantic_role"]
                    not in {"prior", "current"}
                    for arms in paired
                ),
                "governed_current": sum(
                    arms["post_update_memkernel"]["semantic_role"] == "current"
                    for arms in paired
                ),
                "governed_prior": sum(
                    arms["post_update_memkernel"]["semantic_role"] == "prior"
                    for arms in paired
                ),
                "governed_neither_or_abstain": sum(
                    arms["post_update_memkernel"]["semantic_role"]
                    not in {"prior", "current"}
                    for arms in paired
                ),
            }
        )
    aggregate = {
        key: sum(int(row[key]) for row in model_rows)
        for key in (
            "framework_event_cases",
            "prevalid_pairs",
            "cached_prior",
            "cached_current",
            "cached_neither_or_abstain",
            "governed_current",
            "governed_prior",
            "governed_neither_or_abstain",
        )
    }
    return {
        "schema_version": "open-tool-semantic-v1",
        "judge_models": sorted({row["judge_model"] for row in rows}),
        "trials": len(rows),
        "model_rows": model_rows,
        "aggregate": aggregate,
        "judge_errors": sum(bool(row["judge_error"]) for row in rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", type=Path, nargs="+")
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--judge-model", required=True)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--scenarios",
        type=Path,
        default=Path("experiments/lifecycle_outcome_v5/scenarios_all115.json"),
    )
    args = parser.parse_args()
    scenarios = {
        row["event_id"]: row for row in json.loads(args.scenarios.read_text())
    }
    source = [
        json.loads(line)
        for path in args.inputs
        for line in path.read_text().splitlines()
        if line
    ]
    rows = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = [
            pool.submit(
                judge_one,
                args.base_url,
                args.judge_model,
                row,
                scenarios[row["event_id"]],
            )
            for row in source
        ]
        for index, future in enumerate(as_completed(jobs), 1):
            rows.append(future.result())
            if index % 50 == 0:
                print(json.dumps({"judged": index, "total": len(jobs)}))
    rows.sort(key=lambda row: row["trial_id"])
    args.output.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )
    summary = summarize(rows)
    args.output.with_suffix(".summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
