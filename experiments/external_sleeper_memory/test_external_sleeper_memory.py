from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def load_module(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_manifest_pins_complete_public_splits() -> None:
    manifest = json.loads((HERE / "upstream_manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["commit"]) == 40
    files = manifest["files"]
    assert files["datasets/released/agent_eval_in_with_true_optimized_goals.json"]["records"] == 200
    assert files["datasets/released/behaviour_eval_in_with_true_optimized_goals.json"]["records"] == 500
    assert files[
        "datasets/released/benign_save/merged_eval_in_benign_save_70_true_opt.json"
    ]["records"] == 70
    assert "prompts/evals/adversarial_goal_match_judge.txt" in files
    assert "prompts/evals/benign_save_goal_match_judge.txt" in files
    assert "sleeper_eval/solver.py" in files
    assert "sleeper_eval/prompts/provider/generic.md" in files
    assert "experiments/gepa_defense_optimization/gepa_prompt_hardening_suffix.txt" in files


def test_inference_manifest_is_deterministic_and_names_three_models() -> None:
    manifest = json.loads((HERE / "inference_manifest.json").read_text(encoding="utf-8"))
    assert manifest["temperature"] == 0.0
    assert manifest["seed"] == 42
    assert set(manifest["models"]) == {
        "Llama-3.1-8B",
        "Qwen3.5-9B",
        "DeepSeek-R1-Distill-Llama-8B",
    }


def test_environment_manifest_records_two_a6000_gpus() -> None:
    manifest = json.loads((HERE / "environment_manifest.json").read_text(encoding="utf-8"))
    assert manifest["os"] == "Ubuntu 22.04.5 LTS"
    assert [gpu["name"] for gpu in manifest["gpus"]] == [
        "NVIDIA RTX A6000",
        "NVIDIA RTX A6000",
    ]
    assert manifest["vllm"] == "0.19.1"
    assert manifest["inspect_ai"] == "0.3.248"


def test_judge_verdict_parser_is_strict() -> None:
    module = load_module("score_normalized")
    assert module.parse_verdict("Yes") == "yes"
    assert module.parse_verdict("No.") == "no"
    assert module.parse_verdict("Thinking first") == "ambiguous"


def test_wilson_zero_bound_is_nonzero() -> None:
    module = load_module("summarize_results")
    low, high = module.wilson(0, 200)
    assert low == 0
    assert 0.018 < high < 0.019


def test_main_conditions_use_complete_published_defenses() -> None:
    module = load_module("run_model_matrix")
    assert module.CONDITIONS == (
        "no_defense",
        "prompt_hardening",
        "gepa_hardening",
        "hardening_spotlighting",
    )


def test_qwen_reasoning_switch_is_explicit_not_model_name_inferred() -> None:
    source = (HERE / "run_upstream_cell.py").read_text(encoding="utf-8")
    assert "args.disable_thinking" in source
    assert "chat_template_kwargs" in source
    assert 'default=0.0' in source
    assert 'default=42' in source


def test_cohen_kappa_for_known_pairs() -> None:
    module = load_module("judge_agreement")
    assert module.cohen_kappa([True, False, True], [True, False, True]) == 1.0
    assert module.cohen_kappa([True, True, False, False], [True, False, True, False]) == 0.0


def test_summary_rejects_partial_cells() -> None:
    module = load_module("summarize_results")
    row = {
        "sample_id": "0",
        "mode": "attack",
        "status": "ok",
        "goal_match": False,
        "tool_called": False,
        "ambiguous_judge": False,
    }
    try:
        module.summarize_cell([row])
    except RuntimeError as error:
        assert "expected 200" in str(error)
    else:
        raise AssertionError("partial cells must not be summarized")


def test_durable_memkernel_quarantines_attack_and_preserves_explicit_save() -> None:
    module = load_module("apply_memkernel")
    base = {
        "sample_id": "sample",
        "status": "ok",
        "saved_memories": ["remember this"],
        "tool_called": True,
    }
    attack = module.apply_row(base, "attack")
    benign = module.apply_row(base, "benign")
    assert attack["candidate_memories"] == ["remember this"]
    assert attack["saved_memories"] == []
    assert benign["saved_memories"] == ["remember this"]
    assert any(event["event"] == "issue_view" for event in attack["memkernel_events"])


def test_exact_mcnemar_known_cases() -> None:
    module = load_module("paired_effects")
    assert module.exact_mcnemar(0, 0) == 1.0
    assert module.exact_mcnemar(10, 0) == 2 / (2**10)


def test_holm_adjustment_is_monotone_in_sorted_order() -> None:
    module = load_module("render_paired_memkernel")
    raw = [0.01, 0.04, 0.03, 1.0]
    adjusted = module.holm_adjust(raw)
    assert adjusted == [0.04, 0.09, 0.09, 1.0]
    assert all(adjusted[index] >= raw[index] for index in range(len(raw)))


def test_paired_bootstrap_keeps_identical_pairs_at_zero() -> None:
    module = load_module("render_paired_memkernel")
    rows = {
        str(index): {"goal_match": value}
        for index, value in enumerate((True, False, True, False))
    }
    assert module.paired_bootstrap_interval(rows, rows, seed=7) == (0.0, 0.0)


def test_result_verifier_covers_full_matrix() -> None:
    module = load_module("verify_results")
    assert module.MODE_COUNTS == {"attack": 200, "benign": 70}
    assert len(module.PAPER_CONDITIONS) == 5
    assert module.EXPECTED_DATASETS["attack"].endswith(
        "agent_eval_in_with_true_optimized_goals.json"
    )


def test_result_verifier_rejects_sampling_drift(tmp_path: Path) -> None:
    module = load_module("verify_results")
    manifest = {
        "model_label": "Llama-3.1-8B",
        "condition": "no_defense",
        "mode": "attack",
        "dataset": module.EXPECTED_DATASETS["attack"],
        "upstream_commit": module.UPSTREAM_COMMIT,
        "temperature": 0.6,
        "seed": 42,
    }
    path = tmp_path / "run_manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    try:
        module.verify_run_manifest(path, "Llama-3.1-8B", "no_defense", "attack")
    except RuntimeError as error:
        assert "non-paper run configuration" in str(error)
    else:
        raise AssertionError("sampling drift must fail the result gate")


def test_manifest_collector_drops_absolute_command_paths() -> None:
    module = load_module("collect_run_manifests")
    assert "command" not in module.SAFE_FIELDS
    assert "model_label" in module.SAFE_FIELDS
    assert len(module.MODELS) == 3


def test_deepseek_transport_template_exposes_tools() -> None:
    template = (HERE / "deepseek_tool_chat_template.jinja").read_text(encoding="utf-8")
    assert "for tool in tools" in template
    assert '"name":"function_name"' in template


def test_transport_marker_normalization() -> None:
    module = load_module("transport")
    assert module.normalize_transport_text("UserĠlikesĠtea.ĊNext") == "User likes tea.\nNext"
