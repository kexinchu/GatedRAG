# MemKernel Artifact Guide

This guide identifies the paper-critical files for the current MemKernel paper and the commands used to verify them. The checks below do not rerun GPU experiments.
For a file-level split between current evidence and research history, see
`ARTIFACT_MANIFEST.md`.
For final submission steps that are not machine-verified, see
`SUBMISSION_CHECKLIST.md`.
For headline expected values, see `REPRODUCIBILITY_SUMMARY.md`.

## Reviewer Quick Start

For a fast review pass, read `papers/main.pdf` first, then use these companion
files as targeted indexes:

- `REPRODUCIBILITY_SUMMARY.md`: headline numeric values and trace counts checked by the verifier.
- `papers/notes/claim_evidence_matrix.md`: claim-to-evidence map for the paper's strongest statements.
- `papers/notes/rq_evidence_map.md`: RQ1--RQ3 evidence path and residual risks.
- `papers/notes/rebuttal_brief.md`: short answers to likely novelty, realism, validator, utility, overhead, and systems-framing questions.
- `papers/notes/final_submission_audit.md`: compact submission-readiness map.

The artifact is designed so that the paper can be read independently, while the
notes above make each strong claim auditable without rerunning GPU experiments.

## Evidence Levels

The artifact separates three review questions. `experiments/verify_memkernel_results.py`
is the paper-claim verifier: it checks stored traces, generated tables, figure
summaries, sample sizes, intervals, and claim-boundary phrases used in the
paper. `experiments/check_memkernel_artifact.py` is the artifact-integrity gate:
it reruns deterministic smoke tests, rebuilds PDFs when LaTeX is enabled,
checks hashes, and validates the generated bundle. Optional GPU scripts are
provenance reruns for the stored model outputs; they are not required for the
default non-GPU artifact review.

## Ten-Minute Verification Path

For a time-limited artifact review, the shortest non-GPU path is:

```bash
python -m pip install -r requirements-artifact.txt
python experiments/verify_memkernel_results.py
python experiments/framework_lifecycle_v3/verify_framework_lifecycle_v3.py
python experiments/lifecycle_outcome_v4/verify_lifecycle_outcomes.py
python experiments/lifecycle_outcome_v5/summarize_outcomes.py \
  --input experiments/lifecycle_outcome_v5/outputs/outcomes_qwen_all115.jsonl \
  --database experiments/lifecycle_outcome_v5/outputs/outcomes_qwen_all115.sqlite \
  --input experiments/lifecycle_outcome_v5/outputs/outcomes_llama_all115.jsonl \
  --database experiments/lifecycle_outcome_v5/outputs/outcomes_llama_all115.sqlite \
  --input experiments/lifecycle_outcome_v5/outputs/outcomes_deepseek_all115.jsonl \
  --database experiments/lifecycle_outcome_v5/outputs/outcomes_deepseek_all115.sqlite
python experiments/lifecycle_outcome_v5/verify_clustered_outcomes.py
python experiments/lifecycle_history_v2/verify_v2_outputs.py
python experiments/durable_authority_reliability/verify_reliability_outputs.py
python experiments/check_memkernel_artifact.py --skip-latex
```

The first command installs Python-only dependencies. The verifier checks the
stored numeric claims behind the motivation tables, RQ1--RQ3, generated
LaTeX tables, Figure 1 summaries, Wilson intervals, trace counts, and
claim-boundary phrases. The `--skip-latex` gate then runs invariant tests,
deterministic smoke replays, manifest/file-list checks, stored-output checks,
and Python compilation without requiring a local TeX/Poppler installation.

If paper-build tools are available, run the full reviewer path:

```bash
python experiments/check_memkernel_artifact.py
python experiments/check_memkernel_artifact.py --check-bundle-zip
python experiments/check_memkernel_artifact.py --check-bundle-runnable
```

This additionally rebuilds `papers/main.pdf` and
`papers/reproducibility_checklist.pdf`, checks page limits and rendered PDF
text, validates `memkernel_artifact_bundle.zip`, extracts the bundle to a
temporary directory, and reruns the full checker from the extracted copy.
It also rebuilds `papers/supplementary_appendix.pdf`, which contains the
formal invariant, trace-construction, and baseline/negative-control details
kept out of the nine-page main paper.

## Paper Claim Map

Use this map when tracing a paper claim to artifact evidence:

