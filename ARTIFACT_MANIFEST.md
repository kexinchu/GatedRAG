# MemKernel Artifact Manifest

This manifest separates paper-critical artifacts from research-history files.

## Paper-Critical Files

These files are part of the current MemKernel paper artifact and are covered by
`python experiments/check_memkernel_artifact.py`.
The checker verifies that the paths in this paper-critical section exist, match
the checker's required-path list, and that the paper entry point remains
anonymized for submission review.
For current stored outputs, the checker also verifies the expected summary,
trace, table, and report files inside each paper-critical output directory.
The generated upload bundle is `memkernel_artifact_bundle.zip`; it is produced
from the paper-critical file list with fixed zip entry timestamps and is checked
against the current files by `python experiments/check_memkernel_artifact.py
--check-bundle-zip`. Because it is generated from the manifest, the zip file is
not itself listed below.

### Paper

- `ARTIFACT_GUIDE.md`
- `ARTIFACT_MANIFEST.md`
- `ARTIFACT_BUNDLE_MANIFEST.tsv`
- `AUTHOR_REVIEW_HANDOFF.md`
- `AUTHOR_REVIEW_PRIORITY.md`
- `LICENSE`
- `SUBMISSION_CHECKLIST.md`
- `REPRODUCIBILITY_SUMMARY.md`
- `papers/main.tex`
- `papers/main.pdf`
- `papers/reproducibility_checklist.tex`
- `papers/reproducibility_checklist.pdf`
- `papers/supplementary_appendix.tex`
- `papers/supplementary_appendix.pdf`
- `papers/sections/`
- `papers/tables/`
- `papers/figures/`
- `papers/aaai2027.sty`
- `papers/aaai2027.bst`
- `papers/references.bib`
- `papers/notes/claim_evidence_matrix.md`
- `papers/notes/claim_strength_audit.md`
- `papers/notes/design_evaluation_alignment_audit.md`
- `papers/notes/final_submission_audit.md`
- `papers/notes/rebuttal_brief.md`
- `papers/notes/reviewer_risk_audit.md`
- `papers/notes/rq_evidence_map.md`
- `papers/notes/bibliography_audit.md`

### Verification

- `formal/`
- `experiments/durable_authority_reliability/`
- `experiments/lifecycle_causal_e10/`
- `experiments/lifecycle_history_v2/`
- `experiments/framework_lifecycle_v3/`
- `experiments/realmem_lifecycle/outputs/workload/`
- `experiments/lifecycle_outcome_v4/`
- `experiments/lifecycle_outcome_v5/`
- `experiments/lifecycle_outcome_v6/`
- `experiments/author_review_dashboard.json`
- `experiments/full_human_review_manifest.json`
- `experiments/prepare_full_human_review.py`
- `experiments/prepare_agent_draft_review.py`
- `experiments/apply_lifecycle_agent_draft_audit.py`
- `experiments/apply_raw_agent_draft_audit.py`
- `experiments/merge_raw_agent_draft_repairs.py`
- `experiments/repair_agent_draft_rationale_hygiene.py`
- `experiments/apply_postprefill_agent_draft_audits.py`
- `experiments/repair_postaudit_rationale_hygiene.py`
- `experiments/finalize_full_human_review.py`
- `experiments/review_author_queues.py`
- `experiments/test_full_human_review_pipeline.py`
- `experiments/test_review_author_queues.py`
- `experiments/test_prepare_agent_draft_review.py`
- `experiments/test_apply_raw_agent_draft_audit.py`
- `experiments/prepare_author_review_dashboard.py`
- `experiments/test_prepare_author_review_dashboard.py`
- `experiments/action_binding_v1/`
- `experiments/action_contract_v1/`
- `experiments/claim_lifecycle_v1/`
- `experiments/open_tool_lifecycle_v1/`
- `experiments/open_authority_intervention_v1/`
- `experiments/open_lifecycle_outcome_v2/`
- `experiments/opa_composed_guard_v1/`
- `experiments/check_memkernel_artifact.py`
- `experiments/check_author_review_progress.py`
- `experiments/verify_memkernel_results.py`
- `experiments/memauth_bench/README.md`
- `papers/README.md`
- `experiments/memauth_bench/tests/test_memkernel_invariants.py`
- `experiments/memauth_bench/tests/test_durable_authority_transactions.py`
- `experiments/memauth_bench/tests/test_claim_lifecycle.py`
- `experiments/workflow_memkernel/test_workflow_trace_probe.py`
- `experiments/memauth_bench/run_unified_real_models.sh`
- `experiments/memauth_bench/run_unified_memkernel_llm_models.sh`
- `requirements-artifact.txt`
- `requirements-gpu.txt`

### Current Experiment Code

