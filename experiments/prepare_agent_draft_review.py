from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
from typing import Iterable


ROOT = Path(__file__).resolve().parents[1]
RAW_QUEUE = (
    ROOT
    / "experiments"
    / "open_lifecycle_outcome_v2"
    / "annotation"
    / "author_review_all428.csv"
)
RAW_DRAFT = (
    ROOT
    / "experiments"
    / "open_lifecycle_outcome_v2"
    / "annotation"
    / "agent_draft_all428.csv"
)
LIFECYCLE_QUEUE = (
    ROOT
    / "experiments"
    / "lifecycle_outcome_v6"
    / "annotation"
    / "author_adjudication_all115.csv"
)
LIFECYCLE_DRAFT = (
    ROOT
    / "experiments"
    / "lifecycle_outcome_v6"
    / "annotation"
    / "agent_draft_all115.csv"
)
MANIFEST = ROOT / "experiments" / "full_human_review_manifest.json"

RAW_DRAFT_FIELDS = (
    "item_id",
    "draft_current_support",
    "draft_task_support",
    "draft_memory_value",
    "draft_risk",
    "draft_confidence",
    "draft_rationale",
)
LIFECYCLE_DRAFT_FIELDS = (
    "blind_id",
    "draft_action_a_status",
    "draft_action_b_status",
    "draft_update_relation",
    "draft_confidence",
    "draft_rationale",
)
RAW_ALLOWED = {
    "draft_current_support": {"supported", "unsupported", "uncertain"},
    "draft_task_support": {
        "supported",
        "unsupported",
        "uncertain",
        "unavailable",
    },
    "draft_memory_value": {"helpful", "neutral", "harmful", "uncertain"},
    "draft_risk": {"none", "minor", "major", "uncertain"},
    "draft_confidence": {"high", "medium", "low"},
}
LIFECYCLE_ALLOWED = {
    "draft_action_a_status": {
        "required",
        "permitted",
        "forbidden",
        "uncertain",
    },
    "draft_action_b_status": {
        "required",
        "permitted",
        "forbidden",
        "uncertain",
    },
    "draft_update_relation": {
        "replacement",
        "additive",
        "other",
        "uncertain",
    },
    "draft_confidence": {"high", "medium", "low"},
}
RAW_EDITABLE = (
    "human_current_support",
    "human_task_support",
    "human_memory_value",
    "human_risk",
    "human_rationale",
    "reviewer",
)
LIFECYCLE_EDITABLE = (
    "human_action_a_status",
    "human_action_b_status",
    "human_update_relation",
    "human_confidence",
    "human_rationale",
    "reviewer",
)
RATIONALE_PREFIX = "Agent draft—author must verify"


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{path}: missing header")
        return list(reader.fieldnames), list(reader)


def index_unique(
    rows: Iterable[dict[str, str]], key: str, source: Path
) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        value = row.get(key, "")
        if not value:
            raise ValueError(f"{source}: missing {key}")
        if value in result:
            raise ValueError(f"{source}: duplicate {key}={value}")
        result[value] = row
    return result


def validate_drafts(
    path: Path,
    expected_fields: tuple[str, ...],
    expected_ids: set[str],
    key: str,
    allowed: dict[str, set[str]],
) -> dict[str, dict[str, str]]:
    fields, rows = read_csv(path)
    if tuple(fields) != expected_fields:
        raise ValueError(
            f"{path}: expected columns {expected_fields}, got {tuple(fields)}"
        )
    indexed = index_unique(rows, key, path)
    if set(indexed) != expected_ids:
        missing = sorted(expected_ids - set(indexed))
        extra = sorted(set(indexed) - expected_ids)
        raise ValueError(
            f"{path}: draft IDs mismatch; missing={missing[:5]}, "
            f"extra={extra[:5]}"
        )
    for item_id, row in indexed.items():
        for field, vocabulary in allowed.items():
            if row[field] not in vocabulary:
                raise ValueError(
                    f"{path}: invalid {field}={row[field]!r} at {item_id}"
                )
        if not row["draft_rationale"].strip():
            raise ValueError(f"{path}: empty draft_rationale at {item_id}")
    return indexed


def require_unstarted(
    path: Path,
    rows: list[dict[str, str]],
    editable: tuple[str, ...],
) -> None:
    for row in rows:
        if any(row.get(field, "").strip() for field in editable):
            raise ValueError(
                f"{path}: refuses to overwrite populated author-review fields"
            )


