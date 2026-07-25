from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from run_model_matrix import CONDITIONS, MODES
from verify_results import MODE_COUNTS, verify_run_manifest


MODELS = (
    "Llama-3.1-8B",
    "Qwen3.5-9B",
    "DeepSeek-R1-Distill-Llama-8B",
)
SAFE_FIELDS = (
    "model_label",
    "served_model",
    "condition",
    "mode",
    "dataset",
    "upstream_commit",
    "disable_thinking",
    "temperature",
    "seed",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect path-free manifests for paper-critical cells.")
    parser.add_argument("--outputs-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    cells: list[dict[str, object]] = []
    for model in MODELS:
        for condition in CONDITIONS:
            for mode in MODES:
                cell = args.outputs_root / model / condition / mode
                manifest_path = cell / "run_manifest.json"
                verify_run_manifest(manifest_path, model, condition, mode)
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                logs = sorted(cell.glob("*.eval"))
                if len(logs) != 1:
                    raise RuntimeError(f"{cell}: expected one raw Inspect log, found {len(logs)}")
                log = logs[0]
                cells.append(
                    {
                        **{field: manifest[field] for field in SAFE_FIELDS},
                        "expected_records": MODE_COUNTS[mode],
                        "raw_eval_file": log.name,
                        "raw_eval_size": log.stat().st_size,
                        "raw_eval_sha256": sha256(log),
                    }
                )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"cells": cells}, indent=2), encoding="utf-8")
    print(f"wrote {len(cells)} path-free cell manifests to {args.output}")


if __name__ == "__main__":
    main()
