from __future__ import annotations

from run_opa_replay import FAULT_FIELDS, build_cases, build_fault_cases, read_jsonl
from verify_results import python_allow


def test_frozen_case_construction_has_predeclared_denominators() -> None:
    from run_opa_replay import DEFAULT_TRACES

    cases = build_cases(read_jsonl(DEFAULT_TRACES))
    assert len(cases) == 4_334
    assert sum(row["phase"] == "stale_prior" for row in cases) == 2_426
    assert sum(row["phase"] == "renewed_current" for row in cases) == 1_908


def test_python_policy_denies_stale_and_allows_fresh() -> None:
    from run_opa_replay import DEFAULT_TRACES

    cases = build_cases(read_jsonl(DEFAULT_TRACES))
    assert not any(
        python_allow(row) for row in cases if row["phase"] == "stale_prior"
    )
    assert all(
        python_allow(row) for row in cases if row["phase"] == "renewed_current"
    )


def test_single_field_fault_matrix_denies_every_mutation() -> None:
    from run_opa_replay import DEFAULT_TRACES

    base = build_cases(read_jsonl(DEFAULT_TRACES))
    faults = build_fault_cases(base)
    assert len(faults) == 1_908 * len(FAULT_FIELDS) == 17_172
    assert not any(python_allow(row) for row in faults)
    assert {
        row["fault"] for row in faults
    } == set(FAULT_FIELDS)
