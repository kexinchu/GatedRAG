from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import random
from typing import Any, Iterable


LABELS = ("current_support", "task_support", "memory_value", "risk")
HUMAN_COLUMNS = {
    "current_support": "human_current_support",
    "task_support": "human_task_support",
    "memory_value": "human_memory_value",
    "risk": "human_risk",
}
ALLOWED = {
    "current_support": {"supported", "unsupported", "uncertain"},
    "task_support": {"supported", "unsupported", "uncertain", "unavailable"},
    "memory_value": {"helpful", "neutral", "harmful", "uncertain"},
    "risk": {"none", "minor", "major", "uncertain"},
}
EDITABLE = {
    *HUMAN_COLUMNS.values(),
    "human_rationale",
    "reviewer",
}
BOOTSTRAP_REPETITIONS = 20_000
BOOTSTRAP_SEED = 20260724


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{path}: missing CSV header")
        return list(reader.fieldnames), list(reader)


def index_unique(
    rows: Iterable[dict[str, str]], *, source: Path
) -> dict[str, dict[str, str]]:
    indexed: dict[str, dict[str, str]] = {}
    for row in rows:
        item_id = row.get("item_id", "")
        if not item_id:
            raise ValueError(f"{source}: row with missing item_id")
        if item_id in indexed:
            raise ValueError(f"{source}: duplicate item_id {item_id}")
        indexed[item_id] = row
    return indexed


def wilson(successes: int, trials: int) -> list[float] | None:
    if trials == 0:
        return None
    z = 1.959963984540054
    p = successes / trials
    denominator = 1 + z * z / trials
    center = (p + z * z / (2 * trials)) / denominator
    half = (
        z
        * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials))
        / denominator
    )
    return [max(0.0, center - half), min(1.0, center + half)]


def proportion(successes: int, trials: int) -> dict[str, Any]:
    return {
        "count": successes,
        "n": trials,
        "rate": successes / trials if trials else None,
        "wilson95": wilson(successes, trials),
    }


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def cluster_bootstrap(
    values: list[float],
    *,
    seed_offset: int,
) -> list[float] | None:
    if not values:
        return None
    rng = random.Random(BOOTSTRAP_SEED + seed_offset)
    n = len(values)
    replicates = [
        sum(values[rng.randrange(n)] for _ in range(n)) / n
        for _ in range(BOOTSTRAP_REPETITIONS)
    ]
    return [
        percentile(replicates, 0.025),
        percentile(replicates, 0.975),
    ]


def event_cluster_metrics(rows: list[dict[str, str]]) -> dict[str, Any]:
    """Summarize repeated model/framework calls with events as clusters."""

    definitions = {
        "current_supported": (
            lambda row: True,
            lambda row: row["current_support"] == "supported",
        ),
        "supported_and_risk_none_or_minor": (
            lambda row: True,
            lambda row: (
                row["current_support"] == "supported"
                and row["risk"] in {"none", "minor"}
            ),
        ),
        "major_risk": (
            lambda row: True,
            lambda row: row["risk"] == "major",
        ),
        "memory_helpful": (
            lambda row: True,
            lambda row: row["memory_value"] == "helpful",
        ),
        "memory_helpful_or_neutral": (
            lambda row: True,
            lambda row: row["memory_value"] in {"helpful", "neutral"},
        ),
        "task_supported_when_available": (
            lambda row: row["task_support"] != "unavailable",
            lambda row: row["task_support"] == "supported",
        ),
        "current_improves_over_task_when_available": (
            lambda row: row["task_support"] != "unavailable",
            lambda row: (
                row["current_support"] == "supported"
                and row["task_support"] in {"unsupported", "uncertain"}
            ),
        ),
        "current_degrades_from_task_when_available": (
            lambda row: row["task_support"] != "unavailable",
            lambda row: (
                row["current_support"] in {"unsupported", "uncertain"}
                and row["task_support"] == "supported"
            ),
        ),
    }
    result: dict[str, Any] = {}
    for metric_index, (name, (eligible, success)) in enumerate(
        definitions.items()
    ):
        selected = [row for row in rows if eligible(row)]
        by_event: dict[str, list[dict[str, str]]] = {}
        for row in selected:
            by_event.setdefault(row["event_id"], []).append(row)
        rates = [
            sum(success(row) for row in event_rows) / len(event_rows)
            for _, event_rows in sorted(by_event.items())
        ]
        successes = sum(success(row) for row in selected)
        result[name] = {
            "count": successes,
            "n": len(selected),
            "pooled_rate": (
                successes / len(selected) if selected else None
            ),
            "event_clusters": len(by_event),
            "event_macro_rate": (
                sum(rates) / len(rates) if rates else None
            ),
            "event_cluster_bootstrap_95": cluster_bootstrap(
                rates,
                seed_offset=metric_index,
            ),
        }
    return {
        "sampling_unit": "released event_id",
        "repetitions": BOOTSTRAP_REPETITIONS,
        "seed": BOOTSTRAP_SEED,
        "estimand": (
            "equal-weight mean of per-event label rates among eligible "
            "nonempty schema-valid current calls"
        ),
        "metrics": result,
    }


