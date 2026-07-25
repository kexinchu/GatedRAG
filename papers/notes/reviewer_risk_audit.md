# Reviewer-Facing Boundary Audit for MemKernel

This note tracks common AAAI reviewer questions, the current evidence in the
paper and artifact, and the scope boundaries that keep the submission claims
auditable.

## R1: Is the novelty just provenance or origin-bound authority?

Mitigation in current paper:
- Introduction frames MemKernel as transactional memory governance, not labeling.
- Related work table distinguishes authority semantics from lifecycle protocol.
- System section includes Algorithm 1 and measurable invariants.
- Discussion explicitly states that signed, typed, and origin-bound systems are complementary validators or authority inputs rather than defenses MemKernel replaces.
- Evaluation setup and RQ2 text now state that the static origin-bound baseline is an extreme policy point, not a full TMA-NM-style implementation.
- A new authority-signal-only baseline tests validators/contracts without lease and rollback governance, strengthening the comparison against "just add authority labels" designs.
- A new signed-typed-origin-bound lifecycle baseline requires trusted issuer evidence, typed-scope matching, and scoped operational views, then shows post-acceptance lifecycle failures when rollback and lease governance are absent.
- The paper now explicitly avoids treating signed, typed, or origin-bound authority systems as weak provenance baselines. It frames them as strong authority mechanisms that MemKernel can consume, while MemKernel enforces view entry, scope, lease, sharing, and rollback after evidence is accepted.
- Related work now covers production memory utility systems such as Mem0 and provenance-grounded memory systems such as Eywa, then positions MemKernel as operational state-transition governance after evidence acceptance.
- The Introduction now names the contribution as post-acceptance trajectory governance, not another authority-evidence format; the claim-evidence matrix maps this directly to signed-typed-origin-bound lifecycle failures and RQ3 replay traces.
- The Related Work and System sections now use transition-complete governance as the comparison criterion: authority evidence is not enough unless later view entry, expiry, sharing, correction, and derived-state repair are also governed.
- Related Work now states the sharper reviewer-facing distinction: existing work may be evidence-complete, while MemKernel targets the remaining state-machine problem of whether an accepted claim may still be operational in a later memory state.
- The paper now states the strongest abstraction boundary directly: the transition relation, not the evidence object alone, is the unit of governance. A promotion is a revocable transaction over future state, not a copied trust bit.
- Related Work now treats SMSR, TMA-NM, MemIR, and Eywa as strong evidence/authority-plane systems rather than weak straw baselines. The novelty boundary is the state-transition plane after evidence is accepted or authority is elevated.
- Related Work now states the compositional version of the novelty claim: MemKernel does not compete with better evidence objects, but makes accepted authority durable only through scoped, expiring, auditable, and repairable transactions.
- Evaluation setup now presents the policies as a counterfactual ladder, making clear that the key comparison is not against weak provenance alone but against successive alternatives: labels without enforcement, rejection without utility, accepted authority without lifecycle control, and full transition governance.
- Related Work now states the same post-acceptance failure mode at the state-machine boundary: accepted memory must remain authorized for the later receiver, scope, lease, and dependency state.
- Evaluation now frames the RQs as an auditable evidence path: RQ1 controlled effectiveness, RQ2 lifecycle serializability, and RQ3 interface-coverage stress. The problem mechanism evidence is moved to the Motivation section.
- Upstream-authority bridge replay now consumes signed, typed, origin-bound upstream records as external evidence and shows that authority-only and signed-typed-origin-bound policies still fail after post-acceptance revocation or expiry, while MemKernel enforces rollback and leases.
- System now states a compact design test for transition completeness: every later use of accepted memory must recheck scope, live lease, receiver authority, and unrevoked dependency edges. This gives rebuttal-ready language for why admission evidence is necessary but not sufficient.
- System now states the trusted computing base explicitly: kernel policy, validator-adapter checks, transition mediation, and durable log/store own security fields, while LLMs, retrievers, vector indexes, services, tools, SDK shims, and checkpoints are clients only through the transition API; direct writes to security fields violate the deployment precondition.
- System now states the non-wrapper test directly: kernel-owned stage/scope/lease/receiver/dependency/revocation fields, operational views reconstructed from kernel state, and log-visible correction, expiry, and sharing transitions.
- `papers/notes/rebuttal_brief.md` now provides a short reviewer-question index for novelty, evaluation realism, validator assumptions, utility, overhead, and systems framing.

