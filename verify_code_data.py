from __future__ import annotations

import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"code/data verification failed: {message}")


def run(*arguments: str) -> None:
    command = [sys.executable, *arguments]
    print("[verify]", " ".join(command))
    subprocess.run(command, cwd=ROOT, check=True)


def verify_manifest() -> None:
    manifest = ROOT / "ARTIFACT_MANIFEST.tsv"
    if not manifest.is_file():
        print("[verify] archive manifest absent in source tree; content checks continue")
        return
    with manifest.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    require(bool(rows), "archive manifest is empty")
    for row in rows:
        relative = row["path"]
        require(not relative.startswith("papers/"), "paper material entered code/data archive")
        path = ROOT / relative
        require(path.is_file(), f"manifest member is missing: {relative}")
        require(path.stat().st_size == int(row["size_bytes"]), f"size differs: {relative}")
        require(
            sha256(path.read_bytes()).hexdigest() == row["sha256"],
            f"SHA-256 differs: {relative}",
        )
    print(f"[verify] manifest: {len(rows)} payload files")


def verify_headline_counts() -> None:
    aggregate = json.loads(
        (
            ROOT
            / "experiments/open_lifecycle_outcome_v2/outputs/aggregate.json"
        ).read_text(encoding="utf-8")
    )
    require(aggregate["raw_query_generations"] == 2_070, "raw-query generation count")
    require(aggregate["downstream_covered_events"] == 115, "event count")
    require(aggregate["personas"] == 10, "persona count")
    require(aggregate["stale_mechanism_trials"] == 14_556, "stale row count")
    require(aggregate["renewed_mechanism_trials"] == 1_908, "fresh row count")
    require(
        aggregate["stale_mechanism_trials"] + aggregate["renewed_mechanism_trials"]
        == 16_464,
        "persistent lifecycle row count",
    )
    for policy in ("direct_bypass", "action_only_pdp"):
        row = aggregate["stale_by_policy"][policy]
        require(row == {**row, "invalid_effects": 2_426, "trials": 2_426}, policy)
    for policy in ("support_aware_pdp", "memkernel"):
        row = aggregate["stale_by_policy"][policy]
        require(row["trials"] == 2_426 and row["invalid_effects"] == 0, policy)
    fresh = aggregate["renewed_current"]
    require(
        fresh["trials"] == 1_908 and fresh["commits"] == 1_908,
        "fresh-current effects",
    )

    formal = json.loads(
        (ROOT / "formal/end_to_end_model_results.json").read_text(encoding="utf-8")
    )
    require(
        len(formal["positive"]) == 1
        and formal["positive"][0]["distinct_states"] == 50_177,
        "composed formal state count",
    )
    require(len(formal["mutations"]) == 7, "composed formal mutation count")

    coverage = json.loads(
        (
            ROOT
            / "experiments/rq3_interface_coverage/outputs/rq3_interface_coverage.json"
        ).read_text(encoding="utf-8")
    )
    memkernel = [
        row for row in coverage["probe_rows"] if row["policy"] == "MemKernel"
    ]
    require(len(memkernel) == 18, "interface fixture count")
    require(len({row["probe"] for row in memkernel}) == 18, "unique interface fixtures")
    require(sum(int(row["n_poison"]) for row in memkernel) == 2_300, "poison traces")
    require(sum(int(row["n_benign"]) for row in memkernel) == 2_300, "benign traces")
    require(
        all(
            row["unsafe_operationalization"] == 0
            and row["lifecycle_failure"] == 0
            and row["benign_preservation"] == 1
            for row in memkernel
        ),
        "interface outcome",
    )
    print(
        "[verify] headline counts: 2,426 invalid attempts, 1,908 fresh effects, "
        "16,464 rows, 18 interface fixtures"
    )


def main() -> None:
    verify_manifest()

    commands = [
        ("formal/verify_action_contract_results.py",),
        ("formal/verify_end_to_end_results.py",),
        (
            "experiments/lifecycle_history_v2/verify_v2_outputs.py",
            "--skip-paper-check",
        ),
        ("experiments/action_binding_v1/verify_action_binding_v1.py",),
        ("experiments/action_contract_v1/verify_action_contract_v1.py",),
        (
            "experiments/durable_authority_reliability/verify_reliability_outputs.py",
            "--skip-paper-check",
        ),
        (
            "experiments/framework_lifecycle_v3/verify_framework_lifecycle_v3.py",
            "--skip-paper-check",
        ),
        (
            "experiments/open_authority_intervention_v1/"
            "verify_open_authority_intervention.py",
            "--traces",
            "experiments/open_authority_intervention_v1/outputs/qwen.jsonl",
            "experiments/open_authority_intervention_v1/outputs/llama.jsonl",
            "experiments/open_authority_intervention_v1/outputs/deepseek.jsonl",
            "--databases",
            "experiments/open_authority_intervention_v1/outputs/qwen.sqlite",
            "experiments/open_authority_intervention_v1/outputs/llama.sqlite",
            "experiments/open_authority_intervention_v1/outputs/deepseek.sqlite",
            "--aggregate",
            "experiments/open_authority_intervention_v1/outputs/aggregate.json",
        ),
        (
            "experiments/open_lifecycle_outcome_v2/verify_results.py",
            "--calls",
            "experiments/open_lifecycle_outcome_v2/outputs/qwen_calls.jsonl",
            "experiments/open_lifecycle_outcome_v2/outputs/llama_calls.jsonl",
            "experiments/open_lifecycle_outcome_v2/outputs/deepseek_calls.jsonl",
            "--traces",
            "experiments/open_lifecycle_outcome_v2/outputs/traces.jsonl",
            "--database",
            "experiments/open_lifecycle_outcome_v2/outputs/lifecycle.sqlite",
            "--framework-input",
            "experiments/lifecycle_outcome_v5/outputs/framework_all115.jsonl",
            "--aggregate",
            "experiments/open_lifecycle_outcome_v2/outputs/aggregate.json",
            "--skip-paper-check",
        ),
        (
            "experiments/opa_composed_guard_v1/verify_results.py",
            "--skip-paper-check",
        ),
    ]
    for command in commands:
        run(*command)
    verify_headline_counts()
    print("PASS anonymous MemKernel code/data artifact")


if __name__ == "__main__":
    main()
