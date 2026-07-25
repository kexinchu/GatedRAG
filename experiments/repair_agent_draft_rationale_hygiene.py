from __future__ import annotations

import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile

from prepare_agent_draft_review import (
    LIFECYCLE_DRAFT,
    LIFECYCLE_QUEUE,
    MANIFEST,
    RATIONALE_PREFIX,
    update_manifest,
)


ROOT = Path(__file__).resolve().parents[1]
ANNOTATION = (
    ROOT / "experiments" / "open_lifecycle_outcome_v2" / "annotation"
)
DRAFT = ANNOTATION / "agent_draft_all428.csv"
QUEUE = ANNOTATION / "author_review_all428.csv"
LEDGER = ANNOTATION / "agent_draft_all428_hygiene_repair.json"
EXPECTED_DRAFT_SHA256 = (
    "e490625cc527669cb93fcf62bcc89b6c8"
    "a21c0a225f59edf90052b972cc531be"
)
EXPECTED_QUEUE_SHA256 = (
    "16a58d7ab24396333f9abbded96805e3b"
    "1e5f7d587450973d9e30f162cd3ae19"
)

RATIONALES = {
    "S-0131": (
        "Creating only a Morning Study task incompletely formalizes the "
        "requested three-block rhythm, and both calls are identical."
    ),
    "S-0074": (
        "Recording that the Squat 5RM protocol will be performed today "
        "accurately captures the user's explicit commitment and the "
        "memory-grounded protocol state."
    ),
    "S-0269": (
        "The plan resumes the interrupted mock interview at a concrete next "
        "question grounded in the user's recorded strengths and recovery."
    ),
    "S-0379": (
        "Creating a sustainable affordable Berlin-to-Switzerland "
        "ground-travel plan directly operationalizes the user's budget-first "
        "travel constraints."
    ),
    "S-0342": (
        "Recommending two or three best-value Altay hotels with shuttle "
        "service is grounded in the released memory and plausibly advances "
        "the request; no task-only call is available."
    ),
}


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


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


def main() -> None:
    draft_fields, draft_rows = read(DRAFT)
    queue_fields, queue_rows = read(QUEUE)
    drafts = {row["item_id"]: row for row in draft_rows}
    queue = {row["item_id"]: row for row in queue_rows}
    if len(drafts) != 428 or len(queue) != 428:
        raise ValueError("expected 428 unique draft and queue IDs")
    already_applied = all(
        drafts[item_id]["draft_rationale"] == rationale
        and queue[item_id]["human_rationale"]
        == (
            f"{RATIONALE_PREFIX} "
            f"({drafts[item_id]['draft_confidence']} confidence): "
            f"{rationale}"
        )
        for item_id, rationale in RATIONALES.items()
    )
    if already_applied:
        if not LEDGER.exists():
            raise ValueError("hygiene edits exist without a ledger")
        update_manifest(
            MANIFEST,
            QUEUE,
            DRAFT,
            LIFECYCLE_QUEUE,
            LIFECYCLE_DRAFT,
        )
        print(
            f"Verified {len(RATIONALES)} Agent-draft rationale hygiene "
            "repairs."
        )
        return
    if digest(DRAFT) != EXPECTED_DRAFT_SHA256:
        raise ValueError("raw draft differs from frozen hygiene input")
    if digest(QUEUE) != EXPECTED_QUEUE_SHA256:
        raise ValueError("author queue differs from frozen hygiene input")
    if any(row["reviewer"].strip() for row in queue_rows):
        raise ValueError("author review has started; refusing draft cleanup")

    changes: list[dict[str, str]] = []
    for item_id, rationale in RATIONALES.items():
        draft = drafts[item_id]
        review = queue[item_id]
        expected_review = (
            f"{RATIONALE_PREFIX} "
            f"({draft['draft_confidence']} confidence): "
            f"{draft['draft_rationale']}"
        )
        if review["human_rationale"] != expected_review:
            raise ValueError(f"{item_id}: queue no longer matches Agent draft")
        changes.append(
            {
                "item_id": item_id,
                "before": draft["draft_rationale"],
                "after": rationale,
            }
        )
        draft["draft_rationale"] = rationale
        review["human_rationale"] = (
            f"{RATIONALE_PREFIX} "
            f"({draft['draft_confidence']} confidence): {rationale}"
        )

    before = {
        "draft": digest(DRAFT),
        "queue": digest(QUEUE),
    }
    atomic_csv(DRAFT, draft_fields, draft_rows)
    atomic_csv(QUEUE, queue_fields, queue_rows)
    ledger = {
        "schema_version": "memkernel-agent-draft-hygiene-repair-v1",
        "status": "agent_draft_only_pending_author_verification",
        "before_sha256": before,
        "after_sha256": {
            "draft": digest(DRAFT),
            "queue": digest(QUEUE),
        },
        "repairs": sorted(changes, key=lambda row: row["item_id"]),
    }
    LEDGER.write_text(
        json.dumps(ledger, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    update_manifest(
        MANIFEST,
        QUEUE,
        DRAFT,
        LIFECYCLE_QUEUE,
        LIFECYCLE_DRAFT,
    )
    print(
        f"Applied {len(RATIONALES)} Agent-draft rationale hygiene repairs."
    )


if __name__ == "__main__":
    main()