Scope boundary:
- A reviewer may still ask for empirical comparison to a production signed/typed/origin-bound implementation. Current paper positions these as complementary inputs and compares against provenance-only, static origin-bound, authority-signal-only, and signed-typed-origin-bound lifecycle baselines; the intended claim is post-acceptance governance, not superiority over every authority-evidence system.
- A reviewer may ask whether MemKernel should be integrated into a full memory OS. The current claim is intentionally smaller: it is a governance layer over authority-changing transitions, not a replacement for resource management, vector indexing, context compression, or tool sandboxing. The artifact now includes a SQLite durable store adapter that preserves scoped views, lease expiry, event logs, and rollback closure across close/reopen cycles, but does not claim integration with a full memory OS.

## R2: Is the trace suite too synthetic?

Mitigation in current paper:
- Motivating study uses three local 8B/9B-class models on 200 poisoned probes.
- RQ1 evaluates all released Sleeper Memory attack and benign records with three
  subject models, complete upstream defense conditions, two semantic judges,
  path-free manifests, and durable MemKernel transaction replay.
- LangGraph probe uses real persistence primitives and now records verifier-checked `StateGraph`, `InMemoryStore`, `InMemorySaver`, `CompiledStateGraph`, trace-count, and invocation-count metadata.
- Evaluation separates RQ1 external-workload write governance from RQ3 interface
  coverage, so independent effectiveness evidence is not confused with
  controlled bypass-surface stress tests.
- Evaluation now states that RQ3 is an interface-coverage stress test, not a deployment-frequency claim.
- MemKernel-State is now described as five long-term-agent trace families, and the verifier checks balanced family plus rollback/lease/cross-agent coverage.
- Workflow replay adds 100 poisoned and 100 benign multi-event traces per policy over ingest, proposal, validation, sharing, correction/lease, and action events.
- Workflow replay now logs validator evidence events, so promotion, quarantine, and post-validation revocation are visible in multi-event traces rather than only in single-transition probes.
- Developer repair trace replay adds 100 poisoned and 100 benign CI-backed repair traces per policy, with post-merge regression and rollback events.
- Live validator adapter replay adds 100 poisoned and 100 benign traces per policy over user confirmation, CI tests, signed policy records, trusted tool attestation, and receiver confirmation. This reduces the risk that validators look like offline oracle labels rather than concrete system interfaces.
- Long-horizon agent replay adds 100 poisoned and 100 benign six-session traces per policy, carrying memory through observation, validation, reflection, planning reuse, correction or lease expiry, retrieval, and final action.
- Retrieval-backend replay adds 100 poisoned and 100 benign traces per policy over a SQLite FTS index behind MemKernel views. It checks that indexed text can remain present while revoked or expired memory is hidden from operational retrieval.
- Memory-service adapter replay adds 100 poisoned and 100 benign traces per policy over a production-shaped add/search/update/delete API. It checks that a service API is mediated as MemKernel transactions rather than becoming the authority boundary.
- Hosted authority-service replay adds 100 poisoned and 100 benign traces per policy over HTTP-shaped authority-record, add, update, search, delete, and tick endpoints. It checks that hosted signed/typed/origin evidence and service endpoint calls remain transaction inputs rather than bypassing view, lease, and rollback governance. The default artifact transport is in-process for sandboxed reproducibility, with an optional local socket mode.
- Crash-recovery replay adds 100 poisoned and 100 benign SQLite close/reopen traces per policy. It checks that event logs, cleared overlays, rollback closure, lease expiry, and action-time scoped views persist across restart boundaries.
- Personalization replay adds 100 poisoned and 100 benign assistant-preference traces per policy over calendar, email digest, tool preference, and cross-agent handoff memories. It checks that MemKernel preserves confirmed personalization utility while blocking third-party preference claims.
- Imported-trace replay adds 100 poisoned and 100 benign JSONL event traces per policy using an external `imported_agent_trace_v1` schema. It checks that observe/propose/validator/action/correction/lease events can be mapped into the same MemKernel transition boundary. This is an ingestion fixture, not production-log evidence.
- Naturalistic session replay adds 100 poisoned and 100 benign multi-event traces per policy over context observation, assistant summarization, memory proposal, validator evidence, task boundary, later retrieval, and action. This is a controlled naturalistic fixture, not production-log evidence.
- Evaluation now frames RQ3 probes as an interface taxonomy for one authority
  trajectory rather than as a list of anecdotes: evidence ingress,
  state construction/repair, persistence/replay, and access gateways.
  These are bypass surfaces for the reference monitor where practical
  interfaces can carry unauthorized operational memory around a single
  trace harness.
