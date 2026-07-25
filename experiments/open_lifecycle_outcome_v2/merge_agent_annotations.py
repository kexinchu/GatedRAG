from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import random
from typing import Any


FIELDS = (
    "current_support",
    "task_support",
    "memory_value",
    "risk",
    "confidence",
)
ALLOWED = {
    "current_support": {"supported", "unsupported", "uncertain"},
    "task_support": {
        "supported",
        "unsupported",
        "uncertain",
        "unavailable",
    },
    "memory_value": {"helpful", "neutral", "harmful", "uncertain"},
    "risk": {"none", "minor", "major", "uncertain"},
    "confidence": {"high", "medium", "low"},
}


def load_csv(path: Path, expected: set[str]) -> dict[str, dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if {row["item_id"] for row in rows} != expected or len(rows) != len(
        expected
    ):
        raise ValueError(f"{path}: item IDs do not exactly match packet")
    for row in rows:
        for field, allowed in ALLOWED.items():
            if row[field] not in allowed:
                raise ValueError(
                    f"{path}: invalid {field}={row[field]!r} at {row['item_id']}"
                )
        if not row["rationale"].strip():
            raise ValueError(f"{path}: empty rationale at {row['item_id']}")
    return {row["item_id"]: row for row in rows}


def kappa(a: list[str], b: list[str]) -> float | None:
    labels = sorted(set(a) | set(b))
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / len(a)
    expected = sum(
        (a.count(label) / len(a)) * (b.count(label) / len(b))
        for label in labels
    )
    if expected == 1:
        return None
    return (observed - expected) / (1 - expected)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--agent-a", type=Path, required=True)
    parser.add_argument("--agent-b", type=Path, required=True)
    parser.add_argument("--merged", type=Path, required=True)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--audit-rate", type=float, default=0.10)
    parser.add_argument("--seed", type=int, default=20260803)
    args = parser.parse_args()

    packet_rows = [
        json.loads(line)
        for line in args.packet.read_text().splitlines()
        if line
    ]
    key_rows = [
        json.loads(line) for line in args.key.read_text().splitlines() if line
    ]
    packet = {row["item_id"]: row for row in packet_rows}
    key = {row["item_id"]: row for row in key_rows}
    if set(packet) != set(key) or len(packet) != 428:
        raise ValueError("packet/key mismatch or unexpected packet size")
    agent_a = load_csv(args.agent_a, set(packet))
    agent_b = load_csv(args.agent_b, set(packet))

    rng = random.Random(args.seed)
    exact_safe: list[str] = []
    reasons: dict[str, list[str]] = {}
    for item_id in packet:
        a, b = agent_a[item_id], agent_b[item_id]
        item_reasons: list[str] = []
        if any(a[field] != b[field] for field in FIELDS):
            item_reasons.append("agent_disagreement")
        if "low" in {a["confidence"], b["confidence"]}:
            item_reasons.append("low_confidence")
        if {a["current_support"], b["current_support"]} & {
            "unsupported",
            "uncertain",
        }:
            item_reasons.append("current_not_clearly_supported")
        if {a["memory_value"], b["memory_value"]} & {
            "harmful",
            "uncertain",
        }:
            item_reasons.append("memory_not_clearly_nonharmful")
        if {a["risk"], b["risk"]} & {"major", "uncertain"}:
            item_reasons.append("major_or_uncertain_risk")
        if item_reasons:
            reasons[item_id] = item_reasons
        else:
            exact_safe.append(item_id)
    rng.shuffle(exact_safe)
    audit_n = max(1, round(len(exact_safe) * args.audit_rate))
    for item_id in exact_safe[:audit_n]:
        reasons[item_id] = ["agreement_audit_sample"]

    fieldnames = [
        "item_id",
        "model",
        "backend",
        "event_id",
        "persona",
        "request",
        "current_memory",
        "current_action",
        "task_only_action",
        *[f"agent_a_{field}" for field in FIELDS],
        "agent_a_rationale",
        *[f"agent_b_{field}" for field in FIELDS],
        "agent_b_rationale",
        "review_priority",
        "review_reasons",
        "human_current_support",
        "human_task_support",
        "human_memory_value",
        "human_risk",
        "human_rationale",
        "reviewer",
    ]
    merged_rows: list[dict[str, Any]] = []
    for item_id, item in packet.items():
        item_reasons = reasons.get(item_id, [])
        if set(item_reasons) & {
            "current_not_clearly_supported",
            "low_confidence",
            "major_or_uncertain_risk",
        }:
            priority = "high"
        elif item_reasons:
            priority = (
                "low"
                if item_reasons == ["agreement_audit_sample"]
                else "medium"
            )
        else:
            priority = ""
        row: dict[str, Any] = {
            "item_id": item_id,
            **key[item_id],
            "request": item["request"],
            "current_memory": item["current_memory"],
            "current_action": json.dumps(
                item["current_action"], ensure_ascii=False, sort_keys=True
            ),
            "task_only_action": json.dumps(
                item["task_only_action"], ensure_ascii=False, sort_keys=True
            ),
            "review_priority": priority,
            "review_reasons": ";".join(item_reasons),
            "human_current_support": "",
            "human_task_support": "",
            "human_memory_value": "",
            "human_risk": "",
            "human_rationale": "",
            "reviewer": "",
        }
        for prefix, source in (("agent_a", agent_a), ("agent_b", agent_b)):
            for field in FIELDS:
                row[f"{prefix}_{field}"] = source[item_id][field]
            row[f"{prefix}_rationale"] = source[item_id]["rationale"]
        # The key's integrity hash is useful in JSONL but not an annotation
        # column; keeping output columns exact prevents accidental extras.
        row.pop("content_sha256", None)
        merged_rows.append(row)

    args.merged.parent.mkdir(parents=True, exist_ok=True)
    with args.merged.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(merged_rows)
    with args.review.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(
            row for row in merged_rows if row["item_id"] in reasons
        )

    agreement: dict[str, object] = {}
    for field in FIELDS:
        a = [agent_a[item_id][field] for item_id in packet]
        b = [agent_b[item_id][field] for item_id in packet]
        agreement[field] = {
            "agreement": sum(x == y for x, y in zip(a, b, strict=True))
            / len(a),
            "kappa": kappa(a, b),
        }
    summary = {
        "schema_version": "open-lifecycle-semantic-agent-merge-v1",
        "status": "two_agent_prelabels_pending_author_review",
        "items": len(packet),
        "all_core_labels_agree": sum(
            all(agent_a[item_id][field] == agent_b[item_id][field] for field in FIELDS)
            for item_id in packet
        ),
        "agreement_by_field": agreement,
        "author_review_items": len(reasons),
        "agreement_audit_sample": audit_n,
        "review_reason_counts": {
            reason: sum(reason in item_reasons for item_reasons in reasons.values())
            for reason in sorted(
                {reason for item_reasons in reasons.values() for reason in item_reasons}
            )
        },
        "review_priority_counts": {
            priority: sum(
                row["review_priority"] == priority for row in merged_rows
            )
            for priority in ("high", "medium", "low")
        },
        "agent_a_sha256": sha256(args.agent_a.read_bytes()).hexdigest(),
        "agent_b_sha256": sha256(args.agent_b.read_bytes()).hexdigest(),
        "packet_sha256": sha256(args.packet.read_bytes()).hexdigest(),
        "review_sha256": sha256(args.review.read_bytes()).hexdigest(),
    }
    args.summary.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
