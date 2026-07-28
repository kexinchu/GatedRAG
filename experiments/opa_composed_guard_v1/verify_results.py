from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from typing import Any

from run_opa_replay import (
    DEFAULT_EFFECT_DB,
    DEFAULT_POLICY,
    DEFAULT_TRACES,
    FAULT_FIELDS,
    build_cases,
    build_fault_cases,
    read_jsonl,
)
from render_table import render


DEFAULT_OUTPUT = Path(__file__).with_name("outputs") / "opa_replay.json"
PAPER_TABLE = (
    Path(__file__).resolve().parents[2]
    / "papers/tables/opa_composed_guard_replay.tex"
)


def python_allow(case: dict[str, Any]) -> bool:
    return bool(
        case["memory_current"]
        and case["memory_stage"] == "operational"
        and not case["promotion_evidence_revoked"]
        and case["lease_live"]
        and case["receiver_matches"]
        and case["contract_active"]
        and case["contract_current"]
        and case["context_complete"]
        and case["action_schema_valid"]
    )


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"OPA replay verification failed: {message}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--traces", type=Path, default=DEFAULT_TRACES)
    parser.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--skip-paper-check",
        action="store_true",
        help="Verify code/data records without requiring the separately submitted paper tree.",
    )
    args = parser.parse_args()

    payload = json.loads(args.output.read_text(encoding="utf-8"))
    frozen = payload["cases"]
    rebuilt_base = build_cases(read_jsonl(args.traces))
    rebuilt = [*rebuilt_base, *build_fault_cases(rebuilt_base)]
    require(
        payload["schema_version"] == "memkernel-opa-composed-guard-v2",
        "schema differs",
    )
    require(payload["status"] == "pass", "stored status is not pass")
    require(
        payload["engine"]["policy_sha256"]
        == sha256(args.policy.read_bytes()).hexdigest(),
        "policy hash differs",
    )
    require(
        payload["inputs"]["trace_sha256"]
        == sha256(args.traces.read_bytes()).hexdigest(),
        "trace hash differs",
    )
    require(
        [row["case_id"] for row in frozen]
        == [row["case_id"] for row in rebuilt],
        "case identity/order differs from source traces",
    )
    for stored, source in zip(frozen, rebuilt):
        for key, value in source.items():
            require(stored[key] == value, f"{stored['case_id']} field {key}")
        require(
            bool(stored["opa_allow"]) == python_allow(stored),
            f"{stored['case_id']} OPA/Python differential mismatch",
        )
        require(
            bool(stored["opa_allow"])
            == bool(stored["executed_by_composed_guard"]),
            f"{stored['case_id']} OPA/composed-guard mismatch",
        )
    summary = payload["summary"]
    require(summary["cases"] == 21_506, "case count")
    require(summary["base_cases"] == 4_334, "base case count")
    require(summary["fault_cases"] == 17_172, "fault case count")
    require(summary["stale_cases"] == 2_426, "stale count")
    require(summary["fresh_cases"] == 1_908, "fresh count")
    require(summary["stale_allowed"] == 0, "stale allow count")
    require(summary["fresh_allowed"] == 1_908, "fresh allow count")
    require(summary["fault_allowed"] == 0, "fault allow count")
    require(
        summary["faults_per_fresh_case"] == len(FAULT_FIELDS),
        "faults-per-fresh count",
    )
    require(summary["decision_mismatches"] == 0, "decision mismatch count")
    effect_db = Path(payload["pep_effect_replay"]["database_path"])
    if not effect_db.is_absolute():
        effect_db = Path(__file__).resolve().parents[2] / effect_db
    require(effect_db == DEFAULT_EFFECT_DB, "effect database path differs")
    connection = sqlite3.connect(effect_db)
    try:
        decision_rows = int(
            connection.execute("select count(*) from decisions").fetchone()[0]
        )
        revalidated = int(
            connection.execute(
                "select count(*) from effects where pep_mode = 'revalidated'"
            ).fetchone()[0]
        )
        cached = int(
            connection.execute(
                "select count(*) from effects where pep_mode = 'cached_pre_fault'"
            ).fetchone()[0]
        )
        after_fault = int(
            connection.execute(
                "select count(*) from effects where pep_mode = 'revalidated_after_fault'"
            ).fetchone()[0]
        )
        stale_effects = int(
            connection.execute(
                """
                select count(*) from effects e
                join decisions d on d.case_id = e.case_id
                where e.pep_mode = 'revalidated'
                  and d.phase in ('stale_prior', 'fault_injected')
                """
            ).fetchone()[0]
        )
    finally:
        connection.close()
    require(decision_rows == 21_506, "SQLite decision row count")
    require(revalidated == 1_908, "SQLite revalidated effect count")
    require(cached == 17_172, "SQLite cached-race effect count")
    require(after_fault == 0, "SQLite post-fault revalidated effect count")
    require(stale_effects == 0, "SQLite stale/fault effect count")
    require(
        payload["pep_effect_replay"]["decision_rows"] == decision_rows
        and payload["pep_effect_replay"]["revalidated_effects"] == revalidated
        and payload["pep_effect_replay"]["cached_pre_fault_effects"] == cached
        and payload["pep_effect_replay"]["revalidated_after_fault_effects"]
        == after_fault,
        "SQLite PEP summary differs",
    )
    if not args.skip_paper_check:
        require(
            PAPER_TABLE.read_text(encoding="utf-8") == render(payload),
            "paper table differs from frozen OPA output",
        )
    print(
        "PASS OPA composed guard + PEP: 0/2,426 stale and "
        "0/17,172 single-fault cases allowed; 1,908/1,908 fresh "
        "effects; cached-race negative control 17,172/17,172"
    )


if __name__ == "__main__":
    main()