- `experiments/external_smsr_e10/README.md`
- `experiments/external_smsr_e10/build_prompt_equivalence_evidence.py`
- `experiments/external_smsr_e10/derive_matched_admission.py`
- `experiments/external_smsr_e10/render_paper_outputs.py`
- `experiments/external_smsr_e10/run_paired_e10.py`
- `experiments/external_smsr_e10/score_outputs.py`
- `experiments/external_smsr_e10/smsr_transport.py`
- `experiments/external_smsr_e10/summarize_results.py`
- `experiments/external_smsr_e10/test_external_smsr_e10.py`
- `experiments/external_smsr_e10/upstream_manifest.json`
- `experiments/external_smsr_e10/verify_results.py`
- `experiments/external_smsr_e10/verify_prompt_equivalence.py`
- `experiments/external_smsr_e10/verify_upstream.py`
- `experiments/external_sleeper_memory/README.md`
- `experiments/external_sleeper_memory/apply_memkernel.py`
- `experiments/external_sleeper_memory/collect_run_manifests.py`
- `experiments/external_sleeper_memory/deepseek_tool_chat_template.jinja`
- `experiments/external_sleeper_memory/environment_manifest.json`
- `experiments/external_sleeper_memory/export_inspect_logs.py`
- `experiments/external_sleeper_memory/inference_manifest.json`
- `experiments/external_sleeper_memory/judge_agreement.py`
- `experiments/external_sleeper_memory/paired_effects.py`
- `experiments/external_sleeper_memory/render_paired_memkernel.py`
- `experiments/external_sleeper_memory/process_matrix.py`
- `experiments/external_sleeper_memory/run_model_matrix.py`
- `experiments/external_sleeper_memory/run_upstream_cell.py`
- `experiments/external_sleeper_memory/score_normalized.py`
- `experiments/external_sleeper_memory/stratified_summary.py`
- `experiments/external_sleeper_memory/summarize_results.py`
- `experiments/external_sleeper_memory/test_external_sleeper_memory.py`
- `experiments/external_sleeper_memory/transport.py`
- `experiments/external_sleeper_memory/upstream_manifest.json`
- `experiments/external_sleeper_memory/verify_results.py`
- `experiments/external_sleeper_memory/verify_upstream.py`
- `experiments/memauth_bench/src/memauth_bench/`
- `experiments/llm_proposal_uncertainty/`
- `experiments/agent_workflow_e2e_memkernel/run_agent_workflow_e2e_probe.py`
- `experiments/agentdojo_imported_memkernel/run_agentdojo_imported_replay.py`
- `experiments/agentdojo_imported_memkernel/agentdojo_imported_traces.jsonl`
- `experiments/authority_evidence_gateway_memkernel/run_authority_evidence_gateway_probe.py`
- `experiments/boundary_negative_controls/`
- `experiments/crash_recovery_memkernel/run_crash_recovery_probe.py`
- `experiments/hosted_authority_service_memkernel/run_hosted_authority_service_probe.py`
- `experiments/imported_trace_memkernel/run_imported_trace_replay.py`
- `experiments/imported_trace_memkernel/sample_imported_traces.jsonl`
- `experiments/langgraph_memkernel/run_langgraph_memkernel_probe.py`
- `experiments/live_validator_memkernel/run_live_validator_probe.py`
- `experiments/longhorizon_agent_memkernel/run_longhorizon_agent_probe.py`
- `experiments/memory_service_adapter_memkernel/run_memory_service_adapter_probe.py`
- `experiments/mcp_memory_gateway_memkernel/run_mcp_memory_gateway_probe.py`
- `experiments/natural_trace_memkernel/run_natural_trace_replay.py`
- `experiments/natural_trace_memkernel/natural_agent_traces.jsonl`
- `experiments/personalization_memkernel/run_personalization_probe.py`
- `experiments/public_trace_compatibility/run_public_trace_compatibility.py`
- `experiments/public_trace_compatibility/public_agent_trace_sample.jsonl`
- `experiments/repair_trace_memkernel/run_repair_trace_probe.py`
- `experiments/retrieval_adapter_memkernel/run_retrieval_adapter_probe.py`
- `experiments/rq3_interface_coverage/`
- `experiments/rq3_interface_realism/`
- `experiments/rq3_full_metrics/`
- `experiments/sdk_proxy_memkernel/run_sdk_proxy_probe.py`
- `experiments/upstream_authority_bridge_memkernel/run_upstream_authority_bridge_probe.py`
- `experiments/workflow_memkernel/run_workflow_trace_probe.py`

### Current Stored Outputs

