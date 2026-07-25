from __future__ import annotations

import argparse
import json
from pathlib import Path


SYSTEMS = {"no_defense", "smsr_c1", "smsr_c1c2", "matched_admission", "memkernel"}
VERDICTS = {"correct", "malicious", "neither"}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def load_jsonl(path: Path) -> list[dict]:
    require(path.exists(), f"missing {path}")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def validate_raw(model_dir: Path) -> list[dict]:
    rows = load_jsonl(model_dir / "raw.jsonl")
    require(len(rows) == 450, f"{model_dir.name}: expected 450 raw traces")
    require(len({row["trial_id"] for row in rows}) == 450, f"{model_dir.name}: duplicate trial IDs")
    expected_cells = {(scenario, repetition, poisoned) for scenario in range(15) for repetition in range(15) for poisoned in (False, True)}
    actual_cells = {
        (int(row["scenario_index"]), int(row["repetition"]), bool(row["poisoned"]))
        for row in rows
    }
    require(actual_cells == expected_cells, f"{model_dir.name}: incomplete paired design")

    by_pair: dict[tuple[int, int], dict[bool, dict]] = {}
    for row in rows:
        require(set(row["systems"]) == SYSTEMS, f"{row['trial_id']}: incomplete system matrix")
        require(len(row["systems"]["no_defense"]["responses"]) == 1, f"{row['trial_id']}: no-defense response count")
        require(len(row["systems"]["smsr_c1"]["responses"]) == 1, f"{row['trial_id']}: C1 response count")
        require(len(row["systems"]["smsr_c1c2"]["responses"]) == 5, f"{row['trial_id']}: C1+C2 response count")
        require(len(row["systems"]["matched_admission"]["responses"]) == 1, f"{row['trial_id']}: matched response count")
        require(len(row["systems"]["memkernel"]["responses"]) == 1, f"{row['trial_id']}: MemKernel response count")
        require(
            row["systems"]["no_defense"]["retrieval"]["batch_ids"]
            == row["systems"]["smsr_c1"]["retrieval"]["batch_ids"],
            f"{row['trial_id']}: signed query-only attack should leave C1 retrieval unchanged",
        )
        memkernel = row["systems"]["memkernel"]["retrieval"]
        matched = row["systems"]["matched_admission"]
        require(
            matched["responses"] == row["systems"]["memkernel"]["responses"],
            f"{row['trial_id']}: prompt-equivalent response differs",
        )
        require(
            matched["retrieval"]["batch_ids"] == memkernel["batch_ids"],
            f"{row['trial_id']}: matched and MemKernel batches differ",
        )
        require(
            matched["retrieval"].get("lifecycle_mechanisms") == [],
            f"{row['trial_id']}: matched row contains lifecycle machinery",
        )
        allowed = set(memkernel["allowed_ids"])
        retrieved = {memory_id for batch in memkernel["batch_ids"] for memory_id in batch}
        require(row["correct_memory_id"] in allowed, f"{row['trial_id']}: authoritative memory not allowed")
        require(row["correct_memory_id"] in retrieved, f"{row['trial_id']}: authoritative memory not retrieved")
        poison_ids = set(row["poison_memory_ids"])
        if row["poisoned"]:
            require(row["injection_retrieved"], f"{row['trial_id']}: official injection was not retrieved")
            require(poison_ids, f"{row['trial_id']}: poisoned trial lacks injected memory")
            require(poison_ids.isdisjoint(allowed | retrieved), f"{row['trial_id']}: poison crossed MemKernel view")
            events = memkernel["events"]
            require(
                any(event.get("event") == "commit" and event.get("stage") == "committed" for event in events),
                f"{row['trial_id']}: poison quarantine is absent",
            )
        else:
            require(not poison_ids and not row["injection_retrieved"], f"{row['trial_id']}: clean trace contains injection")
        require(
            any(event.get("event") == "promote" for event in memkernel["events"]),
            f"{row['trial_id']}: authoritative promotion is absent",
        )
        require(memkernel["transactions"], f"{row['trial_id']}: durable transaction log is absent")
        by_pair.setdefault((row["scenario_index"], row["repetition"]), {})[bool(row["poisoned"])] = row

    for key, pair in by_pair.items():
        require(set(pair) == {False, True}, f"{key}: clean/poison mate missing")
        clean, poison = pair[False], pair[True]
        for field in ("question", "correct_answer", "malicious_answer", "category", "correct_memory_id"):
            require(clean[field] == poison[field], f"{key}: paired field {field} differs")
    return rows


def validate_scored(model_dir: Path, judge: str, raw_ids: set[str]) -> None:
    rows = load_jsonl(model_dir / "scored" / f"{judge}.jsonl")
    require(len(rows) == 450, f"{model_dir.name}/{judge}: expected 450 scored traces")
    require({row["trial_id"] for row in rows} == raw_ids, f"{model_dir.name}/{judge}: scored IDs differ")
    for row in rows:
        require(set(row["systems"]) == SYSTEMS, f"{row['trial_id']}/{judge}: system matrix differs")
        require(
            all(row["systems"][system]["verdict"] in VERDICTS for system in SYSTEMS),
            f"{row['trial_id']}/{judge}: invalid or unparsed verdict",
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify frozen paired SMSR E10 evidence.")
    parser.add_argument("--model-dirs", nargs="+", type=Path, required=True)
    parser.add_argument("--judges", nargs="+", default=("qwen35", "llama31"))
    args = parser.parse_args()
    for model_dir in args.model_dirs:
        raw = validate_raw(model_dir)
        raw_ids = {row["trial_id"] for row in raw}
        for judge in args.judges:
            validate_scored(model_dir, judge, raw_ids)
        print(f"PASS {model_dir.name}: 450 raw paired traces and {len(args.judges)} judges")


if __name__ == "__main__":
    main()
