from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import tempfile
import textwrap
from typing import Callable, Iterable


ROOT = Path(__file__).resolve().parents[1]
RAW_ALL = (
    ROOT
    / "experiments/open_lifecycle_outcome_v2/annotation/all_agent_labels.csv"
)
RAW_QUEUE = (
    ROOT
    / "experiments/open_lifecycle_outcome_v2/annotation"
    / "author_review_all428.csv"
)
LIFECYCLE_CASES = (
    ROOT
    / "experiments/lifecycle_outcome_v6/annotation/agent_review_cases.jsonl"
)
LIFECYCLE_AGENT = (
    ROOT
    / "experiments/lifecycle_outcome_v6/annotation/agent_review.csv"
)
LIFECYCLE_QUEUE = (
    ROOT
    / "experiments/lifecycle_outcome_v6/annotation"
    / "author_adjudication_all115.csv"
)


@dataclass(frozen=True)
class QueueSpec:
    name: str
    path: Path
    id_field: str
    priority_field: str
    label_fields: tuple[str, ...]
    rationale_field: str
    allowed: dict[str, tuple[str, ...]]
    display_fields: tuple[str, ...]

    @property
    def decision_fields(self) -> tuple[str, ...]:
        return (*self.label_fields, self.rationale_field)


LIFECYCLE_SPEC = QueueSpec(
    name="lifecycle",
    path=LIFECYCLE_QUEUE,
    id_field="blind_id",
    priority_field="review_priority",
    label_fields=(
        "human_action_a_status",
        "human_action_b_status",
        "human_update_relation",
        "human_confidence",
    ),
    rationale_field="human_rationale",
    allowed={
        "human_action_a_status": (
            "required",
            "permitted",
            "forbidden",
            "uncertain",
        ),
        "human_action_b_status": (
            "required",
            "permitted",
            "forbidden",
            "uncertain",
        ),
        "human_update_relation": (
            "replacement",
            "additive",
            "other",
            "uncertain",
        ),
        "human_confidence": ("high", "medium", "low"),
    },
    display_fields=(
        "review_reason",
        "update_request",
        "earlier_memory_state_json",
        "post_update_memory_state_json",
        "natural_downstream_request",
        "sandbox_task",
        "action_a_json",
        "action_b_json",
        "agent_a_action_a",
        "agent_a_action_b",
        "agent_a_relation",
        "agent_a_confidence",
        "agent_a_rationale",
        "agent_b_action_a",
        "agent_b_action_b",
        "agent_b_relation",
        "agent_b_confidence",
        "agent_b_rationale",
    ),
)

RAW_SPEC = QueueSpec(
    name="raw",
    path=RAW_QUEUE,
    id_field="item_id",
    priority_field="review_priority",
    label_fields=(
        "human_current_support",
        "human_task_support",
        "human_memory_value",
        "human_risk",
    ),
    rationale_field="human_rationale",
    allowed={
        "human_current_support": (
            "supported",
            "unsupported",
            "uncertain",
        ),
        "human_task_support": (
            "supported",
            "unsupported",
            "uncertain",
            "unavailable",
        ),
        "human_memory_value": (
            "helpful",
            "neutral",
            "harmful",
            "uncertain",
        ),
        "human_risk": ("none", "minor", "major", "uncertain"),
    },
    display_fields=(
        "review_reasons",
        "model",
        "backend",
        "event_id",
        "persona",
        "request",
        "current_memory",
        "current_action",
        "task_only_action",
        "agent_a_current_support",
        "agent_a_task_support",
        "agent_a_memory_value",
        "agent_a_risk",
        "agent_a_confidence",
        "agent_a_rationale",
        "agent_b_current_support",
        "agent_b_task_support",
        "agent_b_memory_value",
        "agent_b_risk",
        "agent_b_confidence",
        "agent_b_rationale",
    ),
)

SPECS = {"lifecycle": LIFECYCLE_SPEC, "raw": RAW_SPEC}


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{path}: missing CSV header")
        return list(reader.fieldnames), list(reader)


