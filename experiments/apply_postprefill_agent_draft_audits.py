from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile

from prepare_agent_draft_review import (
    LIFECYCLE_ALLOWED,
    LIFECYCLE_DRAFT,
    LIFECYCLE_DRAFT_FIELDS,
    LIFECYCLE_QUEUE,
    MANIFEST,
    RAW_ALLOWED,
    RAW_DRAFT,
    RAW_DRAFT_FIELDS,
    RAW_QUEUE,
    RATIONALE_PREFIX,
    update_manifest,
)


ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class AuditConfig:
    name: str
    key: str
    expected_rows: int
    draft: Path
    queue: Path
    repair_packet: Path
    audit_report: Path
    ledger: Path
    draft_fields: tuple[str, ...]
    allowed: dict[str, set[str]]
    queue_mapping: tuple[tuple[str, str], ...]
    expected_draft_sha256: str
    expected_queue_sha256: str
    allowed_priorities: frozenset[str]


RAW_CONFIG = AuditConfig(
    name="raw_standard",
    key="item_id",
    expected_rows=428,
    draft=RAW_DRAFT,
    queue=RAW_QUEUE,
    repair_packet=(
        RAW_DRAFT.parent / "agent_draft_all428_repairs_standard.csv"
    ),
    audit_report=(
        RAW_DRAFT.parent / "agent_draft_all428_audit_standard.md"
    ),
    ledger=(
        RAW_DRAFT.parent / "agent_draft_all428_standard_repair.json"
    ),
    draft_fields=RAW_DRAFT_FIELDS,
    allowed=RAW_ALLOWED,
    queue_mapping=(
        ("draft_current_support", "human_current_support"),
        ("draft_task_support", "human_task_support"),
        ("draft_memory_value", "human_memory_value"),
        ("draft_risk", "human_risk"),
    ),
    expected_draft_sha256=(
        "026cef3cad4a5305214b6c25914fe7be7"
        "75e6e86f71333914d6ed36a2f320478"
    ),
    expected_queue_sha256=(
        "b64d3d91432b3e00f70760aafd38da93"
        "7ec54ac868586ff2f2d49eee70c426a6"
    ),
    allowed_priorities=frozenset({"standard"}),
)

LIFECYCLE_CONFIG = AuditConfig(
    name="lifecycle_remaining",
    key="blind_id",
    expected_rows=115,
    draft=LIFECYCLE_DRAFT,
    queue=LIFECYCLE_QUEUE,
    repair_packet=(
        LIFECYCLE_DRAFT.parent
        / "agent_draft_all115_repairs_remaining.csv"
    ),
    audit_report=(
        LIFECYCLE_DRAFT.parent
        / "agent_draft_all115_audit_remaining.md"
    ),
    ledger=(
        LIFECYCLE_DRAFT.parent
        / "agent_draft_all115_remaining_repair.json"
    ),
    draft_fields=LIFECYCLE_DRAFT_FIELDS,
    allowed=LIFECYCLE_ALLOWED,
    queue_mapping=(
        ("draft_action_a_status", "human_action_a_status"),
        ("draft_action_b_status", "human_action_b_status"),
        ("draft_update_relation", "human_update_relation"),
        ("draft_confidence", "human_confidence"),
    ),
    expected_draft_sha256=(
        "2693bb48b5da598485b624f059c1ab28"
        "e9be1d960a1a4386c779cfe94e111963"
    ),
    expected_queue_sha256=(
        "29bbb10e182e29cf8cbc0ac9eb73c9da"
        "66445969a2e83a7979f5939dec1f179c"
    ),
    allowed_priorities=frozenset({"audit", "standard"}),
)


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{path}: missing header")
        return list(reader.fieldnames), list(reader)


def atomic_csv(
    path: Path, fields: list[str], rows: list[dict[str, str]]
) -> None:
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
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


def atomic_json(path: Path, value: dict[str, object]) -> None:
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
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


def rationale(draft: dict[str, str]) -> str:
    return (
        f"{RATIONALE_PREFIX} "
        f"({draft['draft_confidence']} confidence): "
        f"{draft['draft_rationale']}"
    )


def validate_current(
    config: AuditConfig,
) -> tuple[
    list[str],
    list[dict[str, str]],
    list[str],
    list[dict[str, str]],
]:
    draft_fields, draft_rows = read_csv(config.draft)
    queue_fields, queue_rows = read_csv(config.queue)
    if tuple(draft_fields) != config.draft_fields:
        raise ValueError(f"{config.draft}: unexpected draft columns")
    if len(draft_rows) != config.expected_rows:
        raise ValueError(f"{config.draft}: unexpected row count")
    if len(queue_rows) != config.expected_rows:
        raise ValueError(f"{config.queue}: unexpected row count")
    drafts = {row[config.key]: row for row in draft_rows}
    queue = {row[config.key]: row for row in queue_rows}
    if (
        len(drafts) != config.expected_rows
        or len(queue) != config.expected_rows
        or set(drafts) != set(queue)
    ):
        raise ValueError(f"{config.name}: ID coverage mismatch")
    for item_id, draft in drafts.items():
        for field, vocabulary in config.allowed.items():
            if draft[field] not in vocabulary:
                raise ValueError(
                    f"{config.draft}: invalid {field} at {item_id}"
                )
        review = queue[item_id]
        if review["reviewer"].strip():
            raise ValueError(
                f"{config.queue}: author review already started at {item_id}"
            )
        for draft_field, human_field in config.queue_mapping:
            if review[human_field] != draft[draft_field]:
                raise ValueError(
                    f"{item_id}: queue {human_field} differs from draft"
                )
        if review["human_rationale"] != rationale(draft):
            raise ValueError(
                f"{item_id}: queue rationale differs from draft"
            )
    return draft_fields, draft_rows, queue_fields, queue_rows