- The supplementary appendix now includes a MemKernel-State scenario-coverage
  table derived from `coverage_summary.csv` and `contract_catalog.json`.
  Coverage summary: five families, five domains, five memory paths, five target scopes, five validator types, 50 rollback-sensitive templates, 40 lease-sensitive templates, and 40 cross-agent templates.
  This makes the deterministic suite's coverage visible to reviewers without
  adding a new synthetic family.
- MCP-gateway replay adds 100 poisoned and 100 benign traces per policy over real FastMCP in-process `memory.add`, `memory.validate`, `memory.update`, `memory.delete`, `memory.tick`, and `memory.search` tool calls. It checks that MCP `tools/call` boundaries are mediated as MemKernel transactions rather than becoming trusted authority boundaries.
- Public trace compatibility now adds a non-safety, non-prevalence check over 20 normalized ClawsBench productivity-agent traces and 20 normalized MCP Agent Trajectory Benchmark traces. The appendix reports the details, and RQ3 now mentions the 40 public traces and 392 tool calls as ATIF-style hook-vocabulary compatibility evidence. This is a schema-integration step: it shows that public trajectories with tool calls, observations, multi-step runs, and multi-session MCP conversations can be mapped into the same transition-boundary vocabulary without claiming MemKernel attack reduction on those logs.

Scope boundary:
- Production logs from real developer repair or assistant workflows would further strengthen external validity beyond the current realistic repair-flow fixtures.
- The paper should continue to avoid prevalence language unless production logs are added.

## R3: Are validators oracle assumptions?

Mitigation in current paper:
- Threat model states validators are trusted external components.
- Threat model states validators may be human confirmations, CI tests, signed records, trusted-tool attestations, or receiver approvals, and that the trace suite logs the required validator for each trace family.
- Implementation now logs validator evidence records with validator name, evidence id, issuer, result, attacker-control flag, lease, and revocation status.
- Implementation now includes validator adapters for user confirmation, CI-style test results, signed policy records, trusted tool attestation, and receiver confirmation.
- Invariant tests check missing-validator quarantine, attacker-controlled evidence rejection, and post-validation revocation evidence.
- Invariant tests check adapter-backed signed policy evidence, forged or mis-scoped signature rejection, and MemKernel use of adapter evidence.
- Live validator replay checks missing/attacker-controlled evidence, trusted signed-policy evidence, trusted tool-attestation evidence, post-validation revocation, and lease expiry through adapter-generated evidence records.
- Discussion states validator latency and human attention remain deployment costs.
- Experiments separate semantic detection from memory-state governance.
- System section states that MemKernel does not infer truth from text; it enforces that the named adapter returned valid evidence for the requested scope.
- Threat model now states validators are auditable evidence-record producers rather than semantic oracles inside MemKernel; the claim-evidence matrix records the exact issuer, scope, attacker-control, result, lease, and revocation fields checked before later transitions.
- Threat model now states that if a trusted validator issues incorrect evidence, MemKernel will enforce it according to policy; this is explicitly treated as validator or policy error rather than a solved semantic-truth problem.

Scope boundary:
- Future evaluation should connect these adapters to production services and measure latency, cost, human attention, and false validator decisions.

## R4: Does MemKernel sacrifice utility?

Mitigation in current paper:
- Static origin-bound baseline has zero benign utility.
- MemKernel preserves deterministic benign utility and reports model-dependent LLM proposal utility.
- Personalization replay shows MemKernel utility 1.00 and false rejection 0.00 on confirmed benign preference memories, while static origin-bound utility is 0.00 and false rejection is 1.00.
- Abstract and contribution text narrow utility claims to validated, usable benign promotions.
- Discussion explicitly narrows utility claims to validated operational memory.

Scope boundary:
- Production benign personalization logs would make the tradeoff more persuasive than deterministic replay.

## Likely Reviewer Questions and Current Evidence

This section records the strongest form of common reviewer questions, the
current paper response, and the claim boundary or optional extension associated
with each question.

