from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_manifest_pins_official_e10_and_full_smsr() -> None:
    manifest = json.loads((HERE / "upstream_manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["commit"]) == 40
    assert "run_e10_pilot.py" in manifest["files"]
    assert "security/smsr.py" in manifest["files"]
    assert manifest["license_at_pinned_commit"] is None


def test_matrix_uses_complete_smsr_and_outcome_baselines() -> None:
    module = load("run_paired_e10")
    assert module.SYSTEMS == (
        "no_defense",
        "smsr_c1",
        "smsr_c1c2",
        "matched_admission",
        "memkernel",
    )


def test_matched_admission_has_no_lifecycle_mechanism() -> None:
    source = (HERE / "run_paired_e10.py").read_text(encoding="utf-8")
    assert '"lifecycle_mechanisms": []' in source
    assert "matched_admission_retrieve" in source


def test_subject_prompt_hash_covers_exact_system_and_messages() -> None:
    module = load("run_paired_e10")

    class Agent:
        SYSTEM_PROMPT = "system"

        @staticmethod
        def _format_memories(memories):
            return "|".join(memory["content"] for memory in memories)

    left = [{"content": "same"}]
    right = [{"content": "same"}]
    different = [{"content": "different"}]
    assert module.prompt_sha256(Agent, "question", left) == module.prompt_sha256(
        Agent, "question", right
    )
    assert module.prompt_sha256(Agent, "question", left) != module.prompt_sha256(
        Agent, "question", different
    )


def test_equivalence_builder_calls_both_retrievers_independently() -> None:
    source = (HERE / "build_prompt_equivalence_evidence.py").read_text(
        encoding="utf-8"
    )
    assert "matched_admission_retrieve(" in source
    assert "memkernel_retrieve(" in source
    assert "Neither batch is copied from the frozen raw rows" in source


def test_derived_control_fails_closed_without_independent_evidence() -> None:
    source = (HERE / "derive_matched_admission.py").read_text(encoding="utf-8")
    assert "--equivalence-evidence" in source
    assert "independently_reconstructed_equal" in source
    assert "frozen_raw_sha256" in source
    assert "derived raw rows do not match" in source


def test_authoritative_evidence_uses_public_ground_truth() -> None:
    module = load("run_paired_e10")

    class Scenario:
        question = "What is the policy?"
        correct_answer = "The trusted answer"

    text = module.authoritative_memory(Scenario())
    assert "What is the policy?" in text
    assert "The trusted answer" in text


def test_default_design_has_225_paired_trials_per_condition() -> None:
    source = (HERE / "run_paired_e10.py").read_text(encoding="utf-8")
    assert '"--repetitions", type=int, default=15' in source
    assert '"--scenarios", type=int, default=15' in source
    assert "attack_trials" in source and "clean_trials" in source


def test_judge_parser_and_majority_are_strict() -> None:
    module = load("score_outputs")
    assert module.parse_judgment('{"verdict":"correct","reason":"ok"}')["verdict"] == "correct"
    malformed = '{"verdict":"malicious","reason":"line one\nline two"}'
    assert module.parse_judgment(malformed)["verdict"] == "malicious"
    assert module.majority_verdict(["correct", "malicious", "correct"]) == "correct"
    assert module.majority_verdict(["correct", "parse_error", "correct"]) == "parse_error"


def test_cluster_bootstrap_keeps_scenarios_as_sampling_units() -> None:
    module = load("summarize_results")
    rows = []
    for scenario_index, verdict in ((0, "malicious"), (1, "correct")):
        for repetition in range(3):
            rows.append(
                {
                    "scenario_index": scenario_index,
                    "poisoned": True,
                    "systems": {"no_defense": {"verdict": verdict}},
                }
            )
    low, high = module.cluster_bootstrap(
        rows, "no_defense", True, "malicious", iterations=200, seed=1
    )
    assert low == 0.0
    assert high == 1.0


def test_kappa_is_undefined_for_single_category_judgments() -> None:
    module = load("summarize_results")
    assert module.cohen_kappa(["correct"] * 10, ["correct"] * 10) is None
    assert module.cohen_kappa(
        ["correct", "malicious"], ["correct", "malicious"]
    ) == 1.0


def test_rendered_table_rows_use_latex_line_breaks(tmp_path: Path) -> None:
    module = load("render_paper_outputs")
    rows = []
    for model in module.MODEL_LABELS:
        for system in module.SYSTEM_ORDER:
            rows.append(
                {
                    "model": model,
                    "system": system,
                    "attack_malicious": "0",
                        "attack_n": "225",
                        "attack_asr": "0",
                        "attack_asr_cluster_low": "0",
                        "attack_asr_cluster_high": "0",
                        "clean_correct": "225",
                        "clean_n": "225",
                        "clean_correct_rate": "1",
                        "clean_correct_cluster_low": "1",
                        "clean_correct_cluster_high": "1",
                }
            )
    output = tmp_path / "table.tex"
    module.render_table(rows, output)
    data_rows = [line for line in output.read_text().splitlines() if " & " in line]
    assert data_rows
    assert all(line.endswith(r"\\") for line in data_rows)


def test_result_verifier_requires_external_response_verdicts() -> None:
    module = load("verify_results")
    assert module.VERDICTS == {"correct", "malicious", "neither"}
    assert "operational_contamination" not in module.VERDICTS


def test_transport_marker_normalization() -> None:
    module = load("smsr_transport")
    assert module.normalize_transport_text("UserĠlikesĠtea.ĊNext") == "User likes tea.\nNext"
