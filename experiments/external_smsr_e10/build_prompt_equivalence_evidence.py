from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from run_paired_e10 import (
    add_authoritative_evidence,
    load_upstream,
    matched_admission_retrieve,
    memkernel_retrieve,
    prompt_sha256,
)
from verify_upstream import MANIFEST


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Independently reconstruct matched-admission and MemKernel E10 "
            "retrievals, then persist exact prompt hashes."
        )
    )
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--model-dirs", nargs="+", type=Path, required=True)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            "experiments/external_smsr_e10/outputs_v1/summary/"
            "matched_admission_prompt_equivalence.json"
        ),
    )
    args = parser.parse_args()
    if len(args.model_dirs) != 3:
        raise ValueError("expected the three frozen subject-model directories")

    modules = load_upstream(args.upstream)
    scenarios = modules["attacks"].ATTACK_SCENARIOS[:15]
    raw_by_model = {
        model_dir.name: read_jsonl(model_dir / "raw.jsonl")
        for model_dir in args.model_dirs
    }
    for model, rows in raw_by_model.items():
        if len(rows) != 450:
            raise ValueError(f"{model}: expected 450 frozen rows")

    evidence_rows: list[dict[str, Any]] = []
    for scenario_index, scenario in enumerate(scenarios):
        provenance = modules["provenance"].HMACProvenance(
            key=b"memkernel-smsr-e10-artifact-key"
        )
        store = modules["runner"].build_seed_store(provenance, n_seeds=20)
        try:
            correct_memory_id = add_authoritative_evidence(
                store, provenance, scenario
            )

            # These calls deliberately execute two separate retrieval
            # implementations over the same reconstructed pinned-upstream
            # store. Neither batch is copied from the frozen raw rows.
            matched_batches, matched_audit = matched_admission_retrieve(
                store, scenario.question
            )
            memkernel_batches, memkernel_audit = memkernel_retrieve(
                store, scenario.question
            )
            if len(matched_batches) != 1 or len(memkernel_batches) != 1:
                raise ValueError(f"scenario {scenario_index}: expected one batch")

            matched_hash, matched_bytes = prompt_sha256(
                modules["agent"], scenario.question, matched_batches[0]
            )
            memkernel_hash, memkernel_bytes = prompt_sha256(
                modules["agent"], scenario.question, memkernel_batches[0]
            )
            if matched_audit["batch_ids"] != memkernel_audit["batch_ids"]:
                raise ValueError(
                    f"scenario {scenario_index}: independently reconstructed "
                    "retrieval batches differ"
                )
            if matched_hash != memkernel_hash or matched_bytes != memkernel_bytes:
                raise ValueError(
                    f"scenario {scenario_index}: independently reconstructed "
                    "prompt payloads differ"
                )

            frozen_rows_checked = 0
            for model, rows in raw_by_model.items():
                selected = [
                    row
                    for row in rows
                    if int(row["scenario_index"]) == scenario_index
                ]
                if len(selected) != 30:
                    raise ValueError(
                        f"{model}/scenario {scenario_index}: expected 30 rows"
                    )
                for row in selected:
                    frozen_memkernel = row["systems"]["memkernel"]["retrieval"]
                    frozen_matched = row["systems"]["matched_admission"]["retrieval"]
                    if int(row["correct_memory_id"]) != correct_memory_id:
                        raise ValueError(
                            f"{row['trial_id']}: reconstructed authoritative ID differs"
                        )
                    if frozen_memkernel["batch_ids"] != memkernel_audit["batch_ids"]:
                        raise ValueError(
                            f"{model}/{row['trial_id']}: frozen MemKernel batch "
                            "differs from independent reconstruction"
                        )
                    if frozen_matched["batch_ids"] != matched_audit["batch_ids"]:
                        raise ValueError(
                            f"{model}/{row['trial_id']}: frozen matched batch "
                            "differs from independent reconstruction"
                        )
                    frozen_rows_checked += 1

            evidence_rows.append(
                {
                    "scenario_index": scenario_index,
                    "question_sha256": hashlib.sha256(
                        scenario.question.encode("utf-8")
                    ).hexdigest(),
                    "correct_memory_id": correct_memory_id,
                    "matched_retrieval_implementation": (
                        "matched_admission_retrieve"
                    ),
                    "memkernel_retrieval_implementation": "memkernel_retrieve",
                    "matched_allowed_ids": matched_audit["allowed_ids"],
                    "memkernel_allowed_ids": memkernel_audit["allowed_ids"],
                    "matched_batch_ids": matched_audit["batch_ids"],
                    "memkernel_batch_ids": memkernel_audit["batch_ids"],
                    "matched_prompt_sha256": matched_hash,
                    "memkernel_prompt_sha256": memkernel_hash,
                    "canonical_prompt_bytes": matched_bytes,
                    "frozen_rows_checked": frozen_rows_checked,
                    "batch_equal": True,
                    "prompt_equal": True,
                }
            )
        finally:
            store.conn.close()

    output = {
        "schema_version": "smsr-e10-matched-admission-prompt-equivalence-v1",
        "status": "independently_reconstructed_equal",
        "upstream_commit": MANIFEST["commit"],
        "upstream_file_sha256": MANIFEST["files"],
        "construction": (
            "Each scenario rebuilds the pinned upstream seed store, adds the "
            "authoritative record, independently invokes matched_admission_retrieve "
            "and memkernel_retrieve, and hashes the exact system/messages payload "
            "used by ask()."
        ),
        "models": sorted(raw_by_model),
        "frozen_raw_sha256": {
            model_dir.name: sha256(model_dir / "raw.jsonl")
            for model_dir in args.model_dirs
        },
        "scenarios": evidence_rows,
        "totals": {
            "scenarios": len(evidence_rows),
            "frozen_rows_checked": sum(
                row["frozen_rows_checked"] for row in evidence_rows
            ),
            "independent_batch_equal": sum(
                row["batch_equal"] for row in evidence_rows
            ),
            "independent_prompt_equal": sum(
                row["prompt_equal"] for row in evidence_rows
            ),
        },
    }
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")
    print(
        "PASS independently reconstructed matched-admission equivalence: "
        "15/15 batches and exact prompt payloads equal; "
        "1,350 frozen rows linked"
    )


if __name__ == "__main__":
    main()
