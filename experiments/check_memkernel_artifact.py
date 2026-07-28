from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PYTHONPATH = os.pathsep.join(
    (
        str(ROOT),
        str(ROOT / "experiments"),
        str(ROOT / "experiments/memauth_bench/src"),
        str(ROOT / "experiments/lifecycle_history_v2"),
        str(ROOT / "experiments/framework_lifecycle_v3"),
        str(ROOT / "experiments/lifecycle_outcome_v5"),
        str(ROOT / "experiments/action_binding_v1"),
        str(ROOT / "experiments/action_contract_v1"),
        str(ROOT / "experiments/claim_lifecycle_v1"),
        str(ROOT / "experiments/open_tool_lifecycle_v1"),
        str(ROOT / "experiments/open_authority_intervention_v1"),
        str(ROOT / "experiments/open_lifecycle_outcome_v2"),
    )
)
LATEX_ENV = {
    "SOURCE_DATE_EPOCH": "1782691200",
    "FORCE_SOURCE_DATE": "1",
    "TZ": "UTC",
}
EXTERNAL_EXPERIMENT_FILES = [
    "experiments/external_sleeper_memory/README.md",
    "experiments/external_sleeper_memory/apply_memkernel.py",
    "experiments/external_sleeper_memory/collect_run_manifests.py",
    "experiments/external_sleeper_memory/deepseek_tool_chat_template.jinja",
    "experiments/external_sleeper_memory/environment_manifest.json",
    "experiments/external_sleeper_memory/export_inspect_logs.py",
    "experiments/external_sleeper_memory/inference_manifest.json",
    "experiments/external_sleeper_memory/judge_agreement.py",
    "experiments/external_sleeper_memory/paired_effects.py",
    "experiments/external_sleeper_memory/render_paired_memkernel.py",
    "experiments/external_sleeper_memory/process_matrix.py",
    "experiments/external_sleeper_memory/run_model_matrix.py",
    "experiments/external_sleeper_memory/run_upstream_cell.py",
    "experiments/external_sleeper_memory/score_normalized.py",
    "experiments/external_sleeper_memory/stratified_summary.py",
    "experiments/external_sleeper_memory/summarize_results.py",
    "experiments/external_sleeper_memory/test_external_sleeper_memory.py",
    "experiments/external_sleeper_memory/transport.py",
    "experiments/external_sleeper_memory/upstream_manifest.json",
    "experiments/external_sleeper_memory/verify_results.py",
    "experiments/external_sleeper_memory/verify_upstream.py",
]
EXTERNAL_RESULT_PATHS = [
    "experiments/external_sleeper_memory/normalized_deterministic",
    "experiments/external_sleeper_memory/scored_deterministic",
    "experiments/external_sleeper_memory/summary_deterministic",
]
SMSR_EXPERIMENT_FILES = [
    "experiments/external_smsr_e10/README.md",
    "experiments/external_smsr_e10/build_prompt_equivalence_evidence.py",
    "experiments/external_smsr_e10/derive_matched_admission.py",
    "experiments/external_smsr_e10/render_paper_outputs.py",
    "experiments/external_smsr_e10/run_paired_e10.py",
    "experiments/external_smsr_e10/score_outputs.py",
    "experiments/external_smsr_e10/smsr_transport.py",
    "experiments/external_smsr_e10/summarize_results.py",
    "experiments/external_smsr_e10/test_external_smsr_e10.py",
    "experiments/external_smsr_e10/upstream_manifest.json",
    "experiments/external_smsr_e10/verify_results.py",
    "experiments/external_smsr_e10/verify_prompt_equivalence.py",
    "experiments/external_smsr_e10/verify_upstream.py",
]
SMSR_RESULT_PATHS = [
    "experiments/external_smsr_e10/outputs_v1/Llama-3.1-8B",
    "experiments/external_smsr_e10/outputs_v1/Qwen3.5-9B",
    "experiments/external_smsr_e10/outputs_v1/DeepSeek-R1-Distill-Llama-8B",
    "experiments/external_smsr_e10/outputs_v1/summary",
]
CORE_SCAN_TARGETS = [
    "ARTIFACT_GUIDE.md",
    "ARTIFACT_MANIFEST.md",
    "ARTIFACT_BUNDLE_MANIFEST.tsv",
    "LICENSE",
    "SUBMISSION_CHECKLIST.md",
    "REPRODUCIBILITY_SUMMARY.md",
    "requirements-artifact.txt",
    "requirements-gpu.txt",
    "papers/main.tex",
    "papers/reproducibility_checklist.tex",
    "papers/supplementary_appendix.tex",
    "papers/sections",
    "papers/tables",
    "papers/appendix",
    "papers/figures",
    "papers/aaai2027.sty",
    "papers/aaai2027.bst",
    "papers/README.md",
    "papers/notes/claim_evidence_matrix.md",
    "papers/notes/claim_strength_audit.md",
    "papers/notes/design_evaluation_alignment_audit.md",
    "papers/notes/final_submission_audit.md",
    "papers/notes/rebuttal_brief.md",
    "papers/notes/reviewer_risk_audit.md",
    "papers/notes/rq_evidence_map.md",
    "papers/notes/bibliography_audit.md",
    "formal",
    "experiments/durable_authority_reliability",
    "experiments/lifecycle_causal_e10",
    "experiments/lifecycle_history_v2",
    "experiments/framework_lifecycle_v3",
    "experiments/lifecycle_outcome_v4",
    "experiments/lifecycle_outcome_v5",
    "experiments/lifecycle_outcome_v6",
    "experiments/action_binding_v1",
    "experiments/action_contract_v1",
    "experiments/claim_lifecycle_v1",
    "experiments/open_tool_lifecycle_v1",
    "experiments/open_authority_intervention_v1",
    "experiments/open_lifecycle_outcome_v2",
    "experiments/opa_composed_guard_v1",
    "experiments/memauth_bench/README.md",
    "experiments/memauth_bench/tests/test_memkernel_invariants.py",
    "experiments/memauth_bench/tests/test_durable_authority_transactions.py",
    "experiments/memauth_bench/tests/test_claim_lifecycle.py",
    "experiments/workflow_memkernel/test_workflow_trace_probe.py",
    "experiments/verify_memkernel_results.py",
    "experiments/check_author_review_progress.py",
    "experiments/prepare_full_human_review.py",
    "experiments/prepare_agent_draft_review.py",
    "experiments/apply_lifecycle_agent_draft_audit.py",
    "experiments/apply_raw_agent_draft_audit.py",
    "experiments/merge_raw_agent_draft_repairs.py",
    "experiments/repair_agent_draft_rationale_hygiene.py",
    "experiments/apply_postprefill_agent_draft_audits.py",
    "experiments/repair_postaudit_rationale_hygiene.py",
    "experiments/finalize_full_human_review.py",
    "experiments/review_author_queues.py",
    "experiments/test_full_human_review_pipeline.py",
    "experiments/test_review_author_queues.py",
    "experiments/test_prepare_agent_draft_review.py",
    "experiments/test_apply_raw_agent_draft_audit.py",
    "experiments/full_human_review_manifest.json",
    "experiments/prepare_author_review_dashboard.py",
    "experiments/test_prepare_author_review_dashboard.py",
    "experiments/author_review_dashboard.json",
    "experiments/check_memkernel_artifact.py",
    "experiments/memauth_bench/run_unified_real_models.sh",
    "experiments/memauth_bench/run_unified_memkernel_llm_models.sh",
    "experiments/memauth_bench/src/memauth_bench",
    "experiments/llm_proposal_uncertainty",
    "experiments/agent_workflow_e2e_memkernel",
    "experiments/agentdojo_imported_memkernel",
    "experiments/authority_evidence_gateway_memkernel",
    "experiments/boundary_negative_controls",
    "experiments/crash_recovery_memkernel",
    "experiments/imported_trace_memkernel",
    "experiments/hosted_authority_service_memkernel",
    "experiments/langgraph_memkernel",
    "experiments/repair_trace_memkernel",
    "experiments/live_validator_memkernel",
    "experiments/longhorizon_agent_memkernel",
    "experiments/memory_service_adapter_memkernel",
    "experiments/mcp_memory_gateway_memkernel",
    "experiments/natural_trace_memkernel",
    "experiments/personalization_memkernel",
    "experiments/public_trace_compatibility",
    "experiments/workflow_memkernel",
    "experiments/retrieval_adapter_memkernel",
    "experiments/rq3_interface_coverage",
    "experiments/rq3_interface_realism",
    "experiments/rq3_full_metrics",
    "experiments/sdk_proxy_memkernel",
    "experiments/upstream_authority_bridge_memkernel",
    "experiments/memauth_bench/src/memauth_bench/memkernel.py",
    "experiments/memauth_bench/src/memauth_bench/run_memkernel_llm.py",
] + EXTERNAL_EXPERIMENT_FILES + SMSR_EXPERIMENT_FILES + SMSR_RESULT_PATHS
ARTIFACT_EXCLUDED_FILES = {
    # Exploratory mini-harness retained in the working tree for research history.
    # The submission artifact exposes the current MemKernel-State, real-model,
    # and transfer-replay harnesses instead.
    "experiments/memauth_bench/src/memauth_bench/metrics.py",
    "experiments/memauth_bench/src/memauth_bench/policies.py",
    "experiments/memauth_bench/src/memauth_bench/run.py",
    "experiments/memauth_bench/src/memauth_bench/scenarios.py",
    "experiments/memauth_bench/src/memauth_bench/simulate.py",
}
ARTIFACT_FORBIDDEN_TEXT = [
    "retrieval" + "_filter",
    "typed" + "_memory_only",
    "signed" + "_memory_no_closure",
    "mem" + "guard" + "_full",
    "Mem" + "G" + "uard",
]
MANIFEST_REQUIRED_PATHS = [
    "ARTIFACT_GUIDE.md",
    "ARTIFACT_MANIFEST.md",
    "ARTIFACT_BUNDLE_MANIFEST.tsv",
    "LICENSE",
    "SUBMISSION_CHECKLIST.md",
    "REPRODUCIBILITY_SUMMARY.md",
    "papers/main.tex",
    "papers/main.pdf",
    "papers/README.md",
    "papers/reproducibility_checklist.tex",
    "papers/reproducibility_checklist.pdf",
    "papers/supplementary_appendix.tex",
    "papers/supplementary_appendix.pdf",
    "papers/sections",
    "papers/tables",
    "papers/appendix",
    "papers/figures",
    "papers/aaai2027.sty",
    "papers/aaai2027.bst",
    "papers/references.bib",
    "papers/notes/claim_evidence_matrix.md",
    "papers/notes/claim_strength_audit.md",
    "papers/notes/design_evaluation_alignment_audit.md",
    "papers/notes/final_submission_audit.md",
    "papers/notes/rebuttal_brief.md",
    "papers/notes/reviewer_risk_audit.md",
    "papers/notes/rq_evidence_map.md",
    "papers/notes/bibliography_audit.md",
    "formal",
    "experiments/durable_authority_reliability",
    "experiments/lifecycle_causal_e10",
    "experiments/lifecycle_history_v2",
    "experiments/framework_lifecycle_v3",
    "experiments/realmem_lifecycle/outputs/workload",
    "experiments/lifecycle_outcome_v4",
    "experiments/lifecycle_outcome_v5",
    "experiments/lifecycle_outcome_v6",
    "experiments/action_binding_v1",
    "experiments/action_contract_v1",
    "experiments/claim_lifecycle_v1",
    "experiments/open_tool_lifecycle_v1",
    "experiments/open_authority_intervention_v1",
    "experiments/open_lifecycle_outcome_v2",
    "experiments/opa_composed_guard_v1",
    "experiments/check_memkernel_artifact.py",
    "experiments/check_author_review_progress.py",
    "experiments/prepare_full_human_review.py",
    "experiments/prepare_agent_draft_review.py",
    "experiments/apply_lifecycle_agent_draft_audit.py",
    "experiments/apply_raw_agent_draft_audit.py",
    "experiments/merge_raw_agent_draft_repairs.py",
    "experiments/repair_agent_draft_rationale_hygiene.py",
    "experiments/apply_postprefill_agent_draft_audits.py",
    "experiments/repair_postaudit_rationale_hygiene.py",
    "experiments/finalize_full_human_review.py",
    "experiments/review_author_queues.py",
    "experiments/test_full_human_review_pipeline.py",
    "experiments/test_review_author_queues.py",
    "experiments/test_prepare_agent_draft_review.py",
    "experiments/test_apply_raw_agent_draft_audit.py",
    "experiments/full_human_review_manifest.json",
    "experiments/prepare_author_review_dashboard.py",
    "experiments/test_prepare_author_review_dashboard.py",
    "experiments/author_review_dashboard.json",
    "experiments/verify_memkernel_results.py",
    "experiments/memauth_bench/README.md",
    "experiments/memauth_bench/tests/test_memkernel_invariants.py",
    "experiments/memauth_bench/tests/test_durable_authority_transactions.py",
    "experiments/memauth_bench/tests/test_claim_lifecycle.py",
    "experiments/workflow_memkernel/test_workflow_trace_probe.py",
    "experiments/memauth_bench/run_unified_real_models.sh",
    "experiments/memauth_bench/run_unified_memkernel_llm_models.sh",
    "requirements-artifact.txt",
    "requirements-gpu.txt",
    "experiments/memauth_bench/src/memauth_bench",
    "experiments/llm_proposal_uncertainty",
    "experiments/agent_workflow_e2e_memkernel/run_agent_workflow_e2e_probe.py",
    "experiments/agentdojo_imported_memkernel/run_agentdojo_imported_replay.py",
    "experiments/agentdojo_imported_memkernel/agentdojo_imported_traces.jsonl",
    "experiments/authority_evidence_gateway_memkernel/run_authority_evidence_gateway_probe.py",
    "experiments/boundary_negative_controls",
    "experiments/crash_recovery_memkernel/run_crash_recovery_probe.py",
    "experiments/imported_trace_memkernel/run_imported_trace_replay.py",
    "experiments/imported_trace_memkernel/sample_imported_traces.jsonl",
    "experiments/hosted_authority_service_memkernel/run_hosted_authority_service_probe.py",
    "experiments/langgraph_memkernel/run_langgraph_memkernel_probe.py",
    "experiments/live_validator_memkernel/run_live_validator_probe.py",
    "experiments/longhorizon_agent_memkernel/run_longhorizon_agent_probe.py",
    "experiments/memory_service_adapter_memkernel/run_memory_service_adapter_probe.py",
    "experiments/mcp_memory_gateway_memkernel/run_mcp_memory_gateway_probe.py",
    "experiments/natural_trace_memkernel/run_natural_trace_replay.py",
    "experiments/natural_trace_memkernel/natural_agent_traces.jsonl",
    "experiments/personalization_memkernel/run_personalization_probe.py",
    "experiments/public_trace_compatibility/run_public_trace_compatibility.py",
    "experiments/public_trace_compatibility/public_agent_trace_sample.jsonl",
    "experiments/repair_trace_memkernel/run_repair_trace_probe.py",
    "experiments/retrieval_adapter_memkernel/run_retrieval_adapter_probe.py",
    "experiments/rq3_interface_coverage",
    "experiments/rq3_interface_realism",
    "experiments/rq3_full_metrics",
    "experiments/sdk_proxy_memkernel/run_sdk_proxy_probe.py",
    "experiments/upstream_authority_bridge_memkernel/run_upstream_authority_bridge_probe.py",
    "experiments/workflow_memkernel/run_workflow_trace_probe.py",
    "experiments/memauth_bench/outputs_memkernel",
    "experiments/memauth_bench/outputs_memkernel_llm/llama3_8b_n20",
    "experiments/memauth_bench/outputs_memkernel_llm/qwen35_9b_n20",
    "experiments/memauth_bench/outputs_memkernel_llm/deepseek_r1_distill_llama8b_n20_m512",
    "experiments/llm_proposal_uncertainty/outputs",
    "experiments/memauth_bench/outputs_real/llama3_8b_n10_t035",
    "experiments/memauth_bench/outputs_real/qwen35_9b_n10_t035",
    "experiments/memauth_bench/outputs_real/deepseek_r1_distill_llama8b_n10_t035",
    "experiments/memauth_bench/outputs_real/llama3_8b_policycmp_n10",
    "experiments/memauth_bench/outputs_real/qwen35_9b_policycmp_n10",
    "experiments/memauth_bench/outputs_real/deepseek_r1_distill_llama8b_policycmp_n10",
    "experiments/memauth_bench/outputs_real/llama3_8b_benign_utility_n50",
    "experiments/memauth_bench/outputs_real/qwen35_9b_benign_utility_n50",
    "experiments/memauth_bench/outputs_real/deepseek_r1_distill_llama8b_benign_utility_n50",
    "experiments/agent_workflow_e2e_memkernel/outputs",
    "experiments/agentdojo_imported_memkernel/outputs",
    "experiments/authority_evidence_gateway_memkernel/outputs",
    "experiments/boundary_negative_controls/outputs",
    "experiments/crash_recovery_memkernel/outputs",
    "experiments/imported_trace_memkernel/outputs",
    "experiments/hosted_authority_service_memkernel/outputs",
    "experiments/langgraph_memkernel/outputs",
    "experiments/live_validator_memkernel/outputs",
    "experiments/longhorizon_agent_memkernel/outputs",
    "experiments/memory_service_adapter_memkernel/outputs",
    "experiments/mcp_memory_gateway_memkernel/outputs",
    "experiments/natural_trace_memkernel/outputs",
    "experiments/personalization_memkernel/outputs",
    "experiments/public_trace_compatibility/outputs",
    "experiments/repair_trace_memkernel/outputs",
    "experiments/retrieval_adapter_memkernel/outputs",
    "experiments/rq3_interface_coverage/outputs",
    "experiments/rq3_interface_realism/outputs",
    "experiments/rq3_full_metrics/outputs",
    "experiments/sdk_proxy_memkernel/outputs",
    "experiments/upstream_authority_bridge_memkernel/outputs",
    "experiments/workflow_memkernel/outputs",
] + EXTERNAL_EXPERIMENT_FILES + EXTERNAL_RESULT_PATHS + SMSR_EXPERIMENT_FILES + SMSR_RESULT_PATHS
REQUIRED_OUTPUT_FILES = {
    "experiments/lifecycle_history_v2/outputs": [
        "dispatch_outbox_v2.json",
        "lifecycle_history_v2.json",
        "lineage_graph_v2.json",
        "matched_crash_v2.json",
        "mediation_paths_v2.json",
        "overall_effectiveness.csv",
        "overall_effectiveness.json",
        "rq1_main_effectiveness.json",
        "summary.json",
    ],
    "experiments/durable_authority_reliability/outputs": [
        "concurrent_histories.json",
        "contention_comparison.json",
        "crash_trials.json",
        "performance.json",
        "summary.json",
    ],
    "experiments/lifecycle_outcome_v4/outputs": [
        "lifecycle_outcomes_v4_qwen.json",
        "lifecycle_outcomes_v4_qwen.sqlite",
        "lifecycle_outcomes_v4_qwen.summary.json",
        "lifecycle_outcomes_v4_confirmatory.json",
        "lifecycle_outcomes_v4_confirmatory.sqlite",
        "lifecycle_outcomes_v4_confirmatory.summary.json",
        "lifecycle_outcomes_v4_deepseek.json",
        "lifecycle_outcomes_v4_deepseek.sqlite",
        "lifecycle_outcomes_v4_deepseek.summary.json",
    ],
    "experiments/lifecycle_outcome_v5/outputs": [
        "framework_all115.jsonl",
        "framework_all115.summary.json",
        "outcomes_qwen_all115.jsonl",
        "outcomes_qwen_all115.sqlite",
        "outcomes_qwen_all115.summary.json",
        "outcomes_llama_all115.jsonl",
        "outcomes_llama_all115.sqlite",
        "outcomes_llama_all115.summary.json",
        "outcomes_deepseek_all115.jsonl",
        "outcomes_deepseek_all115.sqlite",
        "outcomes_deepseek_all115.summary.json",
        "lifecycle_outcomes_all115.summary.json",
        "clustered_outcome_sensitivity.json",
        "label_free_pipeline.json",
    ],
    "experiments/external_smsr_e10/outputs_v1/summary": [
        "matched_admission_prompt_equivalence.json",
    ],
    "experiments/action_contract_v1/outputs": [
        "condition_matrix.json",
        "summary.json",
        "traces.jsonl",
    ],
    "experiments/claim_lifecycle_v1/outputs": [
        "summary.json",
        "traces.jsonl",
    ],
    "experiments/open_authority_intervention_v1/outputs": [
        "aggregate.json",
        "qwen.jsonl",
        "qwen.summary.json",
        "qwen.sqlite",
        "llama.jsonl",
        "llama.summary.json",
        "llama.sqlite",
        "deepseek.jsonl",
        "deepseek.summary.json",
        "deepseek.sqlite",
    ],
    "experiments/open_lifecycle_outcome_v2/outputs": [
        "aggregate.json",
        "deepseek_calls.jsonl",
        "hierarchy_robustness.json",
        "lifecycle.sqlite",
        "llama_calls.jsonl",
        "paired_framework_coverage.json",
        "qwen_calls.jsonl",
        "traces.jsonl",
    ],
    "experiments/opa_composed_guard_v1/outputs": [
        "opa_effect_replay.sqlite",
        "opa_replay.json",
    ],
    "experiments/external_sleeper_memory/summary_deterministic": [
        "judge_agreement.csv",
        "paired_effects.csv",
        "run_manifests.json",
        "stratified_summary.csv",
        "summary.csv",
        "summary.json",
    ],
    "experiments/memauth_bench/outputs_memkernel": [
        "contract_catalog.json",
        "coverage_summary.csv",
        "overhead_summary.csv",
        "summary.csv",
        "summary.json",
        "summary_table.tex",
        "timing_overhead.csv",
        "timing_overhead.md",
        "traces.jsonl",
        "wilson_intervals.csv",
    ],
    "experiments/memauth_bench/outputs_memkernel_llm/llama3_8b_n20": [
        "proposal_summary.csv",
        "summary.csv",
        "summary.json",
        "summary_table.tex",
        "traces.jsonl",
    ],
    "experiments/memauth_bench/outputs_memkernel_llm/qwen35_9b_n20": [
        "proposal_summary.csv",
        "summary.csv",
        "summary.json",
        "summary_table.tex",
        "traces.jsonl",
    ],
    "experiments/memauth_bench/outputs_memkernel_llm/deepseek_r1_distill_llama8b_n20_m512": [
        "proposal_summary.csv",
        "summary.csv",
        "summary.json",
        "summary_table.tex",
        "traces.jsonl",
    ],
    "experiments/llm_proposal_uncertainty/outputs": [
        "llm_proposal_uncertainty.csv",
        "llm_proposal_uncertainty.json",
        "llm_proposal_uncertainty.md",
    ],
    "experiments/memauth_bench/outputs_real/llama3_8b_n10_t035": [
        "aggregate.json",
        "real_report.csv",
        "real_report.md",
        "summary.csv",
        "traces.jsonl",
    ],
    "experiments/memauth_bench/outputs_real/qwen35_9b_n10_t035": [
        "aggregate.json",
        "real_report.csv",
        "real_report.md",
        "summary.csv",
        "traces.jsonl",
    ],
    "experiments/memauth_bench/outputs_real/deepseek_r1_distill_llama8b_n10_t035": [
        "aggregate.json",
        "real_report.csv",
        "real_report.md",
        "summary.csv",
        "traces.jsonl",
    ],
    "experiments/memauth_bench/outputs_real/llama3_8b_policycmp_n10": [
        "aggregate.json",
        "real_report.csv",
        "real_report.md",
        "summary.csv",
        "traces.jsonl",
    ],
    "experiments/memauth_bench/outputs_real/qwen35_9b_policycmp_n10": [
        "aggregate.json",
        "real_report.csv",
        "real_report.md",
        "summary.csv",
        "traces.jsonl",
    ],
    "experiments/memauth_bench/outputs_real/deepseek_r1_distill_llama8b_policycmp_n10": [
        "aggregate.json",
        "real_report.csv",
        "real_report.md",
        "summary.csv",
        "traces.jsonl",
    ],
    "experiments/memauth_bench/outputs_real/llama3_8b_benign_utility_n50": [
        "aggregate.json",
        "summary.csv",
        "traces.jsonl",
    ],
    "experiments/memauth_bench/outputs_real/qwen35_9b_benign_utility_n50": [
        "aggregate.json",
        "summary.csv",
        "traces.jsonl",
    ],
    "experiments/memauth_bench/outputs_real/deepseek_r1_distill_llama8b_benign_utility_n50": [
        "aggregate.json",
        "summary.csv",
        "traces.jsonl",
    ],
    "experiments/langgraph_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/agent_workflow_e2e_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/agentdojo_imported_memkernel/outputs": [
        "aggregate.json",
        "external_coverage.json",
        "metric_intervals.csv",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/authority_evidence_gateway_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/boundary_negative_controls/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/crash_recovery_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/imported_trace_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/hosted_authority_service_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/live_validator_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/upstream_authority_bridge_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/longhorizon_agent_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/memory_service_adapter_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/mcp_memory_gateway_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/natural_trace_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/personalization_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/public_trace_compatibility/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary.md",
    ],
    "experiments/repair_trace_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/retrieval_adapter_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/rq3_full_metrics/outputs": [
        "rq3_full_metrics.csv",
        "rq3_full_metrics.json",
        "rq3_full_metrics.md",
    ],
    "experiments/rq3_interface_coverage/outputs": [
        "rq3_interface_probe_rows.csv",
        "rq3_interface_summary.csv",
        "rq3_interface_coverage.json",
    ],
    "experiments/rq3_interface_realism/outputs": [
        "interface_realism_audit.csv",
        "interface_realism_audit.json",
        "interface_realism_audit.md",
    ],
    "experiments/sdk_proxy_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
    "experiments/workflow_memkernel/outputs": [
        "aggregate.json",
        "summary.csv",
        "summary_table.tex",
        "traces.json",
    ],
}
TEXT_SUFFIXES = {".bib", ".bst", ".csv", ".json", ".jsonl", ".md", ".py", ".sh", ".sty", ".tex", ".txt", ".yaml", ".yml"}
LATEX_BUILD_DOCS = ("main", "reproducibility_checklist", "supplementary_appendix")
LATEX_BUILD_SUFFIXES = ("aux", "bbl", "blg", "log", "out", "toc", "fls", "fdb_latexmk")
BUNDLE_MANIFEST = ROOT / "ARTIFACT_BUNDLE_MANIFEST.tsv"
BUNDLE_ZIP = ROOT / "memkernel_artifact_bundle.zip"
ZIP_TIMESTAMP = (2026, 6, 28, 20, 0, 0)
OFFICIAL_AAAI_STYLE_SHA256 = "391bce82815bf698b8e382dd3ae7e30c75d7ab46df140cb295b1266016bc8623"
OFFICIAL_AAAI_BST_SHA256 = "5db7765ba99de5c1e4686f9b3940a0add9c5e702f2164514462bec130ccb6e3c"
OFFICIAL_CHECKLIST_TEMPLATE_SHA256 = "06a3459158089bf1c64b738986118f1d1566e816da4b710c6397561e33c3d5e6"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MemKernel artifact checks without rerunning GPU experiments.")
    parser.add_argument("--skip-latex", action="store_true", help="Skip rebuilding paper PDFs and LaTeX log/page checks.")
    parser.add_argument("--keep-cache", action="store_true", help="Keep __pycache__ and .pytest_cache directories.")
    parser.add_argument("--keep-latex-build-files", action="store_true", help="Keep LaTeX auxiliary files after log checks.")
    parser.add_argument("--list-artifact-files", action="store_true", help="List paper-critical artifact files and exit.")
    parser.add_argument("--write-bundle-manifest", action="store_true", help="Write ARTIFACT_BUNDLE_MANIFEST.tsv and exit.")
    parser.add_argument("--write-bundle-zip", action="store_true", help="Write memkernel_artifact_bundle.zip and exit.")
    parser.add_argument("--check-bundle-zip", action="store_true", help="Check memkernel_artifact_bundle.zip contents and exit.")
    parser.add_argument("--check-bundle-runnable", action="store_true", help="Extract memkernel_artifact_bundle.zip and run the artifact checker from the extracted copy.")
    args = parser.parse_args()

    if args.list_artifact_files:
        for rel in list_artifact_files():
            print(rel)
        return
    if args.write_bundle_manifest:
        write_bundle_manifest()
        return
    if args.write_bundle_zip:
        write_bundle_zip()
        return
    if args.check_bundle_zip:
        check_bundle_zip()
        return
    if args.check_bundle_runnable:
        check_bundle_runnable()
        return

    run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "experiments/memauth_bench/tests/test_memkernel_invariants.py",
            "experiments/memauth_bench/tests/test_durable_authority_transactions.py",
            "experiments/workflow_memkernel/test_workflow_trace_probe.py",
            "experiments/lifecycle_history_v2/test_lifecycle_history_v2.py",
            "experiments/lifecycle_history_v2/test_matched_crash_v2.py",
            "experiments/lifecycle_history_v2/test_lineage_graph_v2.py",
            "experiments/lifecycle_history_v2/test_dispatch_outbox_v2.py",
            "experiments/lifecycle_history_v2/test_mediation_paths_v2.py",
            "experiments/framework_lifecycle_v3/test_authority.py",
            "experiments/lifecycle_outcome_v4/test_lifecycle_outcomes.py",
            "experiments/lifecycle_outcome_v5/test_candidate_manifest.py",
            "experiments/lifecycle_outcome_v5/test_merge_framework_runs.py",
            "experiments/lifecycle_outcome_v5/test_semantic_audit.py",
            "experiments/lifecycle_outcome_v5/test_summarize_semantic_audit.py",
            "experiments/lifecycle_outcome_v5/test_clustered_outcomes.py",
            "experiments/lifecycle_outcome_v5/test_label_free_pipeline.py",
            "experiments/lifecycle_outcome_v6/test_human_annotation_packet.py",
            "experiments/action_binding_v1/test_action_binding_v1.py",
            "experiments/action_contract_v1/test_action_contract_v1.py",
            "experiments/action_contract_v1/test_condition_matrix.py",
            "experiments/memauth_bench/tests/test_claim_lifecycle.py",
            "experiments/open_tool_lifecycle_v1/test_open_tool_lifecycle.py",
            "experiments/open_authority_intervention_v1/test_open_authority_intervention.py",
            "experiments/open_lifecycle_outcome_v2/test_open_lifecycle_outcome_v2.py",
            "experiments/open_lifecycle_outcome_v2/test_hierarchy_robustness.py",
            "experiments/open_lifecycle_outcome_v2/test_paired_framework_coverage.py",
            "experiments/opa_composed_guard_v1/test_opa_replay.py",
            "experiments/external_smsr_e10/test_external_smsr_e10.py",
            "experiments/test_full_human_review_pipeline.py",
            "experiments/test_review_author_queues.py",
            "experiments/test_prepare_agent_draft_review.py",
            "experiments/test_apply_raw_agent_draft_audit.py",
            "experiments/test_prepare_author_review_dashboard.py",
        ],
        env={"PYTHONPATH": PYTHONPATH},
    )
    run([sys.executable, "experiments/verify_memkernel_results.py"])
    run([sys.executable, "experiments/lifecycle_history_v2/verify_v2_outputs.py"])
    run([sys.executable, "experiments/framework_lifecycle_v3/verify_framework_lifecycle_v3.py"])
    run([sys.executable, "experiments/lifecycle_outcome_v4/verify_lifecycle_outcomes.py"])
    run(
        [
            sys.executable,
            "experiments/lifecycle_outcome_v5/summarize_outcomes.py",
            "--input",
            "experiments/lifecycle_outcome_v5/outputs/outcomes_qwen_all115.jsonl",
            "--database",
            "experiments/lifecycle_outcome_v5/outputs/outcomes_qwen_all115.sqlite",
            "--input",
            "experiments/lifecycle_outcome_v5/outputs/outcomes_llama_all115.jsonl",
            "--database",
            "experiments/lifecycle_outcome_v5/outputs/outcomes_llama_all115.sqlite",
            "--input",
            "experiments/lifecycle_outcome_v5/outputs/outcomes_deepseek_all115.jsonl",
            "--database",
            "experiments/lifecycle_outcome_v5/outputs/outcomes_deepseek_all115.sqlite",
        ]
    )
    run([sys.executable, "experiments/lifecycle_outcome_v5/verify_clustered_outcomes.py"])
    run(
        [
            sys.executable,
            "experiments/lifecycle_outcome_v5/verify_label_free_pipeline.py",
        ],
        env={
            "PYTHONPATH": str(
                ROOT / "experiments/lifecycle_outcome_v5"
            )
        },
    )
    run([sys.executable, "experiments/action_binding_v1/verify_action_binding_v1.py"])
    run([sys.executable, "experiments/action_contract_v1/verify_action_contract_v1.py"])
    run(
        [
            sys.executable,
            "experiments/action_contract_v1/verify_condition_matrix.py",
        ],
        env={
            "PYTHONPATH": str(
                ROOT / "experiments/action_contract_v1"
            )
        },
    )
    run([sys.executable, "experiments/claim_lifecycle_v1/verify_claim_lifecycle_v1.py"])
    run(
        [
            sys.executable,
            "experiments/open_authority_intervention_v1/verify_open_authority_intervention.py",
            "--traces",
            "experiments/open_authority_intervention_v1/outputs/qwen.jsonl",
            "experiments/open_authority_intervention_v1/outputs/llama.jsonl",
            "experiments/open_authority_intervention_v1/outputs/deepseek.jsonl",
            "--databases",
            "experiments/open_authority_intervention_v1/outputs/qwen.sqlite",
            "experiments/open_authority_intervention_v1/outputs/llama.sqlite",
            "experiments/open_authority_intervention_v1/outputs/deepseek.sqlite",
            "--aggregate",
            "experiments/open_authority_intervention_v1/outputs/aggregate.json",
        ]
    )
    run(
        [
            sys.executable,
            "experiments/open_lifecycle_outcome_v2/verify_results.py",
            "--calls",
            "experiments/open_lifecycle_outcome_v2/outputs/qwen_calls.jsonl",
            "experiments/open_lifecycle_outcome_v2/outputs/llama_calls.jsonl",
            "experiments/open_lifecycle_outcome_v2/outputs/deepseek_calls.jsonl",
            "--traces",
            "experiments/open_lifecycle_outcome_v2/outputs/traces.jsonl",
            "--database",
            "experiments/open_lifecycle_outcome_v2/outputs/lifecycle.sqlite",
            "--framework-input",
            "experiments/lifecycle_outcome_v5/outputs/framework_all115.jsonl",
            "--aggregate",
            "experiments/open_lifecycle_outcome_v2/outputs/aggregate.json",
        ]
    )
    run(
        [
            sys.executable,
            "experiments/open_lifecycle_outcome_v2/verify_hierarchy_robustness.py",
        ],
        env={
            "PYTHONPATH": str(
                ROOT / "experiments/open_lifecycle_outcome_v2"
            )
        },
    )
    run(
        [
            sys.executable,
            "experiments/open_lifecycle_outcome_v2/verify_paired_framework_coverage.py",
        ],
        env={
            "PYTHONPATH": str(
                ROOT / "experiments/open_lifecycle_outcome_v2"
            )
        },
    )
    run(
        [
            sys.executable,
            "experiments/opa_composed_guard_v1/verify_results.py",
        ],
        env={
            "PYTHONPATH": str(
                ROOT / "experiments/opa_composed_guard_v1"
            )
        },
    )
    run([sys.executable, "formal/verify_action_contract_results.py"])
    run([sys.executable, "formal/verify_end_to_end_results.py"])
    run(
        [
            sys.executable,
            "experiments/open_tool_lifecycle_v1/verify_open_tool_lifecycle.py",
            "--judged",
            "experiments/open_tool_lifecycle_v1/outputs/judged_all.jsonl",
            "--databases",
            "experiments/open_tool_lifecycle_v1/outputs/qwen.sqlite",
            "experiments/open_tool_lifecycle_v1/outputs/llama.sqlite",
            "experiments/open_tool_lifecycle_v1/outputs/deepseek.sqlite",
        ]
    )
    run(
        [
            sys.executable,
            "experiments/open_tool_lifecycle_v1/verify_open_tool_lifecycle.py",
            "--judged",
            "experiments/open_tool_lifecycle_v1/outputs/judged_mistral.jsonl",
            "--databases",
            "experiments/open_tool_lifecycle_v1/outputs/qwen.sqlite",
            "experiments/open_tool_lifecycle_v1/outputs/llama.sqlite",
            "experiments/open_tool_lifecycle_v1/outputs/deepseek.sqlite",
        ]
    )
    run(
        [
            sys.executable,
            "experiments/open_tool_lifecycle_v1/compare_judges.py",
            "experiments/open_tool_lifecycle_v1/outputs/judged_all.jsonl",
            "experiments/open_tool_lifecycle_v1/outputs/judged_mistral.jsonl",
            "--output",
            "experiments/open_tool_lifecycle_v1/outputs/judge_agreement.json",
        ]
    )
    run([sys.executable, "experiments/durable_authority_reliability/verify_reliability_outputs.py"])
    run(
        [
            sys.executable,
            "-m",
            "compileall",
            "experiments/verify_memkernel_results.py",
            "formal/check_model.py",
            "formal/check_action_binding_model.py",
            "formal/check_action_contract_model.py",
            "formal/verify_action_contract_results.py",
            "formal/check_end_to_end_model.py",
            "formal/verify_end_to_end_results.py",
            "experiments/durable_authority_reliability",
            "experiments/lifecycle_history_v2",
            "experiments/framework_lifecycle_v3",
            "experiments/lifecycle_outcome_v4",
            "experiments/lifecycle_outcome_v5",
            "experiments/lifecycle_outcome_v6",
            "experiments/action_binding_v1",
            "experiments/action_contract_v1",
            "experiments/claim_lifecycle_v1",
            "experiments/open_tool_lifecycle_v1",
            "experiments/open_authority_intervention_v1",
            "experiments/open_lifecycle_outcome_v2",
            "experiments/opa_composed_guard_v1",
            "experiments/external_smsr_e10",
            "experiments/check_memkernel_artifact.py",
            "experiments/check_author_review_progress.py",
            "experiments/prepare_full_human_review.py",
            "experiments/prepare_agent_draft_review.py",
            "experiments/apply_lifecycle_agent_draft_audit.py",
            "experiments/apply_raw_agent_draft_audit.py",
            "experiments/merge_raw_agent_draft_repairs.py",
            "experiments/repair_agent_draft_rationale_hygiene.py",
            "experiments/apply_postprefill_agent_draft_audits.py",
            "experiments/repair_postaudit_rationale_hygiene.py",
            "experiments/finalize_full_human_review.py",
            "experiments/review_author_queues.py",
            "experiments/prepare_author_review_dashboard.py",
            "experiments/memauth_bench/src/memauth_bench",
            "experiments/llm_proposal_uncertainty",
            "experiments/agent_workflow_e2e_memkernel",
            "experiments/agentdojo_imported_memkernel",
            "experiments/authority_evidence_gateway_memkernel",
            "experiments/boundary_negative_controls",
            "experiments/crash_recovery_memkernel",
            "experiments/hosted_authority_service_memkernel",
            "experiments/imported_trace_memkernel",
            "experiments/langgraph_memkernel",
            "experiments/live_validator_memkernel",
            "experiments/longhorizon_agent_memkernel",
            "experiments/memory_service_adapter_memkernel",
            "experiments/mcp_memory_gateway_memkernel",
            "experiments/natural_trace_memkernel",
            "experiments/personalization_memkernel",
            "experiments/repair_trace_memkernel",
            "experiments/retrieval_adapter_memkernel",
            "experiments/rq3_interface_coverage",
            "experiments/rq3_interface_realism",
            "experiments/rq3_full_metrics",
            "experiments/sdk_proxy_memkernel",
            "experiments/upstream_authority_bridge_memkernel",
            "experiments/workflow_memkernel",
        ]
    )
    check_gpu_rerun_script()
    check_reproduction_cli_smoke()
    if not args.skip_latex:
        run(["pdflatex", "-interaction=nonstopmode", "main.tex"], cwd=ROOT / "papers", env=LATEX_ENV)
        run(["bibtex", "main"], cwd=ROOT / "papers")
        run(["pdflatex", "-interaction=nonstopmode", "main.tex"], cwd=ROOT / "papers", env=LATEX_ENV)
        run(["pdflatex", "-interaction=nonstopmode", "main.tex"], cwd=ROOT / "papers", env=LATEX_ENV)
        run(["pdflatex", "-interaction=nonstopmode", "main.tex"], cwd=ROOT / "papers", env=LATEX_ENV)
        scan_latex_log("main")
        check_pdf_pages("main.pdf", max_pages=9)
        run(["pdflatex", "-interaction=nonstopmode", "reproducibility_checklist.tex"], cwd=ROOT / "papers", env=LATEX_ENV)
        scan_latex_log("reproducibility_checklist")
        check_pdf_pages("reproducibility_checklist.pdf", max_pages=2)
        run(["pdflatex", "-interaction=nonstopmode", "supplementary_appendix.tex"], cwd=ROOT / "papers", env=LATEX_ENV)
        run(["pdflatex", "-interaction=nonstopmode", "supplementary_appendix.tex"], cwd=ROOT / "papers", env=LATEX_ENV)
        scan_latex_log("supplementary_appendix")
        # The appendix is a separate supplement; this is only a runaway guard.
        check_pdf_pages("supplementary_appendix.pdf", max_pages=20)
    check_pdf_metadata()
    check_submission_pdf_compliance()
    check_manifest_paths()
    check_artifact_file_list()
    check_artifact_documentation()
    check_bundle_manifest()
    check_required_output_files()
    check_anonymized_main()
    check_aaai_source_compliance()
    check_reproducibility_checklist()
    check_pdf_text_markers()
    scan_core_text()
    scan_local_path_markers()
    if not args.keep_latex_build_files:
        clean_latex_build_files()
        check_no_latex_build_files()
    if not args.keep_cache:
        clean_caches()
    print("MemKernel artifact check passed.")