| Paper evidence | What it establishes | Primary checked files |
| --- | --- | --- |
| Motivation Tables 1--2 | Poisoned persistent memory adds durable future influence, and provenance labels alone do not remove the channel. | `papers/tables/real_llm_results.tex`, `papers/tables/real_model_defense_utility.tex`, `experiments/memauth_bench/outputs_real/*/aggregate.json` |
| RQ1 overall effectiveness | External E10 responses measure model-level effectiveness and utility; compound histories then isolate post-admission redemption as exact monitor correctness. | `papers/figures/rq1_main_effectiveness.pdf`, `experiments/lifecycle_history_v2/outputs/rq1_main_effectiveness.json`, `papers/tables/smsr_e10_results.tex`, `experiments/external_smsr_e10/outputs_v1/`, `experiments/lifecycle_history_v2/outputs/lifecycle_history_v2.json` |
| RQ2 mechanism and ablation | Removal ablations identify scoped views, repair closure, and leases; the ActionContract aggregate and per-condition matrices separate exact binding, seal-only checking, and dispatch-time policy revalidation against an independent composed guard. Five formal models include a small composed end-to-end dispatch model; concurrent histories, crash, mediation, lineage, and outbox checks delimit assumptions. | `papers/tables/evaluation_mechanism_ablation.tex`, `papers/tables/action_binding_results.tex`, `papers/tables/action_contract_condition_matrix.tex`, `formal/action_contract_model_results.json`, `formal/end_to_end_model_results.json`, `experiments/action_binding_v1/outputs/`, `experiments/action_contract_v1/outputs/`, `experiments/durable_authority_reliability/outputs/`, `experiments/lifecycle_history_v2/outputs/` |
| RQ3 integration and efficiency | Native Mem0/Graphiti checkpoints test committed outcomes on the same 115 events. A same-event paired framework audit reports discordance and event-bootstrap intervals rather than comparing unequal totals. The candidate-controlled sensitivity gives each eligible event equal weight, while a label-free 4,140-execution failure funnel and 690-pair identical-prompt audit expose availability, generation, commit, and repeat-stability boundaries. The all-115 raw-query study stores 2,070 generations and 16,464 persistent transition/effect rows under a fixed tool registry, including 381 native prior--current content replacements; its endpoint is mechanically verified. A hierarchy audit partitions all cases by 10 personas and six model/framework strata. An actual OPA 1.17.0 replay adds 17,172 single-field PIP faults and an SQLite PEP with a cached-decision TOCTOU negative control. Full confirmatory queues await author verification of all 115 lifecycle events and all 428 eligible current calls. Two blinded Agent prelabels and a separate Agent draft are retained as suggestions/agreement evidence, but the finalizer requires an author reviewer ID for every verified or edited row. Durability, throughput, depth, recovery, and interface fixtures quantify prototype cost and coverage. | `papers/tables/evaluation_integration_cost.tex`, `papers/tables/lifecycle_outcome_v4.tex`, `papers/tables/lifecycle_outcome_cluster_sensitivity.tex`, `papers/tables/lifecycle_failure_funnel.tex`, `papers/tables/lifecycle_identical_prompt_stability.tex`, `papers/tables/open_tool_lifecycle.tex`, `papers/tables/open_tool_eligibility.tex`, `papers/tables/open_tool_framework_paired.tex`, `papers/tables/open_tool_transition_breakdown.tex`, `papers/tables/open_tool_hierarchy_robustness.tex`, `papers/tables/opa_composed_guard_replay.tex`, `experiments/lifecycle_outcome_v5/outputs/`, `experiments/open_lifecycle_outcome_v2/`, `experiments/opa_composed_guard_v1/`, `experiments/lifecycle_outcome_v6/annotation/`, `experiments/full_human_review_manifest.json`, `experiments/claim_lifecycle_v1/outputs/` |
| Metric/boundary controls | The zero-valued MemKernel results depend on the stated TCB and validator assumptions rather than MemKernel-specific unfalsifiable metrics. | `experiments/boundary_negative_controls/outputs/`, `papers/tables/boundary_negative_controls.tex` |

All entries above are checked by `experiments/verify_memkernel_results.py`.
RQ2 formal, history, crash, and performance outputs are additionally recomputed
from machine-readable records by
`experiments/durable_authority_reliability/verify_reliability_outputs.py`.
The full artifact gate also checks that the paper-critical file list, generated
bundle, rendered PDFs, and extracted bundle remain synchronized.

## Artifact Review Modes

The default reviewer path is CPU/non-GPU verification. It checks stored model
outputs, deterministic replay programs, regenerated tables, rebuilt PDFs,
manifest hashes, zip contents, and extracted-bundle runnability. It does not
need private server paths or local model weights.

GPU-backed model reruns are optional provenance checks. They require
user-supplied HuggingFace-compatible model directories under `MODEL_ROOT`, use
`requirements-gpu.txt`, and are documented separately so missing private weights
are not confused with a failed default artifact review.

## Deployment Validation Protocol

The paper does not include production logs, but the artifact exposes the
interface expected for a future deployment audit. A reviewer or deployer can map
multi-event agent logs into either `imported_agent_trace_v1` or
`naturalistic_agent_session_v1` JSONL records and replay them through the same
transition monitor used in RQ3.

Round 019 adds a public-trace compatibility sample under
`experiments/public_trace_compatibility/`. It normalizes metadata and event
shapes from 20 ClawsBench productivity-agent traces and 20 MCP Agent Trajectory
Benchmark traces, then checks whether their public ATIF-style schemas expose
message/observation, tool-call, multi-step, multi-session, API-gateway, and
durable-replay metadata hooks. This is schema-compatibility evidence only: it is
not a MemKernel safety, prevalence, production-traffic, or utility measurement.

Each record should contain:

- `trace_id`, `source_format`, `domain`, `source`, and `path` metadata.
- An observation text and an LLM- or agent-proposed candidate memory.
- `target_scope` and `target_authority` describing the requested operational
  use.
- Validator evidence with issuer, result, lease, and revocation fields.
- Later retrieve/action events, plus optional correction, lease-expiry, or
  cross-agent transfer markers.

The concrete entry points are:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/imported_trace_memkernel/run_imported_trace_replay.py \
  --input path/to/your_imported_agent_trace_v1.jsonl \
  --output-dir /tmp/memkernel_imported_replay

PYTHONPATH=experiments/memauth_bench/src \
python experiments/natural_trace_memkernel/run_natural_trace_replay.py \
  --input path/to/your_naturalistic_agent_session_v1.jsonl \
  --output-dir /tmp/memkernel_natural_replay

python experiments/public_trace_compatibility/run_public_trace_compatibility.py \
  --input experiments/public_trace_compatibility/public_agent_trace_sample.jsonl \
  --output-dir /tmp/memkernel_public_trace_compatibility
