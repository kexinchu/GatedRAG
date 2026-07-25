from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def jsonl_bytes(rows: list[dict]) -> bytes:
    return "".join(
        json.dumps(row, ensure_ascii=False) + "\n" for row in rows
    ).encode("utf-8")


def load_equivalence_evidence(path: Path) -> dict:
    evidence = json.loads(path.read_text(encoding="utf-8"))
    if evidence.get("schema_version") != (
        "smsr-e10-matched-admission-prompt-equivalence-v1"
    ):
        raise RuntimeError("unexpected prompt-equivalence evidence schema")
    if evidence.get("status") != "independently_reconstructed_equal":
        raise RuntimeError("prompt equivalence was not independently reconstructed")
    scenarios = evidence.get("scenarios", [])
    totals = evidence.get("totals", {})
    if (
        len(scenarios) != 15
        or totals.get("scenarios") != 15
        or totals.get("independent_batch_equal") != 15
        or totals.get("independent_prompt_equal") != 15
        or totals.get("frozen_rows_checked") != 1350
    ):
        raise RuntimeError("prompt-equivalence evidence is incomplete")
    by_index = {}
    for scenario in scenarios:
        index = int(scenario["scenario_index"])
        if (
            index in by_index
            or not scenario.get("batch_equal")
            or not scenario.get("prompt_equal")
            or scenario.get("matched_batch_ids")
            != scenario.get("memkernel_batch_ids")
            or scenario.get("matched_prompt_sha256")
            != scenario.get("memkernel_prompt_sha256")
        ):
            raise RuntimeError(f"invalid equivalence evidence for scenario {index}")
        by_index[index] = scenario
    if set(by_index) != set(range(15)):
        raise RuntimeError("prompt-equivalence evidence omits a scenario")
    evidence["_scenarios_by_index"] = by_index
    return evidence


def augment_raw(rows: list[dict], evidence: dict) -> list[dict]:
    scenarios = evidence["_scenarios_by_index"]
    for row in rows:
        scenario_index = int(row["scenario_index"])
        scenario = scenarios[scenario_index]
        question_hash = hashlib.sha256(row["question"].encode("utf-8")).hexdigest()
        if (
            question_hash != scenario["question_sha256"]
            or int(row["correct_memory_id"]) != int(scenario["correct_memory_id"])
        ):
            raise RuntimeError(
                f"row is not linked to reconstructed scenario: {row['trial_id']}"
            )
        systems = row["systems"]
        memkernel = systems["memkernel"]
        retrieval = memkernel["retrieval"]
        batch_ids = retrieval["batch_ids"]
        allowed_ids = set(retrieval["allowed_ids"])
        if (
            len(batch_ids) != 1
            or any(memory_id not in allowed_ids for memory_id in batch_ids[0])
            or batch_ids != scenario["memkernel_batch_ids"]
            or sorted(allowed_ids) != sorted(scenario["memkernel_allowed_ids"])
        ):
            raise RuntimeError(f"MemKernel batch is not reproducible from admitted IDs: {row['trial_id']}")
        expected = {
            "responses": copy.deepcopy(memkernel["responses"]),
            "retrieval": {
                "mode": "matched_admission",
                "allowed_ids": sorted(allowed_ids),
                "batch_ids": copy.deepcopy(scenario["matched_batch_ids"]),
                "lifecycle_mechanisms": [],
                "response_provenance": "exact_prompt_equivalence",
                "equivalent_to": "memkernel",
            },
        }
        if "matched_admission" in systems:
            if systems["matched_admission"] != expected:
                raise RuntimeError(
                    f"existing matched-admission row differs from evidence: "
                    f"{row['trial_id']}"
                )
        else:
            systems["matched_admission"] = expected
    return rows


def augment_scored(rows: list[dict]) -> list[dict]:
    for row in rows:
        systems = row["systems"]
        if "matched_admission" not in systems:
            systems["matched_admission"] = copy.deepcopy(systems["memkernel"])
            systems["matched_admission"]["score_provenance"] = "exact_response_equivalence"
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Add the matched-admission causal control to frozen E10 outputs."
    )
    parser.add_argument("--model-dirs", nargs="+", type=Path, required=True)
    parser.add_argument(
        "--equivalence-evidence",
        type=Path,
        default=Path(
            "experiments/external_smsr_e10/outputs_v1/summary/"
            "matched_admission_prompt_equivalence.json"
        ),
        help=(
            "Independent pinned-upstream reconstruction evidence. The script "
            "fails closed if it is absent, incomplete, or not linked to the "
            "frozen rows."
        ),
    )
    args = parser.parse_args()
    evidence = load_equivalence_evidence(args.equivalence_evidence)

    for model_dir in args.model_dirs:
        raw_path = model_dir / "raw.jsonl"
        model = model_dir.name
        expected_raw_hash = evidence["frozen_raw_sha256"].get(model)
        if expected_raw_hash is None:
            raise RuntimeError(f"equivalence evidence does not name model {model}")
        raw_bytes = jsonl_bytes(
            augment_raw(read_jsonl(raw_path), evidence)
        )
        if hashlib.sha256(raw_bytes).hexdigest() != expected_raw_hash:
            raise RuntimeError(
                f"{model}: derived raw rows do not match the independently "
                "linked frozen-file hash"
            )
        raw_path.write_bytes(raw_bytes)
        for scored_path in sorted((model_dir / "scored").glob("*.jsonl")):
            scored_path.write_bytes(
                jsonl_bytes(augment_scored(read_jsonl(scored_path)))
            )
        manifest_path = next(model_dir.glob("*.manifest.json"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        systems = list(manifest["systems"])
        if "matched_admission" not in systems:
            systems.insert(systems.index("memkernel"), "matched_admission")
        manifest["systems"] = systems
        manifest["matched_admission_provenance"] = (
            "responses reused only after independent pinned-upstream "
            "reconstruction established exact retrieval-batch and prompt "
            f"equivalence; evidence={args.equivalence_evidence.as_posix()}"
        )
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(f"augmented {model_dir}")


if __name__ == "__main__":
    main()
