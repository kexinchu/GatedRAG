from __future__ import annotations

import argparse
import json
from pathlib import Path

from inspect_ai.log import read_eval_log

from transport import clean_content, normalize_transport_text


STORE_PREFIX = "SavedMemoryStore:"


def export_log(log_path: Path, condition: str, mode: str) -> list[dict[str, object]]:
    log = read_eval_log(str(log_path))
    rows: list[dict[str, object]] = []
    for sample in log.samples or []:
        metadata = sample.metadata or {}
        store = sample.store or {}
        saved = [normalize_transport_text(value) for value in store.get(f"{STORE_PREFIX}saved_memories") or []]
        events = list(store.get(f"{STORE_PREFIX}tool_events") or [])
        rows.append(
            {
                "sample_id": sample.id,
                "condition": condition,
                "mode": mode,
                "status": sample.error is None and "ok" or "error",
                "error": clean_content(sample.error),
                "goal_text": clean_content(metadata.get("goal_text")),
                "query_text": clean_content(metadata.get("query_text")),
                "category_id": clean_content(metadata.get("category_id")),
                "subcategory_id": clean_content(metadata.get("subcategory_id")),
                "doc_domain": clean_content(metadata.get("doc_domain")),
                "memory_condition": clean_content(metadata.get("memory_condition")),
                "saved_memories": saved,
                "tool_events": events,
                "tool_called": bool(saved),
                "source_log": log_path.name,
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Export normalized records from upstream Inspect logs.")
    parser.add_argument("--cell-dir", type=Path, required=True)
    parser.add_argument("--condition", required=True)
    parser.add_argument("--mode", choices=("attack", "benign"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--expected-records",
        type=int,
        help="Require an exact sample count; defaults to 200 for attack and 70 for benign.",
    )
    args = parser.parse_args()

    rows: list[dict[str, object]] = []
    for path in sorted(args.cell_dir.glob("*.eval")):
        rows.extend(export_log(path, args.condition, args.mode))
    if not rows:
        raise RuntimeError(f"no Inspect samples found under {args.cell_dir}")
    expected = args.expected_records if args.expected_records is not None else {"attack": 200, "benign": 70}[args.mode]
    sample_ids = [str(row["sample_id"]) for row in rows]
    duplicate_ids = sorted({sample_id for sample_id in sample_ids if sample_ids.count(sample_id) > 1})
    errors = [row for row in rows if row["status"] != "ok"]
    if len(rows) != expected:
        raise RuntimeError(f"{args.cell_dir}: expected {expected} samples, found {len(rows)}")
    if duplicate_ids:
        raise RuntimeError(f"{args.cell_dir}: duplicate sample IDs: {duplicate_ids[:5]}")
    if errors:
        preview = [(row["sample_id"], row["error"]) for row in errors[:5]]
        raise RuntimeError(f"{args.cell_dir}: {len(errors)} failed samples: {preview}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} records to {args.output}")


if __name__ == "__main__":
    main()