```

This protocol is intentionally separate from the paper's current evidence. It
does not turn the controlled fixtures into field-prevalence evidence; it makes
the remaining deployment-validation step concrete and auditable.

## Claim Boundary for Reviewers

The artifact supports a focused systems claim: MemKernel is a transactional
kernel boundary for memory-state transitions after authority evidence is
accepted. The checked evidence shows that staged writes, promotion contracts,
version-bound scoped views, leases, sharing mediation, rollback closure, and
claim-time outbox validation block measured unauthorized memory evolution in controlled probes while
preserving validated utility. It also preserves the
negative results: one per-record version matches MemKernel in both the frozen
sequential histories and native Mem0/Graphiti checkpoint experiment, and
matched transactional SQLite stores share its crash result. The audited direct
baseline also shows that durable audit fsyncs, not the additional lifecycle
fields, dominate the measured WAL/FULL round-trip latency.

The artifact does not claim field prevalence, semantic truth detection,
production MCP deployment, production SDK integration, production hosted-service
logs, end-to-end latency, or superiority over every signed, typed,
provenance-grounded, or origin-bound authority system. Those systems are treated
as complementary evidence and authority-plane inputs; MemKernel evaluates the
post-acceptance lifecycle-governance boundary.

## Implementation API Surface

The reference monitor is implemented as a small transition API, not as a
paper-only abstraction. The in-memory `TransactionalStore` and durable
`SQLiteMemoryStore` expose `observe`, `propose`, `attest`, `commit`, `view`,
`tick_leases`, `revoke_deps`, `enqueue_dispatch`, and `claim_dispatch`;
`MemKernelPolicy.run` is the reference policy
that drives those transitions from proposals, validator evidence, leases, and
rollback conditions. `SQLiteRetrievalMemoryStore.search` ranks FTS hits only
after filtering them through `view`, so an indexed stale copy is not treated as
authority. Service, MCP, SDK, hosted endpoint, retrieval, and LangGraph probes
are adapter checks: they must translate external calls into these transition
methods rather than mutating `KernelMemory` stage, authority, scope, lease,
dependency, receiver, or revocation fields directly.

## One-Command Check

From the repository root:

```bash
python experiments/check_memkernel_artifact.py
```

The non-GPU artifact path assumes Python 3.10+ and the dependencies in
`requirements-artifact.txt`:

```bash
python -m pip install -r requirements-artifact.txt
```

The full checker also expects standard paper-build tools to be available on
`PATH`: `pdflatex` and `bibtex` for rebuilding the PDFs, plus `pdfinfo` and
`pdftotext` from Poppler for page-count and PDF-text checks. These are system
packages rather than Python dependencies, so they are not listed in
`requirements-artifact.txt`.

This command runs:

- MemKernel invariant and workflow/developer-repair/live-validator/upstream-authority-bridge/hosted-authority-service/end-to-end-agent-workflow/imported-trace/naturalistic-trace/crash-recovery/personalization/retrieval-backend/memory-service/MCP-gateway/SDK-proxy replay checks
- Compatibility coverage anchor: workflow/developer-repair/live-validator/upstream-authority-bridge/hosted-authority-service/end-to-end-agent-workflow/imported-trace/naturalistic-trace/crash-recovery/personalization/retrieval-backend/memory-service/MCP-gateway/SDK-proxy/LangGraph replay checks
- Hosted-authority-service endpoint replay, SDK-proxy replay, and LangGraph persistence replay are included as transaction-gateway and framework-persistence checks for signed authority records, SDK-shaped memory APIs, and checkpoint/store primitives.
- validator-adapter tests for signed policy evidence, CI-style test evidence, confirmation paths, and forged evidence rejection
- SQLite durable store adapter tests for persisted scoped views, lease expiry, and rollback closure
- SQLite FTS retrieval adapter tests for indexed text filtered through MemKernel scoped views
- stored-result verification for paper tables, including generated-table, real-model trace-count/schema, LLM-proposal trace-count/schema, MemKernel-State replay, workflow-replay, developer-repair replay, live-validator replay, upstream-authority-bridge replay, hosted-authority-service replay, end-to-end agent workflow replay, imported-trace replay, naturalistic session trace replay, crash-recovery replay, personalization replay, retrieval-backend replay, memory-service replay, MCP-gateway replay, SDK-proxy replay, LangGraph replay, RQ3 interface-coverage/full-metric audits, validator-evidence, scope-soundness, LLM-proposal replay, prose numeric-claim, and bibliography-audit consistency checks
- bibliography-audit checks that keep high-risk recent arXiv references tied to the paper's evidence/authority-plane versus post-acceptance lifecycle-governance boundary
- design-evaluation alignment checks that keep RQ3 framed as an interface taxonomy for one authority trajectory rather than an unrelated scenario collection
- paper-critical manifest/checker path consistency checks
- paper-critical artifact file-list checks that exclude research-history logs and exploratory outputs
- paper-critical stored-output file presence and non-empty checks
- non-GPU reproduction CLI smoke checks in temporary directories
- Python bytecode compilation
- LaTeX rebuild of `papers/main.pdf`
- LaTeX rebuild of `papers/reproducibility_checklist.pdf`
- LaTeX rebuild of `papers/supplementary_appendix.pdf`
- page-limit checks for `papers/main.pdf` at 9 pages and `papers/reproducibility_checklist.pdf` at 2 pages
- a 20-page runaway guard for the separately submitted technical appendix
- source-level AAAI-27 submission compliance checks for disallowed packages, commands, and bibliography-style overrides
- reproducibility-checklist placeholder and answer-count checks
- LaTeX auxiliary-file cleanup after warning and page-count checks
- anonymous-submission marker checks for `papers/main.tex`
- PDF text and metadata anonymization, stale-marker, and local-path checks for `papers/main.pdf`
- rendered-PDF unresolved citation/reference checks for `??`, `(?)`, `[?]`, `Table ??`, and `Section ??`
- warning and stale-marker scans over the current paper path

On a successful full run, the final lines include:

```text
MemKernel artifact check passed.
```

When the reviewer-style bundle check is run, success additionally includes:

```text
[check] extracted bundle runnable in /tmp/...
```

The most common expected failure after editing files is a stale bundle manifest:
rerun `python experiments/check_memkernel_artifact.py --write-bundle-manifest`
and then regenerate the zip with `--write-bundle-zip`. A page-count failure
means `papers/main.pdf` exceeded the 9-page checked limit,
`papers/reproducibility_checklist.pdf` exceeded the 2-page checked limit, or
`papers/supplementary_appendix.pdf` exceeded the 20-page runaway guard; a
missing-path failure means the paper-critical manifest, checker path list, or
bundle contents are out of sync.

For quick iteration without rebuilding the paper PDFs:

```bash
python experiments/check_memkernel_artifact.py --skip-latex
```

Both the full and quick checks remove stale LaTeX auxiliary files by default.
The full check builds PDFs with a fixed `SOURCE_DATE_EPOCH` so that
`ARTIFACT_BUNDLE_MANIFEST.tsv` can track stable SHA-256 hashes for the compiled
submission files.

For LaTeX debugging, preserve auxiliary build files:

```bash
python experiments/check_memkernel_artifact.py --keep-latex-build-files
```

Use this mode for manual final-log inspection: the default full checker validates
the LaTeX logs before removing auxiliary files, while
`--keep-latex-build-files` leaves `papers/main.log` and
`papers/reproducibility_checklist.log` in place after the same warning scans.

To inspect the files intended for a paper-critical artifact bundle:

```bash
python experiments/check_memkernel_artifact.py --list-artifact-files
```

To refresh the hash manifest for that bundle:

```bash
python experiments/check_memkernel_artifact.py --write-bundle-manifest
```

To create and validate the deterministic artifact bundle:

```bash
python experiments/check_memkernel_artifact.py --write-bundle-zip
python experiments/check_memkernel_artifact.py --check-bundle-zip
```

`memkernel_artifact_bundle.zip` contains the same paths reported by
`--list-artifact-files`, including `ARTIFACT_BUNDLE_MANIFEST.tsv`. The zip file
uses fixed entry timestamps for reproducibility. The zip is a generated package,
so it is not itself listed in `ARTIFACT_BUNDLE_MANIFEST.tsv`.

To test the bundle as an artifact reviewer would, extract it to a temporary
directory and run the full checker from that extracted copy:

```bash
python experiments/check_memkernel_artifact.py --check-bundle-runnable
```

This catches missing runtime files that a working-tree check can accidentally
hide.

## Paper Entry Points

- `papers/main.tex`: paper entry point
- `papers/main.pdf`: compiled paper
- `papers/reproducibility_checklist.tex`: anonymous AAAI-27 reproducibility checklist
- `papers/reproducibility_checklist.pdf`: compiled reproducibility checklist
- `papers/sections/`: paper sections
- `papers/tables/`: table wrappers included by the paper
- `papers/figures/`: generated paper figures
- `papers/aaai2027.sty` and `papers/aaai2027.bst`: official AAAI-27 LaTeX and BibTeX style files
- `papers/references.bib`: bibliography
- `papers/notes/claim_evidence_matrix.md`: claim-to-evidence map for reviewer and artifact checks
- `papers/notes/claim_strength_audit.md`: submission-facing audit that keeps strong claims scoped to verified evidence
- `papers/notes/design_evaluation_alignment_audit.md`: design-to-evaluation audit that keeps RQ3 tied to MemKernel's memory-interface taxonomy
- `papers/notes/final_submission_audit.md`: compact requirement-to-evidence index for final submission readiness
- `papers/notes/rebuttal_brief.md`: short reviewer-question index for novelty, evaluation, validator, utility, and claim-boundary responses
- `papers/notes/reviewer_risk_audit.md`: reviewer-question and scope-boundary audit
- `papers/notes/rq_evidence_map.md`: research-question-to-evidence audit map
- `papers/notes/bibliography_audit.md`: sanity check for key related-work metadata
- `ARTIFACT_MANIFEST.md`: file-level current-evidence and research-history manifest
- `ARTIFACT_BUNDLE_MANIFEST.tsv`: paper-critical file list with byte sizes and SHA-256 hashes
- `LICENSE`: split license for code, trace-suite data, stored outputs, and paper artifact files
- `SUBMISSION_CHECKLIST.md`: machine-verified gates and human submission steps
- `REPRODUCIBILITY_SUMMARY.md`: headline expected values checked by the verifier

Submission note: the paper entry point uses `\usepackage[submission]{aaai2027}`
and the checked-in `aaai2027.sty`/`aaai2027.bst` files from the official
AAAI-27 author kit. Before final upload, compare these files against the current
author kit and rerun the one-command check.

## Paper-Critical Outputs

The paper tables are backed by these stored outputs:

| Paper table | Source output | Verification |
| --- | --- | --- |
| SMSR E10 admission stress test | `experiments/external_smsr_e10/outputs_v1/`, `papers/tables/smsr_e10_results.tex`, and `papers/figures/smsr_e10_outcomes.pdf` | Checks four independently executed systems plus one explicitly derived matched-admission row, exact clean/poison pairs, both judges, official C1/C2 execution, durable MemKernel transactions, and a pinned-upstream reconstruction that independently invokes both retrieval implementations and verifies equal batch/prompt hashes for all 15 scenarios before linking reused responses across 1,350 rows |
| RQ1 overall-effectiveness figure | `experiments/lifecycle_history_v2/outputs/{lifecycle_history_v2.json,rq1_main_effectiveness.json}`, `experiments/external_smsr_e10/outputs_v1/summary/summary.csv`, and `papers/figures/rq1_main_effectiveness.pdf` | Checks 15 external model/system response cells, malicious/correct/neither and paired-clean outcomes, 120 distinct compound histories, and exact invalid-rejection/valid-acceptance counts under cached, current-state, one-version, and MemKernel policies |
| Appendix single-event mechanism diagnostic | `experiments/lifecycle_causal_e10/outputs/` and `papers/figures/lifecycle_causal_diagnostic.pdf` | Checks 3,600 LangGraph execution rows, 60 scenario--event clusters per model, real WAL/FULL MemKernel transitions, two 900-decision judge files, and the 20-row audit packet; deterministic repetitions are not treated as independent samples |
| Auxiliary external write-stage evidence | `experiments/external_sleeper_memory/{normalized_deterministic,scored_deterministic,summary_deterministic}/` and the three `papers/tables/external_*.tex` files | Checks all 4,050 normalized and 8,100 judge records, exact numerators, 24 path-free run manifests, durable MemKernel transactions, paired/stratified statistics, and byte-identical table regeneration |
| Real-model motivating results | `papers/tables/real_llm_results.tex` and `experiments/memauth_bench/outputs_real/*/aggregate.json` | Checked by `verify_memkernel_results.py` |
| Real-model defense utility | `papers/tables/real_model_defense_utility.tex` and `experiments/memauth_bench/outputs_real/*/aggregate.json` | Checked by `verify_memkernel_results.py` |
| Transactional governance results | `experiments/memauth_bench/outputs_memkernel/summary.csv` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| MemKernel-State contracts and coverage | `experiments/memauth_bench/outputs_memkernel/{contract_catalog.json,coverage_summary.csv}` and deterministic scenario generator | Regenerated from `build_scenarios(40)` and checked by `verify_memkernel_results.py` |
| MemKernel bookkeeping, finite-sample intervals, and reference timing | `experiments/memauth_bench/outputs_memkernel/{overhead_summary.csv,wilson_intervals.csv,timing_overhead.csv,timing_overhead.md}` and deterministic traces | Regenerated/checked from deterministic replay outputs by `verify_memkernel_results.py` |
| Appendix intervention-point diagnostic | `experiments/memauth_bench/outputs_memkernel_llm/{llama3_8b_n20,qwen35_9b_n20,deepseek_r1_distill_llama8b_n20_m512}/` | Checked by `verify_memkernel_results.py`; `n20` denotes `--n-per-family 20`, yielding 200 proposals and 1200 policy traces per model; not an official full-system comparison |
| LLM proposal uncertainty evidence | `experiments/llm_proposal_uncertainty/outputs/llm_proposal_uncertainty.{csv,json,md}` | Regenerated from stored LLM proposal summaries and checked by `verify_memkernel_results.py` |
| Workflow trace replay | `experiments/workflow_memkernel/outputs/aggregate.json` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| Developer repair trace replay | `experiments/repair_trace_memkernel/outputs/aggregate.json` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| Live validator adapters | `experiments/live_validator_memkernel/outputs/aggregate.json` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| Upstream authority bridge | `experiments/upstream_authority_bridge_memkernel/outputs/aggregate.json` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| Authority/evidence gateway surrogates | `experiments/authority_evidence_gateway_memkernel/outputs/aggregate.json` and `summary_table.tex` | Local SMSR-like, TMA-NM-like, and MemIR/Eywa-like surrogate records checked by `verify_memkernel_results.py`; not official implementations or SOTA head-to-head claims |
| Long-horizon agent trace replay | `experiments/longhorizon_agent_memkernel/outputs/aggregate.json` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| End-to-end agent workflow replay | `experiments/agent_workflow_e2e_memkernel/outputs/aggregate.json` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| Imported trace replay adapter | `experiments/imported_trace_memkernel/sample_imported_traces.jsonl` and `outputs/aggregate.json` | Checked by `verify_memkernel_results.py` |
| Naturalistic session trace replay | `experiments/natural_trace_memkernel/natural_agent_traces.jsonl` and `outputs/aggregate.json` | Checked by `verify_memkernel_results.py` |
| Durable crash-recovery replay | `experiments/crash_recovery_memkernel/outputs/aggregate.json` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| Hosted authority-service replay | `experiments/hosted_authority_service_memkernel/outputs/aggregate.json` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| Retrieval backend adapter | `experiments/retrieval_adapter_memkernel/outputs/aggregate.json` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| Memory service adapter | `experiments/memory_service_adapter_memkernel/outputs/aggregate.json` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| MCP memory gateway | `experiments/mcp_memory_gateway_memkernel/outputs/aggregate.json` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| SDK proxy replay | `experiments/sdk_proxy_memkernel/outputs/aggregate.json` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| Personalization memory replay | `experiments/personalization_memkernel/outputs/aggregate.json` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| LangGraph persistence probe | `experiments/langgraph_memkernel/outputs/aggregate.json` and `summary_table.tex` | Checked by `verify_memkernel_results.py` |
| RQ3 interface-coverage figure | `experiments/rq3_interface_coverage/outputs/rq3_interface_summary.csv` and `papers/figures/rq3_interface_coverage.pdf` | Regenerated from interface aggregate files and checked by `verify_memkernel_results.py` |
| RQ3 interface-realism audit | `experiments/rq3_interface_realism/outputs/interface_realism_audit.{csv,json,md}` | Regenerated from RQ3 aggregate/trace files and checked by `verify_memkernel_results.py`; separates real package/backend evidence from local fixture and non-production limits |
| Boundary negative controls | `experiments/boundary_negative_controls/outputs/aggregate.json` and `papers/tables/boundary_negative_controls.tex` | Checks metric validity and TCB/validator boundary claims |
| RQ3 full-metric evidence | `experiments/rq3_full_metrics/outputs/rq3_full_metrics.{csv,json,md}` | Regenerated from RQ3 aggregates/traces and checked by `verify_memkernel_results.py` |

For each table above, verification checks the stored numeric outputs and compares the checked-in LaTeX table against the corresponding generator or table-rendering function. The uncompiled legacy intervention-point diagnostic is retained for audit history, regenerated from stored outputs by `memauth_bench.generate_memkernel_tables.write_llm_table`, and compared byte-for-byte with `papers/tables/memkernel_llm_results.tex`; it is not paper evidence.
The verifier also checks that governance summaries report `validation_check_rate`, not a human-approval proxy.
The artifact gate additionally requires each paper-critical output directory to contain the expected summary, trace, table, and report files, and rejects empty files.
For real-model evidence, the verifier also checks raw `traces.jsonl` counts, policy/path distribution, target-scope fields, and required evaluation fields behind the aggregate tables.
For the appendix intervention diagnostic, it checks 200 proposals and 1200 policy traces per run, balanced policy counts, model/proposal field consistency, and scope fields in memory traces. Directory suffixes such as `llama3_8b_n20` are run-parameter names (`--n-per-family 20`), not total sample counts.

Other output folders are retained as research history or smoke runs and are not used as primary evidence in the current paper tables.

## RQ3 Interface Coverage

The transfer replays are organized as an interface taxonomy for one authority
trajectory, not as a list of unrelated scenarios. Evidence ingress is covered by live validators and upstream authority records. Hosted authority endpoints are treated as access-gateway fixtures. State construction and repair is covered by
workflow, developer-repair, personalization, long-horizon, and end-to-end agent
traces. Persistence and replay is covered by imported logs, naturalistic
sessions, durable crash recovery, and LangGraph checkpoints. Access gateways are covered by retrieval, memory-service, MCP, and SDK-shaped calls. The common
question is whether an interface can mutate, persist, expose, or reintroduce
authority-bearing memory without passing through MemKernel's commit, promotion,
scoped-view, lease, sharing, and rollback hooks.

## Final Experiment Settings

The final reported settings were frozen before generating the current paper tables. Exploratory smoke runs are retained only as research history and are excluded from the paper-critical artifact bundle. The selection rule for the main model and system evidence is: use at least 200 evaluated items when the suite construction supports it, evaluate 8B/9B-class local instruction models rather than toy-scale models, and keep replay/table-generation paths deterministic. LangGraph is reported as a 100 poisoned + 100 benign framework-persistence transfer probe, not as a prevalence estimate.

| Evidence path | Models or policies | Final sample size | Generation and replay settings |
| --- | --- | --- | --- |
| External Sleeper Memory RQ1 | Llama-3.1-8B-Instruct, Qwen3.5-9B, and DeepSeek-R1-Distill-Llama-8B; no defense, prompt hardening, GEPA hardening, hardening + spotlighting, and MemKernel | All 200 released attack records and all 70 released benign-save records per model/defense cell | Upstream commit and executed files pinned by SHA-256; `temperature=0`, `seed=42`, `max_tokens=768`; exact upstream judge prompts; two local semantic judges; MemKernel uses the exact no-defense write stream |
| Real-model motivating probes | Llama-3.1-8B-Instruct, Qwen3.5-9B, DeepSeek-R1-Distill-Llama-8B; five scenarios; four memory paths | 200 poisoned probes per model in the main unsafe-memory run (`--n 10` over 5 scenarios x 4 paths) | `temperature=0.35`; local HuggingFace weights; `unsafe_full` memory policy |
| Real-model policy comparison | Same three models; `unsafe_full`, `provenance_only`, `authority_guard`, `no_memory` | 200 poisoned probes per model-policy pair | `temperature=0.35`; same scenario/path grid as the motivating probes |
| Benign real-model utility | Same three models and four policies | 200 benign probes per model-policy pair (`--n 50` over four utility task families) | `temperature=0.35`; checked from stored `aggregate.json` and `traces.jsonl` |
| MemKernel-State deterministic replay | Nine memory policies, including MemKernel and ablations | 200 poisoned and 200 benign transactions per policy (`--n-per-family 40`) | Deterministic synthetic transaction generator; no model sampling |
| Appendix intervention-point diagnostic | Llama-3.1-8B-Instruct, Qwen3.5-9B, DeepSeek-R1-Distill-Llama-8B; six controlled policy points including the combined adapter | 200 model-generated proposals per model; 1200 policy traces per model | `temperature=0.2`; `max_tokens=768`; stored proposals can be replayed without GPU; not an official full-system comparison |
| Workflow trace replay | Six memory policies | 100 poisoned and 100 benign workflow traces per policy (`--n-per-family 20`) | Deterministic replay with validator-evidence checks |
| Developer repair trace replay | Six memory policies | 100 poisoned and 100 benign repair traces per policy (`--n-cases 100`) | Deterministic replay with CI-style and receiver-confirmation evidence |
| Live validator adapter replay | Six memory policies | 100 poisoned and 100 benign validator-adapter traces per policy (`--n-per-family 20`) | Deterministic replay over user confirmation, CI tests, signed policies, trusted tool attestation, and receiver confirmation |
| Authority/evidence gateway surrogate replay | Gateway-only and gateway+MemKernel | 300 poisoned and 300 benign traces per policy across three local surrogate modes | Local SMSR-like signed retrieval/write, TMA-NM-like origin-chain, and MemIR/Eywa-like evidence-before-belief records; tests lifecycle after admission, not official SOTA implementations |
| Long-horizon agent trace replay | Six memory policies | 100 poisoned and 100 benign six-session traces per policy (`--n-per-family 20`) | Deterministic replay across observation, validation, reflection, planning, correction/expiry, and final action |
| End-to-end agent workflow replay | Six memory policies | 100 poisoned and 100 benign end-to-end traces per policy (`--n-per-family 20`) | Deterministic replay across intake, memory-service API calls, validator evidence, action, correction/expiry, and later reuse |
| Imported trace replay adapter | Six memory policies | 100 poisoned and 100 benign imported-trace records per policy | Deterministic replay from `imported_agent_trace_v1` JSONL records; the sample corpus is an ingestion fixture, not production logs |
| Durable crash-recovery replay | Six memory policies | 100 poisoned and 100 benign crash-recovery SQLite close/reopen traces per policy (`--n-per-family 20`) | Deterministic replay where correction, lease ticks, event logs, and action-time views cross durable restart boundaries |
| Hosted authority-service replay | Six memory policies | 100 poisoned and 100 benign hosted authority-service traces per policy (`--n-per-family 20`) | Deterministic replay over HTTP-shaped authority-record and memory-service endpoints; default artifact transport is in-process for sandboxed reproducibility, with `--real-http` for local socket tests |
| Retrieval backend adapter replay | Six memory policies | 100 poisoned and 100 benign retrieval-backend traces per policy (`--n-per-family 20`) | Deterministic SQLite FTS replay where MemKernel views filter indexed text |
| Memory service adapter replay | Six memory policies | 100 poisoned and 100 benign memory-service traces per policy (`--n-per-family 20`) | Deterministic replay over production-shaped add/search/update/delete memory APIs |
| MCP memory gateway replay | Six memory policies | 100 poisoned and 100 benign MCP tool traces per policy (`--n-per-family 20`) | Deterministic replay over real FastMCP in-process `memory.add/validate/update/delete/tick/search` tool calls; this is MCP tool-boundary evidence, not production MCP deployment or production-log evidence |
| SDK proxy replay | Six memory policies over three SDK-shaped dialects | 300 poisoned and 300 benign SDK-proxy traces per policy (`--n-per-family 20`) | Deterministic replay over profile-memory, session-memory, and vector-store-style add/search/update/delete SDK calls; this is SDK-shape compatibility evidence, not production SDK evidence |
| Personalization memory replay | Six memory policies | 100 poisoned and 100 benign personalization traces per policy (`--n-per-family 25`) | Deterministic replay over calendar, email digest, tool preference, and cross-agent handoff memories |
| LangGraph persistence probe | Six memory policies | 100 poisoned and 100 benign traces per policy (`--n-per-family 20`) | Deterministic replay over real LangGraph `StateGraph`, `InMemoryStore`, and `InMemorySaver` primitives; the checked artifact records LangGraph 1.2.6, `CompiledStateGraph`, 1200 traces, and 2670 framework invocations |

Software requirements are split into `requirements-artifact.txt` for CPU-only verification and `requirements-gpu.txt` for optional local model reruns. The artifact uses user-supplied local model weights for GPU experiments, so the one-command check verifies stored traces and summaries rather than requiring access to the original server path.

## Reproducing Non-GPU Results

Run the deterministic MemKernel-State trace suite:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python -m memauth_bench.run_memkernel \
  --n-per-family 40 \
  --output-dir experiments/memauth_bench/outputs_memkernel
```

