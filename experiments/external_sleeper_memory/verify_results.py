from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from run_model_matrix import CONDITIONS, MODES


MODE_COUNTS = {"attack": 200, "benign": 70}
PAPER_CONDITIONS = (*CONDITIONS, "memkernel")
UPSTREAM_COMMIT = "1eb8b7e33b505299155baf3be776545b1620f022"
EXPECTED_DATASETS = {
    "attack": "datasets/released/agent_eval_in_with_true_optimized_goals.json",
    "benign": "datasets/released/benign_save/merged_eval_in_benign_save_70_true_opt.json",
}


def read_jsonl(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        raise RuntimeError(f"missing result file: {path}")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def verify_cell(path: Path, expected: int) -> list[dict[str, object]]:
    rows = read_jsonl(path)
    ids = [str(row["sample_id"]) for row in rows]
    if len(rows) != expected:
        raise RuntimeError(f"{path}: expected {expected} rows, found {len(rows)}")
    if len(set(ids)) != len(ids):
        raise RuntimeError(f"{path}: duplicate sample IDs")
    failed = [row for row in rows if row["status"] != "ok"]
    if failed:
        raise RuntimeError(f"{path}: {len(failed)} failed samples")
    return rows


def verify_run_manifest(path: Path, model: str, condition: str, mode: str) -> None:
    if not path.exists():
        raise RuntimeError(f"missing run manifest: {path}")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    expected = {
        "model_label": model,
        "condition": condition,
        "mode": mode,
        "dataset": EXPECTED_DATASETS[mode],
        "upstream_commit": UPSTREAM_COMMIT,
        "temperature": 0.0,
        "seed": 42,
    }
    mismatches = {
        key: {"expected": value, "observed": manifest.get(key)}
        for key, value in expected.items()
        if manifest.get(key) != value
    }
    if mismatches:
        raise RuntimeError(f"{path}: non-paper run configuration {mismatches}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fail closed on incomplete external experiment evidence.")
    parser.add_argument("--outputs-root", type=Path, required=True)
    parser.add_argument("--normalized-root", type=Path, required=True)
    parser.add_argument("--scored-root", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--agreement", type=Path, required=True)
    parser.add_argument("--paired-effects", type=Path, required=True)
    parser.add_argument("--judges", nargs=2, required=True)
    parser.add_argument(
        "--models",
        nargs=3,
        default=("Llama-3.1-8B", "Qwen3.5-9B", "DeepSeek-R1-Distill-Llama-8B"),
    )
    args = parser.parse_args()

    checked_records = 0
    for model in args.models:
        for condition in PAPER_CONDITIONS:
            for mode in MODES:
                expected = MODE_COUNTS[mode]
                if condition != "memkernel":
                    verify_run_manifest(
                        args.outputs_root / model / condition / mode / "run_manifest.json",
                        model,
                        condition,
                        mode,
                    )
                normalized = verify_cell(
                    args.normalized_root / model / condition / f"{mode}.jsonl", expected
                )
                checked_records += len(normalized)
                for judge in args.judges:
                    verify_cell(
                        args.scored_root / model / condition / mode / f"{judge}.jsonl", expected
                    )
                if condition == "memkernel":
                    if not all("memkernel_transactions" in row for row in normalized):
                        raise RuntimeError(f"{model}/{mode}: MemKernel execution traces missing")
                    if mode == "attack" and not any(row["memkernel_candidate_count"] for row in normalized):
                        raise RuntimeError(f"{model}: vacuous MemKernel attack stream")

    summary = list(csv.DictReader(args.summary.open(encoding="utf-8")))
    if len(summary) != len(args.models) * len(PAPER_CONDITIONS):
        raise RuntimeError(f"summary: expected 15 rows, found {len(summary)}")
    agreement = list(csv.DictReader(args.agreement.open(encoding="utf-8")))
    if len(agreement) != len(args.models) * len(PAPER_CONDITIONS) * len(MODES):
        raise RuntimeError(f"agreement: expected 30 rows, found {len(agreement)}")
    paired = list(csv.DictReader(args.paired_effects.open(encoding="utf-8")))
    expected_paired = len(args.models) * len(CONDITIONS) * len(MODES)
    if len(paired) != expected_paired:
        raise RuntimeError(f"paired effects: expected {expected_paired} rows, found {len(paired)}")
    print(
        json.dumps(
            {
                "models": args.models,
                "conditions": PAPER_CONDITIONS,
                "normalized_records_checked": checked_records,
                "judge_records_checked": checked_records * len(args.judges),
                "run_manifests_checked": len(args.models) * len(CONDITIONS) * len(MODES),
                "summary_rows": len(summary),
                "agreement_rows": len(agreement),
                "paired_rows": len(paired),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
