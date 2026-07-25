from pathlib import Path

from run_mediation_paths_v2 import run


def test_real_transport_paths_preserve_grants_and_mediation(tmp_path: Path) -> None:
    result = run(1)
    assert result["all_mediated_correct"]
    assert all(cell["mediated_stale_dispatches"] == 0 for cell in result["cells"])
    assert all(cell["mediated_valid_rejects"] == 0 for cell in result["cells"])
    assert all(cell["grant_roundtrip_failures"] == 0 for cell in result["cells"])


def test_bypass_controls_are_falsifying() -> None:
    result = run(2)
    assert all(cell["bypass_stale_dispatches"] == 2 for cell in result["cells"])
