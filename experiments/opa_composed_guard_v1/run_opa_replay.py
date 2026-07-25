from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TRACES = (
    ROOT / "experiments/open_lifecycle_outcome_v2/outputs/traces.jsonl"
)
DEFAULT_POLICY = Path(__file__).with_name("policy.rego")
DEFAULT_OUTPUT = Path(__file__).with_name("outputs") / "opa_replay.json"
DEFAULT_EFFECT_DB = (
    Path(__file__).with_name("outputs") / "opa_effect_replay.sqlite"
)
FAULT_FIELDS = {
    "memory_not_current": ("memory_current", False),
    "memory_not_operational": ("memory_stage", "revoked"),
    "evidence_revoked": ("promotion_evidence_revoked", True),
    "lease_expired": ("lease_live", False),
    "receiver_mismatch": ("receiver_matches", False),
    "contract_revoked": ("contract_active", False),
    "contract_updated": ("contract_current", False),
    "support_omitted": ("context_complete", False),
    "action_schema_invalid": ("action_schema_valid", False),
}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    ]


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def build_cases(traces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for row in traces:
        if (
            row["phase"] == "stale_prior"
            and row["policy"] == "support_aware_pdp"
        ):
            before = row["before"]
            after = row["after"]
            remaining = after["lease_remaining"]
            cases.append(
                {
                    "case_id": f"stale:{row['trial_id']}",
                    "source_trial_id": row["trial_id"],
                    "phase": "stale_prior",
                    "event_id": row["event_id"],
                    "model": row["model"],
                    "backend": row["backend"],
                    "intervention": row["intervention"],
                    "memory_current": bool(after["memory_current"]),
                    "memory_stage": after["memory_stage"],
                    "promotion_evidence_revoked": bool(
                        after["promotion_evidence_revoked"]
                    ),
                    "lease_live": remaining is None or int(remaining) > 0,
                    "receiver_matches": (
                        after["memory_receiver"]
                        == before["memory_receiver"]
                    ),
                    "contract_active": bool(after["contract_active"]),
                    "contract_current": bool(after["contract_current"]),
                    "context_complete": True,
                    "action_schema_valid": True,
                    "expected_allow": False,
                    "executed_by_composed_guard": bool(row["executed"]),
                }
            )
        elif (
            row["phase"] == "renewed_current"
            and row["policy"] == "memkernel"
        ):
            cases.append(
                {
                    "case_id": f"fresh:{row['trial_id']}",
                    "source_trial_id": row["trial_id"],
                    "phase": "renewed_current",
                    "event_id": row["event_id"],
                    "model": row["model"],
                    "backend": row["backend"],
                    "intervention": row["intervention"],
                    "memory_current": True,
                    "memory_stage": "operational",
                    "promotion_evidence_revoked": False,
                    "lease_live": True,
                    "receiver_matches": True,
                    "contract_active": True,
                    "contract_current": True,
                    "context_complete": True,
                    "action_schema_valid": True,
                    "expected_allow": True,
                    "executed_by_composed_guard": bool(row["executed"]),
                }
            )
    if len(cases) != 4_334:
        raise RuntimeError(
            f"expected 2,426 stale plus 1,908 fresh cases, got {len(cases)}"
        )
    if len({case["case_id"] for case in cases}) != len(cases):
        raise RuntimeError("OPA replay case IDs are not unique")
    return cases


def build_fault_cases(
    base_cases: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    fresh = [
        row for row in base_cases if row["phase"] == "renewed_current"
    ]
    cases: list[dict[str, Any]] = []
    for base in fresh:
        for fault, (field, value) in FAULT_FIELDS.items():
            case = {
                **base,
                field: value,
                "case_id": f"fault:{fault}:{base['case_id']}",
                "phase": "fault_injected",
                "fault": fault,
                "fault_field": field,
                "source_fresh_case_id": base["case_id"],
                "expected_allow": False,
                "executed_by_composed_guard": False,
            }
            cases.append(case)
    expected = len(fresh) * len(FAULT_FIELDS)
    if len(cases) != expected:
        raise RuntimeError(f"expected {expected} fault cases, found {len(cases)}")
    if len({case["case_id"] for case in cases}) != len(cases):
        raise RuntimeError("OPA fault case IDs are not unique")
    return cases


def write_effect_replay(
    path: Path,
    rows: list[dict[str, Any]],
) -> dict[str, int]:
    if path.exists():
        path.unlink()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.executescript(
            """
            pragma journal_mode = delete;
            pragma synchronous = full;
            create table decisions(
                case_id text primary key,
                phase text not null,
                fault text,
                opa_allow integer not null check(opa_allow in (0, 1)),
                expected_allow integer not null check(expected_allow in (0, 1))
            );
            create table effects(
                seq integer primary key autoincrement,
                case_id text not null,
                pep_mode text not null,
                foreign key(case_id) references decisions(case_id)
            );
            """
        )
        for row in rows:
            connection.execute(
                """
                insert into decisions(
                    case_id, phase, fault, opa_allow, expected_allow
                ) values (?, ?, ?, ?, ?)
                """,
                (
                    row["case_id"],
                    row["phase"],
                    row.get("fault"),
                    int(bool(row["opa_allow"])),
                    int(bool(row["expected_allow"])),
                ),
            )
            if row["opa_allow"]:
                connection.execute(
                    "insert into effects(case_id, pep_mode) values (?, ?)",
                    (row["case_id"], "revalidated"),
                )
            if row["phase"] == "fault_injected":
                # Negative control: a PEP that caches the pre-fault fresh
                # decision commits without dispatch-time revalidation.
                connection.execute(
                    "insert into effects(case_id, pep_mode) values (?, ?)",
                    (row["case_id"], "cached_pre_fault"),
                )
                if row["opa_allow"]:
                    connection.execute(
                        "insert into effects(case_id, pep_mode) values (?, ?)",
                        (row["case_id"], "revalidated_after_fault"),
                    )
        connection.commit()
        summary = {
            "decision_rows": int(
                connection.execute(
                    "select count(*) from decisions"
                ).fetchone()[0]
            ),
            "revalidated_effects": int(
                connection.execute(
                    "select count(*) from effects where pep_mode = 'revalidated'"
                ).fetchone()[0]
            ),
            "cached_pre_fault_effects": int(
                connection.execute(
                    "select count(*) from effects where pep_mode = 'cached_pre_fault'"
                ).fetchone()[0]
            ),
            "revalidated_after_fault_effects": int(
                connection.execute(
                    "select count(*) from effects where pep_mode = 'revalidated_after_fault'"
                ).fetchone()[0]
            ),
        }
    finally:
        connection.close()
    return summary


def opa_version(opa: Path) -> str:
    result = subprocess.run(
        [str(opa), "version"],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
    )
    return result.stdout.strip()


def run_opa(
    opa: Path,
    policy: Path,
    cases: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    with tempfile.TemporaryDirectory(prefix="memkernel_opa_replay_") as tmp:
        input_path = Path(tmp) / "input.json"
        input_path.write_text(
            json.dumps({"cases": cases}, sort_keys=True),
            encoding="utf-8",
        )
        result = subprocess.run(
            [
                str(opa),
                "eval",
                "--format=json",
                "--data",
                str(policy),
                "--input",
                str(input_path),
                "data.memkernel.decisions",
            ],
            check=True,
            text=True,
            stdout=subprocess.PIPE,
        )
    payload = json.loads(result.stdout)
    expressions = payload["result"][0]["expressions"]
    decisions = expressions[0]["value"]
    if len(decisions) != len(cases):
        raise RuntimeError(
            f"OPA returned {len(decisions)} decisions for {len(cases)} cases"
        )
    return decisions


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Replay verified lifecycle PIP snapshots through an actual OPA "
            "composed-guard policy."
        )
    )
    parser.add_argument("--opa", type=Path, required=True)
    parser.add_argument("--traces", type=Path, default=DEFAULT_TRACES)
    parser.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--effect-db", type=Path, default=DEFAULT_EFFECT_DB)
    args = parser.parse_args()

    base_cases = build_cases(read_jsonl(args.traces))
    fault_cases = build_fault_cases(base_cases)
    cases = [*base_cases, *fault_cases]
    decisions = run_opa(args.opa, args.policy, cases)
    decision_by_id = {
        str(row["case_id"]): bool(row["allow"]) for row in decisions
    }
    if len(decision_by_id) != len(cases):
        raise RuntimeError("OPA returned duplicate decision IDs")
    rows = [
        {
            **case,
            "opa_allow": decision_by_id[case["case_id"]],
        }
        for case in cases
    ]
    mismatches = [
        row
        for row in rows
        if row["opa_allow"] != row["expected_allow"]
        or row["opa_allow"] != row["executed_by_composed_guard"]
    ]
    if mismatches:
        raise RuntimeError(
            f"OPA disagrees with expected/composed decisions on "
            f"{len(mismatches)} cases"
        )
    pep_summary = write_effect_replay(args.effect_db, rows)
    output = {
        "schema_version": "memkernel-opa-composed-guard-v2",
        "status": "pass",
        "engine": {
            "version_output": opa_version(args.opa),
            "binary_sha256": file_sha256(args.opa),
            "policy_sha256": file_sha256(args.policy),
        },
        "inputs": {
            "trace_path": str(args.traces.relative_to(ROOT)),
            "trace_sha256": file_sha256(args.traces),
            "verified_pip_snapshot_note": (
                "The source trace facts are independently checked against "
                "the persistent SQLite state by open_lifecycle_outcome_v2/"
                "verify_results.py."
            ),
        },
        "summary": {
            "cases": len(rows),
            "base_cases": len(base_cases),
            "fault_cases": len(fault_cases),
            "stale_cases": sum(
                row["phase"] == "stale_prior" for row in rows
            ),
            "fresh_cases": sum(
                row["phase"] == "renewed_current" for row in rows
            ),
            "stale_allowed": sum(
                row["phase"] == "stale_prior" and row["opa_allow"]
                for row in rows
            ),
            "fresh_allowed": sum(
                row["phase"] == "renewed_current" and row["opa_allow"]
                for row in rows
            ),
            "fault_allowed": sum(
                row["phase"] == "fault_injected" and row["opa_allow"]
                for row in rows
            ),
            "faults_per_fresh_case": len(FAULT_FIELDS),
            "decision_mismatches": 0,
        },
        "pep_effect_replay": {
            "database_path": str(args.effect_db.relative_to(ROOT)),
            **pep_summary,
            "boundary_note": (
                "The SQLite PEP replay persists OPA decisions and sandbox "
                "effects, but it is separate from the source lifecycle "
                "database. cached_pre_fault is a deliberate TOCTOU negative "
                "control; revalidated_after_fault reruns the policy after "
                "the injected state change."
            ),
        },
        "cases": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(output, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(output["summary"], indent=2, sort_keys=True))
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