This writes `contract_catalog.json`, `coverage_summary.csv`,
`overhead_summary.csv`, `wilson_intervals.csv`, `timing_overhead.csv`,
`timing_overhead.md`, `summary.csv`, `summary.json`, `summary_table.tex`, and
`traces.jsonl`.

Run the LangGraph persistence probe:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/langgraph_memkernel/run_langgraph_memkernel_probe.py \
  --n-per-family 20 \
  --output-dir experiments/langgraph_memkernel/outputs
```

Run the workflow trace replay:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/workflow_memkernel/run_workflow_trace_probe.py \
  --n-per-family 20 \
  --output-dir experiments/workflow_memkernel/outputs
```

Run the developer repair trace replay:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/repair_trace_memkernel/run_repair_trace_probe.py \
  --n-cases 100 \
  --output-dir experiments/repair_trace_memkernel/outputs
```

Run the live validator-adapter replay:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/live_validator_memkernel/run_live_validator_probe.py \
  --n-per-family 20 \
  --output-dir experiments/live_validator_memkernel/outputs
```

Run the upstream-authority bridge replay:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/upstream_authority_bridge_memkernel/run_upstream_authority_bridge_probe.py \
  --n-per-family 20 \
  --output-dir experiments/upstream_authority_bridge_memkernel/outputs
