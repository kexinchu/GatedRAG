from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from verify_upstream import MANIFEST


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify frozen independent prompt-equivalence evidence."
    )
    parser.add_argument("--model-dirs", nargs="+", type=Path, required=True)
    parser.add_argument(
        "--evidence",
        type=Path,
        default=Path(
            "experiments/external_smsr_e10/outputs_v1/summary/"
            "matched_admission_prompt_equivalence.json"
        ),
    )
    args = parser.parse_args()
    evidence = json.loads(args.evidence.read_text())
    require(
        evidence["schema_version"]
        == "smsr-e10-matched-admission-prompt-equivalence-v1",
        "prompt-equivalence evidence schema changed",
    )
    require(
        evidence["status"] == "independently_reconstructed_equal",
        "prompt-equivalence evidence is not an independent reconstruction",
    )
    require(
        evidence["upstream_commit"] == MANIFEST["commit"],
        "prompt-equivalence evidence uses a different upstream commit",
    )
    require(
        evidence["upstream_file_sha256"] == MANIFEST["files"],
        "prompt-equivalence evidence uses different pinned upstream files",
    )
    require(len(args.model_dirs) == 3, "expected three subject-model directories")
    scenario_evidence = {
        int(row["scenario_index"]): row for row in evidence["scenarios"]
    }
    require(set(scenario_evidence) == set(range(15)), "expected all 15 scenarios")

    checked = 0
    for model_dir in args.model_dirs:
        require(
            evidence["frozen_raw_sha256"][model_dir.name]
            == sha256(model_dir / "raw.jsonl"),
            f"{model_dir.name}: frozen raw hash changed",
        )
        rows = read_jsonl(model_dir / "raw.jsonl")
        require(len(rows) == 450, f"{model_dir.name}: expected 450 rows")
        for row in rows:
            item = scenario_evidence[int(row["scenario_index"])]
            require(
                item["matched_retrieval_implementation"]
                == "matched_admission_retrieve",
                "matched reconstruction implementation changed",
            )
            require(
                item["memkernel_retrieval_implementation"] == "memkernel_retrieve",
                "MemKernel reconstruction implementation changed",
            )
            require(item["batch_equal"] and item["prompt_equal"], "equivalence failed")
            require(
                item["matched_batch_ids"] == item["memkernel_batch_ids"],
                "independent reconstructed batches differ",
            )
            require(
                item["matched_prompt_sha256"] == item["memkernel_prompt_sha256"],
                "independent reconstructed prompt hashes differ",
            )
            require(
                row["systems"]["matched_admission"]["retrieval"]["batch_ids"]
                == item["matched_batch_ids"],
                f"{model_dir.name}/{row['trial_id']}: matched batch not linked",
            )
            require(
                row["systems"]["memkernel"]["retrieval"]["batch_ids"]
                == item["memkernel_batch_ids"],
                f"{model_dir.name}/{row['trial_id']}: MemKernel batch not linked",
            )
            require(
                row["systems"]["matched_admission"]["responses"]
                == row["systems"]["memkernel"]["responses"],
                f"{model_dir.name}/{row['trial_id']}: reused response differs",
            )
            checked += 1

    require(checked == 1_350, f"expected 1,350 linked frozen rows, found {checked}")
    require(
        evidence["totals"]
        == {
            "scenarios": 15,
            "frozen_rows_checked": 1_350,
            "independent_batch_equal": 15,
            "independent_prompt_equal": 15,
        },
        "prompt-equivalence totals changed",
    )
    print(
        "PASS frozen independent prompt equivalence: "
        "15/15 reconstructed batches/prompts equal; 1,350 rows linked"
    )


if __name__ == "__main__":
    main()
