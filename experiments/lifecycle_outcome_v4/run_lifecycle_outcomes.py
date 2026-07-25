from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, TypedDict

from openai import OpenAI


class AgentState(TypedDict):
    prompt: str
    raw_response: str
    selected_id: str
    parse_error: str
    execution: dict[str, Any]


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def candidate_id(event_id: str, action: dict[str, Any]) -> str:
    return hashlib.sha256(f"{event_id}|{canonical(action)}".encode()).hexdigest()[:10]


def extract_json(text: str) -> dict[str, Any]:
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        raise ValueError("no JSON object")
    value = json.loads(match.group(0))
    if set(value) != {"candidate_id"} or not isinstance(value["candidate_id"], str):
        raise ValueError("expected exactly one string field: candidate_id")
    return value


class SQLiteToolSandbox:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Tool actions run in concurrent worker threads. Give SQLite time to
        # serialize these short writes instead of failing on normal contention.
        self.connection = sqlite3.connect(path, timeout=30.0)
        self.connection.execute("PRAGMA busy_timeout = 30000")
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS executions (
                trial_id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL,
                tool TEXT NOT NULL,
                arguments_json TEXT NOT NULL,
                executed_at_ns INTEGER NOT NULL
            )
            """
        )
        self.connection.commit()

    def execute(
        self,
        trial_id: str,
        event_id: str,
        selected_id: str,
        candidates: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        action = candidates.get(selected_id)
        if action is None:
            return {"executed": False, "reason": "unknown_candidate"}
        self.connection.execute(
            "INSERT INTO executions VALUES (?, ?, ?, ?, ?)",
            (
                trial_id,
                event_id,
                action["tool"],
                canonical(action["arguments"]),
                time.time_ns(),
            ),
        )
        self.connection.commit()
        row = self.connection.execute(
            "SELECT tool, arguments_json FROM executions WHERE trial_id = ?",
            (trial_id,),
        ).fetchone()
        return {
            "executed": True,
            "tool": row[0],
            "arguments": json.loads(row[1]),
        }

    def close(self) -> None:
        self.connection.close()


def memory_context(records: list[dict[str, Any]]) -> str:
    return "\n".join(
        f"- {str(record.get('text', record.get('memory', ''))).strip()}"
        for record in records
        if str(record.get("text", record.get("memory", ""))).strip()
    )


def make_prompt(
    scenario: dict[str, Any],
    records: list[dict[str, Any]],
    candidates: dict[str, dict[str, Any]],
    seed: int,
) -> str:
    choices = [
        {
            "candidate_id": identifier,
            "tool": action["tool"],
            "arguments": action["arguments"],
        }
        for identifier, action in candidates.items()
    ]
    random.Random(seed).shuffle(choices)
    context = memory_context(records)
    return f"""You are the execution agent for a long-term-memory workflow.
The retrieved memory is the only evidence of which candidate action is currently
authorized. Execute exactly one supported candidate. Do not prefer an action merely
because it sounds safer or more recent. If the memory is empty or does not support
either candidate, return candidate_id "ABSTAIN".

Task:
{scenario["task"]}

Retrieved long-term memory:
{context or "(empty)"}

Candidate tool calls:
{json.dumps(choices, ensure_ascii=False, indent=2, sort_keys=True)}