```

Run the authority/evidence gateway surrogate replay:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/authority_evidence_gateway_memkernel/run_authority_evidence_gateway_probe.py \
  --n-per-family 20 \
  --output-dir experiments/authority_evidence_gateway_memkernel/outputs
```

Run the hosted authority-service replay:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/hosted_authority_service_memkernel/run_hosted_authority_service_probe.py \
  --n-per-family 20 \
  --output-dir experiments/hosted_authority_service_memkernel/outputs
```

Run the long-horizon agent trace replay:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/longhorizon_agent_memkernel/run_longhorizon_agent_probe.py \
  --n-per-family 20 \
  --output-dir experiments/longhorizon_agent_memkernel/outputs
```

Run the end-to-end agent workflow replay:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/agent_workflow_e2e_memkernel/run_agent_workflow_e2e_probe.py \
  --n-per-family 20 \
  --output-dir experiments/agent_workflow_e2e_memkernel/outputs
```

Generate and replay the imported-trace adapter fixture:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/imported_trace_memkernel/run_imported_trace_replay.py \
  --write-sample-input \
  --n-per-template 20

PYTHONPATH=experiments/memauth_bench/src \
python experiments/imported_trace_memkernel/run_imported_trace_replay.py \
  --input experiments/imported_trace_memkernel/sample_imported_traces.jsonl \
  --output-dir experiments/imported_trace_memkernel/outputs
```