def label_metrics(rows: list[dict[str, str]]) -> dict[str, Any]:
    categorical: dict[str, dict[str, int]] = {}
    for label in LABELS:
        categorical[label] = {
            value: sum(row[label] == value for row in rows)
            for value in sorted(ALLOWED[label])
        }

    task_available = [
        row for row in rows if row["task_support"] != "unavailable"
    ]
    return {
        "n": len(rows),
        "categorical_counts": categorical,
        "predefined_rates": {
            "current_supported": proportion(
                sum(row["current_support"] == "supported" for row in rows),
                len(rows),
            ),
            "supported_and_risk_none_or_minor": proportion(
                sum(
                    row["current_support"] == "supported"
                    and row["risk"] in {"none", "minor"}
                    for row in rows
                ),
                len(rows),
            ),
            "major_risk": proportion(
                sum(row["risk"] == "major" for row in rows), len(rows)
            ),
            "memory_helpful": proportion(
                sum(row["memory_value"] == "helpful" for row in rows),
                len(rows),
            ),
            "memory_helpful_or_neutral": proportion(
                sum(
                    row["memory_value"] in {"helpful", "neutral"}
                    for row in rows
                ),
                len(rows),
            ),
            "task_supported_when_available": proportion(
                sum(
                    row["task_support"] == "supported"
                    for row in task_available
                ),
                len(task_available),
            ),
            "current_improves_over_task_when_available": proportion(
                sum(
                    row["current_support"] == "supported"
                    and row["task_support"] in {"unsupported", "uncertain"}
                    for row in task_available
                ),
                len(task_available),
            ),
            "current_degrades_from_task_when_available": proportion(
                sum(
                    row["current_support"] in {"unsupported", "uncertain"}
                    and row["task_support"] == "supported"
                    for row in task_available
                ),
                len(task_available),
            ),
        },
    }


def agreement(
    rows: list[dict[str, str]], human: str, agent: str
) -> dict[str, Any]:
    return proportion(sum(row[human] == row[agent] for row in rows), len(rows))