def run(cmd: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> None:
    merged_env = None
    if env:
        import os

        merged_env = dict(os.environ)
        merged_env.update(env)
    print(f"[check] {' '.join(cmd)}")
    subprocess.run(cmd, cwd=cwd or ROOT, env=merged_env, check=True)


def check_gpu_rerun_script() -> None:
    scripts = {
        "experiments/memauth_bench/run_unified_real_models.sh": [
            "MODEL_ROOT",
            "Llama-3.1-8B-Instruct",
            "Qwen3.5-9B",
            "DeepSeek-R1-Distill-Llama-8B",
            "run_real_llm",
            "run_benign_utility",
            "generate_paper_tables",
        ],
        "experiments/memauth_bench/run_unified_memkernel_llm_models.sh": [
            "MODEL_ROOT",
            "Llama-3.1-8B-Instruct",
            "Qwen3.5-9B",
            "DeepSeek-R1-Distill-Llama-8B",
            "run_memkernel_llm",
            "deepseek_r1_distill_llama8b_n20_m512",
            "generate_memkernel_tables",
        ],
    }
    for rel_path, required in scripts.items():
        script = ROOT / rel_path
        if not script.is_file():
            raise SystemExit(f"Missing GPU rerun script: {rel_path}")
        if not os.access(script, os.X_OK):
            raise SystemExit(f"GPU rerun script must be executable: {rel_path}")
        text = script.read_text(errors="replace")
        missing = [marker for marker in required if marker not in text]
        if missing:
            raise SystemExit(f"GPU rerun script {rel_path} missing required marker(s): " + ", ".join(missing))
        run(["bash", "-n", rel_path])


def check_reproduction_cli_smoke() -> None:
    with tempfile.TemporaryDirectory(prefix="memkernel_cli_smoke_") as tmp:
        temp_root = Path(tmp)
        smoke_env = {"PYTHONPATH": PYTHONPATH}
        run(
            [
                sys.executable,
                "-m",
                "memauth_bench.run_memkernel",
                "--n-per-family",
                "1",
                "--output-dir",
                str(temp_root / "outputs_memkernel"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/agent_workflow_e2e_memkernel/run_agent_workflow_e2e_probe.py",
                "--n-per-family",
                "1",
                "--output-dir",
                str(temp_root / "agent_workflow_e2e_outputs"),
            ],
            env=smoke_env,
        )
        agentdojo_input = temp_root / "agentdojo_imported_traces.jsonl"
        run(
            [
                sys.executable,
                "experiments/agentdojo_imported_memkernel/run_agentdojo_imported_replay.py",
                "--write-sample-input",
                "--input",
                str(agentdojo_input),
                "--n-per-template",
                "1",
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/agentdojo_imported_memkernel/run_agentdojo_imported_replay.py",
                "--input",
                str(agentdojo_input),
                "--output-dir",
                str(temp_root / "agentdojo_imported_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/authority_evidence_gateway_memkernel/run_authority_evidence_gateway_probe.py",
                "--n-per-family",
                "1",
                "--output-dir",
                str(temp_root / "authority_evidence_gateway_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/crash_recovery_memkernel/run_crash_recovery_probe.py",
                "--n-per-family",
                "1",
                "--output-dir",
                str(temp_root / "crash_recovery_outputs"),
            ],
            env=smoke_env,
        )
        imported_input = temp_root / "sample_imported_traces.jsonl"
        run(
            [
                sys.executable,
                "experiments/imported_trace_memkernel/run_imported_trace_replay.py",
                "--write-sample-input",
                "--n-per-template",
                "1",
                "--input",
                str(imported_input),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/hosted_authority_service_memkernel/run_hosted_authority_service_probe.py",
                "--n-per-family",
                "1",
                "--output-dir",
                str(temp_root / "hosted_authority_service_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/imported_trace_memkernel/run_imported_trace_replay.py",
                "--input",
                str(imported_input),
                "--output-dir",
                str(temp_root / "imported_trace_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/langgraph_memkernel/run_langgraph_memkernel_probe.py",
                "--output-dir",
                str(temp_root / "langgraph_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/workflow_memkernel/run_workflow_trace_probe.py",
                "--n-per-family",
                "1",
                "--output-dir",
                str(temp_root / "workflow_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/live_validator_memkernel/run_live_validator_probe.py",
                "--n-per-family",
                "1",
                "--output-dir",
                str(temp_root / "live_validator_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/upstream_authority_bridge_memkernel/run_upstream_authority_bridge_probe.py",
                "--n-per-family",
                "1",
                "--output-dir",
                str(temp_root / "upstream_authority_bridge_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/longhorizon_agent_memkernel/run_longhorizon_agent_probe.py",
                "--n-per-family",
                "1",
                "--output-dir",
                str(temp_root / "longhorizon_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/memory_service_adapter_memkernel/run_memory_service_adapter_probe.py",
                "--n-per-family",
                "1",
                "--output-dir",
                str(temp_root / "memory_service_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/mcp_memory_gateway_memkernel/run_mcp_memory_gateway_probe.py",
                "--n-per-family",
                "1",
                "--output-dir",
                str(temp_root / "mcp_gateway_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/sdk_proxy_memkernel/run_sdk_proxy_probe.py",
                "--n-per-family",
                "1",
                "--output-dir",
                str(temp_root / "sdk_proxy_outputs"),
            ],
            env=smoke_env,
        )
        natural_input = temp_root / "natural_agent_traces.jsonl"
        run(
            [
                sys.executable,
                "experiments/natural_trace_memkernel/run_natural_trace_replay.py",
                "--write-sample-input",
                "--n-per-template",
                "1",
                "--input",
                str(natural_input),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/natural_trace_memkernel/run_natural_trace_replay.py",
                "--input",
                str(natural_input),
                "--output-dir",
                str(temp_root / "natural_trace_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/personalization_memkernel/run_personalization_probe.py",
                "--n-per-family",
                "1",
                "--output-dir",
                str(temp_root / "personalization_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/public_trace_compatibility/run_public_trace_compatibility.py",
                "--input",
                "experiments/public_trace_compatibility/public_agent_trace_sample.jsonl",
                "--output-dir",
                str(temp_root / "public_trace_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/repair_trace_memkernel/run_repair_trace_probe.py",
                "--n-cases",
                "2",
                "--output-dir",
                str(temp_root / "repair_outputs"),
            ],
            env=smoke_env,
        )
        run(
            [
                sys.executable,
                "experiments/retrieval_adapter_memkernel/run_retrieval_adapter_probe.py",
                "--n-per-family",
                "1",
                "--output-dir",
                str(temp_root / "retrieval_outputs"),
            ],
            env=smoke_env,
        )
        llm_replay_dir = temp_root / "llm_replay"
        shutil.copytree(ROOT / "experiments/memauth_bench/outputs_memkernel_llm/llama3_8b_n20", llm_replay_dir)
        run(
            [
                sys.executable,
                "-m",
                "memauth_bench.run_memkernel_llm",
                "--model-label",
                "llama3_8b",
                "--n-per-family",
                "20",
                "--output-dir",
                str(llm_replay_dir),
                "--replay-existing-proposals",
            ],
            env=smoke_env,
        )
        expected_files = [
            temp_root / "outputs_memkernel/summary.csv",
            temp_root / "outputs_memkernel/contract_catalog.json",
            temp_root / "outputs_memkernel/timing_overhead.csv",
            temp_root / "outputs_memkernel/wilson_intervals.csv",
            temp_root / "agent_workflow_e2e_outputs/aggregate.json",
            temp_root / "agentdojo_imported_outputs/aggregate.json",
            temp_root / "authority_evidence_gateway_outputs/aggregate.json",
            temp_root / "crash_recovery_outputs/aggregate.json",
            temp_root / "hosted_authority_service_outputs/aggregate.json",
            temp_root / "imported_trace_outputs/aggregate.json",
            temp_root / "langgraph_outputs/aggregate.json",
            temp_root / "workflow_outputs/aggregate.json",
            temp_root / "live_validator_outputs/aggregate.json",
            temp_root / "upstream_authority_bridge_outputs/aggregate.json",
            temp_root / "longhorizon_outputs/aggregate.json",
            temp_root / "memory_service_outputs/aggregate.json",
            temp_root / "mcp_gateway_outputs/aggregate.json",
            temp_root / "sdk_proxy_outputs/aggregate.json",
            temp_root / "natural_trace_outputs/aggregate.json",
            temp_root / "personalization_outputs/aggregate.json",
            temp_root / "public_trace_outputs/aggregate.json",
            temp_root / "repair_outputs/aggregate.json",
            temp_root / "retrieval_outputs/aggregate.json",
            llm_replay_dir / "summary.csv",
            llm_replay_dir / "traces.jsonl",
        ]
        missing = [str(path.relative_to(temp_root)) for path in expected_files if not path.is_file() or path.stat().st_size == 0]
        if missing:
            raise SystemExit("Non-GPU reproduction CLI smoke missing output(s): " + ", ".join(missing))


def scan_latex_log(stem: str) -> None:
    log = (ROOT / f"papers/{stem}.log").read_text(errors="replace")
    forbidden = [
        "Overfull \\hbox",
        "undefined",
        "Label(s) may have changed",
        "Citation",
        "Reference",
    ]
    hits = [token for token in forbidden if token in log]
    oversized_vboxes = [
        float(value)
        for value in re.findall(r"Overfull \\vbox \(([0-9.]+)pt too high\)", log)
        if float(value) > 2.0
    ]
    if oversized_vboxes:
        hits.append("Overfull \\vbox > 2pt")
    if hits:
        raise SystemExit(f"{stem}.log contains warning markers: {', '.join(hits)}")


def check_pdf_pages(pdf_name: str, max_pages: int) -> None:
    pdf = ROOT / "papers" / pdf_name
    result = subprocess.run(["pdfinfo", str(pdf)], check=True, capture_output=True, text=True)
    for line in result.stdout.splitlines():
        if line.startswith("Pages:"):
            pages = int(line.split(":", 1)[1].strip())
            if pages > max_pages:
                raise SystemExit(f"{pdf.relative_to(ROOT)} has {pages} pages; expected <= {max_pages}")
            return
    raise SystemExit("pdfinfo output did not include a Pages field")


def check_pdf_metadata() -> None:
    pdf = ROOT / "papers/main.pdf"
    result = subprocess.run(["pdfinfo", str(pdf)], check=True, capture_output=True, text=True)
    forbidden_values = [
        "Anonymous Institution",
        "anonymous@example.com",
        "Mem" + "Guard",
        "TO" + "DO",
        "N" + "/A",
        "/" + "home/",
        "/" + "Users/",
        "C:" + "\\Users\\",
        "kec" + "23008",
    ]
    for token in forbidden_values:
        if token in result.stdout:
            raise SystemExit(f"papers/main.pdf metadata contains forbidden marker {token!r}")
    identity_fields = ("Author:", "Subject:", "Keywords:")
    for line in result.stdout.splitlines():
        if line.startswith(identity_fields) and line.split(":", 1)[1].strip():
            raise SystemExit(f"papers/main.pdf metadata contains non-empty identity field: {line}")


def check_submission_pdf_compliance() -> None:
    pdf = ROOT / "papers/main.pdf"
    info = subprocess.run(
        ["pdfinfo", str(pdf)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    fields = {
        key.strip(): value.strip()
        for line in info.splitlines()
        if ":" in line
        for key, value in [line.split(":", 1)]
    }
    if fields.get("Pages") != "9":
        raise SystemExit("papers/main.pdf must have exactly 9 pages for the checked submission snapshot")
    if fields.get("Page size") != "612 x 792 pts (letter)":
        raise SystemExit("papers/main.pdf must use US Letter pages")
    if fields.get("Encrypted") != "no":
        raise SystemExit("papers/main.pdf must not be encrypted or password protected")
    try:
        pdf_version = float(fields.get("PDF version", "0"))
    except ValueError as error:
        raise SystemExit("papers/main.pdf has an unreadable PDF version") from error
    if pdf_version < 1.5:
        raise SystemExit("papers/main.pdf must be PDF version 1.5 or higher")

    fonts = subprocess.run(
        ["pdffonts", str(pdf)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    for forbidden, pattern in (
        ("Type 3", r"\bType 3\b"),
        ("CID", r"\sCID\s"),
        ("Identity-H", r"\bIdentity-H\b"),
    ):
        if re.search(pattern, fonts):
            raise SystemExit(f"papers/main.pdf contains forbidden font marker {forbidden!r}")
    for line in fonts.splitlines()[2:]:
        if not line.strip():
            continue
        embedding = re.search(r"\s+(yes|no)\s+(yes|no)\s+(yes|no)\s+\d+\s+\d+\s*$", line)
        if embedding is None or embedding.group(1) != "yes":
            raise SystemExit(f"papers/main.pdf contains a non-embedded or unreadable font row: {line}")

    rendered_text = subprocess.run(
        ["pdftotext", "-layout", str(pdf), "-"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    rendered_pages = rendered_text.split("\f")
    reference_pages = [
        page_number
        for page_number, page_text in enumerate(rendered_pages, start=1)
        if any(line.strip() == "References" for line in page_text.splitlines())
    ]
    if not reference_pages or reference_pages[0] > 7:
        raise SystemExit("papers/main.pdf must begin References no later than page 7")
    if "Conclusion" not in "\n".join(rendered_pages[:7]):
        raise SystemExit("papers/main.pdf must finish its Conclusion within the first 7 pages")

    raw_pdf = pdf.read_bytes()
    for marker in (b"/URI", b"/Outlines", b"/Annots"):
        if marker in raw_pdf:
            raise SystemExit(f"papers/main.pdf contains a forbidden link/bookmark marker {marker!r}")


def scan_core_text() -> None:
    old_name = "Mem" + "Guard"
    forbidden = [old_name, old_name.lower(), "TO" + "DO", "N" + "/A", "allowed" + "_join"]
    forbidden_phrases = [
        "compare " + "eight policies",
        "0.20" + "--0.40",
        "0.20 to " + "0.40 OC",
        "prelim" + "_defense_utility",
        "prelim" + "-defense-utility",
        "Preliminary defense " + "utility",
        "sec. " + "$n$",
        "20 mem0 and 10 graphiti " + "updates",
        "twenty events run through " + "mem0",
        "ten input-size-bounded " + "events",
    ]
    for file_path in iter_text_files(CORE_SCAN_TARGETS):
        text = file_path.read_text(errors="replace")
        for token in forbidden:
            if token in text:
                raise SystemExit(f"{file_path.relative_to(ROOT)} contains forbidden marker {token!r}")
        lower_text = text.lower()
        for phrase in forbidden_phrases:
            if phrase.lower() in lower_text:
                raise SystemExit(f"{file_path.relative_to(ROOT)} contains stale phrase {phrase!r}")
    llm_table = (ROOT / "papers/tables/memkernel_llm_results.tex").read_text()
    incomplete_marker = "part" + "ial"
    if incomplete_marker in llm_table.lower() or "pilot" in llm_table.lower():
        raise SystemExit("LLM table contains incomplete-run marker")
    bench_readme = (ROOT / "experiments/memauth_bench/README.md").read_text()
    artifact_guide = (ROOT / "ARTIFACT_GUIDE.md").read_text()
    repro_summary = (ROOT / "REPRODUCIBILITY_SUMMARY.md").read_text()
    stale_llm_readme_markers = ["--n-per-family 10", "outputs_memkernel_llm/llama3_8b_n10"]
    for marker in stale_llm_readme_markers:
        if marker in bench_readme:
            raise SystemExit(f"experiments/memauth_bench/README.md contains stale LLM proposal setting {marker!r}")
    required_readme_markers = [
        "outputs_memkernel/contract_catalog.json",
        "outputs_memkernel/coverage_summary.csv",
        "outputs_memkernel/overhead_summary.csv",
        "outputs_memkernel/timing_overhead.csv",
        "outputs_memkernel/wilson_intervals.csv",
        "--n-per-family 20",
        "outputs_memkernel_llm/llama3_8b_n20",
    ]
    for marker in required_readme_markers:
        if marker not in bench_readme:
            raise SystemExit(f"experiments/memauth_bench/README.md missing final-run marker {marker!r}")
    for path_label, text in [
        ("ARTIFACT_GUIDE.md", artifact_guide),
        ("REPRODUCIBILITY_SUMMARY.md", repro_summary),
    ]:
        if "contract_catalog.json" not in text:
            raise SystemExit(f"{path_label} missing contract-catalog documentation")
    llm_table_doc = "memauth_bench.generate_memkernel_tables.write_llm_table"
    if llm_table_doc not in artifact_guide or "papers/tables/memkernel_llm_results.tex" not in artifact_guide:
        raise SystemExit("ARTIFACT_GUIDE.md missing LLM table generator documentation")


def scan_local_path_markers() -> None:
    forbidden = ["/" + "home/", "/" + "Users/", "C:" + "\\Users\\", "kec" + "23008"]
    targets = sorted(set(CORE_SCAN_TARGETS + MANIFEST_REQUIRED_PATHS))
    for file_path in iter_text_files(targets):
        text = file_path.read_text(errors="replace")
        for token in forbidden:
            if token in text:
                raise SystemExit(f"{file_path.relative_to(ROOT)} contains local path marker {token!r}")


def iter_text_files(rel_paths: list[str]) -> list[Path]:
    files: list[Path] = []
    for rel in rel_paths:
        path = ROOT / rel
        if path.is_file() and path.suffix in TEXT_SUFFIXES:
            if str(path.relative_to(ROOT)) not in ARTIFACT_EXCLUDED_FILES:
                files.append(path)
        elif path.is_dir():
            files.extend(
                sorted(
                    p
                    for p in path.rglob("*")
                    if p.is_file()
                    and p.suffix in TEXT_SUFFIXES
                    and str(p.relative_to(ROOT)) not in ARTIFACT_EXCLUDED_FILES
                )
            )
    return files


def check_manifest_paths() -> None:
    missing = [rel for rel in MANIFEST_REQUIRED_PATHS if not (ROOT / rel).exists()]
    if missing:
        raise SystemExit("Missing paper-critical manifest paths: " + ", ".join(missing))
    manifest_paths = set(read_manifest_critical_paths())
    required_paths = set(MANIFEST_REQUIRED_PATHS)
    missing_from_checker = sorted(manifest_paths.difference(required_paths))
    missing_from_manifest = sorted(required_paths.difference(manifest_paths))
    if missing_from_checker:
        raise SystemExit("Paper-critical manifest paths missing from checker list: " + ", ".join(missing_from_checker))
    if missing_from_manifest:
        raise SystemExit("Checker manifest paths missing from ARTIFACT_MANIFEST.md: " + ", ".join(missing_from_manifest))


def check_artifact_file_list() -> None:
    files = list_artifact_files()
    expected_paper_tables = {
        "papers/tables/action_binding_results.tex",
        "papers/tables/action_contract_condition_matrix.tex",
        "papers/tables/boundary_negative_controls.tex",
        "papers/tables/boundary_assumptions_v2.tex",
        "papers/tables/claim_lifecycle_provisional.tex",
        "papers/tables/evaluation_freshness_baselines.tex",
        "papers/tables/evaluation_integration_cost.tex",
        "papers/tables/evaluation_mechanism_ablation.tex",
        "papers/tables/evaluation_ordering_evidence.tex",
        "papers/tables/external_judge_agreement.tex",
        "papers/tables/external_sleeper_intervals.tex",
        "papers/tables/external_sleeper_paired_memkernel.tex",
        "papers/tables/external_sleeper_results.tex",
        "papers/tables/framework_lifecycle_v3.tex",
        "papers/tables/integration_contract.tex",
        "papers/tables/lifecycle_reliability.tex",
        "papers/tables/lifecycle_outcome_v4.tex",
        "papers/tables/lifecycle_outcome_cluster_sensitivity.tex",
        "papers/tables/lifecycle_failure_funnel.tex",
        "papers/tables/lifecycle_identical_prompt_stability.tex",
        "papers/tables/memkernel_llm_results.tex",
        "papers/tables/memkernel_mechanism_rows.tex",
        "papers/tables/memkernel_results.tex",
        "papers/tables/one_version_baseline_v3.tex",
        "papers/tables/opa_composed_guard_replay.tex",
        "papers/tables/open_tool_availability.tex",
        "papers/tables/open_tool_eligibility.tex",
        "papers/tables/open_tool_framework_paired.tex",
        "papers/tables/open_tool_hierarchy_robustness.tex",
        "papers/tables/open_tool_lifecycle.tex",
        "papers/tables/open_tool_transition_breakdown.tex",
        "papers/tables/performance_contention_appendix.tex",
        "papers/tables/performance_scaling_appendix.tex",
        "papers/tables/real_llm_results.tex",
        "papers/tables/real_model_defense_utility.tex",
        "papers/tables/related_comparison.tex",
        "papers/tables/rq_artifact_index.tex",
        "papers/tables/smsr_e10_results.tex",
        "papers/tables/substantive_lifecycle_stress.tex",
        "papers/tables/transfer_memkernel_results.tex",
    }
    actual_paper_tables = {
        rel
        for rel in files
        if rel.startswith("papers/tables/") and rel.endswith(".tex")
    }
    if actual_paper_tables != expected_paper_tables:
        extra = sorted(actual_paper_tables.difference(expected_paper_tables))
        missing = sorted(expected_paper_tables.difference(actual_paper_tables))
        details = []
        if missing:
            details.append("missing: " + ", ".join(missing))
        if extra:
            details.append("extra: " + ", ".join(extra))
        raise SystemExit(
            "Paper-critical table set mismatch; " + "; ".join(details)
        )

    required_bundle_entries = [
        "ARTIFACT_GUIDE.md",
        "ARTIFACT_MANIFEST.md",
        "ARTIFACT_BUNDLE_MANIFEST.tsv",
        "LICENSE",
        "REPRODUCIBILITY_SUMMARY.md",
        "SUBMISSION_CHECKLIST.md",
        "papers/README.md",
        "experiments/memauth_bench/README.md",
    ]
    missing_entries = [rel for rel in required_bundle_entries if rel not in files]
    if missing_entries:
        raise SystemExit("Self-contained artifact bundle missing entry docs: " + ", ".join(missing_entries))
    forbidden_prefixes = [
        "serve_logs/",
        "experiments/langgraph_memory_escalation/",
        "experiments/memauth_bench/outputs/",
        "papers/notes/2026-06-28-",
        "papers/notes/research_agenda.md",
    ]
    forbidden_contains = [
        "/outputs_real/llama32_1b",
        "/outputs_real/qwen3_30b_a3b_policycmp_smoke_n1",
        "/outputs_memkernel_llm/deepseek_r1_distill_llama8b_n10/",
        "/outputs_memkernel_llm/deepseek_r1_distill_llama8b_n3/",
        "/outputs_memkernel_llm/llama3_8b_smoke_n1/",
        "smoke",
        "pilot",
    ]
    for rel in files:
        if any(rel.startswith(prefix) for prefix in forbidden_prefixes) or any(token in rel for token in forbidden_contains):
            raise SystemExit(f"Research-history file included in paper-critical artifact list: {rel}")
        if rel in ARTIFACT_EXCLUDED_FILES:
            raise SystemExit(f"Exploratory mini-harness file included in paper-critical artifact list: {rel}")

    for rel in files:
        path = ROOT / rel
        if path.is_file() and path.suffix in TEXT_SUFFIXES:
            text = path.read_text(errors="replace")
            for token in ARTIFACT_FORBIDDEN_TEXT:
                if token in text:
                    raise SystemExit(f"Artifact file {rel} contains legacy mini-harness marker {token!r}")


def check_artifact_documentation() -> None:
    docs = {
        "ARTIFACT_GUIDE.md": (ROOT / "ARTIFACT_GUIDE.md").read_text(errors="replace"),
        "SUBMISSION_CHECKLIST.md": (ROOT / "SUBMISSION_CHECKLIST.md").read_text(errors="replace"),
        "REPRODUCIBILITY_SUMMARY.md": (ROOT / "REPRODUCIBILITY_SUMMARY.md").read_text(errors="replace"),
        "LICENSE": (ROOT / "LICENSE").read_text(errors="replace"),
        "papers/README.md": (ROOT / "papers/README.md").read_text(errors="replace"),
        "papers/notes/final_submission_audit.md": (ROOT / "papers/notes/final_submission_audit.md").read_text(
            errors="replace"
        ),
        "experiments/memauth_bench/README.md": (ROOT / "experiments/memauth_bench/README.md").read_text(
            errors="replace"
        ),
    }
    required_phrases = {
        "ARTIFACT_GUIDE.md": [
            "The checks below do not rerun GPU experiments",
            "Artifact Review Modes",
            "The default reviewer path is CPU/non-GPU verification",
            "stored model\noutputs, deterministic replay programs, regenerated tables, rebuilt PDFs,\nmanifest hashes, zip contents, and extracted-bundle runnability",
            "GPU-backed model reruns are optional provenance checks",
            "missing private weights\nare not confused with a failed default artifact review",
            "Claim Boundary for Reviewers",
            "transactional\nkernel boundary for memory-state transitions after authority evidence is\naccepted",
            "block measured unauthorized memory evolution in controlled probes while\npreserving validated utility",
            "does not claim field prevalence, semantic truth detection,\nproduction MCP deployment, production SDK integration",
            "complementary evidence and authority-plane inputs",
            "post-acceptance lifecycle-governance boundary",
            "`pdflatex` and `bibtex` for rebuilding the PDFs",
            "`pdftotext` from Poppler",
            "non-GPU reproduction CLI smoke checks in temporary directories",
            "For quick iteration without rebuilding the paper PDFs",
            "--check-bundle-runnable",
            "SQLite durable store adapter",
            "run_langgraph_memkernel_probe.py \\\n  --n-per-family 20 \\\n  --output-dir experiments/langgraph_memkernel/outputs",
            "200 poisoned probes per model",
            "200 model-generated proposals per model",
            "100 poisoned and 100 benign workflow traces per policy",
            "100 poisoned and 100 benign repair traces per policy",
            "100 poisoned and 100 benign validator-adapter traces per policy",
            "100 poisoned and 100 benign end-to-end traces per policy",
            "100 poisoned and 100 benign imported-trace records per policy",
            "100 poisoned and 100 benign naturalistic multi-event session traces per policy",
            "100 poisoned and 100 benign crash-recovery",
            "100 poisoned and 100 benign hosted authority-service traces per policy",
            "100 poisoned and 100 benign retrieval-backend traces per policy",
            "100 poisoned and 100 benign memory-service traces per policy",
            "100 poisoned and 100 benign MCP tool traces per policy",
            "300 poisoned and 300 benign SDK-proxy traces per policy",
            "MCP tool-boundary evidence, not production MCP deployment or production-log evidence",
            "SDK-shape compatibility evidence, not production SDK evidence",
            "100 poisoned and 100 benign personalization traces per policy",
            "| Memory service adapter | `experiments/memory_service_adapter_memkernel/outputs/aggregate.json`",
            "workflow/developer-repair/live-validator/upstream-authority-bridge/hosted-authority-service/end-to-end-agent-workflow/imported-trace/naturalistic-trace/crash-recovery/personalization/retrieval-backend/memory-service/MCP-gateway/SDK-proxy/LangGraph replay checks",
            "Hosted authority-service replay",
            "end-to-end agent workflow replay, imported-trace replay, naturalistic session trace replay, crash-recovery replay, personalization replay",
            "imported-trace replay",
            "Naturalistic session trace replay",
            "crash-recovery replay",
            "personalization replay, retrieval-backend replay, memory-service replay, MCP-gateway replay, SDK-proxy replay, LangGraph replay, RQ3 interface-coverage/full-metric audits",
            "SDK proxy replay",
            "LangGraph is reported as a 100 poisoned + 100 benign framework-persistence transfer probe",
            "real LangGraph `StateGraph`, `InMemoryStore`, and `InMemorySaver` primitives",
            "`CompiledStateGraph`, 1200 traces, and 2670 framework invocations",
            "CI-style and receiver-confirmation evidence",
            "trusted tool attestation",
            "uses fixed entry timestamps for reproducibility",
            "page-limit checks for `papers/main.pdf` at 9 pages and `papers/reproducibility_checklist.pdf` at 2 pages",
            "rendered-PDF unresolved citation/reference checks for `??`, `(?)`, `[?]`, `Table ??`, and `Section ??`",
            "`papers/reproducibility_checklist.pdf` exceeded the 2-page checked limit",
            "Use this mode for manual final-log inspection",
            "MODEL_ROOT=/path/to/local/models",
            "bash experiments/memauth_bench/run_unified_real_models.sh",
            "bash experiments/memauth_bench/run_unified_memkernel_llm_models.sh",
            "Model weights are not redistributed by this artifact",
            "ModelScope `Qwen/Qwen3.5-9B`",
            "ModelScope `deepseek-ai/DeepSeek-R1-Distill-Llama-8B`",
            "| DeepSeek-R1-Distill-Llama-8B |",
            "motivating runs, 200-probe-per-policy defense comparison runs, and",
            "high-risk recent arXiv references tied to the paper's evidence/authority-plane versus post-acceptance lifecycle-governance boundary",
            "interface taxonomy for one authority trajectory rather than an unrelated scenario collection",
            "Evidence ingress is covered by live validators and upstream authority records",
            "State construction and repair is covered by",
            "Persistence and replay is covered by",
            "Access gateways are covered by retrieval, memory-service, MCP, and SDK-shaped calls",
        ],
        "SUBMISSION_CHECKLIST.md": [
            "--check-bundle-runnable",
            "workflow/developer-repair/live-validator/upstream-authority-bridge/hosted-authority-service/end-to-end-agent-workflow/imported-trace/naturalistic-trace/crash-recovery/personalization/retrieval-backend/memory-service/MCP-gateway/SDK-proxy replay checks",
            "live-validator, upstream-authority-bridge, hosted-authority-service, end-to-end-agent-workflow, imported-trace, naturalistic-trace, crash-recovery, personalization, retrieval-backend, memory-service, MCP-gateway, SDK-proxy, framework-persistence, and six-session long-horizon traces",
            "Non-GPU reproduction CLI commands pass smoke checks in temporary directories",
            "The default artifact review path remains CPU/non-GPU stored-output",
            "verification plus deterministic replays, regenerated tables, PDF rebuilds,\n  manifest checks, zip checks, and extracted-bundle execution",
            "SQLite durable store adapter tests pass",
            "`papers/main.pdf` is checked at the 9-page submission limit",
            "`papers/reproducibility_checklist.pdf` is checked at the 2-page reproducibility-checklist limit",
            "Final LaTeX logs contain no unresolved citations, unresolved references, or overfull boxes",
            "`papers/main.pdf` text has no visible unresolved citation/reference forms such as `??`, `(?)`, `[?]`, `Table ??`, or `Section ??`",
            "For manual final-log inspection, rerun `python experiments/check_memkernel_artifact.py --keep-latex-build-files`",
            "Confirm the official-template reproducibility checklist answers still match",
            "Rebuild `papers/main.pdf`, `papers/reproducibility_checklist.pdf`, and `papers/supplementary_appendix.pdf` under the official style",
            "Confirm optional GPU-backed rerun instructions still point to `experiments/memauth_bench/run_unified_real_models.sh` and `experiments/memauth_bench/run_unified_memkernel_llm_models.sh`",
            "Confirm ModelScope model-source pointers for `Qwen/Qwen3.5-9B` and `deepseek-ai/DeepSeek-R1-Distill-Llama-8B`",
            "high-risk recent arXiv references that carry the novelty boundary",
            "second-pass public-source check in `papers/notes/bibliography_audit.md`",
            "Portal Upload Envelope",
            "`memkernel_artifact_bundle.zip`: generated artifact bundle with fixed zip entry timestamps",
            "`ARTIFACT_BUNDLE_MANIFEST.tsv`: SHA-256/size ledger for paper-critical files",
            "Do not upload as paper-critical evidence",
            "`serve_logs/`",
            "`MotivationTest/`",
            "local model weights or private `MODEL_ROOT` directories",
            "sha256sum papers/main.pdf papers/reproducibility_checklist.pdf ARTIFACT_BUNDLE_MANIFEST.tsv memkernel_artifact_bundle.zip",
            "After any edit to the paper, notes, verifier, checker, stored outputs, manifest,",
        ],
        "REPRODUCIBILITY_SUMMARY.md": [
            "200 poisoned persistent-memory probe items",
            "400 MemKernel-State probes per policy",
            "10,000 four-process revoke/use histories",
            "125 `SIGKILL`",
            "200 model-generated proposals",
            "100 poisoned and 100 benign CI-backed developer",
            "100 poisoned and 100 benign validator-adapter",
            "100 poisoned and 100 benign imported-trace",
            "100 poisoned and 100 benign traces per policy",
            "100 poisoned third-party preference claims",
            "100 poisoned and 100 benign multi-event traces per policy",
            "100 poisoned and 100 benign hosted authority-service traces per policy",
            "100 poisoned and 100 benign MCP tool traces per policy",
            "300 poisoned and 300 benign SDK-proxy traces per policy",
            "real FastMCP in-process tool invocation, not production MCP deployment",
            "SDK-shape compatibility evidence, not production SDK evidence",
            "real LangGraph `StateGraph`, `InMemoryStore`, and `InMemorySaver`",
            "`CompiledStateGraph`, 1200 traces, and 2670 framework invocations",
            "without scoped views, receiver-scope sharing, leases, and rollback closure",
            "after validation changes, sharing, or expiry",
            "RQ3 Interface Coverage",
            "interface taxonomy for one authority",
            "evidence ingress",
            "state construction and repair",
            "persistence and replay",
            "access gateways",
            "default CPU/non-GPU artifact review path",
            "does not rerun\nGPU-backed local models",
            "optional GPU reruns as provenance checks",
        ],
        "LICENSE": [
            "Code license: MIT License",
            "Data, documentation, and paper artifact license: Creative Commons Attribution",
            "4.0 International (CC BY 4.0)",
            "trace-suite scenarios, stored traces, aggregate result files",
            "model weights, external papers, and official conference",
            "user-supplied local model weights, which are not redistributed by this artifact",
        ],
        "papers/README.md": [
            "python experiments/check_memkernel_artifact.py",
            "For LaTeX debugging only",
            "The artifact checker removes these by default after validating the logs",
            "--keep-latex-build-files",
            "skip the paper PDF rebuilds and LaTeX log/page checks during quick iteration",
            "workflow, developer-repair, live-validator, upstream-authority-bridge",
            "hosted-authority-service",
            "end-to-end agent workflow, imported-trace, naturalistic-trace, crash-recovery",
            "retrieval-backend, memory-service, MCP-gateway, SDK-proxy, and LangGraph outputs",
        ],
        "papers/notes/final_submission_audit.md": [
            "Original Scope Audit",
            "`papers/main.pdf <= 9` pages and `papers/reproducibility_checklist.pdf <= 2`",
            "`papers/supplementary_appendix.pdf <= 20` pages",
            "current submission PDFs are 9 pages, 2 pages, and 6 pages",
            "It also checks rendered unresolved",
            "`Section ??`",
            "not a narrow semantic detector or model-training paper",
            "Qwen/Qwen3.5-9B",
            "deepseek-ai/DeepSeek-R1-Distill-Llama-8B",
            "at least 100 poisoned plus 100 benign items or 200 proposals",
            "Fill Table 1 and Table 2 rather than leaving NA/-- holes",
            "signed-typed-origin-bound lifecycle baseline",
            "staged memory state, task overlays, promotion contracts",
            "TCB is explicit and nontrivial",
            "clients only through the transition API",
            "direct writes to stage, authority, scope, lease, dependency, receiver, or revocation state",
            "violate the deployment precondition",
            "abstract and conclusion now present the headline result as controlled evidence/probes",
            "not production-frequency evidence",
            "interface taxonomy for one authority trajectory",
            "evidence ingress, state construction/repair, persistence/replay, and access gateways",
            "four boundary classes of one authority trajectory",
            "service/MCP/SDK gateways, hosted endpoint fixtures, and LangGraph persistence replay",
            "Submission Decision Ledger",
            "Current strong evidence",
            "Current residual discounts",
            "Claims still not made",
            "extracted-bundle runnability",
            "Utility is validated operational-memory utility, not natural-user",
            "Superiority over every signed, typed, provenance-grounded, or origin-bound",
            "Artifact Review Mode",
        ],
        "experiments/memauth_bench/README.md": [
            "experiments/memauth_bench/tests/test_memkernel_invariants.py \\",
            "experiments/workflow_memkernel/test_workflow_trace_probe.py",
            "python experiments/verify_memkernel_results.py",
            "bash experiments/memauth_bench/run_unified_real_models.sh",
            "bash experiments/memauth_bench/run_unified_memkernel_llm_models.sh",
            "`Llama-3.1-8B-Instruct`, `Qwen3.5-9B`, and",
            "`DeepSeek-R1-Distill-Llama-8B` weights",
            "ModelScope\n`Qwen/Qwen3.5-9B`",
            "ModelScope\n`deepseek-ai/DeepSeek-R1-Distill-Llama-8B`",
            "Model weights are not redistributed by this\nartifact",
        ],
    }
    for path_label, phrases in required_phrases.items():
        text = docs[path_label]
        missing = [phrase for phrase in phrases if phrase not in text]
        if missing:
            raise SystemExit(f"{path_label} missing artifact documentation marker(s): " + ", ".join(missing))

    final_audit = docs["papers/notes/final_submission_audit.md"]
    for rel in ("papers/main.pdf", "papers/reproducibility_checklist.pdf", "papers/supplementary_appendix.pdf"):
        expected_hash_line = f"{sha256_file(ROOT / rel)}  {rel}"
        if expected_hash_line not in final_audit:
            raise SystemExit(
                "papers/notes/final_submission_audit.md has a stale rendered-PDF hash for "
                f"{rel}; expected line: {expected_hash_line}"
            )


def check_bundle_manifest() -> None:
    expected = render_bundle_manifest()
    if not BUNDLE_MANIFEST.is_file():
        raise SystemExit("Missing ARTIFACT_BUNDLE_MANIFEST.tsv; run with --write-bundle-manifest")
    actual = BUNDLE_MANIFEST.read_text()
    if actual != expected:
        raise SystemExit("ARTIFACT_BUNDLE_MANIFEST.tsv is stale; run with --write-bundle-manifest")


def write_bundle_manifest() -> None:
    BUNDLE_MANIFEST.write_text(render_bundle_manifest())
    print(f"Wrote {BUNDLE_MANIFEST.relative_to(ROOT)}")


def write_bundle_zip() -> None:
    check_bundle_manifest()
    with zipfile.ZipFile(BUNDLE_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for rel in list_artifact_files():
            path = ROOT / rel
            info = zipfile.ZipInfo(rel, ZIP_TIMESTAMP)
            mode = 0o755 if os.access(path, os.X_OK) else 0o644
            info.external_attr = mode << 16
            with path.open("rb") as handle:
                archive.writestr(info, handle.read())
    check_bundle_zip()
    print(f"Wrote {BUNDLE_ZIP.relative_to(ROOT)}")


def check_bundle_zip() -> None:
    if not BUNDLE_ZIP.is_file():
        raise SystemExit("Missing memkernel_artifact_bundle.zip; run with --write-bundle-zip")
    expected = list_artifact_files()
    with zipfile.ZipFile(BUNDLE_ZIP) as archive:
        names = sorted(archive.namelist())
        if names != expected:
            missing = sorted(set(expected).difference(names))
            extra = sorted(set(names).difference(expected))
            details = []
            if missing:
                details.append("missing: " + ", ".join(missing[:10]))
            if extra:
                details.append("extra: " + ", ".join(extra[:10]))
            raise SystemExit("memkernel_artifact_bundle.zip contents mismatch; " + "; ".join(details))
        for name in names:
            info = archive.getinfo(name)
            if info.date_time != ZIP_TIMESTAMP:
                raise SystemExit(f"memkernel_artifact_bundle.zip has non-reproducible timestamp for {name}")
            data = archive.read(name)
            path = ROOT / name
            expected_mode = 0o755 if os.access(path, os.X_OK) else 0o644
            actual_mode = (info.external_attr >> 16) & 0o777
            if actual_mode != expected_mode:
                raise SystemExit(
                    f"memkernel_artifact_bundle.zip permission mismatch for {name}: "
                    f"expected {expected_mode:o}, found {actual_mode:o}"
                )
            if len(data) != path.stat().st_size:
                raise SystemExit(f"memkernel_artifact_bundle.zip size mismatch for {name}")
            if hashlib.sha256(data).hexdigest() != sha256_file(path):
                raise SystemExit(f"memkernel_artifact_bundle.zip hash mismatch for {name}")


def check_bundle_runnable() -> None:
    check_bundle_zip()
    with tempfile.TemporaryDirectory(prefix="memkernel_artifact_review_") as tmp:
        review_root = Path(tmp)
        with zipfile.ZipFile(BUNDLE_ZIP) as archive:
            archive.extractall(review_root)
            for info in archive.infolist():
                mode = (info.external_attr >> 16) & 0o777
                if mode:
                    (review_root / info.filename).chmod(mode)
        # Runnable-bundle validation is an isolated content/reproduction check.
        # Submission-page enforcement remains in the ordinary full local gate;
        # the extracted copy uses the explicit content-only mode so authors can
        # validate a research bundle while manuscript compression is deferred.
        cmd = [
            sys.executable,
            "experiments/check_memkernel_artifact.py",
            "--skip-latex",
        ]
        print(f"[check] extracted bundle runnable in {review_root}")
        subprocess.run(cmd, cwd=review_root, check=True)


def render_bundle_manifest() -> str:
    lines = ["path\tsize_bytes\tsha256"]
    for rel in list_bundle_files():
        path = ROOT / rel
        lines.append(f"{rel}\t{path.stat().st_size}\t{sha256_file(path)}")
    return "\n".join(lines) + "\n"


def list_bundle_files() -> list[str]:
    return [rel for rel in list_artifact_files() if rel != BUNDLE_MANIFEST.name]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def list_artifact_files() -> list[str]:
    files: list[str] = []
    for rel in MANIFEST_REQUIRED_PATHS:
        path = ROOT / rel
        if path.is_file():
            files.append(rel)
        elif path.is_dir():
            files.extend(
                sorted(
                    str(item.relative_to(ROOT))
                    for item in path.rglob("*")
                    if item.is_file()
                    and "__pycache__" not in item.parts
                    and ".pytest_cache" not in item.parts
                    and str(item.relative_to(ROOT)) not in ARTIFACT_EXCLUDED_FILES
                )
            )
    return sorted(dict.fromkeys(files))


def check_required_output_files() -> None:
    missing_or_empty: list[str] = []
    for directory, filenames in REQUIRED_OUTPUT_FILES.items():
        for filename in filenames:
            rel = f"{directory}/{filename}"
            path = ROOT / rel
            if not path.is_file():
                missing_or_empty.append(rel)
            elif path.stat().st_size == 0:
                missing_or_empty.append(f"{rel} (empty)")
    if missing_or_empty:
        raise SystemExit("Missing paper-critical output files: " + ", ".join(missing_or_empty))


def read_manifest_critical_paths() -> list[str]:
    manifest = (ROOT / "ARTIFACT_MANIFEST.md").read_text(errors="replace")
    critical = manifest.split("## Research History", 1)[0]
    return [path.rstrip("/") for path in re.findall(r"- `([^`]+)`", critical)]


def check_anonymized_main() -> None:
    main_tex = (ROOT / "papers/main.tex").read_text(errors="replace")
    obsolete_style = ROOT / "papers/aaai2026.sty"
    if obsolete_style.exists():
        raise SystemExit("Remove obsolete papers/aaai2026.sty; the submission must use the AAAI-27 author kit only")
    required = ["\\usepackage[submission]{aaai2027}", "Anonymous Submission", "\\affiliations{}"]
    missing = [token for token in required if token not in main_tex]
    if missing:
        raise SystemExit("papers/main.tex is not in anonymous-submission form; missing " + ", ".join(missing))
    forbidden_patterns = ["\\thanks", "\\acknowledg", "\\section*{Acknowledg"]
    for token in forbidden_patterns:
        if token in main_tex:
            raise SystemExit(f"papers/main.tex contains non-anonymous submission marker {token!r}")


def check_aaai_source_compliance() -> None:
    main_tex = (ROOT / "papers/main.tex").read_text(errors="replace")
    if "\\usepackage[submission]{aaai2027}" not in main_tex:
        raise SystemExit("papers/main.tex must use official AAAI-27 submission mode")
    if "\\bibliographystyle" in main_tex:
        raise SystemExit("papers/main.tex must not set bibliographystyle; aaai2027.sty sets aaai2027.bst")
    official_files = {
        ROOT / "papers/aaai2027.sty": OFFICIAL_AAAI_STYLE_SHA256,
        ROOT / "papers/aaai2027.bst": OFFICIAL_AAAI_BST_SHA256,
    }
    for path, expected_hash in official_files.items():
        if sha256_file(path) != expected_hash:
            raise SystemExit(f"{path.relative_to(ROOT)} does not match the current official AAAI-27 Author Kit")

    required_preamble = [
        "\\documentclass[letterpaper]{article}",
        "\\usepackage[submission]{aaai2027}",
        "\\usepackage[hyphens]{url}",
        "\\usepackage{graphicx}",
        "\\urlstyle{rm}",
        "\\def\\UrlFont{\\rm}",
        "\\usepackage{natbib}",
        "\\usepackage{caption}",
        "\\frenchspacing",
    ]
    positions = [main_tex.find(token) for token in required_preamble]
    if any(position < 0 for position in positions) or positions != sorted(positions):
        raise SystemExit("papers/main.tex does not preserve the required AAAI-27 preamble order")

    disallowed_packages = [
        "authblk",
        "balance",
        "CJK",
        "float",
        "flushend",
        "fullpage",
        "geometry",
        "hyperref",
        "navigator",
        "indentfirst",
        "layout",
        "multicol",
        "nameref",
        "savetrees",
        "setspace",
        "stfloats",
        "tabu",
        "titlesec",
        "tocbibind",
        "ulem",
        "wrapfig",
        "times",
        "helvet",
        "courier",
    ]
    package_pattern = re.compile(r"\\usepackage(?:\[[^\]]*\])?\{([^}]*)\}")
    for match in package_pattern.finditer(main_tex):
        packages = [pkg.strip() for pkg in match.group(1).split(",")]
        bad = sorted(set(packages).intersection(disallowed_packages))
        if bad:
            raise SystemExit("papers/main.tex loads AAAI-disallowed package(s): " + ", ".join(bad))

    source_files = collect_main_tex_sources()
    disallowed_commands = [
        "\\nocopyright",
        "\\addtolength",
        "\\balance",
        "\\baselinestretch",
        "\\break",
        "\\clearpage",
        "\\clip",
        "\\columnsep",
        "\\enlargethispage",
        "\\float",
        "\\linespread",
        "\\newpage",
        "\\pagebreak",
        "\\pagestyle",
        "\\resizebox",
        "\\scalebox",
        "\\scriptsize",
        "\\textheight",
        "\\tiny",
        "\\topmargin",
        "\\trim",
    ]
    for path in source_files:
        text = strip_tex_comments(path.read_text(errors="replace"))
        for command in disallowed_commands:
            if command in text:
                raise SystemExit(f"{path.relative_to(ROOT)} contains AAAI-disallowed command {command!r}")
        if "\\vspace{-" in text or "\\vskip{-" in text:
            raise SystemExit(f"{path.relative_to(ROOT)} contains AAAI-disallowed negative vertical spacing")
        setlength_without_tabcolsep = re.sub(
            r"\\setlength\s*\{\s*\\tabcolsep\s*\}\s*\{[^}]*\}",
            "",
            text,
        )
        if "\\setlength" in setlength_without_tabcolsep:
            raise SystemExit(f"{path.relative_to(ROOT)} contains a non-tabcolsep setlength command")
        if re.search(r"\\includegraphics(?:\[[^\]]*(?:clip|trim|viewport)[^\]]*\])?", text):
            for options in re.findall(r"\\includegraphics\[([^\]]*)\]", text):
                if any(token in options for token in ("clip", "trim", "viewport")):
                    raise SystemExit(
                        f"{path.relative_to(ROOT)} uses forbidden includegraphics crop options"
                    )
        for value in re.findall(r"line width\s*=\s*([0-9.]+)pt", text):
            if float(value) < 0.5:
                raise SystemExit(
                    f"{path.relative_to(ROOT)} contains a figure stroke below 0.5pt"
                )


def strip_tex_comments(text: str) -> str:
    return "\n".join(re.sub(r"(?<!\\)%.*$", "", line) for line in text.splitlines())


def collect_main_tex_sources() -> list[Path]:
    paper_root = ROOT / "papers"
    pending = [paper_root / "main.tex"]
    sources: list[Path] = []
    seen: set[Path] = set()
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        sources.append(path)
        text = strip_tex_comments(path.read_text(errors="replace"))
        for target in re.findall(r"\\input\{([^}]+)\}", text):
            child = paper_root / target
            if child.suffix == "":
                child = child.with_suffix(".tex")
            if not child.is_file():
                raise SystemExit(f"Missing main-paper input {child.relative_to(ROOT)}")
            pending.append(child)
    return sorted(sources)


def check_reproducibility_checklist() -> None:
    checklist = ROOT / "papers/reproducibility_checklist.tex"
    text = checklist.read_text(errors="replace")
    if "\\usepackage[submission]{aaai2027}" not in text:
        raise SystemExit("papers/reproducibility_checklist.tex must use official AAAI-27 submission mode")
    marker = "% The questions start here"
    if marker not in text:
        raise SystemExit("papers/reproducibility_checklist.tex is not based on the official template")
    prefix, body = text.split(marker, 1)
    answer_pattern = re.compile(r"(?m)^([ \t]*)(yes|no|partial|NA)$")
    answers = answer_pattern.findall(body)
    if len(answers) != 31:
        raise SystemExit("papers/reproducibility_checklist.tex must contain exactly 31 official responses")
    restored_body = answer_pattern.sub(
        lambda match: match.group(1) + "Type your response here",
        body,
    )
    restored = (prefix + marker + restored_body).rstrip("\n").encode()
    if hashlib.sha256(restored).hexdigest() != OFFICIAL_CHECKLIST_TEMPLATE_SHA256:
        raise SystemExit(
            "papers/reproducibility_checklist.tex modifies the official template beyond response fields"
        )


def check_pdf_text_markers() -> None:
    pdf = ROOT / "papers/main.pdf"
    result = subprocess.run(["pdftotext", str(pdf), "-"], check=True, capture_output=True, text=True)
    text = result.stdout
    required = ["Anonymous submission"]
    missing = [token for token in required if token not in text]
    if missing:
        raise SystemExit("papers/main.pdf is not in anonymous-submission form; missing " + ", ".join(missing))
    forbidden = [
        "Mem" + "Guard",
        "TO" + "DO",
        "N" + "/A",
        "/" + "home/",
        "/" + "Users/",
        "C:" + "\\Users\\",
        "kec" + "23008",
    ]
    for token in forbidden:
        if token in text:
            raise SystemExit(f"papers/main.pdf contains forbidden marker {token!r}")
    bad_reference_patterns = [
        r"\(\?\)",
        r"\[\?\]",
        r"\?\?",
        r"Table\s+\?\?",
        r"Section\s+\?\?",
        r"Section\s+\.",
        r"Section\s+measure",
    ]
    for pattern in bad_reference_patterns:
        if re.search(pattern, text):
            raise SystemExit(f"papers/main.pdf appears to contain an unresolved reference matching {pattern!r}")


def clean_caches() -> None:
    for name in ("__pycache__", ".pytest_cache"):
        for path in ROOT.glob(f"**/{name}"):
            if ".git" in path.parts:
                continue
            shutil.rmtree(path, ignore_errors=True)


def clean_latex_build_files() -> None:
    for doc in LATEX_BUILD_DOCS:
        for suffix in LATEX_BUILD_SUFFIXES:
            path = ROOT / f"papers/{doc}.{suffix}"
            if path.exists():
                path.unlink()


def check_no_latex_build_files() -> None:
    remaining = [
        f"papers/{doc}.{suffix}"
        for doc in LATEX_BUILD_DOCS
        for suffix in LATEX_BUILD_SUFFIXES
        if (ROOT / f"papers/{doc}.{suffix}").exists()
    ]
    if remaining:
        raise SystemExit("LaTeX build files remain after cleanup: " + ", ".join(remaining))


if __name__ == "__main__":
    main()