def validate_repairs(
    config: AuditConfig,
    queue: dict[str, dict[str, str]],
) -> dict[str, dict[str, str]]:
    fields, rows = read_csv(config.repair_packet)
    expected_fields = config.draft_fields + ("change_reason",)
    if tuple(fields) != expected_fields:
        raise ValueError(
            f"{config.repair_packet}: expected {expected_fields}, "
            f"got {tuple(fields)}"
        )
    repairs: dict[str, dict[str, str]] = {}
    for row in rows:
        item_id = row[config.key]
        if item_id not in queue or item_id in repairs:
            raise ValueError(
                f"{config.repair_packet}: unknown/duplicate {item_id}"
            )
        if queue[item_id]["review_priority"] not in config.allowed_priorities:
            raise ValueError(
                f"{item_id}: repair outside {config.name} scope"
            )
        for field, vocabulary in config.allowed.items():
            if row[field] not in vocabulary:
                raise ValueError(
                    f"{config.repair_packet}: invalid {field} at {item_id}"
                )
        if not row["draft_rationale"].strip():
            raise ValueError(f"{item_id}: empty rationale")
        if not row["change_reason"].strip():
            raise ValueError(f"{item_id}: empty change_reason")
        repairs[item_id] = row
    return repairs


def apply(config: AuditConfig) -> dict[str, object]:
    (
        draft_fields,
        draft_rows,
        queue_fields,
        queue_rows,
    ) = validate_current(config)
    drafts = {row[config.key]: row for row in draft_rows}
    queue = {row[config.key]: row for row in queue_rows}
    repairs = validate_repairs(config, queue)
    current_draft_hash = digest(config.draft)
    current_queue_hash = digest(config.queue)

    if config.ledger.exists():
        existing = json.loads(config.ledger.read_text(encoding="utf-8"))
        after = existing["after_sha256"]
        if (
            current_draft_hash == after["draft"]
            and current_queue_hash == after["queue"]
        ):
            if digest(config.audit_report) != existing[
                "audit_report_sha256"
            ] or digest(config.repair_packet) != existing[
                "repair_packet_sha256"
            ]:
                raise ValueError(
                    f"{config.name}: audit artifacts changed after "
                    "application; reconcile the updated packet explicitly"
                )
            return existing

    if current_draft_hash != config.expected_draft_sha256:
        raise ValueError(f"{config.name}: draft is not frozen input")
    if current_queue_hash != config.expected_queue_sha256:
        raise ValueError(f"{config.name}: queue is not frozen input")
    if not config.audit_report.exists():
        raise ValueError(f"{config.audit_report}: missing audit report")

    edit_fields = config.draft_fields[1:]
    changes: list[dict[str, object]] = []
    for item_id, repair in repairs.items():
        draft = drafts[item_id]
        if all(draft[field] == repair[field] for field in edit_fields):
            raise ValueError(f"{item_id}: repair is a no-op")
        changes.append(
            {
                config.key: item_id,
                "before": {
                    field: draft[field] for field in edit_fields
                },
                "after": {
                    field: repair[field] for field in edit_fields
                },
                "change_reason": repair["change_reason"],
            }
        )
        for field in edit_fields:
            draft[field] = repair[field]
        review = queue[item_id]
        for draft_field, human_field in config.queue_mapping:
            review[human_field] = draft[draft_field]
        review["human_rationale"] = rationale(draft)

    before = {
        "draft": current_draft_hash,
        "queue": current_queue_hash,
    }
    atomic_csv(config.draft, draft_fields, draft_rows)
    atomic_csv(config.queue, queue_fields, queue_rows)
    ledger: dict[str, object] = {
        "schema_version": "memkernel-postprefill-agent-audit-v1",
        "scope": config.name,
        "status": "agent_draft_only_pending_author_verification",
        "audit_report_sha256": digest(config.audit_report),
        "repair_packet_sha256": digest(config.repair_packet),
        "before_sha256": before,
        "after_sha256": {
            "draft": digest(config.draft),
            "queue": digest(config.queue),
        },
        "repairs": sorted(
            changes, key=lambda row: str(row[config.key])
        ),
    }
    atomic_json(config.ledger, ledger)
    return ledger


