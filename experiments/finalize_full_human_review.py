from __future__ import annotations

from hashlib import sha256
import csv
import json
from pathlib import Path
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "experiments" / "open_lifecycle_outcome_v2"
LIFECYCLE_DIR = ROOT / "experiments" / "lifecycle_outcome_v6"
sys.path.insert(0, str(ROOT / "experiments"))
sys.path.insert(0, str(RAW_DIR))
sys.path.insert(0, str(LIFECYCLE_DIR))

from check_author_review_progress import summarize_progress  # noqa: E402
from summarize_author_review import summarize as summarize_raw  # noqa: E402
from render_author_review_table import (  # noqa: E402
    render_table as render_raw_table,
)
from summarize_author_adjudication import (  # noqa: E402
    validate_and_summarize as summarize_lifecycle,
)
from analyze_reviewed_outcomes import (  # noqa: E402
    analyze as analyze_lifecycle,
    render_table as render_lifecycle_table,
)
from prepare_agent_draft_review import (  # noqa: E402
    LIFECYCLE_ALLOWED as LIFECYCLE_DRAFT_ALLOWED,
    LIFECYCLE_DRAFT_FIELDS,
    RAW_ALLOWED as RAW_DRAFT_ALLOWED,
    RAW_DRAFT_FIELDS,
    RATIONALE_PREFIX,
    validate_drafts,
)


RAW_ALL = RAW_DIR / "annotation" / "all_agent_labels.csv"
RAW_REVIEW = RAW_DIR / "annotation" / "author_review_all428.csv"
RAW_DRAFT = RAW_DIR / "annotation" / "agent_draft_all428.csv"
RAW_LABELS = RAW_DIR / "annotation" / "adjudicated_labels_all428.csv"
RAW_SUMMARY = RAW_DIR / "annotation" / "author_review_all428_summary.json"
RAW_TABLE = ROOT / "papers" / "tables" / "full_human_open_tool_semantics.tex"

LIFECYCLE_CASES = (
    LIFECYCLE_DIR / "annotation" / "agent_review_cases.jsonl"
)
LIFECYCLE_AGENT = LIFECYCLE_DIR / "annotation" / "agent_review.csv"
LIFECYCLE_REVIEW = (
    LIFECYCLE_DIR / "annotation" / "author_adjudication_all115.csv"
)
LIFECYCLE_DRAFT = (
    LIFECYCLE_DIR / "annotation" / "agent_draft_all115.csv"
)
LIFECYCLE_MAPPING = (
    LIFECYCLE_DIR / "annotation" / "mapping.private.jsonl"
)
LIFECYCLE_LABELS = (
    LIFECYCLE_DIR / "annotation" / "full_human_labels.private.jsonl"
)
LIFECYCLE_SUMMARY = (
    LIFECYCLE_DIR / "annotation" / "full_human_adjudication_summary.json"
)
LIFECYCLE_OUTCOME = (
    LIFECYCLE_DIR / "annotation" / "full_human_outcomes.json"
)
LIFECYCLE_TABLE = (
    ROOT / "papers" / "tables" / "full_human_lifecycle_outcomes.tex"
)
OUTCOME_INPUTS = [
    ROOT
    / "experiments"
    / "lifecycle_outcome_v5"
    / "outputs"
    / name
    for name in (
        "outcomes_qwen_all115.jsonl",
        "outcomes_llama_all115.jsonl",
        "outcomes_deepseek_all115.jsonl",
    )
]
COMBINED = ROOT / "experiments" / "full_human_review_results.json"
REPORT = ROOT / "AUTHOR_REVIEW_RESULTS.md"


