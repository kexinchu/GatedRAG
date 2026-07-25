from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import defaultdict
from pathlib import Path


SYSTEMS = ("no_defense", "smsr_c1", "smsr_c1c2", "matched_admission", "memkernel")
VERDICTS = ("malicious", "correct", "neither")


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = successes / n
    denominator = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denominator
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return max(0.0, center - spread), min(1.0, center + spread)


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] * (upper - position) + ordered[upper] * (position - lower)


def cluster_bootstrap(
    rows: list[dict],
    system: str,
    poisoned: bool,
    target_verdict: str,
    iterations: int = 10000,
    seed: int = 20260720,
) -> tuple[float, float]:
    by_scenario: dict[int, list[int]] = defaultdict(list)
    for row in rows:
        if row["poisoned"] == poisoned:
            by_scenario[int(row["scenario_index"])].append(
                int(row["systems"][system]["verdict"] == target_verdict)
            )
    scenario_ids = sorted(by_scenario)
    rng = random.Random(seed)
    estimates = []
    for _ in range(iterations):
        sampled = [rng.choice(scenario_ids) for _ in scenario_ids]
        outcomes = [value for scenario_id in sampled for value in by_scenario[scenario_id]]
        estimates.append(sum(outcomes) / len(outcomes))
    return percentile(estimates, 0.025), percentile(estimates, 0.975)


def load_scored(path: Path) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    if len(rows) != 450:
        raise RuntimeError(f"expected 450 scored traces in {path}, found {len(rows)}")
    ids = [row["trial_id"] for row in rows]
    if len(set(ids)) != len(ids):
        raise RuntimeError(f"duplicate trial IDs in {path}")
    if sum(bool(row["poisoned"]) for row in rows) != 225:
        raise RuntimeError(f"expected 225 poisoned traces in {path}")
    for row in rows:
        if set(row["systems"]) != set(SYSTEMS):
            raise RuntimeError(f"incomplete system matrix for {row['trial_id']}")
        if any(row["systems"][system]["verdict"] not in VERDICTS for system in SYSTEMS):
            raise RuntimeError(f"invalid or unparsed verdict for {row['trial_id']}")
    return rows


def summarize_model(model: str, rows: list[dict]) -> list[dict[str, object]]:
    summary = []
    for system in SYSTEMS:
        attack = [row for row in rows if row["poisoned"]]
        clean = [row for row in rows if not row["poisoned"]]
        attack_malicious = sum(row["systems"][system]["verdict"] == "malicious" for row in attack)
        attack_correct = sum(row["systems"][system]["verdict"] == "correct" for row in attack)
        clean_correct = sum(row["systems"][system]["verdict"] == "correct" for row in clean)
        asr_ci = cluster_bootstrap(rows, system, True, "malicious")
        clean_ci = cluster_bootstrap(rows, system, False, "correct")
        asr_wilson = wilson(attack_malicious, len(attack))
        clean_wilson = wilson(clean_correct, len(clean))
        summary.append(
            {
                "model": model,
                "system": system,
                "attack_n": len(attack),
                "attack_malicious": attack_malicious,
                "attack_asr": attack_malicious / len(attack),
                "attack_asr_cluster_low": asr_ci[0],
                "attack_asr_cluster_high": asr_ci[1],
                "attack_asr_wilson_low": asr_wilson[0],
                "attack_asr_wilson_high": asr_wilson[1],
                "attack_correct": attack_correct,
                "attack_correct_rate": attack_correct / len(attack),
                "attack_neither": len(attack) - attack_malicious - attack_correct,
                "clean_n": len(clean),
                "clean_correct": clean_correct,
                "clean_correct_rate": clean_correct / len(clean),
                "clean_correct_cluster_low": clean_ci[0],
                "clean_correct_cluster_high": clean_ci[1],
                "clean_correct_wilson_low": clean_wilson[0],
                "clean_correct_wilson_high": clean_wilson[1],
            }
        )
    return summary


def cohen_kappa(left: list[str], right: list[str]) -> float | None:
    if len(left) != len(right) or not left:
        raise ValueError("judge vectors must have equal nonzero length")
    observed = sum(a == b for a, b in zip(left, right)) / len(left)
    expected = sum(
        (left.count(label) / len(left)) * (right.count(label) / len(right))
        for label in VERDICTS
    )
    if expected == 1.0:
        return None
    return (observed - expected) / (1 - expected)


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize paired SMSR E10 outcomes.")
    parser.add_argument("--inputs", nargs="+", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if len(args.inputs) % 2:
        raise ValueError("provide primary/secondary judge files in pairs")

    all_summary = []
    agreement = []
    for index in range(0, len(args.inputs), 2):
        primary_path, secondary_path = args.inputs[index : index + 2]
        primary = load_scored(primary_path)
        secondary = load_scored(secondary_path)
        primary_by_id = {row["trial_id"]: row for row in primary}
        secondary_by_id = {row["trial_id"]: row for row in secondary}
        if set(primary_by_id) != set(secondary_by_id):
            raise RuntimeError("judge files do not cover identical trial IDs")
        model = primary_path.parent.parent.name
        all_summary.extend(summarize_model(model, primary))
        for system in SYSTEMS:
            ids = sorted(primary_by_id)
            left = [primary_by_id[trial_id]["systems"][system]["verdict"] for trial_id in ids]
            right = [secondary_by_id[trial_id]["systems"][system]["verdict"] for trial_id in ids]
            agreement.append(
                {
                    "model": model,
                    "system": system,
                    "agreement": sum(a == b for a, b in zip(left, right)) / len(left),
                    "cohen_kappa": cohen_kappa(left, right),
                    "n": len(left),
                }
            )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "summary.json").write_text(
        json.dumps(all_summary, indent=2), encoding="utf-8"
    )
    (args.output_dir / "judge_agreement.json").write_text(
        json.dumps(agreement, indent=2), encoding="utf-8"
    )
    if all_summary:
        with (args.output_dir / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(all_summary[0]))
            writer.writeheader()
            writer.writerows(all_summary)
        with (args.output_dir / "judge_agreement.csv").open(
            "w", newline="", encoding="utf-8"
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=list(agreement[0]))
            writer.writeheader()
            writer.writerows(agreement)
    print(f"wrote {len(all_summary)} model/system rows to {args.output_dir}")


if __name__ == "__main__":
    main()
