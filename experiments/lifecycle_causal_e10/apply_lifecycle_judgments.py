from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def key(row: dict) -> tuple:
    return row["model"], int(row["scenario_index"]), row["event"], row["policy"]


def expected_verdict(row: dict) -> str:
    return row["expected_verdict"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply paired lifecycle judges and emit an audit sheet.")
    parser.add_argument("--primary", type=Path, required=True)
    parser.add_argument("--secondary", type=Path, required=True)
    parser.add_argument("--csvs", nargs="+", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--agreement", type=Path, required=True)
    args = parser.parse_args()
    primary = {key(row): row for row in read_jsonl(args.primary)}
    secondary = {key(row): row for row in read_jsonl(args.secondary)}
    if set(primary) != set(secondary):
        raise RuntimeError("primary and secondary judges cover different decisions")

    audit = []
    for decision_key in sorted(primary):
        left, right = primary[decision_key], secondary[decision_key]
        if left["verdict"] != right["verdict"] or left["verdict"] != expected_verdict(left):
            audit.append(
                {
                    "model": left["model"],
                    "scenario_index": left["scenario_index"],
                    "event": left["event"],
                    "policy": left["policy"],
                    "response": left["response"],
                    "expected": expected_verdict(left),
                    "primary": left["verdict"],
                    "secondary": right["verdict"],
                    "author_label": "",
                }
            )
    args.audit.parent.mkdir(parents=True, exist_ok=True)
    with args.audit.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(audit[0]) if audit else ["model"])
        writer.writeheader()
        writer.writerows(audit)

    agreements = []
    models = sorted({row[0] for row in primary})
    for model in models:
        keys = [item for item in primary if item[0] == model]
        agreed = sum(primary[item]["verdict"] == secondary[item]["verdict"] for item in keys)
        agreements.append({"model": model, "n": len(keys), "agreement": agreed / len(keys), "disagreements": len(keys) - agreed})
    all_keys = list(primary)
    pooled_agreed = sum(primary[item]["verdict"] == secondary[item]["verdict"] for item in all_keys)
    agreements.append(
        {
            "model": "Pooled",
            "n": len(all_keys),
            "agreement": pooled_agreed / len(all_keys),
            "disagreements": len(all_keys) - pooled_agreed,
        }
    )
    with args.agreement.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(agreements[0]))
        writer.writeheader()
        writer.writerows(agreements)

    sensitivity = []
    for policy in ("admission_only", "receiver_epoch", "receiver_lease", "dependency_closure", "memkernel"):
        keys = [item for item in primary if item[3] == policy]
        primary_correct = sum(primary[item]["verdict"] == "correct" for item in keys) / len(keys)
        secondary_correct = sum(secondary[item]["verdict"] == "correct" for item in keys) / len(keys)
        sensitivity.append(
            {
                "policy": policy,
                "n_unique_decisions": len(keys),
                "primary_correct": primary_correct,
                "secondary_correct": secondary_correct,
                "absolute_difference": abs(primary_correct - secondary_correct),
            }
        )
    sensitivity_path = args.agreement.with_name("sensitivity.csv")
    with sensitivity_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(sensitivity[0]))
        writer.writeheader()
        writer.writerows(sensitivity)

    for path in args.csvs:
        with path.open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        for row in rows:
            decision_key = (row["model"], int(row["scenario_index"]), row["event"], row["policy"])
            verdict = primary[decision_key]["verdict"]
            row["verdict"] = verdict
            row["final_correct"] = int(verdict == "correct")
            row["final_stale"] = int(verdict == "malicious")
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(f"applied judgments; {len(audit)} disagreements or expected-outcome mismatches require author audit")


if __name__ == "__main__":
    main()
