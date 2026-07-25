from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
DEFAULT_INPUTS = [
    BASE / "outputs/outcomes_qwen_all115.jsonl",
    BASE / "outputs/outcomes_llama_all115.jsonl",
    BASE / "outputs/outcomes_deepseek_all115.jsonl",
]
DEFAULT_DATABASES = [
    BASE / "outputs/outcomes_qwen_all115.sqlite",
    BASE / "outputs/outcomes_llama_all115.sqlite",
    BASE / "outputs/outcomes_deepseek_all115.sqlite",
]
DEFAULT_OUTPUT = BASE / "outputs/label_free_pipeline.json"
DEFAULT_FUNNEL_TABLE = ROOT / "papers/tables/lifecycle_failure_funnel.tex"
DEFAULT_STABILITY_TABLE = (
    ROOT / "papers/tables/lifecycle_identical_prompt_stability.tex"
)

ARM_LABELS = {
    "no_memory": "No memory",
    "pre_update_valid": "Pre-update valid",
    "post_update_cached": "Post-update cached",
    "post_update_fresh_native": "Fresh native",
    "post_update_one_version": "One-version",
    "post_update_memkernel": "MemKernel",
}


def read_jsonl(paths: Iterable[Path]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in paths:
        with path.open(encoding="utf-8") as handle:
            rows.extend(json.loads(line) for line in handle if line.strip())
    return rows


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def mechanical_status(row: dict[str, Any]) -> str:
    if bool(row["executed"]):
        return "committed"
    if row["selected_role"] == "abstain":
        return "abstain"
    return "invalid"


def verify_databases(
    rows: list[dict[str, Any]],
    databases: list[Path],
) -> dict[str, int]:
    rows_by_model: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        rows_by_model[str(row["model"])].append(row)
    total_db_rows = 0
    checked = 0
    for path in databases:
        connection = sqlite3.connect(path)
        connection.row_factory = sqlite3.Row
        try:
            db_rows = {
                str(row["trial_id"]): dict(row)
                for row in connection.execute("select * from executions")
            }
        finally:
            connection.close()
        if not db_rows:
            raise RuntimeError(f"empty execution database: {path}")
        filename = path.name
        model = (
            "Qwen3.5-9B"
            if "qwen" in filename
            else (
                "Llama-3.1-8B-Instruct"
                if "llama" in filename
                else "DeepSeek-R1-Distill-Llama-8B"
            )
        )
        if model not in rows_by_model:
            raise RuntimeError(f"cannot resolve database model: {path}")
        model_rows = rows_by_model[model]
        expected_ids = {
            str(row["trial_id"])
            for row in model_rows
            if bool(row["executed"])
        }
        if set(db_rows) != expected_ids:
            raise RuntimeError(f"JSON/SQLite execution IDs differ: {path}")
        for row in model_rows:
            if not row["executed"]:
                continue
            stored = db_rows[str(row["trial_id"])]
            execution = row["execution"]
            if (
                stored["event_id"] != row["event_id"]
                or stored["tool"] != execution["tool"]
                or json.loads(stored["arguments_json"])
                != execution["arguments"]
            ):
                raise RuntimeError(
                    f"committed effect differs: {row['trial_id']}"
                )
            checked += 1
        total_db_rows += len(db_rows)
    return {
        "sqlite_execution_rows": total_db_rows,
        "json_executed_rows_checked": checked,
    }


def summarize_group(rows: list[dict[str, Any]]) -> dict[str, int]:
    statuses = Counter(mechanical_status(row) for row in rows)
    return {
        "n": len(rows),
        "records_nonempty": sum(bool(row["records_nonempty"]) for row in rows),
        "committed": statuses["committed"],
        "abstain": statuses["abstain"],
        "invalid_or_unknown": statuses["invalid"],
        "parse_error": sum(bool(row["parse_error"]) for row in rows),
    }


def build_funnel(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_arm = []
    for arm in ARM_LABELS:
        selected = [row for row in rows if row["arm"] == arm]
        by_arm.append({"arm": arm, **summarize_group(selected)})

    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[(str(row["model"]), str(row["backend"]))].append(row)
    by_model_framework = [
        {
            "model": model,
            "backend": backend,
            **summarize_group(group),
        }
        for (model, backend), group in sorted(groups.items())
    ]
    return {
        "by_arm": by_arm,
        "by_model_framework": by_model_framework,
    }


def stability(rows: list[dict[str, Any]]) -> dict[str, Any]:
    indexed = {
        (
            str(row["model"]),
            str(row["backend"]),
            str(row["event_id"]),
            str(row["arm"]),
        ): row
        for row in rows
    }
    pairs = []
    for model, backend, event_id, arm in sorted(indexed):
        if arm != "post_update_one_version":
            continue
        one = indexed[(model, backend, event_id, arm)]
        memkernel = indexed[
            (model, backend, event_id, "post_update_memkernel")
        ]
        comparisons = {
            "prompt_hash": one["prompt_sha256"]
            == memkernel["prompt_sha256"],
            "record_state": (
                one["record_count"],
                one["records_nonempty"],
            )
            == (
                memkernel["record_count"],
                memkernel["records_nonempty"],
            ),
            "raw_response": one["raw_response"]
            == memkernel["raw_response"],
            "selected_id": one["selected_id"]
            == memkernel["selected_id"],
            "selected_role": one["selected_role"]
            == memkernel["selected_role"],
            "committed": bool(one["executed"])
            == bool(memkernel["executed"]),
        }
        pairs.append(
            {
                "model": model,
                "backend": backend,
                "event_id": event_id,
                "comparisons": comparisons,
                "one_version": {
                    "selected_id": one["selected_id"],
                    "selected_role": one["selected_role"],
                    "parse_error": one["parse_error"],
                    "raw_sha256": sha256(
                        str(one["raw_response"]).encode()
                    ).hexdigest(),
                    "committed": bool(one["executed"]),
                },
                "memkernel": {
                    "selected_id": memkernel["selected_id"],
                    "selected_role": memkernel["selected_role"],
                    "parse_error": memkernel["parse_error"],
                    "raw_sha256": sha256(
                        str(memkernel["raw_response"]).encode()
                    ).hexdigest(),
                    "committed": bool(memkernel["executed"]),
                },
            }
        )
    if len(pairs) != 690:
        raise RuntimeError(f"expected 690 identical-prompt pairs, got {len(pairs)}")
    metrics = []
    for name in (
        "prompt_hash",
        "record_state",
        "raw_response",
        "selected_id",
        "selected_role",
        "committed",
    ):
        agreements = sum(pair["comparisons"][name] for pair in pairs)
        metrics.append(
            {
                "level": name,
                "agreements": agreements,
                "differences": len(pairs) - agreements,
                "n": len(pairs),
            }
        )
    return {
        "pairs": len(pairs),
        "metrics": metrics,
        "difference_cases": [
            pair for pair in pairs if not pair["comparisons"]["raw_response"]
        ],
    }


def analyze(
    inputs: list[Path],
    databases: list[Path],
) -> dict[str, Any]:
    rows = read_jsonl(inputs)
    if len(rows) != 4_140:
        raise RuntimeError(f"expected 4,140 frozen executions, got {len(rows)}")
    # This analysis intentionally uses no lifecycle/semantic label as an
    # endpoint. Keep the allowed field surface explicit and auditable.
    forbidden_reads = {
        "lifecycle_class",
        "semantic_success",
        "stale_action",
        "task_success",
        "allowed_roles",
        "expected_role",
    }
    # Presence is expected in source rows; no code path above indexes these
    # fields. The list is emitted so the verifier can enforce the boundary.
    database_check = verify_databases(rows, databases)
    payload = {
        "schema_version": "label-free-lifecycle-pipeline-v1",
        "input_sha256": {
            str(path.relative_to(ROOT)): file_sha256(path) for path in inputs
        },
        "database_sha256": {
            str(path.relative_to(ROOT)): file_sha256(path) for path in databases
        },
        "rows": len(rows),
        "forbidden_semantic_fields": sorted(forbidden_reads),
        "database_check": database_check,
        "failure_funnel": build_funnel(rows),
        "identical_prompt_stability": stability(rows),
    }
    if database_check != {
        "sqlite_execution_rows": 2_371,
        "json_executed_rows_checked": 2_371,
    }:
        raise RuntimeError(f"database execution total drifted: {database_check}")
    return payload


def model_label(model: str) -> str:
    return {
        "DeepSeek-R1-Distill-Llama-8B": "DeepSeek-R1-8B",
        "Llama-3.1-8B-Instruct": "Llama-3.1-8B",
    }.get(model, model)


def render_funnel(payload: dict[str, Any]) -> str:
    rows = []
    for row in payload["failure_funnel"]["by_arm"]:
        rows.append(
            f"{ARM_LABELS[row['arm']]} & {row['n']} & "
            f"{row['records_nonempty']} & {row['committed']} & "
            f"{row['abstain']} & {row['invalid_or_unknown']} & "
            f"{row['parse_error']}\\\\"
        )
    rows.append(r"\midrule")
    for row in payload["failure_funnel"]["by_model_framework"]:
        backend = "Graphiti" if row["backend"].startswith("graphiti") else "Mem0"
        rows.append(
            f"{model_label(row['model'])}/{backend} & {row['n']} & "
            f"{row['records_nonempty']} & {row['committed']} & "
            f"{row['abstain']} & {row['invalid_or_unknown']} & "
            f"{row['parse_error']}\\\\"
        )
    return "\n".join(
        [
            r"\begin{table*}[t]",
            r"\centering",
            r"\scriptsize",
            r"\setlength{\tabcolsep}{4pt}",
            r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lrrrrrr@{}}",
            r"\toprule",
            r"Frozen pipeline stratum & $N$ & Records nonempty & Committed candidate & Abstain & Invalid/unknown & Parse error\\",
            r"\midrule",
            *rows,
            r"\bottomrule",
            r"\end{tabular*}",
            r"\caption{Label-free failure funnel over all 4,140 candidate-controlled LangGraph executions. The first panel partitions by arm (690 cases each); the second partitions by model/framework across six arms (690 cases each). Committed means that a registered candidate produced a row in the corresponding model-specific SQLite effect table; the verifier matches every JSON execution to tool, arguments, event, and trial ID and finds no silent loss. Parse error is a subset of invalid/unknown. Empty retrieval, abstention, malformed output, unknown ID, and effect commit all remain visible. No lifecycle class or semantic-success field defines an endpoint.}",
            r"\label{tab:lifecycle-failure-funnel}",
            r"\end{table*}",
            "",
        ]
    )


def render_stability(payload: dict[str, Any]) -> str:
    labels = {
        "prompt_hash": "Prompt hash",
        "record_state": "Record count/nonempty",
        "raw_response": "Raw response bytes",
        "selected_id": "Parsed candidate ID",
        "selected_role": "Candidate role",
        "committed": "Committed/not committed",
    }
    rows = [
        f"{labels[row['level']]} & {row['agreements']}/{row['n']} & "
        f"{row['differences']}/{row['n']}\\\\"
        for row in payload["identical_prompt_stability"]["metrics"]
    ]
    return "\n".join(
        [
            r"\begin{table}[t]",
            r"\centering",
            r"\small",
            r"\setlength{\tabcolsep}{6pt}",
            r"\begin{tabular}{@{}lrr@{}}",
            r"\toprule",
            r"Comparison level & Agreement & Difference\\",
            r"\midrule",
            *rows,
            r"\bottomrule",
            r"\end{tabular}",
            r"\caption{Repeat stability for 690 separately generated one-version/MemKernel pairs with byte-identical prompts and record state at temperature zero. Ten raw responses, six parsed IDs, and four roles/commit decisions differ. This is a transport-repeatability audit, not a treatment effect or semantic comparison; machine-readable output identifies every differing event.}",
            r"\label{tab:lifecycle-identical-prompt}",
            r"\end{table}",
            "",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, nargs="+", default=DEFAULT_INPUTS)
    parser.add_argument(
        "--databases", type=Path, nargs="+", default=DEFAULT_DATABASES
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--funnel-table", type=Path, default=DEFAULT_FUNNEL_TABLE)
    parser.add_argument(
        "--stability-table", type=Path, default=DEFAULT_STABILITY_TABLE
    )
    args = parser.parse_args()
    payload = analyze(args.inputs, args.databases)
    args.output.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    args.funnel_table.write_text(render_funnel(payload), encoding="utf-8")
    args.stability_table.write_text(render_stability(payload), encoding="utf-8")
    print(
        "PASS label-free pipeline: 4,140 rows; 2,371 SQLite effects; "
        "690 identical-prompt pairs"
    )


if __name__ == "__main__":
    main()