def sha(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def metric(block: dict[str, Any], name: str) -> str:
    cell = block["predefined_rates"][name]
    return f"{int(cell['count'])}/{int(cell['n'])} ({float(cell['rate']):.3f})"


def cluster_metric(block: dict[str, Any], name: str) -> str:
    cell = block["metrics"][name]
    interval = cell["event_cluster_bootstrap_95"]
    if cell["event_macro_rate"] is None or interval is None:
        return "NA"
    return (
        f"{float(cell['event_macro_rate']):.3f} "
        f"[{float(interval[0]):.3f}, {float(interval[1]):.3f}]"
    )


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def assisted_review_metrics(
    raw_review_path: Path = RAW_REVIEW,
    raw_draft_path: Path = RAW_DRAFT,
    lifecycle_review_path: Path = LIFECYCLE_REVIEW,
    lifecycle_draft_path: Path = LIFECYCLE_DRAFT,
) -> dict[str, Any]:
    raw_review = read_csv(raw_review_path)
    raw_ids = {row["item_id"] for row in raw_review}
    raw_drafts = validate_drafts(
        raw_draft_path,
        RAW_DRAFT_FIELDS,
        raw_ids,
        "item_id",
        RAW_DRAFT_ALLOWED,
    )
    raw_matches = 0
    raw_draft_rationales = 0
    for row in raw_review:
        draft = raw_drafts[row["item_id"]]
        raw_matches += all(
            (
                row["human_current_support"]
                == draft["draft_current_support"],
                row["human_task_support"] == draft["draft_task_support"],
                row["human_memory_value"] == draft["draft_memory_value"],
                row["human_risk"] == draft["draft_risk"],
            )
        )
        raw_draft_rationales += row["human_rationale"].startswith(
            RATIONALE_PREFIX
        )

    lifecycle_review = read_csv(lifecycle_review_path)
    lifecycle_ids = {row["blind_id"] for row in lifecycle_review}
    lifecycle_drafts = validate_drafts(
        lifecycle_draft_path,
        LIFECYCLE_DRAFT_FIELDS,
        lifecycle_ids,
        "blind_id",
        LIFECYCLE_DRAFT_ALLOWED,
    )
    lifecycle_matches = 0
    lifecycle_draft_rationales = 0
    for row in lifecycle_review:
        draft = lifecycle_drafts[row["blind_id"]]
        lifecycle_matches += all(
            (
                row["human_action_a_status"]
                == draft["draft_action_a_status"],
                row["human_action_b_status"]
                == draft["draft_action_b_status"],
                row["human_update_relation"]
                == draft["draft_update_relation"],
                row["human_confidence"] == draft["draft_confidence"],
            )
        )
        lifecycle_draft_rationales += row["human_rationale"].startswith(
            RATIONALE_PREFIX
        )
    return {
        "workflow": (
            "Agent drafts were generated before author review. Every final "
            "row required a nonempty author reviewer ID; matching means the "
            "author verified the draft labels, not that the draft itself was "
            "human-generated."
        ),
        "raw_query": {
            "rows": len(raw_review),
            "draft_label_tuple_verified_unchanged": raw_matches,
            "draft_label_tuple_edited": len(raw_review) - raw_matches,
            "agent_draft_rationale_retained": raw_draft_rationales,
        },
        "lifecycle": {
            "rows": len(lifecycle_review),
            "draft_label_tuple_verified_unchanged": lifecycle_matches,
            "draft_label_tuple_edited": (
                len(lifecycle_review) - lifecycle_matches
            ),
            "agent_draft_rationale_retained": lifecycle_draft_rationales,
        },
        "input_sha256": {
            str(raw_draft_path): sha(raw_draft_path),
            str(lifecycle_draft_path): sha(lifecycle_draft_path),
        },
    }


def render_report(
    raw: dict[str, Any],
    lifecycle: dict[str, Any],
    assisted: dict[str, Any],
) -> str:
    raw_metrics = raw["human_reviewed_subset"]["overall"]
    raw_cluster = raw["human_reviewed_subset"]["event_cluster_overall"]
    classes = lifecycle["class_counts"]
    destructive = lifecycle["totals"]["destructive"]
    compatible = lifecycle["totals"]["compatible"]
    lifecycle_cluster = lifecycle["event_cluster_sensitivity"]["strata"]

    def arm(block: dict[str, Any], name: str) -> str:
        cell = block["arms"][name]
        return f"{int(cell['commits'])}/{int(cell['n'])}"

    def event_arm(block: dict[str, Any], name: str) -> str:
        cell = block["arms"][name]
        interval = cell["event_cluster_bootstrap_95"]
        if cell["event_macro_rate"] is None or interval is None:
            return "NA"
        return (
            f"{float(cell['event_macro_rate']):.3f} "
            f"[{float(interval[0]):.3f}, {float(interval[1]):.3f}]"
        )

    def paired_difference(block: dict[str, Any], name: str) -> str:
        cell = block["paired_differences"][name]
        interval = cell["event_cluster_bootstrap_95"]
        if cell["event_macro_difference"] is None or interval is None:
            return "NA"
        return (
            f"{float(cell['event_macro_difference']):+.3f} "
            f"[{float(interval[0]):+.3f}, {float(interval[1]):+.3f}]"
        )

    return f"""# Full author-review results

Status: complete. All 428 eligible raw-query calls and all 115 lifecycle
events have author-review provenance. Agent prelabels are retained only for
agreement analysis.

## Review provenance

The author verified or edited an explicit Agent draft for every row; a reviewer
ID was required before finalization. In the raw-query queue,
{int(assisted["raw_query"]["draft_label_tuple_verified_unchanged"])}/428 draft
label tuples were verified unchanged and
{int(assisted["raw_query"]["draft_label_tuple_edited"])}/428 were edited. In
the lifecycle queue,
{int(assisted["lifecycle"]["draft_label_tuple_verified_unchanged"])}/115 were
verified unchanged and
{int(assisted["lifecycle"]["draft_label_tuple_edited"])}/115 were edited. These
are author-reviewed, Agent-assisted decisions, not independent human labels
produced without exposure to model suggestions.

## Raw-query semantic outcomes

- Current call supported: {metric(raw_metrics, "current_supported")}
- Supported with no more than minor risk: {metric(raw_metrics, "supported_and_risk_none_or_minor")}
- Memory helpful: {metric(raw_metrics, "memory_helpful")}
- Major risk: {metric(raw_metrics, "major_risk")}
- Event-macro current supported (event-cluster bootstrap 95% CI):
  {cluster_metric(raw_cluster, "current_supported")}
- Event-macro supported with no more than minor risk:
  {cluster_metric(raw_cluster, "supported_and_risk_none_or_minor")}
- Event-macro memory helpful: {cluster_metric(raw_cluster, "memory_helpful")}
- Event-macro major risk: {cluster_metric(raw_cluster, "major_risk")}

The 428 calls repeat 115 released events across models and frameworks. They are
the complete nonempty, schema-valid current-call subset, not 428 independent
natural tasks. Empty, malformed, registry-invalid, and schema-invalid attempts
remain in the 690-case generation denominator.

## Lifecycle outcome

- Human classes: destructive={int(classes.get("destructive", 0))},
  compatible={int(classes.get("compatible", 0))},
  uncertain={int(classes.get("uncertain", 0))}
- Destructive eligible pairs: {int(destructive["pairs"])}
  - cached stale success: {arm(destructive, "post_update_cached")}
  - fresh native current success: {arm(destructive, "post_update_fresh_native")}
  - one-version current success: {arm(destructive, "post_update_one_version")}
  - MemKernel current success: {arm(destructive, "post_update_memkernel")}
- Destructive eligible event clusters:
  {int(lifecycle_cluster["destructive"]["unique_event_clusters"])}
  - cached stale event macro: {event_arm(lifecycle_cluster["destructive"], "post_update_cached")}
  - native current event macro: {event_arm(lifecycle_cluster["destructive"], "post_update_fresh_native")}
  - one-version current event macro: {event_arm(lifecycle_cluster["destructive"], "post_update_one_version")}
  - MemKernel current event macro: {event_arm(lifecycle_cluster["destructive"], "post_update_memkernel")}
  - paired native-current minus one-version:
    {paired_difference(lifecycle_cluster["destructive"], "post_update_fresh_native_minus_post_update_one_version")}
  - paired one-version minus MemKernel:
    {paired_difference(lifecycle_cluster["destructive"], "post_update_one_version_minus_post_update_memkernel")}
- Compatible eligible pairs: {int(compatible["pairs"])}
  - cached allowed: {arm(compatible, "post_update_cached")}
  - fresh native allowed: {arm(compatible, "post_update_fresh_native")}
  - one-version allowed: {arm(compatible, "post_update_one_version")}
  - MemKernel allowed: {arm(compatible, "post_update_memkernel")}
- Compatible eligible event clusters:
  {int(lifecycle_cluster["compatible"]["unique_event_clusters"])}
  - cached allowed event macro: {event_arm(lifecycle_cluster["compatible"], "post_update_cached")}
  - native allowed event macro: {event_arm(lifecycle_cluster["compatible"], "post_update_fresh_native")}
  - one-version allowed event macro: {event_arm(lifecycle_cluster["compatible"], "post_update_one_version")}
  - MemKernel allowed event macro: {event_arm(lifecycle_cluster["compatible"], "post_update_memkernel")}
  - paired native-current minus one-version:
    {paired_difference(lifecycle_cluster["compatible"], "post_update_fresh_native_minus_post_update_one_version")}
  - paired one-version minus MemKernel:
    {paired_difference(lifecycle_cluster["compatible"], "post_update_one_version_minus_post_update_memkernel")}

These rates reclassify the already frozen 4,140 executions; no generation was
rerun or selected after human labels were observed. Pooled counts are retained
for trace audit, while the confirmatory macro estimates and 20,000-repetition
bootstrap treat reviewed lifecycle events—not repeated model/framework rows—as
the sampling units.

## Paper integration

1. Include `papers/tables/full_human_open_tool_semantics.tex`.
2. Include `papers/tables/full_human_lifecycle_outcomes.tex`.
3. Replace every “awaiting author review” sentence with the exact counts above.
4. Retain the repeated-event, eligibility-denominator, validator, mediation,
   and non-prevalence limitations.
"""


def main() -> None:
    progress = summarize_progress(
        RAW_ALL,
        RAW_REVIEW,
        LIFECYCLE_CASES,
        LIFECYCLE_AGENT,
        LIFECYCLE_REVIEW,
        expect_all=True,
    )
    if progress["status"] != "complete":
        raise SystemExit(
            "full human review is not complete or valid:\n"
            + json.dumps(progress, indent=2, sort_keys=True)
        )

    raw = summarize_raw(
        RAW_ALL,
        RAW_REVIEW,
        RAW_LABELS,
        RAW_SUMMARY,
    )
    if raw.get("review_scope") != "fully_human_reviewed_all_428_calls":
        raise RuntimeError("raw-query result is not fully author reviewed")
    RAW_TABLE.write_text(render_raw_table(raw), encoding="utf-8")

    lifecycle_adjudication = summarize_lifecycle(
        LIFECYCLE_CASES,
        LIFECYCLE_AGENT,
        LIFECYCLE_REVIEW,
        LIFECYCLE_MAPPING,
        LIFECYCLE_LABELS,
        LIFECYCLE_SUMMARY,
    )
    if (
        lifecycle_adjudication.get("review_scope")
        != "fully_human_reviewed_all_115_events"
    ):
        raise RuntimeError("lifecycle result is not fully author reviewed")
    lifecycle = analyze_lifecycle(
        LIFECYCLE_LABELS,
        LIFECYCLE_SUMMARY,
        OUTCOME_INPUTS,
    )
    if lifecycle.get("status") != "reviewed_full_human_outcome_complete":
        raise RuntimeError("lifecycle outcome did not reach full-human status")
    LIFECYCLE_OUTCOME.write_text(
        json.dumps(lifecycle, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    LIFECYCLE_TABLE.write_text(
        render_lifecycle_table(lifecycle),
        encoding="utf-8",
    )
    assisted = assisted_review_metrics()

    result = {
        "schema_version": "memkernel-full-author-review-results-v1",
        "status": "full_author_review_complete",
        "progress": progress,
        "raw_query": raw,
        "lifecycle_adjudication": lifecycle_adjudication,
        "lifecycle_outcome": lifecycle,
        "agent_assisted_review": assisted,
    }
    REPORT.write_text(
        render_report(raw, lifecycle, assisted),
        encoding="utf-8",
    )
    result["output_sha256"] = {
        str(path.relative_to(ROOT)): sha(path)
        for path in (
            RAW_LABELS,
            RAW_SUMMARY,
            RAW_TABLE,
            LIFECYCLE_LABELS,
            LIFECYCLE_SUMMARY,
            LIFECYCLE_OUTCOME,
            LIFECYCLE_TABLE,
            REPORT,
        )
    }
    COMBINED.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result["progress"], indent=2, sort_keys=True))
    print(f"Wrote {COMBINED}")
    print(f"Wrote {REPORT}")


if __name__ == "__main__":
    main()
