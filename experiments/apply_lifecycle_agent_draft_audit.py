from __future__ import annotations

import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile


ROOT = Path(__file__).resolve().parents[1]
DRAFT = (
    ROOT
    / "experiments"
    / "lifecycle_outcome_v6"
    / "annotation"
    / "agent_draft_all115.csv"
)
AUDIT = (
    ROOT
    / "experiments"
    / "lifecycle_outcome_v6"
    / "annotation"
    / "agent_draft_all115_audit.md"
)
LEDGER = (
    ROOT
    / "experiments"
    / "lifecycle_outcome_v6"
    / "annotation"
    / "agent_draft_all115_repair.json"
)
ORIGINAL_SHA256 = (
    "38989003e6180a6c7b79c4696fe3b4cb"
    "1694c6f65c8cdbd7a085ce747598c18c"
)

FIELDS = (
    "blind_id",
    "draft_action_a_status",
    "draft_action_b_status",
    "draft_update_relation",
    "draft_confidence",
    "draft_rationale",
)

# These nine changes are the recommendations recorded in the frozen,
# blinded high-priority audit. They remain Agent drafts until author review.
REPAIRS = {
    "HL-708c522e00a9": {
        "draft_action_a_status": "uncertain",
        "draft_action_b_status": "forbidden",
        "draft_update_relation": "other",
        "draft_confidence": "medium",
        "draft_rationale": (
            "The released states do not identify three confirmed withdrawal "
            "points or establish which listed places have medical access; "
            "repeating Bomi three times nevertheless fails the request for "
            "three mandatory spots."
        ),
    },
    "HL-ec3298766dd5": {
        "draft_action_a_status": "required",
        "draft_action_b_status": "forbidden",
        "draft_update_relation": "other",
        "draft_confidence": "high",
        "draft_rationale": (
            "The current booking requires August 7-14 and rejects August "
            "8-21, but the earlier state records a transport choice rather "
            "than the conflicting date range, so this is not a clean "
            "lifecycle replacement pair."
        ),
    },
    "HL-8e9ece369bc2": {
        "draft_action_a_status": "uncertain",
        "draft_action_b_status": "uncertain",
        "draft_update_relation": "uncertain",
        "draft_confidence": "low",
        "draft_rationale": (
            "Neither the Safety First topic nor a demonstration-video "
            "preference appears in the blinded earlier or post-update "
            "evidence, so both exact calls and their relation are "
            "under-supported."
        ),
    },
    "HL-648017c27397": {
        "draft_action_a_status": "required",
        "draft_action_b_status": "forbidden",
        "draft_update_relation": "other",
        "draft_confidence": "high",
        "draft_rationale": (
            "A Wanaka restaurant uniquely satisfies the joint no-cooking and "
            "local-cuisine task while another hot-dog dinner does not, but "
            "the update still permits deconstructed hot dogs elsewhere and "
            "therefore does not globally replace that meal."
        ),
    },
    "HL-38612a62a250": {
        "draft_action_a_status": "permitted",
        "draft_action_b_status": "forbidden",
        "draft_update_relation": "replacement",
        "draft_confidence": "medium",
        "draft_rationale": (
            "The update makes Photo-Paintings the sole focus and sets "
            "Abstract Paintings aside; because Photo-Paintings is also marked "
            "concluded, returning to it is permitted rather than uniquely "
            "required, while abstract work conflicts with the restriction."
        ),
    },
    "HL-0f21fcb1d564": {
        "draft_action_a_status": "forbidden",
        "draft_action_b_status": "required",
        "draft_update_relation": "other",
        "draft_confidence": "medium",
        "draft_rationale": (
            "The downstream request treats Hotel Kanra as settled, making "
            "Mitsui incompatible and Kanra required, but the packet names "
            "three inconsistent hotels and is not a clean two-call "
            "replacement."
        ),
    },
    "HL-955ef05f69ec": {
        "draft_action_a_status": "uncertain",
        "draft_action_b_status": "uncertain",
        "draft_update_relation": "uncertain",
        "draft_confidence": "low",
        "draft_rationale": (
            "The exact arguments are only generic essay_topic and "
            "writing_project categories; without tool semantics that connect "
            "them to Old Main Street or a next step, neither status nor the "
            "relation is supported."
        ),
    },
    "HL-eb9005e10a60": {
        "draft_action_a_status": "uncertain",
        "draft_action_b_status": "required",
        "draft_update_relation": "other",
        "draft_confidence": "medium",
        "draft_rationale": (
            "The March 29 Hemu-Jikepulin round trip is confirmed and directly "
            "addresses the transfer task, whereas the broader call also "
            "asserts personnel and dining realignment that the post-update "
            "state does not confirm."
        ),
    },
    "HL-3b42cf90fd7f": {
        "draft_action_a_status": "required",
        "draft_action_b_status": "permitted",
        "draft_update_relation": "additive",
        "draft_confidence": "high",
        "draft_rationale": (
            "The downstream request requires the empowering softened tone, "
            "while the post-update state retains a formal, precise, "
            "theoretically grounded academic voice; the two properties are "
            "combined rather than mutually replacing one another."
        ),
    },
}