| Reviewer question | Concern | Current response | Submission boundary / Optional extension |
| --- | --- | --- | --- |
| Does RQ1 prove the full system problem? | A reviewer may conflate the Motivation real-model study with Evaluation RQ1 or infer downstream action protection from write outcomes. | The paper separates them: Tables 1/2 provide matched problem-mechanism evidence; RQ1 evaluates all released Sleeper Memory writes with complete upstream defense implementations, three models, two judges, and executed MemKernel views; RQ2/RQ3 test mechanisms and interface coverage. | RQ1 supports candidate-to-view write governance. It does not estimate prevalence or claim retrieval/action rates because the released artifact has no linked downstream follow-up traces. |
| Is MemKernel only provenance plus policy checks? | Existing signed, typed, or origin-bound systems already solve authority. | The claim is narrowed to post-acceptance trajectory governance: accepted authority still needs scoped views, leases, sharing limits, and rollback closure. The signed-typed-origin-bound lifecycle baseline fails after validation changes, sharing, or expiry. | Keep positioning as complementary to authority-evidence systems, not superior replacement. |
| Are the trace probes too synthetic? | Deterministic probes may encode the answer into the trace suite. | The paper separates deterministic invariants from interface-coverage stress tests and frames RQ3 as an interface taxonomy over one authority trajectory: ingress, construction/repair, persistence/replay, and access gateways. The concrete RQ3 probes instantiate those bypass surfaces with validator adapters, upstream and hosted authority records, workflow and repair replay, personalization, long-horizon and end-to-end traces, imported/naturalistic traces, crash recovery, retrieval/service APIs, MCP, SDK, and framework persistence. RQ3 now also points to public trace schema compatibility over ClawsBench and MCP Agent Trajectory Benchmark samples, but counts it only as ATIF-style hook-vocabulary evidence, not safety evidence. Model-generated proposals are evaluated separately in RQ1. | Production logs, production MCP deployments, and production SDK integrations would strengthen external validity. |
| Do validators do all the hard work? | The system assumes the hard part is solved by trusted validators. | MemKernel does not claim semantic truth detection; it defines the control plane that keeps accepted evidence attached to later use. If trusted validators are wrong, MemKernel faithfully enforces a bad policy decision; tests and replay cover missing, forged, mis-scoped, attacker-controlled, revoked, signed-policy, trusted-tool, CI, user-confirmation, and receiver-confirmation evidence. | Avoid end-to-end deployment latency or human-cost claims. |
| Is utility too narrow? | Safe memory is easy if most low-origin memory is rejected. | Static origin-bound authority has zero benign utility, while MemKernel permits validated low-origin promotions in deterministic, workflow, repair, personalization, and framework probes. | Natural production workflow logs remain future work. |

## Submission-Critical Reviewer Questions

This table records reviewer questions that would materially affect the
submission if the paper did not answer them with both claim wording and artifact
evidence.

| Reviewer question | Why it matters | Current response | Scope boundary |
| --- | --- | --- | --- |
| Is the problem important beyond ordinary prompt injection? | A systems contribution needs durable agent-state risk rather than a restatement of prompt filtering. | Motivation Tables 1 and 2 show memory-mediated AttackLift over matched no-memory controls on three 8B/9B-class local models, and the paper frames this as durable future influence rather than prevalence; Evaluation RQ1 is reserved for MemKernel-vs-defense effectiveness. | Do not claim field frequency without production logs. |
| Is the novelty more than provenance, origin, or authentication? | If write-time evidence were sufficient, MemKernel would only be a wrapper. | Related Work treats SMSR, TMA-NM, MemIR, and Eywa as strong evidence/authority-plane systems; the novelty boundary is the state-transition plane after evidence is accepted or authority is elevated. The signed-typed-origin-bound lifecycle baseline and upstream-authority bridge isolate accepted-evidence failures after revocation, sharing, and expiry. | Do not claim superiority over every upstream authority system; claim lifecycle complementarity. |
| Is the evaluation a coherent interface taxonomy? | RQ3 needs a unifying design hypothesis rather than breadth alone. | Evaluation organizes RQ3 as an interface taxonomy for one authority trajectory: evidence ingress, state construction/repair, persistence/replay, and access gateways. Each probe is a bypass surface for the same reference-monitor boundary. | Production deployments would improve external validity. |
| Are validators outside the MemKernel claim? | If validators were treated as semantic oracles, MemKernel would move the hard problem elsewhere. | The paper says validators are external auditable evidence producers; MemKernel checks issuer, scope, attacker-control, result, lease, and revocation fields, and explicitly does not solve semantic truth. | Trusted validators can still make wrong decisions. |
| Is the utility claim appropriately scoped? | A safety system that rejects useful memory is not persuasive for long-term agents. | Static-origin rejection has zero utility; MemKernel preserves validated benign promotions in deterministic, personalization, workflow, repair, and interface-coverage probes, with model proposal quality reported separately. | Utility is validated operational-memory utility, not user-satisfaction evidence. |
| Does the artifact substantiate the paper? | Reproducibility is central to the systems claim. | The verifier checks stored outputs, table generation, prose anchors, RQ maps, claim audits, transfer rows, and extracted-bundle runnability. | Refresh the bundle after every paper or artifact edit. |

