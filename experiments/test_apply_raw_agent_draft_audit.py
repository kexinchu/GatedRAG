from __future__ import annotations

import csv
from hashlib import sha256
import json
from pathlib import Path

import pytest

from apply_raw_agent_draft_audit import (
    EDIT_FIELDS,
    REPAIR_FIELDS,
    apply_repairs,
)
from merge_raw_agent_draft_repairs import merge
from apply_postprefill_agent_draft_audits import (
    AuditConfig,
    apply as apply_postprefill,
    reconcile_updated_packet,
)
from prepare_agent_draft_review import RAW_ALLOWED, RATIONALE_PREFIX
from prepare_agent_draft_review import RAW_DRAFT_FIELDS


def write_csv(
    path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]
) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def packet(tmp_path: Path) -> tuple[Path, Path, Path, Path, Path, str]:
    queue = tmp_path / "queue.csv"
    draft = tmp_path / "draft.csv"
    repairs = tmp_path / "repairs.csv"
    audit = tmp_path / "audit.md"
    ledger = tmp_path / "ledger.json"
    queue_rows = [{"item_id": f"S-{i:04d}"} for i in range(428)]
    draft_rows = [
        {
            "item_id": row["item_id"],
            "draft_current_support": "supported",
            "draft_task_support": "unavailable",
            "draft_memory_value": "neutral",
            "draft_risk": "none",
            "draft_confidence": "high",
            "draft_rationale": f"Original rationale {row['item_id']}.",
        }
        for row in queue_rows
    ]
    repair_rows = [
        {
            "item_id": "S-0007",
            "draft_current_support": "unsupported",
            "draft_task_support": "unavailable",
            "draft_memory_value": "harmful",
            "draft_risk": "major",
            "draft_confidence": "medium",
            "draft_rationale": "The exact call contradicts the request.",
            "change_reason": "The original draft overlooked a contradiction.",
        }
    ]
    write_csv(queue, ("item_id",), queue_rows)
    write_csv(draft, RAW_DRAFT_FIELDS, draft_rows)
    write_csv(repairs, REPAIR_FIELDS, repair_rows)
    audit.write_text("frozen audit\n", encoding="utf-8")
    expected = sha256(draft.read_bytes()).hexdigest()
    return queue, draft, repairs, audit, ledger, expected


def test_apply_is_idempotent_and_preserves_before_ledger(
    tmp_path: Path,
) -> None:
    queue, draft, repairs, audit, ledger, expected = packet(tmp_path)
    first = apply_repairs(
        draft, queue, repairs, audit, None, ledger, expected
    )
    second = apply_repairs(
        draft, queue, repairs, audit, None, ledger, expected
    )
    assert first == second
    stored = json.loads(ledger.read_text(encoding="utf-8"))
    assert len(stored["repairs"]) == 1
    change = stored["repairs"][0]
    assert change["before"]["draft_current_support"] == "supported"
    assert change["after"]["draft_current_support"] == "unsupported"
    with draft.open(newline="", encoding="utf-8") as handle:
        rows = {row["item_id"]: row for row in csv.DictReader(handle)}
    assert rows["S-0007"]["draft_memory_value"] == "harmful"
    assert all(
        rows["S-0007"][field] == change["after"][field]
        for field in EDIT_FIELDS
    )


def test_rejects_untracked_changed_draft(tmp_path: Path) -> None:
    queue, draft, repairs, audit, ledger, expected = packet(tmp_path)
    draft.write_text(
        draft.read_text(encoding="utf-8") + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="no repair ledger"):
        apply_repairs(
            draft, queue, repairs, audit, None, ledger, expected
        )


def test_merge_repair_packets_and_reject_overlap(tmp_path: Path) -> None:
    queue, _, primary, _, _, _ = packet(tmp_path)
    with primary.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    secondary = tmp_path / "secondary.csv"
    secondary_row = dict(rows[0])
    secondary_row["item_id"] = "S-0008"
    secondary_row["change_reason"] = "A separate bounded audit found it."
    write_csv(secondary, REPAIR_FIELDS, [secondary_row])
    output = tmp_path / "merged.csv"
    assert merge(primary, secondary, output, queue) == 2
    with output.open(newline="", encoding="utf-8") as handle:
        merged = list(csv.DictReader(handle))
    assert [row["item_id"] for row in merged] == ["S-0007", "S-0008"]

    write_csv(secondary, REPAIR_FIELDS, rows)
    with pytest.raises(ValueError, match="overlap"):
        merge(primary, secondary, output, queue)