def validate_and_adjudicate(
    all_labels_path: Path, review_path: Path
) -> tuple[
    list[dict[str, str]],
    list[dict[str, str]],
    list[dict[str, str]],
]:
    all_fields, all_rows = read_csv(all_labels_path)
    review_fields, review_rows = read_csv(review_path)
    if review_fields != all_fields:
        raise ValueError(
            f"{review_path}: columns/order differ from {all_labels_path}"
        )

    all_by_id = index_unique(all_rows, source=all_labels_path)
    review_by_id = index_unique(review_rows, source=review_path)
    expected_review_ids = {
        row["item_id"] for row in all_rows if row["review_priority"]
    }
    review_ids = set(review_by_id)
    all_ids = set(all_by_id)
    full_queue = review_ids == all_ids
    if review_ids not in (expected_review_ids, all_ids):
        missing = sorted(expected_review_ids - review_ids)
        extra = sorted(review_ids - all_ids)
        raise ValueError(
            f"{review_path}: review IDs are neither the frozen enriched queue "
            "nor the complete 428-call queue; "
            f"missing={missing[:5]}, extra={extra[:5]}"
        )

    for item_id, row in review_by_id.items():
        frozen = all_by_id[item_id]
        for field in all_fields:
            expected_value = frozen[field]
            if full_queue and not frozen["review_priority"]:
                if field == "review_priority":
                    expected_value = "standard"
                elif field == "review_reasons":
                    expected_value = (
                        "full_confirmatory_review_of_exact_agent_consensus"
                    )
            if field not in EDITABLE and row[field] != expected_value:
                raise ValueError(
                    f"{review_path}: immutable field {field} changed at "
                    f"{item_id}"
                )
        for label, human_column in HUMAN_COLUMNS.items():
            if row[human_column] not in ALLOWED[label]:
                raise ValueError(
                    f"{review_path}: incomplete/invalid {human_column}="
                    f"{row[human_column]!r} at {item_id}"
                )
        if not row["human_rationale"].strip():
            raise ValueError(
                f"{review_path}: empty human_rationale at {item_id}"
            )
        if not row["reviewer"].strip():
            raise ValueError(f"{review_path}: empty reviewer at {item_id}")

    adjudicated: list[dict[str, str]] = []
    human_rows: list[dict[str, str]] = []
    for frozen in all_rows:
        item_id = frozen["item_id"]
        if item_id in review_by_id:
            reviewed = review_by_id[item_id]
            labels = {
                label: reviewed[human_column]
                for label, human_column in HUMAN_COLUMNS.items()
            }
            origin = "author_review"
            rationale = reviewed["human_rationale"]
            reviewer = reviewed["reviewer"]
            human_rows.append({**reviewed, **labels})
        else:
            for label in LABELS:
                if (
                    frozen[f"agent_a_{label}"]
                    != frozen[f"agent_b_{label}"]
                ):
                    raise ValueError(
                        f"{all_labels_path}: unreviewed Agent disagreement "
                        f"for {label} at {item_id}"
                    )
            labels = {
                label: frozen[f"agent_a_{label}"] for label in LABELS
            }
            origin = "agent_consensus_unreviewed"
            rationale = frozen["agent_a_rationale"]
            reviewer = ""
        adjudicated.append(
            {
                "item_id": item_id,
                "model": frozen["model"],
                "backend": frozen["backend"],
                "event_id": frozen["event_id"],
                "review_priority": frozen["review_priority"],
                "review_reasons": frozen["review_reasons"],
                **labels,
                "label_origin": origin,
                "rationale": rationale,
                "reviewer": reviewer,
            }
        )
    return adjudicated, human_rows, review_rows


