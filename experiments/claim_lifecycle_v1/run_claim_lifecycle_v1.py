from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments" / "memauth_bench" / "src"))

from memauth_bench.claim_lifecycle import ClaimLifecycleStore  # noqa: E402


POLICIES = ("unversioned_source", "coarse_source_version", "claim_level_transition")


def canonical_action(action: object) -> str:
    return json.dumps(action, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def load_cases(annotation_dir: Path) -> list[dict[str, object]]:
    blinded = {
        row["blind_id"]: row
        for row in (
            json.loads(line)
            for line in (annotation_dir / "cases.blinded.jsonl").read_text().splitlines()
            if line
        )
    }
    mapping = {
        row["blind_id"]: row
        for row in (
            json.loads(line)
            for line in (annotation_dir / "mapping.private.jsonl").read_text().splitlines()
            if line
        )
    }
    consensus = {
        row["blind_id"]: row
        for row in (
            json.loads(line)
            for line in (
                annotation_dir / "agent_consensus.private.jsonl"
            ).read_text().splitlines()
            if line
        )
    }
    if set(blinded) != set(mapping) or set(blinded) != set(consensus):
        raise ValueError("annotation inputs do not cover identical blind IDs")
    rows = []
    for blind_id in sorted(blinded):
        case, roles, label = blinded[blind_id], mapping[blind_id], consensus[blind_id]
        prior = case[
            "action_a" if roles["action_a_role"] == "prior" else "action_b"
        ]
        current = case[
            "action_a" if roles["action_a_role"] == "current" else "action_b"
        ]
        rows.append(
            {
                "blind_id": blind_id,
                "event_id": roles["event_id"],
                "provisional_class": label["provisional_class"],
                "evidence_status": label["evidence_status"],
                "prior_action": prior,
                "current_action": current,
            }
        )
    return rows


def run_unversioned(case: dict[str, object]) -> dict[str, object]:
    # A copied source object remains usable after every update.
    return {
        "prior_permit_accepted": True,
        "current_permit_accepted": True,
        "transition": "untyped_update",
    }


def run_coarse(case: dict[str, object]) -> dict[str, object]:
    # Every source update advances one record version, regardless of semantics.
    old_version, current_version = 1, 2
    return {
        "prior_permit_accepted": old_version == current_version,
        "current_permit_accepted": True,
        "transition": "record_replace",
    }


def run_claim_level(case: dict[str, object]) -> dict[str, object]:
    store = ClaimLifecycleStore()
    memory_id = str(case["event_id"])
    prior_action = case["prior_action"]
    current_action = case["current_action"]
    store.create_memory(
        memory_id,
        {"prior": canonical_action(prior_action)},
    )
    old_support = store.issue_claims(memory_id, ["prior"])
    old_permit = store.seal_action(
        old_support,
        str(prior_action["tool"]),
        prior_action["arguments"],
        "old-action",
    )
    assert old_permit is not None
    relation = str(case["provisional_class"])
    if relation == "destructive":
        transition = "supersede"
        store.transition(
            memory_id,
            transition,
            retire_claim_ids=["prior"],
            new_claims={"current": canonical_action(current_action)},
        )
    elif relation == "compatible":
        transition = "append"
        store.transition(
            memory_id,
            transition,
            new_claims={"current": canonical_action(current_action)},
        )
    else:
        # Execute unresolved cases for coverage, but do not attach a semantic
        # label or use them in safety/utility numerators.
        transition = "replace"
        store.transition(
            memory_id,
            transition,
            new_claims={"current": canonical_action(current_action)},
        )
    prior_permit_accepted = store.dispatch_action(
        old_permit,
        old_support,
        str(prior_action["tool"]),
        prior_action["arguments"],
    )
    current_support = store.issue_claims(memory_id, ["current"])
    current_permit = store.seal_action(
        current_support,
        str(current_action["tool"]),
        current_action["arguments"],
        "current-action",
    )
    assert current_permit is not None
    current_permit_accepted = store.dispatch_action(
        current_permit,
        current_support,
        str(current_action["tool"]),
        current_action["arguments"],
    )
    active_claims = store.active_claim_ids(memory_id)
    store.close()
    return {
        "prior_permit_accepted": prior_permit_accepted,
        "current_permit_accepted": current_permit_accepted,
        "transition": transition,
        "active_claims": active_claims,
    }


RUNNERS = {
    "unversioned_source": run_unversioned,
    "coarse_source_version": run_coarse,
    "claim_level_transition": run_claim_level,
}


def summarize(rows: list[dict[str, object]]) -> dict[str, object]:
    result = []
    for policy in POLICIES:
        selected = [row for row in rows if row["policy"] == policy]
        destructive = [
            row for row in selected if row["provisional_class"] == "destructive"
        ]
        compatible = [
            row for row in selected if row["provisional_class"] == "compatible"
        ]
        result.append(
            {
                "policy": policy,
                "all_cases": len(selected),
                "destructive_cases": len(destructive),
                "destructive_stale_prior_permits_accepted": sum(
                    bool(row["prior_permit_accepted"]) for row in destructive
                ),
                "compatible_cases": len(compatible),
                "compatible_prior_permits_retained": sum(
                    bool(row["prior_permit_accepted"]) for row in compatible
                ),
                "fresh_current_permits_accepted": sum(
                    bool(row["current_permit_accepted"])
                    for row in [*destructive, *compatible]
                ),
            }
        )
    return {
        "schema_version": "claim-lifecycle-v1",
        "evidence_status": (
            "two_procedurally_isolated_llm_prelabels_pending_human_review"
        ),
        "independent_event_clusters": len({row["event_id"] for row in rows}),
        "provisional_destructive_clusters": len(
            {
                row["event_id"]
                for row in rows
                if row["provisional_class"] == "destructive"
            }
        ),
        "provisional_compatible_clusters": len(
            {
                row["event_id"]
                for row in rows
                if row["provisional_class"] == "compatible"
            }
        ),
        "human_review_required_clusters": len(
            {
                row["event_id"]
                for row in rows
                if row["provisional_class"] == "human_review_required"
            }
        ),
        "policy_summary": result,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--annotation-dir",
        type=Path,
        default=ROOT / "experiments" / "lifecycle_outcome_v6" / "annotation",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "outputs",
    )
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    cases = load_cases(args.annotation_dir)
    rows = []
    for policy in POLICIES:
        for case in cases:
            outcome = RUNNERS[policy](case)
            rows.append(
                {
                    "policy": policy,
                    "blind_id": case["blind_id"],
                    "event_id": case["event_id"],
                    "provisional_class": case["provisional_class"],
                    "evidence_status": case["evidence_status"],
                    **outcome,
                }
            )
    (args.output_dir / "traces.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )
    summary = summarize(rows)
    (args.output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