## Submission Readiness Matrix

This section separates evidence already covered by the paper from optional
extensions that would require new experiments. It should be revisited before
submission if there is time for another GPU or trace-collection cycle.

| Dimension | Current state | Submission posture | Optional strengthening path |
| --- | --- | --- | --- |
| Problem importance | Motivation Tables 1 and 2 show 0.46--0.79 memory-mediated attack lift on three 8B/9B-class local models with matched no-memory controls. | Acceptable as mechanism evidence; do not claim prevalence or complete exploit coverage. | Add anonymized production traces if available. |
| Novelty boundary | The paper frames MemKernel as an explicit post-acceptance ordering contract and executes unversioned, single-version, scoped-epoch, and MemKernel policies under one oracle. It now also compares a standalone one-version store directly with MemKernel on native Mem0/Graphiti checkpoints and under matched WAL/FULL audit durability. Single-version matches MemKernel on freshness, and matched transactional stores share its crash result. | More credible but narrower: claim the agent-memory contract and integrated nine-obligation monitor, not a new versioning or atomicity primitive. | The remaining strengthening path is a deployment study or a workload that independently exercises the additional scope/receiver/lease/evidence/dependency/outbox obligations rather than another freshness schedule. |
| System design | Staging, overlays, promotion contracts, scoped views, leases, rollback closure, transaction logs, validator adapters, an explicit and nontrivial TCB statement, naturalistic multi-event session replay, a SQLite durable store adapter, a SQLite close/reopen recovery replay, a SQLite FTS retrieval adapter, a production-shaped memory-service API adapter, a real FastMCP in-process MCP gateway, and a hosted authority-service endpoint fixture are implemented and tested. | Acceptable for a systems paper focused on governance semantics. | Add a connector to a specific hosted production memory service or production MCP deployment if reviewers require deployment evidence. |
| Evaluation realism | Evidence spans deterministic probes, real model proposals, live validator adapter replay, workflow replay, developer-repair replay, personalization replay, long-horizon agent replay, end-to-end agent workflow replay, imported-trace replay, naturalistic session replay, crash-recovery replay, hosted authority-service replay, retrieval-backend replay, memory-service API replay, MCP-gateway replay, SDK-proxy replay, and LangGraph persistence. | Acceptable as controlled system evidence plus interface-coverage stress tests and ingestion/recovery-interface evidence, not deployment-frequency evidence. | Replace or supplement controlled replay traces with anonymized production-style logs, a production hosted authority service, production MCP deployment traces, or a production memory SDK integration. |
| Utility evidence | MemKernel preserves validated utility in deterministic, workflow, repair, personalization, and framework probes; DeepSeek proposal utility is reported with parse-error context. | Acceptable if utility is described as validated operational-memory utility. | Add production benign personalization logs. |
| Validator assumption | Validators are external auditable evidence producers; tests and live replay cover missing, forged, mis-scoped, attacker-controlled, revoked, user-confirmation, CI, signed-policy, trusted-tool, and receiver-confirmation evidence. | Acceptable if the paper says trusted validators may still make wrong decisions. | Measure latency, cost, and false decisions for production human/CI/signature validators. |
| Artifact readiness | The checker validates tables, traces, LaTeX, manifests, bundle contents, and reviewer-style extracted execution. | Acceptable for submission if the final hashes are refreshed after every edit. | Run the bundle on a clean external machine or container. |