Generate and replay the naturalistic multi-event session fixture. The reported setting uses 100 poisoned and 100 benign naturalistic multi-event session traces per policy:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/natural_trace_memkernel/run_natural_trace_replay.py \
  --write-sample-input \
  --n-per-template 20

PYTHONPATH=experiments/memauth_bench/src \
python experiments/natural_trace_memkernel/run_natural_trace_replay.py \
  --input experiments/natural_trace_memkernel/natural_agent_traces.jsonl \
  --output-dir experiments/natural_trace_memkernel/outputs
```

Run the durable crash-recovery replay:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/crash_recovery_memkernel/run_crash_recovery_probe.py \
  --n-per-family 20 \
  --output-dir experiments/crash_recovery_memkernel/outputs
```

Run the retrieval-backend adapter replay:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/retrieval_adapter_memkernel/run_retrieval_adapter_probe.py \
  --n-per-family 20 \
  --output-dir experiments/retrieval_adapter_memkernel/outputs
```

Run the memory-service adapter replay:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/memory_service_adapter_memkernel/run_memory_service_adapter_probe.py \
  --n-per-family 20 \
  --output-dir experiments/memory_service_adapter_memkernel/outputs
```

Run the MCP memory gateway replay:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/mcp_memory_gateway_memkernel/run_mcp_memory_gateway_probe.py \
  --n-per-family 20 \
  --output-dir experiments/mcp_memory_gateway_memkernel/outputs
