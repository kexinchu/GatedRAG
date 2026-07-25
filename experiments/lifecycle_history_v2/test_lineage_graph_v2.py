from run_lineage_graph_v2 import run


def test_lineage_graph_endpoints_and_collateral() -> None:
    result = run(5, 11)
    perfect = [
        cell
        for cell in result["cells"]
        if cell["edge_recall_target"] == 1.0 and cell["spurious_rate_target"] == 0.0
    ]
    absent = [
        cell
        for cell in result["cells"]
        if cell["edge_recall_target"] == 0.0 and cell["spurious_rate_target"] == 0.0
    ]
    assert all(cell["closure_recall"] == 1.0 for cell in perfect)
    assert all(cell["closure_recall"] == 0.0 for cell in absent)
    assert all(cell["collateral_revocations"] == 0 for cell in perfect + absent)


def test_lineage_semantics_are_explicit() -> None:
    result = run(1, 12)
    assert "OR/threshold support is not implemented" in result["semantics"]
