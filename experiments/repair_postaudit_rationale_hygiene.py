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
    RAW_DRAFT,
    RAW_QUEUE,
    update_manifest,
)


LEDGER = (
    RAW_DRAFT.parent / "agent_draft_all428_postaudit_hygiene.json"
)
EXPECTED_DRAFT_SHA256 = (
    "56fb5d5c65f3e93bfda5138569d75e0c"
    "4187c37abc0c9a4a5d048f8f719fc1cd"
)
EXPECTED_QUEUE_SHA256 = (
    "f9df51732c3cb03b6cb896b9da679c1a"
    "17c7151b4f85cb46a86cae766b851175"
)
ITEM_ID = "S-0127"
RATIONALE = (
    "The plan records that the user is back and ready to compare the "
    "narrowed flight options under the remembered dates, route, party size, "
    "and layover constraints; no task-only call is available."
)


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
    draft_fields, draft_rows = read(RAW_DRAFT)
    queue_fields, queue_rows = read(RAW_QUEUE)
    drafts = {row["item_id"]: row for row in draft_rows}
    queue = {row["item_id"]: row for row in queue_rows}
    draft = drafts[ITEM_ID]
    review = queue[ITEM_ID]
    expected_review = (
        f"{RATIONALE_PREFIX} "
        f"({draft['draft_confidence']} confidence): {RATIONALE}"
    )
    if (
        draft["draft_rationale"] == RATIONALE
        and review["human_rationale"] == expected_review
    ):
        if not LEDGER.exists():
            raise ValueError("post-audit cleanup exists without ledger")
        update_manifest(
            MANIFEST,
            RAW_QUEUE,
            RAW_DRAFT,
            LIFECYCLE_QUEUE,
            LIFECYCLE_DRAFT,
        )
        print("Verified one post-audit rationale hygiene repair.")
        return
    if digest(RAW_DRAFT) != EXPECTED_DRAFT_SHA256:
        raise ValueError("raw draft differs from frozen cleanup input")
    if digest(RAW_QUEUE) != EXPECTED_QUEUE_SHA256:
        raise ValueError("author queue differs from frozen cleanup input")
    if any(row["reviewer"].strip() for row in queue_rows):
        raise ValueError("author review has started; refusing cleanup")
    old = draft["draft_rationale"]
    old_review = (
        f"{RATIONALE_PREFIX} "
        f"({draft['draft_confidence']} confidence): {old}"
    )
    if review["human_rationale"] != old_review:
        raise ValueError("queue rationale no longer matches Agent draft")
    before = {
        "draft": digest(RAW_DRAFT),
        "queue": digest(RAW_QUEUE),
    }
    draft["draft_rationale"] = RATIONALE
    review["human_rationale"] = expected_review
    atomic_csv(RAW_DRAFT, draft_fields, draft_rows)
    atomic_csv(RAW_QUEUE, queue_fields, queue_rows)
    LEDGER.write_text(
        json.dumps(
            {
                "schema_version": (
                    "memkernel-postaudit-rationale-hygiene-v1"
                ),
                "status": (
                    "agent_draft_only_pending_author_verification"
                ),
                "item_id": ITEM_ID,
                "before_rationale": old,
                "after_rationale": RATIONALE,
                "before_sha256": before,
                "after_sha256": {
                    "draft": digest(RAW_DRAFT),
                    "queue": digest(RAW_QUEUE),
                },
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    update_manifest(
        MANIFEST,
        RAW_QUEUE,
        RAW_DRAFT,
        LIFECYCLE_QUEUE,
        LIFECYCLE_DRAFT,
    )
    print("Applied one post-audit rationale hygiene repair.")


if __name__ == "__main__":
    main()