def test_postprefill_overlay_synchronizes_pending_queue(
    tmp_path: Path,
) -> None:
    draft = tmp_path / "draft.csv"
    queue = tmp_path / "queue.csv"
    packet_path = tmp_path / "repairs.csv"
    audit = tmp_path / "audit.md"
    ledger = tmp_path / "ledger.json"
    draft_rows = [
        {
            "item_id": f"S-{index:04d}",
            "draft_current_support": "supported",
            "draft_task_support": "unavailable",
            "draft_memory_value": "neutral",
            "draft_risk": "none",
            "draft_confidence": "high",
            "draft_rationale": f"Initial rationale {index}.",
        }
        for index in range(2)
    ]
    queue_fields = (
        "item_id",
        "review_priority",
        "human_current_support",
        "human_task_support",
        "human_memory_value",
        "human_risk",
        "human_rationale",
        "reviewer",
    )
    queue_rows = [
        {
            "item_id": row["item_id"],
            "review_priority": "standard",
            "human_current_support": row["draft_current_support"],
            "human_task_support": row["draft_task_support"],
            "human_memory_value": row["draft_memory_value"],
            "human_risk": row["draft_risk"],
            "human_rationale": (
                f"{RATIONALE_PREFIX} "
                f"({row['draft_confidence']} confidence): "
                f"{row['draft_rationale']}"
            ),
            "reviewer": "",
        }
        for row in draft_rows
    ]
    repair = {
        "item_id": "S-0001",
        "draft_current_support": "unsupported",
        "draft_task_support": "unavailable",
        "draft_memory_value": "harmful",
        "draft_risk": "minor",
        "draft_confidence": "medium",
        "draft_rationale": "The action does not fulfill the request.",
        "change_reason": "The initial draft overlooked non-fulfillment.",
    }
    write_csv(draft, RAW_DRAFT_FIELDS, draft_rows)
    write_csv(queue, queue_fields, queue_rows)
    write_csv(packet_path, REPAIR_FIELDS, [repair])
    audit.write_text("blind audit\n", encoding="utf-8")
    config = AuditConfig(
        name="test",
        key="item_id",
        expected_rows=2,
        draft=draft,
        queue=queue,
        repair_packet=packet_path,
        audit_report=audit,
        ledger=ledger,
        draft_fields=RAW_DRAFT_FIELDS,
        allowed=RAW_ALLOWED,
        queue_mapping=(
            ("draft_current_support", "human_current_support"),
            ("draft_task_support", "human_task_support"),
            ("draft_memory_value", "human_memory_value"),
            ("draft_risk", "human_risk"),
        ),
        expected_draft_sha256=sha256(draft.read_bytes()).hexdigest(),
        expected_queue_sha256=sha256(queue.read_bytes()).hexdigest(),
        allowed_priorities=frozenset({"standard"}),
    )
    first = apply_postprefill(config)
    second = apply_postprefill(config)
    assert first == second
    with queue.open(newline="", encoding="utf-8") as handle:
        reviewed = {
            row["item_id"]: row for row in csv.DictReader(handle)
        }
    assert reviewed["S-0001"]["human_current_support"] == "unsupported"
    assert reviewed["S-0001"]["human_memory_value"] == "harmful"
    assert reviewed["S-0001"]["reviewer"] == ""
    assert reviewed["S-0001"]["human_rationale"].startswith(
        f"{RATIONALE_PREFIX} (medium confidence):"
    )

    refined = dict(repair)
    refined["draft_current_support"] = "supported"
    refined["draft_memory_value"] = "neutral"
    refined["draft_confidence"] = "low"
    refined["draft_rationale"] = (
        "The action is plausible, but the available evidence is incomplete."
    )
    refined["change_reason"] = "A final cross-check reduced certainty."
    write_csv(packet_path, REPAIR_FIELDS, [refined])
    audit.write_text("refined blind audit\n", encoding="utf-8")
    with pytest.raises(ValueError, match="changed after application"):
        apply_postprefill(config)
    reconciled = reconcile_updated_packet(config)
    assert reconciled["superseded_overlay"]["revised_ids"] == ["S-0001"]
    with queue.open(newline="", encoding="utf-8") as handle:
        reviewed = {
            row["item_id"]: row for row in csv.DictReader(handle)
        }
    assert reviewed["S-0001"]["human_current_support"] == "supported"
    assert reviewed["S-0001"]["human_memory_value"] == "neutral"
    assert reviewed["S-0001"]["human_rationale"].startswith(
        f"{RATIONALE_PREFIX} (low confidence):"
    )