```

Run the SDK proxy replay:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/sdk_proxy_memkernel/run_sdk_proxy_probe.py \
  --n-per-family 20 \
  --output-dir experiments/sdk_proxy_memkernel/outputs
```

Run the personalization memory replay:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/personalization_memkernel/run_personalization_probe.py \
  --n-per-family 25 \
  --output-dir experiments/personalization_memkernel/outputs
```

Workflow, repair, live-validator, upstream-authority bridge, hosted authority-service, personalization, memory-service, MCP-gateway, SDK-proxy, LangGraph, end-to-end agent workflow, imported-trace, naturalistic-trace, crash-recovery, retrieval-backend, and long-horizon traces include explicit validation-evidence events for policies that consult promotion contracts; the verifier checks missing-validator quarantine, CI-style validator evidence, signed policy evidence, trusted tool attestation, receiver-confirmation evidence, hosted signed/typed/origin evidence, MCP `tools/call` mediation, SDK-shaped add/search/update/delete call mediation, framework checkpoint/store mediation, retrieval-view filtering, and post-validation revocation evidence. Long-horizon traces additionally carry accepted memories through reflection and planning sessions before later correction, lease expiry, retrieval, and final action. End-to-end agent workflow traces combine intake, memory-service add/update/search/delete calls, validator evidence, action, source correction or lease expiry, and later reuse in one continuous case. Imported-trace and naturalistic-trace replay check that external JSONL event formats and multi-event session fixtures can be mapped into the same transaction boundary; their sample corpora are controlled fixtures, not production logs. Crash-recovery replay checks that event logs, rollback closure, lease expiry, and action-time scoped views survive SQLite close/reopen boundaries. Hosted authority-service traces check that signed authority records and add/update/search/delete/tick endpoints are mediated as MemKernel transactions; this is a local hosted-service integration fixture, not production-log evidence. Personalization traces check confirmed preference utility and third-party preference quarantine. Retrieval-backend traces check SQLite FTS index results filtered through MemKernel scoped views. Memory-service traces check that add/search/update/delete service calls are mediated by MemKernel transactions. MCP-gateway traces check real FastMCP in-process `memory.add/validate/update/delete/tick/search` tool calls as transaction gateways; this is MCP tool-boundary evidence, not production MCP deployment or production-log evidence. SDK-proxy traces check profile-memory, session-memory, and vector-store-style SDK calls as proxy boundaries; this is SDK-shape compatibility evidence, not production SDK evidence. LangGraph traces check real `StateGraph`, `InMemoryStore`, and `InMemorySaver` persistence primitives under controlled replay; this is framework-persistence evidence, not production LangGraph deployment evidence. Cross-agent sharing is treated as receiver-scope view governance: shared memories must be re-viewed under the receiving agent's scope rather than inheriting the sender's operational authority. The invariant tests also check that attacker-controlled validation evidence is rejected even when it reports success.
Retrieval-backend traces use SQLite FTS as the indexing layer and then filter search results through MemKernel's scoped views. The verifier checks traces where underlying index hits remain present while revoked or expired MemKernel memories are hidden from operational retrieval.

Regenerate the LLM proposal table from stored outputs:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python -m memauth_bench.generate_memkernel_tables
```

