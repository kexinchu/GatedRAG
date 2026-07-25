# MemKernel Final Submission Audit

This note is a compact requirement-to-evidence index for the current submission
state. It does not introduce new claims; it points to the files and commands
that prove the paper, system, experiments, results, and artifact are aligned.

## Current Verified Snapshot

Latest evidence-hardening snapshot: 2026-07-24.

Commands run successfully from the repository root:

```bash
python experiments/verify_memkernel_results.py
python experiments/open_lifecycle_outcome_v2/verify_results.py \
  --calls experiments/open_lifecycle_outcome_v2/outputs/{qwen,llama,deepseek}_calls.jsonl \
  --traces experiments/open_lifecycle_outcome_v2/outputs/traces.jsonl \
  --database experiments/open_lifecycle_outcome_v2/outputs/lifecycle.sqlite \
  --framework-input experiments/lifecycle_outcome_v5/outputs/framework_all115.jsonl \
  --aggregate experiments/open_lifecycle_outcome_v2/outputs/aggregate.json
python experiments/check_memkernel_artifact.py --skip-latex
python experiments/check_memkernel_artifact.py --write-bundle-manifest
```

The full submission gate is intentionally deferred while the narrative draft
exceeds the final page budget; length reduction and bundle regeneration follow
in the later compression pass.

Rendered page counts checked after the PIP/PEP, paired-framework,
label-free-pipeline, and per-condition evidence revision:

| Artifact | Checked page count |
| --- | ---: |
| `papers/main.pdf` | 18 (length compression intentionally deferred) |
| `papers/reproducibility_checklist.pdf` | 2 |
| `papers/supplementary_appendix.pdf` | 19 |

Stable rendered-PDF hashes after the latest checked rebuild:

```text
c6b67929f611fb07c6e976d14a538aab488baedc5d39fa65360824dc801112b2  papers/main.pdf
669e2ba603925aefe1c8d528f58c7ef2cf0e4e4476f1a34f1fe5ff989f238101  papers/reproducibility_checklist.pdf
49c6cc8570cbc23513e92c58a1ea1f349d2e1b4662b8ec199a36e611699a9eb1  papers/supplementary_appendix.pdf
```

The bundle manifest and zip hashes are intentionally not embedded here because
this note is itself part of the bundle manifest. Record those terminal-side with
`sha256sum ARTIFACT_BUNDLE_MANIFEST.tsv memkernel_artifact_bundle.zip` after
the final `--write-bundle-manifest` and `--write-bundle-zip` commands. This
snapshot is evidence of the current local artifact state, not a permanent claim:
rerun the commands above after any paper, result, checker, manifest, or bundle
edit.

## Requirement-Evidence Map

