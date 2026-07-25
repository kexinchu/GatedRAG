# MemKernel Claim-Strength Audit

This note records a submission-facing audit of the current strongest paper
claims. It complements `claim_evidence_matrix.md`: the matrix maps claims to
evidence, while this audit judges whether the wording is appropriately scoped
for an AAAI systems submission.

## Audit Summary

Compatibility wording for the scoped claim remains: post-acceptance trajectory governance
is a system-design claim, not a superiority claim over authority-evidence systems.
Do not claim replacement of SMSR, TMA-NM, MemIR, Eywa, signed memory, typed
memory, or origin-bound authority; the new matched
results further prohibit claims of novel versioning or database atomicity.

| Claim surface | Current strength | Evidence status | Judgment | Action |
| --- | --- | --- | --- | --- |
| Problem importance: persistent memory adds future attack influence. | Mechanism evidence over three 8B/9B-class local models. | 200 matched poisoned/no-memory probes per model; verifier checks raw traces, aggregates, table rows, and intervals. | Appropriately scoped if not described as prevalence. | Keep "mechanism evidence" and "not a prevalence claim" language. |
| Core novelty: explicit post-acceptance ordering contract. | System-design and integration claim, not a new database/version primitive or superiority claim over authority-evidence systems. | Related-work boundary; independent-oracle histories; matched crash baselines; mediation, lineage-DAG, and outbox studies; validator/workflow/service/framework probes. | Defensible only with the negative results stated prominently. | Do not claim that multi-epoch composition is necessary, that crash atomicity is unique, or that MemKernel outperforms a correct versioned lifecycle contract. |
| RQ1 effectiveness: MemKernel prevents poisoned downstream responses without converting abstention into success; a derived matched-admission row isolates admission. | Independent-workload downstream-response claim plus prompt-equivalent counterfactual. | All 15 released SMSR E10 scenarios, 15 paired retrieval repetitions, three 8B/9B-class models, four independently executed systems, official C1/C2 paths, one derived matched-admission row, malicious/correct/neither outcomes, paired-clean correctness, and scenario-cluster bootstrap intervals. | Strong for the released task under the common signed-answer construction; matched admission is not an independent inference or judge sample and identifies admission by checked prompt equality plus response reuse. | Keep abstention/neither outcomes and clean correctness visible; call the fifth row derived and do not attribute its equality to lifecycle machinery or deployment prevalence. |
| RQ2 lifecycle serializability: version-bound use and declared closure preserve real-time order. | Bounded-model and durable-system claim with matched negative comparisons. | Five bounded models include a 50,177-state composed dispatch check and 21 mechanism-deletion configurations; 14,000 concurrent histories, 120 independent-oracle histories, 375 matched crash trials, and measured mediation/lineage/outbox boundaries provide implementation evidence. | Stronger internally, but novelty is narrower: one-version and transactional baselines match the relevant MemKernel results. The composed check closes the prior cross-model conjunction gap only at its finite bounds. | Do not call bounded checking an unbounded proof or refinement theorem, process crashes a distributed-store evaluation, or claim exactly-once physical effects. |
| RQ3 native integration and interface coverage: lifecycle hazards recur in native memory checkpoints and outside the core state-transition suite. | Native-framework stale-checkpoint claim plus raw-query persistent-effect and interface-coverage stress-test claims. | Pinned Mem0 2.0.12 and Graphiti 0.29.2 over all 115 downstream-covered RealMemBench updates; 2,070 raw prior/current/task-only generations under one fixed registry; 16,464 transition/effect rows crossing five authority-policy transitions, 381 native prior--current byte replacements, and six paths; real LangGraph dispatch; live validators, authority bridges, workflow/repair, long-horizon, durable replay, hosted, retrieval, MCP, SDK, and service probes. | Stronger external integration and non-degenerate lifecycle-effect evidence, but not a proprietary-mechanism win: an equally informed support-aware guard matches MemKernel, and free-form semantic utility awaits author review. | Keep raw-query/no-gold construction, empty-retrieval and parse/schema denominators, repeated-event structure, low Agent semantic agreement, local infrastructure, and "not deployment prevalence" limitations explicit. |