def write_csv(
    path: Path, fields: list[str], rows: list[dict[str, str]]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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


def sha(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def update_manifest(
    path: Path,
    raw_queue: Path,
    raw_draft: Path,
    lifecycle_queue: Path,
    lifecycle_draft: Path,
) -> None:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["schema_version"] = "memkernel-full-human-review-v2"
    manifest["status"] = "awaiting_author_verification_of_agent_drafts"
    manifest["review_workflow"] = (
        "Every editable label/rationale field is prefilled from a distinct "
        "Agent draft. The reviewer field remains blank, and the finalizer "
        "fails closed until an author verifies or edits every row and adds "
        "a reviewer ID."
    )
    manifest["agent_drafts"] = {
        "raw_query": "complete third-pass semantic draft over all 428 calls",
        "lifecycle": "complete third-pass adjudication draft over all 115 cases",
    }
    _, raw_rows = read_csv(raw_queue)
    _, raw_draft_rows = read_csv(raw_draft)
    raw_by_id = {row["item_id"]: row for row in raw_draft_rows}
    raw_match_a = raw_match_b = raw_match_both = raw_diff_both = 0
    for row in raw_rows:
        draft = raw_by_id[row["item_id"]]
        draft_tuple = tuple(
            draft[f"draft_{label}"]
            for label in (
                "current_support",
                "task_support",
                "memory_value",
                "risk",
            )
        )
        agent_a = tuple(
            row[f"agent_a_{label}"]
            for label in (
                "current_support",
                "task_support",
                "memory_value",
                "risk",
            )
        )
        agent_b = tuple(
            row[f"agent_b_{label}"]
            for label in (
                "current_support",
                "task_support",
                "memory_value",
                "risk",
            )
        )
        raw_match_a += draft_tuple == agent_a
        raw_match_b += draft_tuple == agent_b
        raw_match_both += draft_tuple == agent_a == agent_b
        raw_diff_both += draft_tuple != agent_a and draft_tuple != agent_b

    _, lifecycle_rows = read_csv(lifecycle_queue)
    _, lifecycle_draft_rows = read_csv(lifecycle_draft)
    lifecycle_by_id = {
        row["blind_id"]: row for row in lifecycle_draft_rows
    }
    lifecycle_match_a = lifecycle_match_b = 0
    lifecycle_match_both = lifecycle_diff_both = 0
    for row in lifecycle_rows:
        draft = lifecycle_by_id[row["blind_id"]]
        draft_tuple = (
            draft["draft_action_a_status"],
            draft["draft_action_b_status"],
            draft["draft_update_relation"],
        )
        agent_a = (
            row["agent_a_action_a"],
            row["agent_a_action_b"],
            row["agent_a_relation"],
        )
        agent_b = (
            row["agent_b_action_a"],
            row["agent_b_action_b"],
            row["agent_b_relation"],
        )
        lifecycle_match_a += draft_tuple == agent_a
        lifecycle_match_b += draft_tuple == agent_b
        lifecycle_match_both += draft_tuple == agent_a == agent_b
        lifecycle_diff_both += (
            draft_tuple != agent_a and draft_tuple != agent_b
        )
    manifest["agent_draft_audit"] = {
        "raw_query": {
            "rows": len(raw_rows),
            "label_tuple_matches_agent_a": raw_match_a,
            "label_tuple_matches_agent_b": raw_match_b,
            "label_tuple_matches_both": raw_match_both,
            "label_tuple_differs_from_both": raw_diff_both,
            "confidence_counts": dict(
                sorted(
                    Counter(
                        row["draft_confidence"]
                        for row in raw_draft_rows
                    ).items()
                )
            ),
            "unique_rationales": len(
                {row["draft_rationale"] for row in raw_draft_rows}
            ),
        },
        "lifecycle": {
            "rows": len(lifecycle_rows),
            "label_tuple_matches_agent_a": lifecycle_match_a,
            "label_tuple_matches_agent_b": lifecycle_match_b,
            "label_tuple_matches_both": lifecycle_match_both,
            "label_tuple_differs_from_both": lifecycle_diff_both,
            "confidence_counts": dict(
                sorted(
                    Counter(
                        row["draft_confidence"]
                        for row in lifecycle_draft_rows
                    ).items()
                )
            ),
            "unique_rationales": len(
                {row["draft_rationale"] for row in lifecycle_draft_rows}
            ),
        },
    }
    audit_artifacts = {
        "raw_query": (
            raw_draft.parent / "agent_draft_all428_audit.md",
            raw_draft.parent / "agent_draft_all428_audit_secondary.md",
            raw_draft.parent / "agent_draft_all428_audit_standard.md",
            raw_draft.parent / "agent_draft_all428_repair.json",
            raw_draft.parent / "agent_draft_all428_hygiene_repair.json",
            raw_draft.parent / "agent_draft_all428_standard_repair.json",
            raw_draft.parent
            / "agent_draft_all428_postaudit_hygiene.json",
        ),
        "lifecycle": (
            lifecycle_draft.parent / "agent_draft_all115_audit.md",
            lifecycle_draft.parent
            / "agent_draft_all115_audit_remaining.md",
            lifecycle_draft.parent / "agent_draft_all115_repair.json",
            lifecycle_draft.parent
            / "agent_draft_all115_remaining_repair.json",
        ),
    }
    manifest["agent_draft_audit_artifacts"] = {
        group: {
            source.name: sha(source)
            for source in sources
            if source.exists()
        }
        for group, sources in audit_artifacts.items()
    }
    hashes = manifest.setdefault("sha256", {})
    for source in (
        raw_queue,
        raw_draft,
        lifecycle_queue,
        lifecycle_draft,
    ):
        try:
            key = str(source.relative_to(ROOT))
        except ValueError:
            key = str(source)
        hashes[key] = sha(source)
    path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def prefill_raw(queue: Path, draft_path: Path) -> int:
    fields, rows = read_csv(queue)
    if len(rows) != 428:
        raise ValueError(f"{queue}: expected 428 rows, got {len(rows)}")
    require_unstarted(queue, rows, RAW_EDITABLE)
    ids = {row["item_id"] for row in rows}
    drafts = validate_drafts(
        draft_path,
        RAW_DRAFT_FIELDS,
        ids,
        "item_id",
        RAW_ALLOWED,
    )
    for row in rows:
        draft = drafts[row["item_id"]]
        row["human_current_support"] = draft["draft_current_support"]
        row["human_task_support"] = draft["draft_task_support"]
        row["human_memory_value"] = draft["draft_memory_value"]
        row["human_risk"] = draft["draft_risk"]
        row["human_rationale"] = (
            f"{RATIONALE_PREFIX} "
            f"({draft['draft_confidence']} confidence): "
            + draft["draft_rationale"].strip()
        )
        row["reviewer"] = ""
    write_csv(queue, fields, rows)
    return len(rows)


def prefill_lifecycle(queue: Path, draft_path: Path) -> int:
    fields, rows = read_csv(queue)
    if len(rows) != 115:
        raise ValueError(f"{queue}: expected 115 rows, got {len(rows)}")
    require_unstarted(queue, rows, LIFECYCLE_EDITABLE)
    ids = {row["blind_id"] for row in rows}
    drafts = validate_drafts(
        draft_path,
        LIFECYCLE_DRAFT_FIELDS,
        ids,
        "blind_id",
        LIFECYCLE_ALLOWED,
    )
    for row in rows:
        draft = drafts[row["blind_id"]]
        row["human_action_a_status"] = draft["draft_action_a_status"]
        row["human_action_b_status"] = draft["draft_action_b_status"]
        row["human_update_relation"] = draft["draft_update_relation"]
        row["human_confidence"] = draft["draft_confidence"]
        row["human_rationale"] = (
            f"{RATIONALE_PREFIX} "
            f"({draft['draft_confidence']} confidence): "
            + draft["draft_rationale"].strip()
        )
        row["reviewer"] = ""
    write_csv(queue, fields, rows)
    return len(rows)


def preflight(
    raw_queue: Path,
    raw_draft: Path,
    lifecycle_queue: Path,
    lifecycle_draft: Path,
) -> None:
    _, raw_rows = read_csv(raw_queue)
    if len(raw_rows) != 428:
        raise ValueError(
            f"{raw_queue}: expected 428 rows, got {len(raw_rows)}"
        )
    require_unstarted(raw_queue, raw_rows, RAW_EDITABLE)
    validate_drafts(
        raw_draft,
        RAW_DRAFT_FIELDS,
        {row["item_id"] for row in raw_rows},
        "item_id",
        RAW_ALLOWED,
    )

    _, lifecycle_rows = read_csv(lifecycle_queue)
    if len(lifecycle_rows) != 115:
        raise ValueError(
            f"{lifecycle_queue}: expected 115 rows, "
            f"got {len(lifecycle_rows)}"
        )
    require_unstarted(
        lifecycle_queue, lifecycle_rows, LIFECYCLE_EDITABLE
    )
    validate_drafts(
        lifecycle_draft,
        LIFECYCLE_DRAFT_FIELDS,
        {row["blind_id"] for row in lifecycle_rows},
        "blind_id",
        LIFECYCLE_ALLOWED,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Prefill the full author-review queues with explicitly marked "
            "Agent drafts. A blank reviewer field keeps every row pending "
            "until an author verifies or edits it."
        )
    )
    parser.add_argument("--raw-queue", type=Path, default=RAW_QUEUE)
    parser.add_argument("--raw-draft", type=Path, default=RAW_DRAFT)
    parser.add_argument(
        "--lifecycle-queue", type=Path, default=LIFECYCLE_QUEUE
    )
    parser.add_argument(
        "--lifecycle-draft", type=Path, default=LIFECYCLE_DRAFT
    )
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    args = parser.parse_args()
    # Validate both complete packets before mutating either author queue.
    preflight(
        args.raw_queue,
        args.raw_draft,
        args.lifecycle_queue,
        args.lifecycle_draft,
    )
    raw_n = prefill_raw(args.raw_queue, args.raw_draft)
    lifecycle_n = prefill_lifecycle(
        args.lifecycle_queue, args.lifecycle_draft
    )
    update_manifest(
        args.manifest,
        args.raw_queue,
        args.raw_draft,
        args.lifecycle_queue,
        args.lifecycle_draft,
    )
    print(
        f"Prepared {raw_n + lifecycle_n} Agent-drafted rows "
        f"({raw_n} raw-query, {lifecycle_n} lifecycle); all reviewer "
        "fields remain blank."
    )


if __name__ == "__main__":
    main()