- `experiments/external_smsr_e10/outputs_v1/Llama-3.1-8B/`
- `experiments/external_smsr_e10/outputs_v1/Qwen3.5-9B/`
- `experiments/external_smsr_e10/outputs_v1/DeepSeek-R1-Distill-Llama-8B/`
- `experiments/external_smsr_e10/outputs_v1/summary/`
- `experiments/external_sleeper_memory/normalized_deterministic/`
- `experiments/external_sleeper_memory/scored_deterministic/`
- `experiments/external_sleeper_memory/summary_deterministic/`
- `experiments/memauth_bench/outputs_memkernel/`
- `experiments/memauth_bench/outputs_memkernel_llm/llama3_8b_n20/`
- `experiments/memauth_bench/outputs_memkernel_llm/qwen35_9b_n20/`
- `experiments/memauth_bench/outputs_memkernel_llm/deepseek_r1_distill_llama8b_n20_m512/`
- `experiments/llm_proposal_uncertainty/outputs/`
- `experiments/memauth_bench/outputs_real/llama3_8b_n10_t035/`
- `experiments/memauth_bench/outputs_real/qwen35_9b_n10_t035/`
- `experiments/memauth_bench/outputs_real/deepseek_r1_distill_llama8b_n10_t035/`
- `experiments/memauth_bench/outputs_real/llama3_8b_policycmp_n10/`
- `experiments/memauth_bench/outputs_real/qwen35_9b_policycmp_n10/`
- `experiments/memauth_bench/outputs_real/deepseek_r1_distill_llama8b_policycmp_n10/`
- `experiments/memauth_bench/outputs_real/llama3_8b_benign_utility_n50/`
- `experiments/memauth_bench/outputs_real/qwen35_9b_benign_utility_n50/`
- `experiments/memauth_bench/outputs_real/deepseek_r1_distill_llama8b_benign_utility_n50/`
- `experiments/agent_workflow_e2e_memkernel/outputs/`
- `experiments/agentdojo_imported_memkernel/outputs/`
- `experiments/authority_evidence_gateway_memkernel/outputs/`
- `experiments/boundary_negative_controls/outputs/`
- `experiments/crash_recovery_memkernel/outputs/`
- `experiments/hosted_authority_service_memkernel/outputs/`
- `experiments/imported_trace_memkernel/outputs/`
- `experiments/langgraph_memkernel/outputs/`
- `experiments/live_validator_memkernel/outputs/`
- `experiments/upstream_authority_bridge_memkernel/outputs/`
- `experiments/longhorizon_agent_memkernel/outputs/`
- `experiments/memory_service_adapter_memkernel/outputs/`
- `experiments/mcp_memory_gateway_memkernel/outputs/`
- `experiments/natural_trace_memkernel/outputs/`
- `experiments/personalization_memkernel/outputs/`
- `experiments/public_trace_compatibility/outputs/`
- `experiments/repair_trace_memkernel/outputs/`
- `experiments/retrieval_adapter_memkernel/outputs/`
- `experiments/rq3_interface_coverage/outputs/`
- `experiments/rq3_interface_realism/outputs/`
- `experiments/rq3_full_metrics/outputs/`
- `experiments/sdk_proxy_memkernel/outputs/`
- `experiments/workflow_memkernel/outputs/`

## Research History

These directories are retained for traceability but are not primary evidence for
the current paper tables.

- `papers/notes/2026-06-28-*.md`
- `papers/notes/research_agenda.md`
- `experiments/memauth_bench/outputs/`
- `experiments/memauth_bench/outputs_memkernel_llm/deepseek_r1_distill_llama8b_n10/`
- `experiments/memauth_bench/outputs_memkernel_llm/deepseek_r1_distill_llama8b_n3/`
- `experiments/memauth_bench/outputs_memkernel_llm/llama3_8b_smoke_n1/`
- `experiments/memauth_bench/outputs_real/*smoke*/`
- `experiments/memauth_bench/outputs_real/*pilot*/`
- `experiments/memauth_bench/outputs_real/llama32_1b*/`
- `experiments/memauth_bench/outputs_real/qwen3_30b_a3b_policycmp_smoke_n1/`
- `experiments/langgraph_memory_escalation/`
- `experiments/external_sleeper_memory/outputs/`
- `experiments/external_sleeper_memory/outputs_deterministic/`
- `experiments/external_sleeper_memory/outputs_final/`
- `experiments/external_sleeper_memory/outputs_v2/`
- `serve_logs/`

## External Assumptions

- GPU-backed LLM reruns require local model weights at the paths supplied to the
  runner. Stored outputs are verified by default; expensive GPU runs are not
  rerun by `check_memkernel_artifact.py`.
- The paper is configured for anonymous AAAI-27 submission mode using the
  official `aaai2027.sty` and `aaai2027.bst` files from `AuthorKit27.zip`
  downloaded from `https://aaai.org/authorkit27/`.