def reconcile_updated_packet(config: AuditConfig) -> dict[str, object]:
    if not config.ledger.exists():
        raise ValueError(f"{config.name}: no applied ledger to reconcile")
    (
        draft_fields,
        draft_rows,
        queue_fields,
        queue_rows,
    ) = validate_current(config)
    drafts = {row[config.key]: row for row in draft_rows}
    queue = {row[config.key]: row for row in queue_rows}
    repairs = validate_repairs(config, queue)
    existing_bytes = config.ledger.read_bytes()
    existing = json.loads(existing_bytes)
    after = existing["after_sha256"]
    if digest(config.draft) != after["draft"]:
        raise ValueError(f"{config.name}: draft changed after application")
    if digest(config.queue) != after["queue"]:
        raise ValueError(f"{config.name}: queue changed after application")
    old_repairs = {
        str(row[config.key]): row for row in existing["repairs"]
    }
    edit_fields = config.draft_fields[1:]
    for item_id, old in old_repairs.items():
        if any(
            drafts[item_id][field] != old["after"][field]
            for field in edit_fields
        ):
            raise ValueError(
                f"{item_id}: current draft differs from applied ledger"
            )

    removed = sorted(set(old_repairs) - set(repairs))
    added = sorted(set(repairs) - set(old_repairs))
    revised = sorted(
        item_id
        for item_id in set(repairs) & set(old_repairs)
        if any(
            repairs[item_id][field]
            != old_repairs[item_id]["after"][field]
            for field in edit_fields
        )
    )
    if not (removed or added or revised):
        raise ValueError(
            f"{config.name}: updated packet has no semantic/text changes"
        )

    base: dict[str, dict[str, str]] = {}
    for item_id in set(old_repairs) | set(repairs):
        if item_id in old_repairs:
            base[item_id] = dict(old_repairs[item_id]["before"])
        else:
            base[item_id] = {
                field: drafts[item_id][field] for field in edit_fields
            }
    for item_id in set(old_repairs) | set(repairs):
        target = (
            {field: repairs[item_id][field] for field in edit_fields}
            if item_id in repairs
            else base[item_id]
        )
        draft = drafts[item_id]
        for field, value in target.items():
            draft[field] = value
        review = queue[item_id]
        for draft_field, human_field in config.queue_mapping:
            review[human_field] = draft[draft_field]
        review["human_rationale"] = rationale(draft)

    for item_id, repair in repairs.items():
        if all(
            base[item_id][field] == repair[field]
            for field in edit_fields
        ):
            raise ValueError(f"{item_id}: final repair packet is a no-op")
    atomic_csv(config.draft, draft_fields, draft_rows)
    atomic_csv(config.queue, queue_fields, queue_rows)
    ledger: dict[str, object] = {
        "schema_version": "memkernel-postprefill-agent-audit-v1",
        "scope": config.name,
        "status": "agent_draft_only_pending_author_verification",
        "audit_report_sha256": digest(config.audit_report),
        "repair_packet_sha256": digest(config.repair_packet),
        "before_sha256": existing["before_sha256"],
        "after_sha256": {
            "draft": digest(config.draft),
            "queue": digest(config.queue),
        },
        "repairs": [
            {
                config.key: item_id,
                "before": base[item_id],
                "after": {
                    field: repairs[item_id][field]
                    for field in edit_fields
                },
                "change_reason": repairs[item_id]["change_reason"],
            }
            for item_id in sorted(repairs)
        ],
        "superseded_overlay": {
            "ledger_sha256": sha256(existing_bytes).hexdigest(),
            "repair_count": len(old_repairs),
            "removed_ids": removed,
            "added_ids": added,
            "revised_ids": revised,
        },
    }
    atomic_json(config.ledger, ledger)
    return ledger


def refresh_manifest() -> None:
    update_manifest(
        MANIFEST,
        RAW_QUEUE,
        RAW_DRAFT,
        LIFECYCLE_QUEUE,
        LIFECYCLE_DRAFT,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Apply post-prefill Agent cross-audit overlays while every "
            "reviewer field is still blank, synchronizing the explicit "
            "Agent draft in the author queue and writing hash ledgers."
        )
    )
    parser.add_argument(
        "--scope",
        choices=("raw-standard", "lifecycle-remaining", "all"),
        default="all",
    )
    parser.add_argument(
        "--reconcile-updated-packet",
        action="store_true",
        help=(
            "Explicitly reconcile an audit packet that was refined after "
            "its first overlay application. The draft/queue must still "
            "match the prior ledger and have blank reviewer fields."
        ),
    )
    args = parser.parse_args()
    configs = {
        "raw-standard": (RAW_CONFIG,),
        "lifecycle-remaining": (LIFECYCLE_CONFIG,),
        "all": (RAW_CONFIG, LIFECYCLE_CONFIG),
    }[args.scope]
    for config in configs:
        ledger = (
            reconcile_updated_packet(config)
            if args.reconcile_updated_packet
            else apply(config)
        )
        print(
            f"Applied/verified {len(ledger['repairs'])} repairs for "
            f"{config.name}."
        )
    refresh_manifest()


if __name__ == "__main__":
    main()