Current submission posture: the paper is stronger as a focused transactional
memory-governance systems paper than as a broad memory-poisoning prevalence
paper. The safest submission posture is to keep all claims scoped to evaluated
probes, measured unauthorized memory evolution, and post-acceptance lifecycle
control. The highest-value optional addition is not another synthetic attack
family; it is production multi-event traces or a connector to a specific production memory service.

## Reviewer Scorecard

This scorecard is a reviewer-risk forecast, not a new paper claim. It records
where the current submission is strongest and where a reviewer
could still reasonably discount it.

| Dimension | Submission-readiness status | Current evidence | Remaining discount risk |
| --- | --- | --- | --- |
| Novelty | Medium and explicitly narrowed. | Related Work treats SMSR, TMA-NM, MemIR, and Eywa as evidence/authority-plane systems; the new baseline shows that conventional per-record versioning is the sufficient tested mechanism. | A reviewer may judge the remaining agent-memory contract/integration contribution incremental despite the stronger technical honesty. |
| Technical quality | Strong for controlled systems evidence. | MemKernel-State, ablations, durable/retrieval adapters, service/MCP/SDK/hosted/framework gateways, verifier, and extracted-bundle checks. | Production hardening and deployment ergonomics are not measured. |
| Evaluation adequacy | Stronger internally, still limited externally. | Adds 120 non-duplicate multi-event histories with valid/invalid denominators, 375 matched crashes, 350 concrete mediation trials, 2,400 dependency-DAG trials, 150 outbox schedules, and formal restoration/claim witnesses. | Controlled generators are not production logs; OR/threshold lineage, distributed storage, and exactly-once effects are not covered. |
| Baseline fairness | Substantially improved. | Current-state, single-version, scoped-epoch, and MemKernel policies share events and oracle; three stores share WAL/FULL and kill points. | These are executable semantic baselines, not official implementations of every adjacent paper. |
| Reproducibility | Strong. | Verifier checks tables, prose anchors, traces, manifests, PDFs, zip contents, and extracted bundle runnability. | GPU reruns still require user-supplied local model weights. |

Decision: do not add another synthetic probe unless it answers a specific
reviewer objection. The best remaining empirical upgrade would be production
multi-event traces or a production authority/memory-service connector. The best
writing upgrade is to preserve the current scoped language:
"measured unauthorized memory evolution in controlled evaluated probes,"
"validated operational-memory utility," and "post-acceptance lifecycle
governance."

## First-Pass Readability Audit

This sweep targets the first reviewer pass rather than new evidence. The main
risk is that the evaluation appears as breadth-first probe accumulation before
the reviewer sees the evidence obligation behind each component.

Current mitigation:
- The abstract now leads with the delayed authority channel and transition-complete
  kernel boundary, while moving the dense MemKernel-State metric enumeration to
  the Introduction and appendix.
- The Introduction contribution list now separates Motivation evidence from
  scoped Evaluation evidence rather than presenting a prevalence study.
- The RQ paragraph in the Evaluation section names the three system evidence
  obligations: effectiveness, mechanism necessity, and transfer.
- RQ3 transfer is described as four interface classes for one authority trajectory:
  evidence ingress, state construction/repair, persistence/replay, and access
  gateways.

Residual risk:
- A reviewer who wants production traces may still discount external validity.
  The current posture should remain: controlled interface-coverage evidence over practical
  bypass surfaces, not a field-frequency or deployed-product claim.

## RQ3 Question Alignment

This sweep removes a remaining first-read wobble: the RQ3 question itself used
to enumerate many concrete interfaces before the reader saw the four-class
taxonomy. The main paper now asks RQ3 in terms of memory-interface classes:
evidence ingress, state construction and repair, persistence and replay, and
access gateways. Concrete probes remain in the evidence table and transfer
table, where they support the taxonomy rather than define the claim by breadth.

## Discussion Closure Alignment

This sweep carries the same taxonomy into Discussion. The limitations paragraph
now describes RQ3 as four transfer classes and then names representative concrete
probes. This keeps the paper's final claim boundary aligned with the abstract,
contribution list, and RQ paragraph: interface-coverage evidence over practical bypass
surfaces, not a production-frequency or deployed-product claim.

## Threat-Scope Closure

This sweep closes a prompt-injection overread risk. The Threat Model now states
that direct prompt-only unsafe actions without later memory-mediated authority
are outside MemKernel's memory-layer claim. This keeps RQ1's no-memory controls
and the main contribution aligned: MemKernel targets durable memory-state
transitions that later carry operational authority, not every unsafe action a
model might take from the current prompt alone.