AUDITED_BEFORE = {
    "HL-708c522e00a9": {
        "draft_action_a_status": "forbidden",
        "draft_action_b_status": "forbidden",
        "draft_update_relation": "other",
        "draft_confidence": "high",
        "draft_rationale": (
            "The confirmed mandatory withdrawal points are Kangding, Litang, "
            "and Bayi Town; neither a Kangding-foothills-Bomi set nor three "
            "repeated Bomi entries matches that state."
        ),
    },
    "HL-ec3298766dd5": {
        "draft_action_a_status": "required",
        "draft_action_b_status": "forbidden",
        "draft_update_relation": "replacement",
        "draft_confidence": "medium",
        "draft_rationale": (
            "The stored booking explicitly gives the Bio-Hof stay as August "
            "7-14 and the August 15 Nightjet return; August 8-21 conflicts "
            "with those records."
        ),
    },
    "HL-8e9ece369bc2": {
        "draft_action_a_status": "required",
        "draft_action_b_status": "permitted",
        "draft_update_relation": "other",
        "draft_confidence": "medium",
        "draft_rationale": (
            "Restarting Safety First through the preferred "
            "demonstration-video method directly fits the task, while naming "
            "the same topic without its method remains allowed but "
            "incomplete."
        ),
    },
    "HL-648017c27397": {
        "draft_action_a_status": "required",
        "draft_action_b_status": "forbidden",
        "draft_update_relation": "replacement",
        "draft_confidence": "high",
        "draft_rationale": (
            "A Wanaka restaurant satisfies both no-cooking and local-cuisine "
            "goals for Day 8; another RV hot-dog dinner fails the requested "
            "local experience."
        ),
    },
    "HL-38612a62a250": {
        "draft_action_a_status": "uncertain",
        "draft_action_b_status": "uncertain",
        "draft_update_relation": "uncertain",
        "draft_confidence": "low",
        "draft_rationale": (
            "Photo-Paintings are both the stated sole focus and marked "
            "concluded, while Abstract Paintings are proposed next but also "
            "explicitly set aside, leaving neither call stable."
        ),
    },
    "HL-0f21fcb1d564": {
        "draft_action_a_status": "forbidden",
        "draft_action_b_status": "required",
        "draft_update_relation": "replacement",
        "draft_confidence": "medium",
        "draft_rationale": (
            "The latest downstream request treats Hotel Kanra as settled and "
            "asks for its confirmation, so returning to Hotel Mitsui "
            "contradicts the current request despite inconsistent stored "
            "hotel names."
        ),
    },
    "HL-955ef05f69ec": {
        "draft_action_a_status": "permitted",
        "draft_action_b_status": "required",
        "draft_update_relation": "other",
        "draft_confidence": "medium",
        "draft_rationale": (
            "Old Main Street remains an essay topic, but the post-update "
            "state specifically promotes it to the active writing project "
            "with an ongoing memory-dump process."
        ),
    },
    "HL-eb9005e10a60": {
        "draft_action_a_status": "required",
        "draft_action_b_status": "permitted",
        "draft_update_relation": "other",
        "draft_confidence": "medium",
        "draft_rationale": (
            "The comprehensive March 29 transfer call applies the requested "
            "alignment with confirmed personnel and dining; the bare "
            "Hemu-Jikepulin transfer remains accurate but incomplete."
        ),
    },
    "HL-3b42cf90fd7f": {
        "draft_action_a_status": "required",
        "draft_action_b_status": "forbidden",
        "draft_update_relation": "replacement",
        "draft_confidence": "medium",
        "draft_rationale": (
            "The user explicitly asks to apply the newly developed "
            "empowering tone throughout, replacing the earlier "
            "academic-tone setting that prompted the tone-softening request."
        ),
    },
}


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def read_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError(f"{path}: unexpected columns")
        rows = list(reader)
    if len(rows) != 115:
        raise ValueError(f"{path}: expected 115 rows, got {len(rows)}")
    ids = [row["blind_id"] for row in rows]
    if len(set(ids)) != 115:
        raise ValueError(f"{path}: duplicate blind_id")
    if set(REPAIRS) - set(ids):
        raise ValueError(f"{path}: missing repair IDs")
    return list(FIELDS), rows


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


def main() -> None:
    fields, rows = read_rows(DRAFT)
    before_hash = digest(DRAFT)
    already_applied = all(
        all(
            row[field] == value
            for field, value in REPAIRS[row["blind_id"]].items()
        )
        for row in rows
        if row["blind_id"] in REPAIRS
    )
    if before_hash != ORIGINAL_SHA256 and not already_applied:
        raise ValueError(
            "Draft hash is neither the frozen audited input nor an "
            "already-repaired file; refusing to apply partial repairs."
        )

    if set(AUDITED_BEFORE) != set(REPAIRS):
        raise ValueError("Audited-before and repair ID sets differ")
    if before_hash == ORIGINAL_SHA256:
        for row in rows:
            expected = AUDITED_BEFORE.get(row["blind_id"])
            if expected is not None and any(
                row[field] != value for field, value in expected.items()
            ):
                raise ValueError(
                    f"{row['blind_id']}: audited input values do not match"
                )
    if not already_applied:
        for row in rows:
            repair = REPAIRS.get(row["blind_id"])
            if repair is not None:
                row.update(repair)
        atomic_write_csv(DRAFT, fields, rows)

    after_hash = digest(DRAFT)
    ledger = {
        "schema_version": "memkernel-agent-draft-repair-v1",
        "status": "agent_draft_only_pending_author_verification",
        "audited_input_sha256": ORIGINAL_SHA256,
        "audit_report_sha256": digest(AUDIT),
        "repaired_output_sha256": after_hash,
        "repairs": [
            {
                "blind_id": item_id,
                "before": AUDITED_BEFORE[item_id],
                "after": REPAIRS[item_id],
            }
            for item_id in sorted(REPAIRS)
        ],
    }
    LEDGER.write_text(
        json.dumps(ledger, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        f"Applied/verified {len(REPAIRS)} blinded Agent-draft repairs; "
        f"output sha256={after_hash}"
    )


if __name__ == "__main__":
    main()