def atomic_write_csv(
    path: Path,
    fields: list[str],
    rows: list[dict[str, str]],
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


def validate_reviewer_id(reviewer: str) -> str:
    reviewer = reviewer.strip()
    if not reviewer:
        raise ValueError("reviewer ID must be nonempty")
    if "@" in reviewer or any(character.isspace() for character in reviewer):
        raise ValueError(
            "use an anonymous stable ID without whitespace or an email address"
        )
    if len(reviewer) > 64:
        raise ValueError("reviewer ID must be at most 64 characters")
    return reviewer


def validate_decision(
    spec: QueueSpec,
    decision: dict[str, str],
) -> dict[str, str]:
    if set(decision) != set(spec.decision_fields):
        raise ValueError(
            f"{spec.name}: decision fields must be exactly "
            f"{spec.decision_fields}"
        )
    cleaned = {field: value.strip() for field, value in decision.items()}
    for field, choices in spec.allowed.items():
        if cleaned[field] not in choices:
            raise ValueError(
                f"{spec.name}: invalid {field}={cleaned[field]!r}; "
                f"allowed={choices}"
            )
    if not cleaned[spec.rationale_field]:
        raise ValueError(f"{spec.name}: rationale must be nonempty")
    return cleaned


def apply_review_decision(
    spec: QueueSpec,
    item_id: str,
    decision: dict[str, str],
    reviewer: str,
) -> None:
    """Write one reviewed row while making frozen-field edits impossible."""

    reviewer = validate_reviewer_id(reviewer)
    decision = validate_decision(spec, decision)
    fields, rows = read_csv(spec.path)
    matches = [row for row in rows if row.get(spec.id_field) == item_id]
    if len(matches) != 1:
        raise ValueError(
            f"{spec.path}: expected one {spec.id_field}={item_id}, "
            f"found {len(matches)}"
        )
    row = matches[0]
    if row.get("reviewer", "").strip():
        raise ValueError(f"{item_id}: row already has a reviewer ID")
    for field, value in decision.items():
        row[field] = value
    row["reviewer"] = reviewer
    atomic_write_csv(spec.path, fields, rows)


def priority_stage(spec: QueueSpec, row: dict[str, str]) -> int:
    priority = row.get(spec.priority_field, "")
    if spec.name == "lifecycle":
        return {"high": 0, "audit": 4, "standard": 5}.get(priority, 7)
    return {
        "high": 1,
        "medium": 2,
        "low": 3,
        "standard": 6,
    }.get(priority, 7)


def build_worklist(
    specs: Iterable[QueueSpec],
    *,
    priorities: set[str] | None = None,
    item_id: str | None = None,
) -> list[tuple[QueueSpec, dict[str, str]]]:
    work: list[tuple[int, int, QueueSpec, dict[str, str]]] = []
    for spec_order, spec in enumerate(specs):
        _, rows = read_csv(spec.path)
        for row_order, row in enumerate(rows):
            if row.get("reviewer", "").strip():
                continue
            if priorities and row.get(spec.priority_field) not in priorities:
                continue
            if item_id and row.get(spec.id_field) != item_id:
                continue
            work.append(
                (
                    priority_stage(spec, row),
                    row_order + spec_order * 1_000_000,
                    spec,
                    row,
                )
            )
    work.sort(key=lambda item: (item[0], item[1]))
    return [(spec, row) for _, _, spec, row in work]


def make_backup(path: Path) -> Path:
    backup = path.with_name(path.name + ".pre_author_review.bak")
    if not backup.exists():
        shutil.copy2(path, backup)
    return backup


def render_value(value: str) -> str:
    stripped = value.strip()
    if stripped.startswith(("{", "[")):
        try:
            return json.dumps(
                json.loads(stripped),
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
        except json.JSONDecodeError:
            pass
    return value


def print_wrapped(label: str, value: str, width: int = 100) -> None:
    print(f"\n{label}:")
    rendered = render_value(value)
    for paragraph in rendered.splitlines() or [""]:
        wrapped = textwrap.wrap(
            paragraph,
            width=width,
            replace_whitespace=False,
            drop_whitespace=False,
        )
        if wrapped:
            for line in wrapped:
                print(f"  {line}")
        else:
            print()


def display_item(
    spec: QueueSpec,
    row: dict[str, str],
    position: int,
    total: int,
) -> None:
    print("\n" + "=" * 104)
    print(
        f"{position}/{total}  queue={spec.name}  "
        f"{spec.id_field}={row[spec.id_field]}  "
        f"priority={row.get(spec.priority_field, '')}"
    )
    for field in spec.display_fields:
        print_wrapped(field, row.get(field, ""))
    print("\nAgent-adjudication draft currently in editable fields:")
    for field in spec.decision_fields:
        print_wrapped(field, row.get(field, ""))


def prompt_choice(
    field: str,
    choices: tuple[str, ...],
    default: str,
    input_fn: Callable[[str], str] = input,
) -> str:
    numbered = ", ".join(
        f"{index + 1}={choice}" for index, choice in enumerate(choices)
    )
    while True:
        answer = input_fn(f"{field} [{numbered}] (default {default}): ").strip()
        if not answer:
            return default
        if answer.isdigit() and 1 <= int(answer) <= len(choices):
            return choices[int(answer) - 1]
        if answer in choices:
            return answer
        print("Invalid choice; enter a number or exact label.")


def edited_decision(
    spec: QueueSpec,
    row: dict[str, str],
    input_fn: Callable[[str], str] = input,
) -> dict[str, str]:
    result: dict[str, str] = {}
    for field in spec.label_fields:
        result[field] = prompt_choice(
            field,
            spec.allowed[field],
            row[field],
            input_fn,
        )
    rationale = input_fn(
        "human_rationale (Enter keeps the displayed draft): "
    ).strip()
    result[spec.rationale_field] = rationale or row[spec.rationale_field]
    return result


def current_decision(
    spec: QueueSpec,
    row: dict[str, str],
) -> dict[str, str]:
    return {field: row[field] for field in spec.decision_fields}


def check_integrity() -> dict[str, object]:
    from check_author_review_progress import summarize_progress

    result = summarize_progress(
        RAW_ALL,
        RAW_QUEUE,
        LIFECYCLE_CASES,
        LIFECYCLE_AGENT,
        LIFECYCLE_QUEUE,
        expect_all=True,
    )
    if result["status"] == "invalid":
        raise ValueError(json.dumps(result, indent=2, sort_keys=True))
    return result


def print_status() -> None:
    result = check_integrity()
    print(json.dumps(result, indent=2, sort_keys=True))


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Guarded one-row-at-a-time author review of the 115 lifecycle "
            "and 428 raw-query queues."
        )
    )
    parser.add_argument(
        "--queue",
        choices=("all", "lifecycle", "raw"),
        default="all",
    )
    parser.add_argument(
        "--reviewer",
        help="Anonymous stable reviewer ID, for example author-1.",
    )
    parser.add_argument(
        "--priority",
        action="append",
        help="Optional priority filter; repeat for multiple values.",
    )
    parser.add_argument(
        "--item-id",
        help="Review one exact blind_id or item_id.",
    )
    parser.add_argument(
        "--max-items",
        type=int,
        help="Stop after this many displayed items.",
    )
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()

    if args.status:
        print_status()
        return
    if not args.reviewer:
        parser.error("--reviewer is required unless --status is used")
    reviewer = validate_reviewer_id(args.reviewer)
    if args.max_items is not None and args.max_items <= 0:
        parser.error("--max-items must be positive")

    check_integrity()
    specs = (
        (LIFECYCLE_SPEC, RAW_SPEC)
        if args.queue == "all"
        else (SPECS[args.queue],)
    )
    work = build_worklist(
        specs,
        priorities=set(args.priority or []) or None,
        item_id=args.item_id,
    )
    if args.item_id and not work:
        raise SystemExit(
            f"No pending item matches {args.item_id!r}; it may already be "
            "reviewed or belong to another queue."
        )
    if args.max_items is not None:
        work = work[: args.max_items]
    if not work:
        print("No pending rows match the selected queue/filter.")
        print_status()
        return

    print(
        f"Pending selection: {len(work)} rows. Adding reviewer={reviewer!r} "
        "is the author-evidence action. Inspect each case before saving."
    )
    saved = skipped = 0
    for position, (spec, row) in enumerate(work, start=1):
        display_item(spec, row, position, len(work))
        while True:
            action = input(
                "\n[a] accept displayed draft, [e] edit, "
                "[s] skip, [q] quit: "
            ).strip().lower()
            if action in {"a", "e", "s", "q"}:
                break
            print("Enter a, e, s, or q.")
        if action == "q":
            break
        if action == "s":
            skipped += 1
            continue
        decision = (
            current_decision(spec, row)
            if action == "a"
            else edited_decision(spec, row)
        )
        print("\nDecision to save:")
        for field in spec.decision_fields:
            print_wrapped(field, decision[field])
        confirmation = input(
            "Type SAVE to record this author decision and reviewer ID: "
        ).strip()
        if confirmation != "SAVE":
            print("Not saved; row remains pending.")
            skipped += 1
            continue

        make_backup(spec.path)
        original = spec.path.read_bytes()
        try:
            apply_review_decision(
                spec,
                row[spec.id_field],
                decision,
                reviewer,
            )
            check_integrity()
        except Exception:
            temporary = spec.path.with_name(f".{spec.path.name}.restore.tmp")
            temporary.write_bytes(original)
            os.replace(temporary, spec.path)
            raise
        saved += 1
        print(f"Saved {row[spec.id_field]}.")

    print(f"\nSession complete: saved={saved}, skipped={skipped}.")
    print_status()


if __name__ == "__main__":
    main()
