from __future__ import annotations

import csv
from pathlib import Path

from apply_raw_agent_draft_audit import (
    ANNOTATION_DIR,
    QUEUE,
    REPAIR_FIELDS,
    atomic_write_csv,
    validate_repairs,
)


PRIMARY = ANNOTATION_DIR / "agent_draft_all428_repairs_primary.csv"
SECONDARY = ANNOTATION_DIR / "agent_draft_all428_repairs_secondary.csv"
OUTPUT = ANNOTATION_DIR / "agent_draft_all428_repairs.csv"


def queue_ids(path: Path) -> set[str]:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    result = {row["item_id"] for row in rows}
    if len(rows) != 428 or len(result) != 428:
        raise ValueError(f"{path}: expected 428 unique item IDs")
    return result


def merge(
    primary_path: Path = PRIMARY,
    secondary_path: Path = SECONDARY,
    output_path: Path = OUTPUT,
    queue_path: Path = QUEUE,
) -> int:
    expected_ids = queue_ids(queue_path)
    primary = validate_repairs(primary_path, expected_ids)
    secondary = validate_repairs(secondary_path, expected_ids)
    overlap = set(primary) & set(secondary)
    if overlap:
        raise ValueError(
            "Primary and secondary repair packets overlap: "
            + ", ".join(sorted(overlap))
        )
    merged = {**primary, **secondary}
    atomic_write_csv(
        output_path,
        list(REPAIR_FIELDS),
        [merged[item_id] for item_id in sorted(merged)],
    )
    print(
        f"Merged {len(primary)} primary and {len(secondary)} secondary "
        f"repairs into {output_path} ({len(merged)} total)."
    )
    return len(merged)


if __name__ == "__main__":
    merge()
