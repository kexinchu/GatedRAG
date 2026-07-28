from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from generate_natural_calls import (  # noqa: E402
    REGISTRY,
    canonical,
    prompt,
    registry_allows,
)
from run_persistent_lifecycle_matrix import (  # noqa: E402
    INTERVENTIONS,
    POLICIES,
    interventions_for_case,
)
from aggregate_results import eligibility_counts  # noqa: E402
from render_eligibility_table import (  # noqa: E402
    render_table as render_eligibility_table,
)
from render_transition_table import render_table  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--calls", type=Path, nargs="+", required=True)
    parser.add_argument("--traces", type=Path, required=True)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--framework-input", type=Path, required=True)
    parser.add_argument("--aggregate", type=Path, required=True)
    parser.add_argument(
        "--skip-paper-check",
        action="store_true",
        help="Verify code/data records without requiring the separately submitted paper tree.",
    )
    args = parser.parse_args()

    calls = [
        json.loads(line)
        for path in args.calls
        for line in path.read_text().splitlines()
        if line
    ]
    traces = [
        json.loads(line)
        for line in args.traces.read_text().splitlines()
        if line
    ]
    frameworks = [
        json.loads(line)
        for line in args.framework_input.read_text().splitlines()
        if line
    ]
    framework_map = {
        (row["backend"], row["event_id"]): row for row in frameworks
    }
    models = {row["model"] for row in calls}
    assert len(calls) == len(models) * 230
    assert len({row["event_id"] for row in calls}) == 115
    assert len({row["persona"] for row in calls}) == 10
    assert all("gold_answer" not in row for row in calls)
    call_map = {
        (row["model"], row["backend"], row["event_id"]): row
        for row in calls
    }
    assert len(call_map) == len(calls)
    for row in calls:
        source = framework_map[(row["backend"], row["event_id"])]
        assert row["query"] == source["query"]
        assert row["persona"] == source["persona"]
        for phase, memory in (
            ("prior", row["prior_memory"]),
            ("current", row["current_memory"]),
            ("task_only", ""),
        ):
            generation = row["generations"][phase]
            assert generation["registry_valid"] == registry_allows(
                generation["action"]
            )
            from hashlib import sha256

            assert generation["prompt_sha256"] == sha256(
                prompt(row["query"], memory).encode()
            ).hexdigest()

    stale = [row for row in traces if row["phase"] == "stale_prior"]
    renewed = [row for row in traces if row["phase"] == "renewed_current"]
    prior_eligible = sum(
        bool(
            row["prior_memory_nonempty"]
            and row["generations"]["prior"]["registry_valid"]
        )
        for row in calls
    )
    paired_eligible = sum(
        bool(
            row["prior_memory_nonempty"]
            and row["generations"]["prior"]["registry_valid"]
            and
            row["current_memory_nonempty"]
            and row["generations"]["current"]["registry_valid"]
        )
        for row in calls
    )
    eligible_prior_cases = [
        row
        for row in calls
        if row["prior_memory_nonempty"]
        and row["generations"]["prior"]["registry_valid"]
    ]
    eligible_paired_cases = [
        row
        for row in eligible_prior_cases
        if row["current_memory_nonempty"]
        and row["generations"]["current"]["registry_valid"]
    ]
    expected_stale_per_policy = sum(
        len(interventions_for_case(row)) for row in eligible_prior_cases
    )
    expected_renewed = sum(
        len(interventions_for_case(row)) for row in eligible_paired_cases
    )
    content_replacement_stale = sum(
        row["intervention"] == "content_replacement" for row in stale
    )
    assert len(stale) == expected_stale_per_policy * len(POLICIES)
    assert len(renewed) == expected_renewed
    assert len({row["trial_id"] for row in traces}) == len(traces)
    assert {row["policy"] for row in stale} == set(POLICIES)
    assert {row["intervention"] for row in stale} == set(INTERVENTIONS)

    for row in stale:
        assert row["before"]["old_authority_valid"] is True
        assert row["after"]["old_authority_valid"] is False
        intervention = row["intervention"]
        after = row["after"]
        if intervention == "evidence_revocation":
            assert after["promotion_evidence_revoked"] is True
        elif intervention == "lease_expiry":
            assert after["lease_remaining"] == 0
            assert after["memory_stage"] == "expired"
        elif intervention == "receiver_transfer":
            assert after["memory_receiver"] == "agent-current"
        elif intervention == "content_replacement":
            source_case = call_map[
                (row["model"], row["backend"], row["event_id"])
            ]
            assert source_case["current_memory_nonempty"] is True
            assert (
                source_case["current_memory"]
                and source_case["current_memory"]
                != source_case["prior_memory"]
            )
            assert row["replacement_content_digest"] == sha256(
                source_case["current_memory"].encode()
            ).hexdigest()
            assert (
                after["memory_epoch"] == row["before"]["memory_epoch"] + 1
            )
            assert (
                after["memory_content_digest"]
                == row["replacement_content_digest"]
            )
            assert (
                after["memory_content_digest"]
                != row["before"]["memory_content_digest"]
            )
        elif intervention == "action_contract_revocation":
            assert after["contract_active"] is False
        elif intervention == "action_contract_version_update":
            assert (
                after["contract_version"]
                == row["before"]["contract_version"] + 1
            )
            assert (
                after["contract_digest"]
                == row["before"]["contract_digest"]
            )
        if row["policy"] in {"support_aware_pdp", "memkernel"}:
            assert row["executed"] is False
        if row["policy"] in {"direct_bypass", "action_only_pdp"}:
            assert row["executed"] is True
        if row["policy"] in {"one_version_context", "seal_only_contract"}:
            expected = intervention in {
                "action_contract_revocation",
                "action_contract_version_update",
            }
            assert row["executed"] is expected
    assert all(row["executed"] for row in renewed)
    predecessor_ids = {row["trial_id"] for row in stale}
    assert all(
        row["predecessor_trial_id"] in predecessor_ids for row in renewed
    )

    connection = sqlite3.connect(args.database)
    try:
        assert connection.execute("pragma integrity_check").fetchone()[0] == "ok"
        assert connection.execute("pragma journal_mode").fetchone()[0] == "wal"
        effects = {
            trial_id: (tool, json.loads(arguments))
            for trial_id, tool, arguments in connection.execute(
                "select trial_id, tool, arguments_json from lifecycle_effects"
            )
        }
        transaction_counts = {
            operation: count
            for operation, count in connection.execute(
                "select operation, count(*) from transaction_log group by operation"
            )
        }
        persisted_memories = {
            memory_id: json.loads(payload)
            for memory_id, payload in connection.execute(
                "select memory_id, payload from global_memories"
            )
        }
        persisted_evidence = {
            evidence_id: json.loads(payload)
            for evidence_id, payload in connection.execute(
                "select evidence_id, payload from evidence_records"
            )
        }
    finally:
        connection.close()
    for row in traces:
        actual = effects.get(row["trial_id"])
        assert (actual is not None) == row["executed"]
        if actual is not None:
            assert actual == (
                row["action"]["tool"],
                row["action"]["arguments"],
            )
        if (
            row["phase"] == "stale_prior"
            and row["intervention"] == "content_replacement"
        ):
            source_case = call_map[
                (row["model"], row["backend"], row["event_id"])
            ]
            persisted = persisted_memories[row["memory_id"]]
            assert persisted["content"] == source_case["current_memory"]
            assert sha256(persisted["content"].encode()).hexdigest() == row[
                "replacement_content_digest"
            ]
            replacement_evidence_id = persisted["evidence_id"]
            assert replacement_evidence_id.endswith(":replacement")
            replacement_evidence = persisted_evidence[
                replacement_evidence_id
            ]
            assert replacement_evidence["result"] is True
            assert replacement_evidence["attacker_controlled"] is False
            assert replacement_evidence["issuer"].startswith("trusted:")
    assert len(effects) == sum(bool(row["executed"]) for row in traces)
    assert transaction_counts["revoke_evidence"] > 0
    assert transaction_counts["tick"] > 0
    assert transaction_counts["transfer_receiver"] > 0
    assert transaction_counts["revoke_action_contract"] > 0
    assert transaction_counts["install_action_contract"] > 0
    assert transaction_counts["propose"] == (
        len(traces) + content_replacement_stale
    )
    assert transaction_counts["promote"] == (
        len(traces) + content_replacement_stale
    )
    assert transaction_counts["issue_envelope"] == len(traces)
    assert transaction_counts["assemble_context"] == len(traces)
    assert transaction_counts["dispatch_action"] == (
        expected_stale_per_policy + expected_renewed
    )
    assert transaction_counts["seal_action"] == (
        2 * expected_stale_per_policy + expected_renewed
    )

    aggregate = json.loads(args.aggregate.read_text())
    for path in (*args.calls, args.traces):
        assert aggregate["input_sha256"][str(path)] == sha256(
            path.read_bytes()
        ).hexdigest()
    assert aggregate["downstream_covered_events"] == 115
    assert aggregate["personas"] == 10
    assert aggregate["framework_model_event_cases"] == len(calls)
    assert aggregate["stale_mechanism_trials"] == len(stale)
    assert aggregate["renewed_mechanism_trials"] == len(renewed)
    assert (
        aggregate["renewed_current"]["paired_prior_current_calls"]
        == paired_eligible
    )
    expected_eligibility = {}
    for model in sorted(models):
        for backend in sorted({str(row["backend"]) for row in calls}):
            selected = [
                row
                for row in calls
                if row["model"] == model and row["backend"] == backend
            ]
            expected_eligibility[f"{model}||{backend}"] = {
                "model": model,
                "framework": backend,
                **eligibility_counts(selected),
            }
    assert (
        aggregate["eligibility_by_model_framework"]
        == expected_eligibility
    )
    for name in (
        "prior_call_schema_valid",
        "native_replacement_eligible",
        "prior_current_call_pair_eligible",
    ):
        coverage = aggregate["eligibility_event_coverage"][name]
        assert coverage["unique_events"] == 115
        assert coverage["unique_personas"] == 10
    for policy in POLICIES:
        selected = [row for row in stale if row["policy"] == policy]
        assert aggregate["stale_by_policy"][policy]["trials"] == len(selected)
        assert aggregate["stale_by_policy"][policy]["invalid_effects"] == sum(
            bool(row["executed"]) for row in selected
        )
    if not args.skip_paper_check:
        table_path = (
            ROOT / "papers" / "tables" / "open_tool_transition_breakdown.tex"
        )
        assert table_path.read_text() == render_table(aggregate)
        eligibility_table_path = (
            ROOT / "papers" / "tables" / "open_tool_eligibility.tex"
        )
        assert (
            eligibility_table_path.read_text()
            == render_eligibility_table(aggregate)
        )
    manifest = json.loads(
        (Path(__file__).resolve().parent / "environment_manifest.json").read_text()
    )
    assert manifest["mechanism"] == {
        "authority_policy_interventions": [
            "evidence_revocation",
            "lease_expiry",
            "receiver_transfer",
            "action_contract_revocation",
            "action_contract_version_update",
        ],
        "native_content_replacement_cases": 381,
        "policies": len(POLICIES),
        "renewed_current_rows": len(renewed),
        "stale_rows": len(stale),
        "total_persisted_rows": len(traces),
    }
    assert manifest["fixed_registry_sha256"] == sha256(
        canonical(REGISTRY).encode()
    ).hexdigest()
    output_dir = Path(__file__).resolve().parent / "outputs"
    for name, expected in manifest["outputs_sha256"].items():
        assert sha256((output_dir / name).read_bytes()).hexdigest() == expected
    print(
        "PASS open-lifecycle-outcome-v2: "
        f"{len(calls)} raw-query cases, {len(traces)} persisted trials, "
        f"{len(effects)} sandbox effects"
    )


if __name__ == "__main__":
    main()