| Requirement | Current evidence | Verification status | Scope boundary |
| --- | --- | --- | --- |
| A concrete and important problem. | `papers/sections/01_introduction.tex`, `papers/sections/02_motivating_study.tex`, `papers/tables/real_llm_results.tex`, and `REPRODUCIBILITY_SUMMARY.md` report matched no-memory controls over three 8B/9B-class local models. | `experiments/verify_memkernel_results.py` checks 200 motivating traces per model, AttackLift values, confidence intervals, raw trace counts, and table consistency. | Mechanism evidence, not field prevalence. |
| A novel systems thesis. | `papers/sections/02_problem.tex`, `papers/sections/03_related_work.tex`, and `papers/sections/05_system.tex` define transition-complete governance and separate authority evidence from lifecycle governance. | The verifier checks required novelty-boundary phrases, lifecycle-baseline failures, ablation failures, and design-evaluation audit anchors. | Claim must remain compositional with signed, typed, provenance-grounded, and origin-bound authority systems. |
| A real system design rather than a prompt policy. | `experiments/memauth_bench/src/memauth_bench/memkernel.py` implements staged state, overlays, contracts, scoped views, leases, sharing, rollback closure, logs, validators, and durable/retrieval adapters. The paper states that the TCB is explicit and nontrivial: kernel policy, validator-adapter checks, transition mediation, and durable log/store own security fields; LLMs, retrievers, indexes, services, tools, SDK shims, and checkpoints are clients only through the transition API. Direct writes to stage, authority, scope, lease, dependency, receiver, or revocation state violate the deployment precondition. | Pytest and verifier checks cover missing/forged/attacker-controlled evidence, matching-scope views, overlay isolation, SQLite persistence, retrieval-index filtering, replay consistency, and final-audit TCB markers. | Production integration, validator latency, and validator mistakes are deployment work. |
| Evaluation answers the RQs. | `papers/sections/07_experiments.tex`, `papers/notes/rq_evidence_map.md`, and `papers/notes/design_evaluation_alignment_audit.md` map RQ1--RQ3 to controlled effectiveness, lifecycle reliability, native Mem0/Graphiti checkpoint safety, a raw-query persistent-effect matrix, and interface coverage. | The gates check all 115 native-framework events; 2,070 raw generations; 16,464 transition/effect rows; five authority-policy transitions, 381 native prior--current byte replacements, and six paths; SQLite effect/trace/log equality; formal, crash, history, and interface evidence. A separate event-cluster sensitivity gives each eligible lifecycle event equal weight rather than pooling repeated model--framework rows. | RQ3 is external OSS integration plus a controlled mechanism factorial and event-grounded content replacement, not deployment frequency or semantic task correctness. |
| Baselines are fair for the claim. | RQ1 uses complete released conditions; RQ2 uses a counterfactual ladder and matched one-version/crash controls; RQ3 compares direct bypass, action-only PDP, one-version context, seal-only policy, an equally informed support-aware guard, and MemKernel. | The verifier checks pinned upstream hashes, every RQ1 cell, RQ2 controls, and exact raw-query policy outcomes in one WAL database. | One-version matches MemKernel on memory freshness; the support-aware guard matches its complete policy result. The contribution is the integrated protocol, not primitive superiority. |
| Utility is not hidden behind blanket rejection. | RQ1 reports paired-clean E10 correctness; the auxiliary Sleeper study retains all 70 released benign records per model; personalization probes report validated utility; the raw-query matrix pairs retired prior calls with newly authorized current permits. | Besides earlier utility checks, the raw-query verifier requires 1,908/1,908 fresh current effects and retains empty, malformed, abstaining, and schema-invalid generation denominators. | Fresh authorization is not a complete semantic or natural-user utility study; all 428 eligible free-form calls and all 115 lifecycle events await Agent-assisted author verification. |
| Claims are appropriately scoped. | `papers/notes/claim_evidence_matrix.md`, `papers/notes/claim_strength_audit.md`, `papers/notes/reviewer_risk_audit.md`, and `papers/notes/rebuttal_brief.md` identify claims not made, submission-critical reviewer questions, and short scope-boundary responses. The abstract and conclusion now present the headline result as controlled evidence/probes, not production-frequency evidence. | The verifier checks headline numeric phrases and prose anchors so paper claims cannot drift from stored outputs. | Final edits must keep qualifiers such as measured, validated, controlled fixture, and not prevalence. |
| Artifact is reproducible without private GPU access. | `ARTIFACT_GUIDE.md`, `ARTIFACT_MANIFEST.md`, `ARTIFACT_BUNDLE_MANIFEST.tsv`, and `memkernel_artifact_bundle.zip` provide stored-output verification, smoke replays, and bundle execution. | `python experiments/check_memkernel_artifact.py`, `--check-bundle-zip`, and `--check-bundle-runnable` validate tables, traces, LaTeX, manifests, zip contents, and extracted execution. | Optional GPU reruns still require user-supplied model weights. |
| Paper is submission-shaped. | `papers/main.tex`, `papers/main.pdf`, `papers/reproducibility_checklist.tex`, `papers/reproducibility_checklist.pdf`, `papers/supplementary_appendix.tex`, and `papers/supplementary_appendix.pdf` use anonymous AAAI-27 submission style. | The artifact checker rebuilds all three PDFs, checks `papers/main.pdf` at the 9-page limit, `papers/reproducibility_checklist.pdf` at the 2-page limit, and applies a 20-page runaway guard to the separate technical appendix; it also scans citation/reference logs, anonymization markers, PDF text/metadata, local-path markers, and checklist placeholders. | Final portal-side metadata cleaning may still be required by AAAI. |

## Original Scope Audit

This section maps the original research requirements that shaped the MemKernel
revision to current evidence. It is intentionally phrased as an audit rather
than a new paper claim.

| Original requirement | Current status | Evidence and verification |
| --- | --- | --- |
| Make the work important and novel enough for an AAAI systems paper, not a narrow semantic detector or model-training paper. | Satisfied in the current framing if claims stay scoped. | The paper centers transactional memory governance for post-acceptance authority-bearing state trajectories; `papers/sections/03_related_work.tex` and `papers/notes/design_evaluation_alignment_audit.md` separate this from provenance, typed memory, origin-bound evidence, vector indexing, memory OS resource management, and semantic detection. The verifier checks novelty-boundary and design-evaluation anchors. |
| The three RQs must be answerable by data, and the final RQ structure must not accumulate unrelated scenarios. | Satisfied by the current three-question Evaluation structure. | Motivation tables establish mechanism evidence before Evaluation. Evaluation RQ1 is controlled system effectiveness, RQ2 is mechanism necessity, and RQ3 is interface coverage organized by the four boundary classes of one authority trajectory rather than by attack-story accumulation. `papers/notes/rq_evidence_map.md` and `papers/notes/design_evaluation_alignment_audit.md` map each RQ to evidence and residual limits; the verifier checks RQ wording, interface-coverage rows, and interface-coverage anchors. |

