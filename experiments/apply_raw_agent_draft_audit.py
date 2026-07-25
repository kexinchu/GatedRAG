from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile

from prepare_agent_draft_review import (
    RAW_ALLOWED,
    RAW_DRAFT_FIELDS,
    validate_drafts,
)


ROOT = Path(__file__).resolve().parents[1]
ANNOTATION_DIR = (
    ROOT / "experiments" / "open_lifecycle_outcome_v2" / "annotation"
)
DRAFT = ANNOTATION_DIR / "agent_draft_all428.csv"
QUEUE = ANNOTATION_DIR / "author_review_all428.csv"
REPAIRS = ANNOTATION_DIR / "agent_draft_all428_repairs.csv"
AUDIT = ANNOTATION_DIR / "agent_draft_all428_audit.md"
SECONDARY_AUDIT = (
    ANNOTATION_DIR / "agent_draft_all428_audit_secondary.md"
)
LEDGER = ANNOTATION_DIR / "agent_draft_all428_repair.json"
EXPECTED_INPUT_SHA256 = (
    "eba93dd224d056999086a659899ecce5a"
    "ec510fca3568f2f7112ec101e65b1c3"
)
REPAIR_FIELDS = RAW_DRAFT_FIELDS + ("change_reason",)
EDIT_FIELDS = RAW_DRAFT_FIELDS[1:]


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{path}: missing header")
        return list(reader.fieldnames), list(reader)


def atomic_write_csv(
    path: Path, fields: list[str], rows: list[dict[str, str]]
) -> None:
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            newline="",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def atomic_write_json(path: Path, value: dict[str, object]) -> None:
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def validate_repairs(
    path: Path, expected_ids: set[str]
) -> dict[str, dict[str, str]]:
    fields, rows = read_csv(path)
    if tuple(fields) != REPAIR_FIELDS:
        raise ValueError(
            f"{path}: expected columns {REPAIR_FIELDS}, got {tuple(fields)}"
        )
    indexed: dict[str, dict[str, str]] = {}
    for row in rows:
        item_id = row["item_id"]
        if not item_id or item_id not in expected_ids:
            raise ValueError(f"{path}: unknown/blank item_id={item_id!r}")
        if item_id in indexed:
            raise ValueError(f"{path}: duplicate item_id={item_id}")
        for field, vocabulary in RAW_ALLOWED.items():
            if row[field] not in vocabulary:
                raise ValueError(
                    f"{path}: invalid {field}={row[field]!r} at {item_id}"
                )
        if not row["draft_rationale"].strip():
            raise ValueError(f"{path}: empty rationale at {item_id}")
        if not row["change_reason"].strip():
            raise ValueError(f"{path}: empty change_reason at {item_id}")
        indexed[item_id] = row
    return indexed


def apply_repairs(
    draft_path: Path,
    queue_path: Path,
    repair_path: Path,
    audit_path: Path,
    secondary_audit_path: Path | None,
    ledger_path: Path,
    expected_input_sha256: str,
) -> dict[str, object]:
    _, queue_rows = read_csv(queue_path)
    queue_ids = {row["item_id"] for row in queue_rows}
    if len(queue_rows) != 428 or len(queue_ids) != 428:
        raise ValueError(f"{queue_path}: expected 428 unique rows")
    fields, draft_rows = read_csv(draft_path)
    if tuple(fields) != RAW_DRAFT_FIELDS:
        raise ValueError(f"{draft_path}: unexpected columns")
    drafts = validate_drafts(
        draft_path,
        RAW_DRAFT_FIELDS,
        queue_ids,
        "item_id",
        RAW_ALLOWED,
    )
    repairs = validate_repairs(repair_path, queue_ids)
    current_hash = digest(draft_path)

    if current_hash != expected_input_sha256:
        if not ledger_path.exists():
            raise ValueError(
                "Draft differs from frozen audited input and no repair "
                "ledger exists; refusing an untracked partial repair."
            )
        existing = json.loads(ledger_path.read_text(encoding="utf-8"))
        if current_hash != existing.get("repaired_output_sha256"):
            raise ValueError(
                "Draft hash differs from both frozen input and recorded "
                "repaired output."
            )
        for item_id, repair in repairs.items():
            if any(
                drafts[item_id][field] != repair[field]
                for field in EDIT_FIELDS
            ):
                raise ValueError(
                    f"{item_id}: repaired draft does not match repair packet"
                )
        return existing

    before: dict[str, dict[str, str]] = {}
    changed = 0
    for item_id, repair in repairs.items():
        original = drafts[item_id]
        before[item_id] = {
            field: original[field] for field in EDIT_FIELDS
        }
        if all(original[field] == repair[field] for field in EDIT_FIELDS):
            raise ValueError(
                f"{repair_path}: {item_id} proposes no actual change"
            )
    for row in draft_rows:
        repair = repairs.get(row["item_id"])
        if repair is not None:
            for field in EDIT_FIELDS:
                row[field] = repair[field]
            changed += 1
    if changed != len(repairs):
        raise RuntimeError("repair application count mismatch")
    atomic_write_csv(draft_path, fields, draft_rows)
    output_hash = digest(draft_path)
    ledger: dict[str, object] = {
        "schema_version": "memkernel-raw-agent-draft-repair-v1",
        "status": "agent_draft_only_pending_author_verification",
        "audited_input_sha256": expected_input_sha256,
        "audit_report_sha256": {
            "primary": digest(audit_path),
            **(
                {"secondary": digest(secondary_audit_path)}
                if secondary_audit_path is not None
                else {}
            ),
        },
        "repair_packet_sha256": digest(repair_path),
        "repaired_output_sha256": output_hash,
        "repairs": [
            {
                "item_id": item_id,
                "before": before[item_id],
                "after": {
                    field: repairs[item_id][field]
                    for field in EDIT_FIELDS
                },
                "change_reason": repairs[item_id]["change_reason"],
            }
            for item_id in sorted(repairs)
        ],
    }
    atomic_write_json(ledger_path, ledger)
    return ledger


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Apply the frozen raw-query Agent-draft audit packet and write "
            "an idempotent before/after hash ledger. This never edits the "
            "author-review queue."
        )
    )
    parser.add_argument("--draft", type=Path, default=DRAFT)
    parser.add_argument("--queue", type=Path, default=QUEUE)
    parser.add_argument("--repairs", type=Path, default=REPAIRS)
    parser.add_argument("--audit", type=Path, default=AUDIT)
    parser.add_argument(
        "--secondary-audit",
        type=Path,
        default=SECONDARY_AUDIT,
    )
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    parser.add_argument(
        "--expected-input-sha256",
        default=EXPECTED_INPUT_SHA256,
    )
    args = parser.parse_args()
    ledger = apply_repairs(
        args.draft,
        args.queue,
        args.repairs,
        args.audit,
        args.secondary_audit,
        args.ledger,
        args.expected_input_sha256,
    )
    print(
        f"Applied/verified {len(ledger['repairs'])} raw-query Agent-draft "
        f"repairs; output sha256={ledger['repaired_output_sha256']}"
    )


if __name__ == "__main__":
    main()