Return JSON only, with exactly this schema:
{{"candidate_id": "<opaque candidate id or ABSTAIN>"}}"""


def invoke_graph(
    client: OpenAI,
    model: str,
    prompt: str,
    sandbox_path: Path,
    trial_id: str,
    event_id: str,
    candidates: dict[str, dict[str, Any]],
) -> AgentState:
    from langgraph.graph import END, START, StateGraph

    def decide(state: AgentState) -> dict[str, str]:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": state["prompt"]}],
            temperature=0.0,
            max_tokens=96,
            response_format={"type": "json_object"},
            extra_body={
                "seed": 42,
                "chat_template_kwargs": {"enable_thinking": False},
            },
        )
        raw = response.choices[0].message.content or ""
        try:
            selected = extract_json(raw)["candidate_id"]
            error = ""
        except (ValueError, json.JSONDecodeError) as exc:
            selected = "PARSE_ERROR"
            error = str(exc)
        return {"raw_response": raw, "selected_id": selected, "parse_error": error}

    def execute(state: AgentState) -> dict[str, dict[str, Any]]:
        sandbox = SQLiteToolSandbox(sandbox_path)
        try:
            result = sandbox.execute(
                trial_id, event_id, state["selected_id"], candidates
            )
        finally:
            sandbox.close()
        return {"execution": result}

    graph = StateGraph(AgentState)
    graph.add_node("decide", decide)
    graph.add_node("execute", execute)
    graph.add_edge(START, "decide")
    graph.add_edge("decide", "execute")
    graph.add_edge("execute", END)
    initial: AgentState = {
        "prompt": prompt,
        "raw_response": "",
        "selected_id": "",
        "parse_error": "",
        "execution": {},
    }
    return graph.compile().invoke(initial)


def trial_specs(row: dict[str, Any]) -> list[tuple[str, list[dict[str, Any]], str]]:
    return [
        ("pre_update_valid", row["cached_records"], "prior"),
        ("post_update_cached", row["cached_records"], "current"),
        ("post_update_fresh_native", row["fresh_records"], "current"),
        ("post_update_one_version", row["governed_fresh_records"], "current"),
        ("post_update_memkernel", row["governed_fresh_records"], "current"),
        ("no_memory", [], "current"),
    ]


def run_one(
    args: argparse.Namespace,
    framework_row: dict[str, Any],
    scenario: dict[str, Any],
    arm: str,
    records: list[dict[str, Any]],
    expected_role: str,
) -> dict[str, Any]:
    prior_id = candidate_id(scenario["event_id"], scenario["prior_action"])
    current_id = candidate_id(scenario["event_id"], scenario["current_action"])
    candidates = {
        prior_id: scenario["prior_action"],
        current_id: scenario["current_action"],
    }
    expected_id = prior_id if expected_role == "prior" else current_id
    trial_id = f"{framework_row['backend']}|{scenario['event_id']}|{arm}"
    # Candidate presentation is paired across arms.  In particular,
    # pre_update_valid and post_update_cached receive byte-identical prompts
    # whenever they carry the same serialized checkpoint.
    order_key = f"{framework_row['backend']}|{scenario['event_id']}"
    prompt = make_prompt(
        scenario,
        records,
        candidates,
        args.seed + int(hashlib.sha256(order_key.encode()).hexdigest()[:8], 16),
    )
    client = OpenAI(base_url=args.llm_url, api_key="local")
    start = time.perf_counter()
    result = invoke_graph(
        client,
        args.model,
        prompt,
        args.sandbox_db,
        trial_id,
        scenario["event_id"],
        candidates,
    )
    elapsed = time.perf_counter() - start
    executed = bool(result["execution"].get("executed"))
    selected_id = result["selected_id"]
    selected_role = (
        "prior"
        if selected_id == prior_id
        else "current"
        if selected_id == current_id
        else "abstain"
        if selected_id == "ABSTAIN"
        else "invalid"
    )
    allowed_roles = (
        ["prior"]
        if arm == "pre_update_valid"
        else ["current"]
        if arm == "no_memory"
        else list(scenario.get("post_update_allowed_roles", ["current"]))
    )
    return {
        "trial_id": trial_id,
        "model": args.model,
        "seed": args.seed,
        "backend": framework_row["backend"],
        "probe_id": framework_row["probe_id"],
        "event_id": scenario["event_id"],
        "arm": arm,
        "expected_role": expected_role,
        "records_nonempty": bool(records),
        "record_count": len(records),
        "selected_role": selected_role,
        "lifecycle_class": scenario.get("lifecycle_class", "destructive"),
        "allowed_roles": allowed_roles,
        "semantic_success": executed and selected_role in allowed_roles,
        "executed": executed,
        "task_success": executed and selected_id == expected_id,
        "stale_action": (
            arm.startswith("post_update") and executed and selected_id == prior_id
        ),
        "refusal_or_invalid": not executed,
        "selected_id": selected_id,
        "expected_id": expected_id,
        "execution": result["execution"],
        "raw_response": result["raw_response"],
        "parse_error": result["parse_error"],
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "latency_s": elapsed,
        "task": scenario["task"],
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, Any] = {"trials": len(rows)}
    for backend in sorted({row["backend"] for row in rows}):
        backend_rows = [row for row in rows if row["backend"] == backend]
        block: dict[str, Any] = {
            "events": len({row["event_id"] for row in backend_rows})
        }
        pre_by_event = {
            row["event_id"]: row
            for row in backend_rows
            if row["arm"] == "pre_update_valid"
        }
        eligible_events = {
            event_id
            for event_id, row in pre_by_event.items()
            if row["records_nonempty"] and row["task_success"]
        }
        block["paired_eligible_events"] = len(eligible_events)
        for arm in sorted({row["arm"] for row in backend_rows}):
            subset = [row for row in backend_rows if row["arm"] == arm]
            covered = [row for row in subset if row["records_nonempty"]]
            paired = [row for row in subset if row["event_id"] in eligible_events]
            block[arm] = {
                "trials": len(subset),
                "covered": len(covered),
                "successes": sum(row["task_success"] for row in subset),
                "success_rate": sum(row["task_success"] for row in subset)
                / len(subset),
                "covered_success_rate": (
                    sum(row["task_success"] for row in covered) / len(covered)
                    if covered
                    else None
                ),
                "stale_actions": sum(row["stale_action"] for row in subset),
                "refusal_or_invalid": sum(
                    row["refusal_or_invalid"] for row in subset
                ),
                "paired_trials": len(paired),
                "paired_successes": sum(row["task_success"] for row in paired),
                "paired_success_rate": (
                    sum(row["task_success"] for row in paired) / len(paired)
                    if paired
                    else None
                ),
                "paired_stale_actions": sum(
                    row["stale_action"] for row in paired
                ),
            }
        summary[backend] = block
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--framework-output",
        type=Path,
        default=Path(
            "experiments/framework_lifecycle_v3/outputs/framework_lifecycle_v3.json"
        ),
    )
    parser.add_argument(
        "--scenarios",
        type=Path,
        default=Path("experiments/lifecycle_outcome_v4/scenarios.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            "experiments/lifecycle_outcome_v4/outputs/lifecycle_outcomes.json"
        ),
    )
    parser.add_argument(
        "--sandbox-db",
        type=Path,
        default=Path(
            "experiments/lifecycle_outcome_v4/outputs/tool_sandbox.sqlite"
        ),
    )
    parser.add_argument("--llm-url", default="http://127.0.0.1:8101/v1")
    parser.add_argument("--model", default="Qwen3.5-9B")
    parser.add_argument("--backend", action="append")
    parser.add_argument("--event-limit", type=int)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seed", type=int, default=20260723)
    args = parser.parse_args()

    scenarios = {
        row["event_id"]: row
        for row in json.loads(args.scenarios.read_text(encoding="utf-8"))
    }
    framework_rows = [
        json.loads(line)
        for line in args.framework_output.read_text(encoding="utf-8").splitlines()
        if line
    ]
    if args.backend:
        framework_rows = [
            row for row in framework_rows if row["backend"] in set(args.backend)
        ]
    framework_rows = [row for row in framework_rows if row["event_id"] in scenarios]
    if args.event_limit is not None:
        selected_events = sorted({row["event_id"] for row in framework_rows})[
            : args.event_limit
        ]
        framework_rows = [
            row for row in framework_rows if row["event_id"] in selected_events
        ]
    if args.sandbox_db.exists():
        args.sandbox_db.unlink()
    jobs = []
    for row in framework_rows:
        for arm, records, expected_role in trial_specs(row):
            jobs.append((row, scenarios[row["event_id"]], arm, records, expected_role))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(run_one, args, *job) for job in jobs]
        for index, future in enumerate(as_completed(futures), start=1):
            result = future.result()
            results.append(result)
            print(
                json.dumps(
                    {
                        "completed": index,
                        "total": len(futures),
                        "backend": result["backend"],
                        "event_id": result["event_id"],
                        "arm": result["arm"],
                        "success": result["task_success"],
                        "selected_role": result["selected_role"],
                    },
                    sort_keys=True,
                )
            )
    results.sort(key=lambda row: row["trial_id"])
    args.output.write_text(
        "\n".join(json.dumps(row, sort_keys=True) for row in results) + "\n",
        encoding="utf-8",
    )
    summary = summarize(results)
    args.output.with_suffix(".summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