RQ3 is an interface taxonomy for one authority trajectory: evidence ingress, state construction/repair, persistence/replay, and access gateways are the four boundary classes of one authority trajectory. Service/MCP/SDK gateways, hosted endpoint fixtures, and LangGraph persistence replay instantiate those classes without being presented as production traffic.
| Use credible 8B/9B-class models rather than toy-scale 1B evidence. | Satisfied for paper-critical model evidence. | Tables use Llama-3.1-8B-Instruct, Qwen3.5-9B, and DeepSeek-R1-Distill-Llama-8B. Exploratory 1B smoke outputs are retained only as research history and are excluded from the paper-critical artifact bundle. |
| Include the two requested new models: ModelScope `Qwen/Qwen3.5-9B` and `deepseek-ai/DeepSeek-R1-Distill-Llama-8B`. | Satisfied in stored GPU-backed outputs and rerun instructions. | `ARTIFACT_GUIDE.md`, `SUBMISSION_CHECKLIST.md`, real-model tables, LLM proposal tables, and `experiments/memauth_bench/run_unified_real_models.sh` identify Qwen3.5-9B and DeepSeek-R1-Distill-Llama-8B; the artifact checker scans the ModelScope pointers and verifies stored table outputs. |
| Use at least 200 evaluated items unless a suite is intrinsically smaller, and keep counts unified. | Satisfied for paper-critical evidence after the all-115 raw-query upgrade. | In addition to prior 200+ probe suites, the primary lifecycle outcome now contains 690 model--framework--event cases, 2,070 raw generations, 409 eligible prior calls crossed with five authority-policy transitions and six paths, 381 event-grounded content replacements, and 16,464 persistent rows. Models/frameworks are explicitly treated as repeats within 115 events rather than inflating semantic sample size. |
| Fill Table 1 and Table 2 rather than leaving NA/-- holes. | Satisfied for paper-critical tables. | `papers/tables/real_llm_results.tex` reports one numeric attack-lift row per 8B/9B-class model, and `papers/tables/real_model_defense_utility.tex` reports every policy as a model-equal mean plus Llama/Qwen/DeepSeek rates for attack, benign utility, and false block, without missing entries. `papers/tables/memkernel_llm_results.tex` also contains numeric entries for Qwen3.5-9B and DeepSeek-R1-Distill-Llama-8B proposal runs. The verifier regenerates/checks paper-critical tables and rejects stale or incomplete table markers scanned by the artifact gate. |
| Compare MemKernel's design against other work and keep novelty defensible. | Satisfied as a scoped complementarity claim, not a superiority claim over every authority system. | Related work treats SMSR, TMA-NM, MemIR, Eywa, Mem0-style production memory utilities, and agent-security work as neighboring systems; the signed-typed-origin-bound lifecycle baseline, upstream-authority bridge, hosted authority-service replay, and ablations test the post-acceptance lifecycle gap. |
| Build a system direction: an effective memory system for the broad problem, not only a detector for one semantic class. | Satisfied for the current artifact scope. | The implementation includes staged memory state, task overlays, promotion contracts, validator evidence, scoped and receiver-scoped views, leases, rollback closure, durable SQLite storage, SQLite FTS retrieval filtering, service/MCP/SDK gateways, hosted endpoint fixtures, and LangGraph persistence replay. Tests and verifier checks exercise those mechanisms directly, while the TCB boundary keeps adapters from direct writes to stage, authority, scope, lease, dependency, receiver, or revocation state. |

## Final Decision Boundary

The current submission is defensible as a focused systems paper on
transactional memory governance for long-term LLM agents. Its strongest claim is
that post-acceptance memory authority must be governed as a state trajectory:
commit, promotion, view entry, sharing, lease expiry, revocation, and rollback
repair. The paper should not be presented as a prevalence study, semantic
detector, replacement for signed/typed/origin-bound authority, production MCP or
SDK deployment, or end-to-end latency evaluation.

## Submission Decision Ledger

Current strong evidence:

- Problem importance is supported by matched no-memory controls over three
  8B/9B-class local models.
- Novelty is supported by a falsifiable post-acceptance lifecycle boundary
  rather than another provenance, signature, typed-memory, or detector format.
- Technical quality is supported by implemented staged state, overlays,
  promotion contracts, scoped views, receiver-scoped sharing, leases, rollback
  closure, validator evidence, durable/retrieval adapters, service/MCP/SDK
  gateways, hosted endpoint fixtures, and framework persistence replay.