The retained interface-coverage stress includes the end-to-end agent workflow,
upstream-authority bridge replay, and hosted authority-service replay. That
portion is not external prevalence evidence, and the hosted path remains a
local endpoint fixture rather than a production deployment.
Compatibility anchor: Native-framework stale-checkpoint claim plus interface-coverage stress-test claim.
| Utility: governance need not collapse into blanket rejection. | Paired-clean E10 correctness, valid-grant acceptance, fresh-current persistent effects, and auxiliary benign-save evidence. | MemKernel preserves every tested poisoned and clean E10 answer (the derived matched-admission row reuses these outcomes); all monitors accept 100/100 valid lifecycle uses; fresh current MemKernel commits 1,908/1,908 paired effects; the appendix retains the released Sleeper benign-save result as auxiliary write-stage evidence. | Strong as several scoped non-reject-all checks, weaker as a natural-user utility study. | Name each endpoint explicitly; do not convert valid-grant acceptance, clean correctness, or benign saves into a broad utility claim. |
| Durable overhead and contention are explicit. | Narrow storage-path claim. | WAL/NORMAL and WAL/FULL direct-write controls, MemKernel operations, dependency depths, 1/4/8-client contention, and recovery through 10,002 log rows. | Reports the actual durable path and exposes FULL-mode single-writer tails. | Excludes validator, LLM, human, retrieval, network, CI, and distributed deployment costs. |
| Artifact readiness. | Reproducibility claim. | Verifier, artifact checker, bundle zip, and extracted runnable checks. | Strong for stored-output and deterministic replay reproducibility. | Refresh manifest/zip after every paper or artifact edit. |

## Claims That Would Be Too Strong

- "MemKernel solves memory poisoning" is too broad. The supported claim is that
  it blocks measured unauthorized memory evolution under the evaluated
  governance probes.
- "MemKernel outperforms signed, typed, or origin-bound defenses" is too broad.
  The supported claim is that lifecycle governance is complementary after
  authority evidence is accepted or elevated.
- "The evaluation shows real-world prevalence" is unsupported. Tables 1 and 2
  provide problem-mechanism evidence; Evaluation RQ1 is system-effectiveness
  evidence over an independently released persistent-memory workload; RQ3 is
  interface-coverage stress, with imported/naturalistic-trace replay
  showing that an external JSONL event schema can be mapped to the same
  transaction boundary and crash-recovery replay showing that the boundary
  survives durable close/reopen transitions.
- "Validators are correct" is unsupported. The system assumes validators outside
  attacker control and records their evidence; trusted validators may still make
  wrong decisions.
- "Overhead is negligible" is too broad. The paper measures deterministic
  reference-monitor bookkeeping and local Python replay timing, not LLM,
  retrieval, human, CI, network, or production deployment latency.
- "MemKernel requires composed lifecycle epochs" is unsupported. A single
  per-record version matches it on every frozen sequential history.
- "MemKernel uniquely survives crashes" is unsupported. Both matched SQLite
  baselines have the same 0/125 recovery result.

## Current Submission Posture

The current paper is strongest as a focused systems contribution:
transactional governance for long-term agent memory after evidence is accepted.
The abstract and conclusion now present the headline result as controlled
evidence/probes, not production-frequency evidence.
The principal remaining reviewer risk is novelty: the new evidence correctly
shows that the core ordering mechanism is conventional per-record versioning.
The highest-value future evidence is not another synthetic attack family, but
natural production traces or a production upstream signed/typed/origin-bound
validator integration that exercises the same state-transition boundary. The
current naturalistic trace fixture is controlled replay evidence, the
upstream-authority bridge is local replay evidence for the same composition
boundary, the hosted authority-service probe is a local endpoint fixture, and
the MCP-gateway probe is real in-process FastMCP tool-boundary evidence rather
than production MCP deployment, production-SDK, or production-log evidence.

## Submission-Readiness Boundary

The current submission is strongest under a scoped systems-paper standard: the
paper identifies an important memory-mediated authority mechanism, contributes a
falsifiable transition-governance boundary, implements the kernel machinery,
tests deterministic effectiveness and mechanism necessity, exercises practical
memory-interface bypass surfaces, and ships a runnable artifact with
stored-output verification. The remaining discounts are narrow mechanism
novelty and missing deployment evidence: production multi-event logs, a
production authority/memory-service connector, production MCP or SDK traces,
measured validator cost, and natural-user utility would strengthen the case. These should
be described as future strengthening paths, not as current claims.