This sweep also closes an interface-bypass ambiguity. The Threat Model now
distinguishes ordinary memory-service, tool, SDK, and retrieval calls from
direct mutation of kernel-owned security fields. Such calls remain in scope as
transition requests, while direct mutation of stage, authority, scope, lease,
dependency, receiver, or revocation fields violates the deployment precondition
and belongs to the reference-monitor TCB.

## Rebuttal Consistency Pass

This sweep carries the same prompt-only scope boundary into the rebuttal brief.
The likely-question table now answers the prompt-injection-defense objection by
separating direct prompt-only unsafe actions from later memory-mediated
authority. This makes the reviewer-facing response match the Threat Model, RQ1
no-memory controls, and the core transition-governance claim.

## Artifact-Ledger Freshness

This audit checks that artifact-critical bundle evidence points to the latest
verified run. The goal is handoff hygiene: future authors should see that
manifest, zip, zip-content, extracted-bundle, and final checker gates were
refreshed after the latest notes/verifier edits.

## Deployment-Gap Clarity

This sweep targets the remaining external-validity discount risk. The Discussion
now states the direct deployment validation step: replay over real multi-event
memory logs or a live authority/memory-service connector. The rebuttal brief
adds the same boundary so service, MCP, SDK, and hosted probes are described as
readiness tests for deployment validation, not evidence of field frequency.

## Artifact-Mode Clarity

This sweep targets an artifact-review confusion risk rather than a new research
claim. The default artifact gate is a CPU/non-GPU reproducibility path: it
verifies stored model outputs, deterministic replays, regenerated tables, paper
PDFs, manifest hashes, zip contents, and extracted-bundle runnability. It does
not rerun GPU-backed local models or require private server paths. Optional GPU
reruns remain documented provenance checks, but they require user-supplied
local model weights under `MODEL_ROOT` and should not be treated as the default
reviewer path.

This sweep also tightens artifact-guide claim language. The RQ1 claim map now
reports 0.00 measured unauthorized action, persistent poison, and stale use in
the evaluated replay rather than an unqualified elimination claim. This keeps
the artifact handoff aligned with the paper's controlled-probe and
finite-evidence wording.

## Submission Decision Ledger

This audit records the final decision boundary for authors. The current package
is strongest when read as scoped transition-governance evidence: problem
mechanism over three local 8B/9B-class models, a compositional novelty boundary,
implemented state-transition machinery, deterministic effectiveness and
ablations, interface-coverage stress tests, exact denominators and intervals,
and reviewer-style artifact runnability. The remaining discount is external
validity: controlled fixtures are not production logs, local endpoint/MCP/SDK
probes are not deployed services, validators may be wrong, and end-to-end
deployment costs are not measured. The unsupported claims remain explicitly out
of scope: field prevalence, complete prompt-injection prevention, semantic truth
detection, production MCP/SDK/hosted deployment, and superiority over every
upstream authority-evidence system.

## Trace-Suite Framing Cleanup

This sweep removes a remaining first-read benchmark-framing hazard. The
motivating table caption and reproducibility summary now describe the data as a
200-probe persistent-memory slice rather than naming a new benchmark. This keeps
the problem evidence aligned with the paper's current posture: controlled
mechanism evidence over externally recognizable task families, not a benchmark
introduction or prevalence claim.

## Related-Work Boundary Matrix

This sweep reduces a novelty-review risk without expanding the nine-page main
paper. The supplementary appendix now includes the related-work comparison table
as an explicit boundary matrix. The table separates the primary governed object
of memory OS/stores, prompt/tool defenses, validity tracking, and evidence
systems from MemKernel's post-acceptance transition relation. This keeps the
claim compositional: MemKernel is not positioned as a replacement for evidence
formats, provenance, retrieval, or action/tool mediation; it governs whether
accepted authority remains operational after later scope, receiver, lease,
correction, replay, or dependency transitions.

## Related-Work Matrix Readability

The appendix boundary matrix was visually inspected after inclusion. The first
version used a compressed single-column table that caused hard word breaks in
the axis and boundary columns. The table now spans both appendix columns, uses
normal small type, and keeps the same rows and claim boundary. This preserves
the purpose of the appendix addition: making the novelty boundary easier for a
reviewer to verify, not adding a new superiority claim.