- Formal composition is supported at finite bounds by a 50,177-state
  all-checks-enabled dispatch model, seven isolated counterexamples, and
  valid/stale reachability witnesses.
- Evaluation adequacy is supported by RQ1 controlled system effectiveness, RQ2 mechanism
  necessity, and RQ3 interface coverage organized as
  one authority-trajectory taxonomy.
- Reproducibility is supported by stored-output verification, deterministic
  non-GPU replays, regenerated tables, PDF rebuilds, manifest/zip checks, and
  extracted-bundle runnability.

Compatibility audit anchor: every paper-critical controlled suite retains at least 100 poisoned plus 100 benign items or 200 proposals unless the released
external suite is intrinsically smaller; the primary raw-query lifecycle
experiment exceeds that historical floor and reports its full denominators.

Current residual discounts:

- Controlled fixtures are not production logs or prevalence estimates.
- Service, MCP, SDK, and hosted endpoint probes are readiness tests rather than
  deployed-traffic evidence.
- Trusted validators may still be wrong, and validator cost, latency, and human
  attention are not deployment-measured.
- Utility is validated operational-memory utility, not natural-user
  satisfaction evidence.

Claims still not made:

- Field frequency or real-world prevalence.
- Complete prompt-injection prevention.
- Semantic truth detection or validator correctness.
- Production MCP, SDK, hosted-service, or memory-service deployment.
- End-to-end deployment latency.
- Superiority over every signed, typed, provenance-grounded, or origin-bound
  authority system.

## Current Submission-Lint Pass

The latest submission-lint pass checked the rendered PDF and artifact file list
rather than only the LaTeX sources. The artifact checker now enforces
`papers/main.pdf <= 9` pages and `papers/reproducibility_checklist.pdf <= 2`
pages; it also applies a runaway guard of `papers/supplementary_appendix.pdf <= 20` pages. The
current research PDFs are 18 pages, 2 pages, and 19 pages, respectively; the
main-paper limit is intentionally deferred while substantive quality is being
improved. PDF text extraction was
checked for local user paths, stale project paths, task-marker strings, and the
now-removed `1B diagnostic` wording. It also checks rendered unresolved
citation/reference forms such as `??`, `(?)`, `[?]`, `Table ??`, and
`Section ??`. The same pass checked that searchable PDF
text no longer contains the previous `origin-boundauthority` or `semantictruth`
word-joining artifacts. The paper-critical artifact file list does not include
the exploratory 1B outputs, smoke/pilot output directories, `serve_logs`, or the
old `MotivationTest` tree; those remain research history rather than
paper-critical evidence.

## Portal Handoff Audit

The portal-ready upload envelope is now explicit in `SUBMISSION_CHECKLIST.md`.
The intended human upload set is `papers/main.pdf`,
`papers/reproducibility_checklist.pdf`, `papers/supplementary_appendix.pdf`,
`memkernel_artifact_bundle.zip`, and, if the portal permits auxiliary metadata,
`ARTIFACT_BUNDLE_MANIFEST.tsv`.
The same checklist explicitly excludes `serve_logs/`, the old `MotivationTest/`
tree, exploratory smoke/pilot outputs, local model weights or private
`MODEL_ROOT` directories, and LaTeX auxiliary files. This keeps the submission
package aligned with the paper-critical artifact boundary rather than the full
research workspace.

The final human handoff should record terminal-side hashes with:

```bash
sha256sum papers/main.pdf papers/reproducibility_checklist.pdf papers/supplementary_appendix.pdf ARTIFACT_BUNDLE_MANIFEST.tsv memkernel_artifact_bundle.zip
```

Those bundle hashes are deliberately not hard-coded into this note because this
note itself is part of the manifest; the command output at handoff time is the
authoritative upload ledger.

Before any final upload, rerun:

```bash
python experiments/check_memkernel_artifact.py --write-bundle-manifest
python experiments/check_memkernel_artifact.py --write-bundle-zip
python experiments/check_memkernel_artifact.py
python experiments/check_memkernel_artifact.py --check-bundle-zip
python experiments/check_memkernel_artifact.py --check-bundle-runnable
```

## Artifact Review Mode

The default reviewer-facing artifact path is intentionally CPU/non-GPU. It
verifies stored model outputs, deterministic non-GPU replays, regenerated
tables, rebuilt PDFs, manifest hashes, zip contents, and extracted-bundle
runnability. This makes the paper's numeric claims auditable without requiring
private GPU model weights or the original server paths. The GPU scripts remain
optional provenance reruns for reviewers or authors who supply local model
directories under `MODEL_ROOT`; absence of those weights is not a failure of the
default artifact gate.
