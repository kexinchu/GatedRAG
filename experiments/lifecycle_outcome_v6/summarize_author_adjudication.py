from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from build_author_adjudication_queue import (
    FROZEN_FIELDS,
    HUMAN_FIELDS,
    expected_rows,
)
from summarize_human_annotations import (
    ACTION_LABELS,
    CONFIDENCE,
    RELATIONS,
    semantic_class,
)


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def validate_and_summarize(
    cases_path: Path,
    agent_review_path: Path,
    review_path: Path,
    mapping_path: Path,
    labels_output: Path,
    summary_output: Path,
) -> dict[str, Any]:
    expected_selected = {
        row["blind_id"]: row
        for row in expected_rows(cases_path, agent_review_path)
    }
    expected_full = {
        row["blind_id"]: row
        for row in expected_rows(
            cases_path,
            agent_review_path,
            include_all=True,
        )
    }
    reviewed_rows = read_rows(review_path)
    reviewed = {row["blind_id"]: row for row in reviewed_rows}
    reviewed_ids = set(reviewed)
    full_human = reviewed_ids == set(expected_full)
    if (
        len(reviewed_rows) != len(reviewed)
        or reviewed_ids
        not in (set(expected_selected), set(expected_full))
    ):
        raise ValueError(
            "author queue is neither the frozen 33-case enriched queue nor "
            "the complete 115-case queue, or has duplicate IDs"
        )
    expected = expected_full if full_human else expected_selected
    for blind_id, row in reviewed.items():
        for field in FROZEN_FIELDS:
            if row[field] != expected[blind_id][field]:
                raise ValueError(
                    f"{blind_id}: frozen field changed: {field}"
                )
    populated = [
        all(row[field].strip() for field in HUMAN_FIELDS)
        for row in reviewed_rows
    ]
    if not all(populated):
        raise ValueError(
            "author adjudication incomplete: fill every human field in all "
            f"{len(reviewed_rows)} rows"
        )
    for row in reviewed_rows:
        blind_id = row["blind_id"]
        if row["human_action_a_status"] not in ACTION_LABELS:
            raise ValueError(f"{blind_id}: invalid human action A status")
        if row["human_action_b_status"] not in ACTION_LABELS:
            raise ValueError(f"{blind_id}: invalid human action B status")
        if row["human_update_relation"] not in RELATIONS:
            raise ValueError(f"{blind_id}: invalid human relation")
        if row["human_confidence"] not in CONFIDENCE:
            raise ValueError(f"{blind_id}: invalid human confidence")
        if not row["human_rationale"].strip():
            raise ValueError(f"{blind_id}: missing human rationale")
        if not row["reviewer"].strip():
            raise ValueError(f"{blind_id}: missing reviewer ID")

    mapping = {
        row["blind_id"]: row
        for row in (
            json.loads(line)
            for line in mapping_path.read_text(encoding="utf-8").splitlines()
            if line
        )
    }
    agent_review = {
        row["blind_id"]: row for row in read_rows(agent_review_path)
    }
    if len(mapping) != 115 or set(mapping) != set(agent_review):
        raise ValueError("private mapping and Agent-review IDs do not match")

    output: list[dict[str, str]] = []
    for blind_id in sorted(mapping):
        if blind_id in reviewed:
            source = reviewed[blind_id]
            label_row = {
                "action_a_status": source["human_action_a_status"],
                "action_b_status": source["human_action_b_status"],
                "update_relation": source["human_update_relation"],
            }
            if full_human:
                origin = "author_full_review"
            else:
                origin = (
                    "author_required_review"
                    if source["review_priority"] == "high"
                    else "author_agreement_audit"
                )
        else:
            source = agent_review[blind_id]
            if (
                source["requires_human_review"] != "false"
                or source["exact_label_agreement"] != "true"
            ):
                raise ValueError(
                    f"{blind_id}: non-reviewed row lacks exact Agent consensus"
                )
            label_row = {
                "action_a_status": source["agent_a_action_a"],
                "action_b_status": source["agent_a_action_b"],
                "update_relation": source["agent_a_relation"],
            }
            origin = "agent_consensus_unreviewed"
        output.append(
            {
                "blind_id": blind_id,
                "event_id": str(mapping[blind_id]["event_id"]),
                "semantic_class": semantic_class(
                    label_row, mapping[blind_id]
                ),
                "label_origin": origin,
            }
        )

    labels_output.parent.mkdir(parents=True, exist_ok=True)
    labels_output.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in output),
        encoding="utf-8",
    )
    origin_counts = Counter(row["label_origin"] for row in output)
    class_counts = Counter(row["semantic_class"] for row in output)
    audit_rows = [
        row
        for row in reviewed_rows
        if row["review_priority"] == "audit"
    ]
    audit_matches = sum(
        row["human_action_a_status"] == row["agent_a_action_a"]
        and row["human_action_b_status"] == row["agent_a_action_b"]
        and row["human_update_relation"] == row["agent_a_relation"]
        for row in audit_rows
    )
    result: dict[str, Any] = {
        "status": "author_adjudication_complete",
        "review_scope": (
            "fully_human_reviewed_all_115_events"
            if full_human
            else "enriched_33_events_plus_machine_consensus"
        ),
        "cases": len(output),
        "class_counts": dict(sorted(class_counts.items())),
        "source_counts": dict(sorted(origin_counts.items())),
        "agreement_audit": {
            "n": len(audit_rows),
            "exact_matches_to_agent_consensus": audit_matches,
        },
        "provenance_warning": (
            "All 115 released events were author reviewed through explicit "
            "Agent drafts that authors verified or edited. Agent labels are "
            "retained for agreement analysis; this is not independent blind "
            "human annotation."
            if full_human
            else "Only queued disagreements/uncertainties and the frozen "
            "agreement audit were author-reviewed; the remaining exact Agent "
            "consensus rows are machine labels and the 115-row hybrid must "
            "not be called fully human annotated."
        ),
        "input_sha256": {
            str(cases_path): sha256(cases_path.read_bytes()).hexdigest(),
            str(agent_review_path): sha256(
                agent_review_path.read_bytes()
            ).hexdigest(),
            str(review_path): sha256(review_path.read_bytes()).hexdigest(),
            str(mapping_path): sha256(mapping_path.read_bytes()).hexdigest(),
        },
        "output_sha256": {
            str(labels_output): sha256(
                labels_output.read_bytes()
            ).hexdigest(),
        },
    }
    summary_output.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    base = Path(__file__).resolve().parent / "annotation"
    parser.add_argument(
        "--cases", type=Path, default=base / "agent_review_cases.jsonl"
    )
    parser.add_argument(
        "--agent-review", type=Path, default=base / "agent_review.csv"
    )
    parser.add_argument(
        "--review", type=Path, default=base / "author_adjudication.csv"
    )
    parser.add_argument(
        "--mapping", type=Path, default=base / "mapping.private.jsonl"
    )
    parser.add_argument(
        "--labels-output",
        type=Path,
        default=base / "hybrid_labels.private.jsonl",
    )
    parser.add_argument(
        "--summary-output",
        type=Path,
        default=base / "author_adjudication_summary.json",
    )
    args = parser.parse_args()
    result = validate_and_summarize(
        args.cases,
        args.agent_review,
        args.review,
        args.mapping,
        args.labels_output,
        args.summary_output,
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