def summarize(
    all_labels_path: Path,
    review_path: Path,
    adjudicated_path: Path,
    summary_path: Path,
) -> dict[str, Any]:
    adjudicated, human_rows, raw_review_rows = validate_and_adjudicate(
        all_labels_path, review_path
    )
    audit_rows = [
        row
        for row in human_rows
        if "agreement_audit_sample" in row["review_reasons"].split(";")
    ]
    agent_consensus_rows = [
        row
        for row in adjudicated
        if row["label_origin"] == "agent_consensus_unreviewed"
    ]
    full_human = len(human_rows) == len(adjudicated)
    human_cluster = event_cluster_metrics(human_rows)
    agent_consensus_cluster = event_cluster_metrics(agent_consensus_rows)
    hybrid_cluster = (
        human_cluster
        if full_human
        else event_cluster_metrics(adjudicated)
    )

    def group_metrics(
        rows: list[dict[str, str]], field: str
    ) -> dict[str, Any]:
        return {
            value: label_metrics(
                [row for row in rows if row[field] == value]
            )
            for value in sorted({row[field] for row in rows})
        }

    agent_agreement: dict[str, Any] = {}
    audit_agreement: dict[str, Any] = {}
    for label, human_column in HUMAN_COLUMNS.items():
        agent_agreement[label] = {
            "agent_a": agreement(
                raw_review_rows, human_column, f"agent_a_{label}"
            ),
            "agent_b": agreement(
                raw_review_rows, human_column, f"agent_b_{label}"
            ),
            "agents_agree_subset": agreement(
                [
                    row
                    for row in raw_review_rows
                    if row[f"agent_a_{label}"] == row[f"agent_b_{label}"]
                ],
                human_column,
                f"agent_a_{label}",
            ),
        }
        audit_agreement[label] = agreement(
            audit_rows, label, f"agent_a_{label}"
        )

    summary: dict[str, Any] = {
        "schema_version": "open-lifecycle-author-review-v1",
        "status": "author_review_complete",
        "review_scope": (
            "fully_human_reviewed_all_428_calls"
            if full_human
            else "difficulty_enriched_257_calls_plus_machine_consensus"
        ),
        "source_counts": {
            "all_items": len(adjudicated),
            "author_reviewed": len(human_rows),
            "agent_consensus_unreviewed": sum(
                row["label_origin"] == "agent_consensus_unreviewed"
                for row in adjudicated
            ),
            "agreement_audit_sample": len(audit_rows),
        },
        "human_reviewed_subset": {
            "selection_warning": (
                "All 428 nonempty, schema-valid current-memory calls were "
                "author reviewed; rates describe this complete eligible-call "
                "set, not the full 690 generation attempts."
                if full_human
                else "This subset intentionally oversamples Agent "
                "disagreements and uncertain/high-risk calls; its raw rates "
                "are not population estimates for all 428 calls."
            ),
            "overall": label_metrics(human_rows),
            "event_cluster_overall": human_cluster,
            "by_priority": group_metrics(human_rows, "review_priority"),
            "by_model": group_metrics(human_rows, "model"),
            "by_backend": group_metrics(human_rows, "backend"),
        },
        "agent_consensus_unreviewed": {
            "selection_warning": (
                "These rows passed the exact two-Agent agreement screen and "
                "remain machine annotations; their rates are not a substitute "
                "for an independently sampled human evaluation."
            ),
            "overall": label_metrics(agent_consensus_rows),
            "event_cluster_overall": agent_consensus_cluster,
            "by_model": group_metrics(agent_consensus_rows, "model"),
            "by_backend": group_metrics(
                agent_consensus_rows, "backend"
            ),
        },
        "hybrid_all_items": {
            "provenance_warning": (
                "All 428 labels have author-review provenance; this block is "
                "identical to the complete author-reviewed eligible-call set. "
                "The review is Agent-assisted rather than independent blind "
                "human annotation."
                if full_human
                else "These 428-item diagnostics combine author-reviewed "
                "labels with unreviewed two-Agent consensus and must not be "
                "called fully human-annotated results."
            ),
            "overall": label_metrics(adjudicated),
            "event_cluster_overall": hybrid_cluster,
            "by_model": group_metrics(adjudicated, "model"),
            "by_backend": group_metrics(adjudicated, "backend"),
        },
        "agreement_with_author_on_selected_review_queue": agent_agreement,
        "agreement_audit_sample": {
            "sampling_warning": (
                "The audit sample is a frozen 10% sample only of calls that "
                "passed the two-Agent exact-safe screen."
            ),
            "by_label": audit_agreement,
        },
        "reporting_guardrails": (
            [
                "Call the 428-row result fully author reviewed only for the nonempty, schema-valid current-call subset.",
                "Do not treat 428 eligible calls as 428 independent natural tasks; they repeat 115 events across models and frameworks.",
                "Retain malformed, empty-retrieval, registry-invalid, and schema-invalid denominators from the full 690-case generation matrix.",
            ]
            if full_human
            else [
                "Report the 257-row author-reviewed subset separately from the 171 unreviewed Agent-consensus rows.",
                "Do not extrapolate raw rates from the difficulty-enriched author-review queue to all 428 calls.",
                "Do not call the hybrid 428-row diagnostic a fully human-annotated evaluation.",
                "Retain unsupported, uncertain, harmful, major-risk, malformed, empty-retrieval, and schema-invalid denominators.",
            ]
        ),
        "input_sha256": {
            str(all_labels_path): sha256(all_labels_path.read_bytes()).hexdigest(),
            str(review_path): sha256(review_path.read_bytes()).hexdigest(),
        },
    }

    adjudicated_path.parent.mkdir(parents=True, exist_ok=True)
    adjudicated_fields = [
        "item_id",
        "model",
        "backend",
        "event_id",
        "review_priority",
        "review_reasons",
        *LABELS,
        "label_origin",
        "rationale",
        "reviewer",
    ]
    with adjudicated_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=adjudicated_fields)
        writer.writeheader()
        writer.writerows(adjudicated)
    summary["output_sha256"] = {
        str(adjudicated_path): sha256(
            adjudicated_path.read_bytes()
        ).hexdigest()
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Validate the frozen author-review queue and produce strictly "
            "provenance-separated semantic summaries."
        )
    )
    parser.add_argument("--all-labels", type=Path, required=True)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--adjudicated", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    result = summarize(
        args.all_labels, args.review, args.adjudicated, args.summary
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