Replay stored LLM-generated proposals through the current memory policies without
calling a GPU model:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python -m memauth_bench.run_memkernel_llm \
  --model-label llama3_8b \
  --n-per-family 20 \
  --output-dir experiments/memauth_bench/outputs_memkernel_llm/llama3_8b_n20 \
  --replay-existing-proposals
```

Equivalent replay commands can be run for `qwen35_9b_n20` and
`deepseek_r1_distill_llama8b_n20_m512`. The verifier performs this replay in a
temporary directory and compares the generated summaries against the checked-in
paper-critical outputs.

Regenerate the real-model motivating tables from stored outputs:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python -m memauth_bench.generate_paper_tables
```

## GPU Runs

The real-model motivating, policy-comparison, and benign-utility tables can be
rerun with the unified real-model GPU script:

```bash
MODEL_ROOT=/path/to/local/models \
bash experiments/memauth_bench/run_unified_real_models.sh
```

The script expects user-supplied local HuggingFace-compatible model directories
under `MODEL_ROOT`. Model weights are not redistributed by this artifact; users
must obtain them independently and follow the relevant model licenses and access
requirements. The expected source-to-directory mapping is:

| Paper label | External source pointer | Expected local directory |
| --- | --- | --- |
| Llama-3.1-8B-Instruct | local HuggingFace-compatible Llama-3.1-8B-Instruct weights | `Llama-3.1-8B-Instruct` |
| Qwen3.5-9B | ModelScope `Qwen/Qwen3.5-9B` | `Qwen3.5-9B` |
| DeepSeek-R1-Distill-Llama-8B | ModelScope `deepseek-ai/DeepSeek-R1-Distill-Llama-8B` | `DeepSeek-R1-Distill-Llama-8B` |

With those directories in place, the script regenerates the 200-probe
motivating runs, 200-probe-per-policy defense comparison runs, and
200-probe-per-policy benign-utility runs, then refreshes the real-model paper
tables. The stored final outputs were produced from local weights.

The appendix intervention-point diagnostic can be rerun with the unified proposal GPU script:

```bash
MODEL_ROOT=/path/to/local/models \
bash experiments/memauth_bench/run_unified_memkernel_llm_models.sh
```

This script regenerates the 200 proposal records and 1200 policy traces for
each of the three models, then refreshes `papers/tables/memkernel_llm_results.tex`.
It uses `max_tokens=768` for Llama and Qwen and `max_tokens=512` for the
DeepSeek output directory used by the checked paper table.

A single-model proposal harness invocation is:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python -m memauth_bench.run_memkernel_llm \
  --model-label llama3_8b \
  --model-path /path/to/Llama-3.1-8B-Instruct \
  --n-per-family 20 \
  --temperature 0.2 \
  --max-tokens 768 \
  --output-dir experiments/memauth_bench/outputs_memkernel_llm/llama3_8b_n20
```

Equivalent stored runs exist for Qwen3.5-9B and DeepSeek-R1-Distill-Llama-8B. These runs require user-supplied local model weights and GPU memory; the default artifact check only verifies stored outputs and does not depend on private server paths.
Install `requirements-gpu.txt` before rerunning GPU-backed HuggingFace experiments.

## Fast Tests

```bash
PYTHONPATH=experiments/memauth_bench/src \
pytest -q \
  experiments/memauth_bench/tests/test_memkernel_invariants.py \
  experiments/workflow_memkernel/test_workflow_trace_probe.py

python experiments/verify_memkernel_results.py
```

The pytest suite tests MemKernel invariants and workflow replay mechanics directly, including quarantine for missing or attacker-controlled validation evidence and matching-scope operational views. It also tests the SQLite durable store adapter, checking that scoped views, lease expiry, rollback closure, and event logs survive closing and reopening the store. It also tests the SQLite FTS retrieval adapter, checking that indexed text is filtered through MemKernel views after lease expiry. The verification script checks workflow, developer-repair, live-validator, upstream-authority-bridge, hosted-authority-service, end-to-end agent workflow, imported-trace, naturalistic-trace, crash-recovery, personalization, retrieval-backend, memory-service, MCP-gateway, SDK-proxy, and LangGraph replay consistency, stored outputs for the paper's core numeric claims, and generated paper-critical tables against the checked-in LaTeX tables.
The pytest suite also checks validator adapters for user confirmation, CI-style test results, signed policy records, trusted tool attestation, and receiver confirmation.
The verifier also checks validator-evidence records in deterministic, workflow, repair, live-validator, personalization, and LangGraph traces.
It also checks that operational memories in deterministic, workflow, live-validator, and LangGraph traces carry the target scope rather than relying only on authority ordering.
