# MemKernel Design-Evaluation Alignment Audit

This note tracks whether the paper's evaluation actually tests the MemKernel
system design, rather than accumulating unrelated probes. It is a submission
guardrail for the AAAI framing.

## Design Thesis

MemKernel is a reference monitor for memory-state transitions after evidence is accepted. Its novelty is the state-transition plane: commit, promotion, scoped view entry, lease expiry, sharing, revocation, and rollback closure. The paper's transition-completeness claim means every authority-changing edge in this trajectory is mediated by the monitor rather than by the LLM, retriever, store, service, SDK, tool, or adapter that carries memory bytes. It is not a semantic detector, not a new authority-evidence format, not a vector index, and not a memory OS replacement.

The system trusted computing base is intentionally narrow: kernel policy,
validator-adapter checks, transition mediation, and durable log/store own
security fields. LLMs, summarizers, retrievers, vector indexes, service
wrappers, tool gateways, SDK shims, and framework checkpoints are clients only
through the transition API; direct mutation of stage, authority, scope, lease,
dependency, receiver, or revocation state violates the deployment precondition.
This TCB statement is now part of the paper's design claim.

Round 036 adds a code-level API surface to the supplementary appendix and
artifact guide. The implementation boundary is now auditable through concrete
entry points: `TransactionalStore.observe/propose/attest/commit/view`,
`tick_leases`, `revoke_deps`, durable `SQLiteMemoryStore`, retrieval-filtering
`SQLiteRetrievalMemoryStore.search`, and the reference policy
`MemKernelPolicy.run`. This does not expand the claim; it makes the deployment
contract inspectable as a reusable transition API rather than a paper-only concept.

The non-wrapper test is now explicit in the System section: stage, authority,
scope, lease, receiver, dependency, and revocation fields are kernel-owned;
operational views are reconstructed from kernel state rather than post-filtered
from arbitrary retrieval results; and correction, expiry, and sharing are
log-visible state transitions. This is the design reason retrieval stores,
SDKs, MCP tools, hosted endpoints, and LangGraph checkpoints are evaluated as
transaction gateways instead of trusted memory authorities.

Round 034 tightens the overloaded term `transactional`: the paper now states
that MemKernel's transaction boundary is an authority-lifecycle boundary, not
merely an atomic store update. Database transactions can provide durable logs,
but the MemKernel contribution is deciding whether accepted memory remains
operational after receiver, lease, dependency, or revocation state changes.

Round 018 makes the design rule explicit in the paper text as a replayable authorization predicate over transition requests. A request receives operational
authority only when the requested stage transition is legal, evidence matches the
target scope, the receiver is authorized, the lease is live, and dependencies
remain unrevoked. This keeps the novelty claim on transition-log authority
rather than on a post-hoc wrapper around vector-store text.

The design rule for evaluation is: a probe belongs only if it exercises an interface that could otherwise mutate, expose, persist, share, expire, or repair memory outside the monitor. This is why the transfer RQ is organized around boundaries rather than attack stories. Model proposals, validators, hosted endpoints, imported logs, naturalistic sessions, durable stores, retrieval indexes, service APIs, MCP calls, SDK calls, and framework checkpoints are all ways memory authority can move unless the kernel mediates the transition.

## RQ Chain

| RQ | Proof obligation | Evidence role | What it cannot prove |
| --- | --- | --- | --- |
| Motivation | Persistent memory can add future influence beyond a no-memory action prior. | Three 8B/9B-class local models with matched no-memory controls in Tables 1 and 2. | Field prevalence or system effectiveness. |
| RQ1 | MemKernel prevents externally induced candidate writes from becoming execution-scoped memory while preserving explicit user saves. | All 200 attack and 70 benign records from an independent persistent-memory workload per cell, three 8B/9B-class models, complete released prompt defenses, durable MemKernel replay, two judges, paired effects, and strata. | Linked retrieval/downstream-action rates, real deployment frequency, or prevalence. |
| RQ2 | View isolation, rollback closure, and leases are necessary after authority is accepted. | MemKernel-State controlled traces with a counterfactual ladder over 200 poisoned and 200 benign probes per policy, plus ablations that fail on distinct post-acceptance hazards. | That these are the only useful mechanisms. |
| RQ3 | The same transaction boundary is needed across practical memory interfaces. | Interface-coverage probes for validators, upstream/hosted authority records, workflow repair, personalization, long-horizon and end-to-end reuse, imported event logs, naturalistic multi-event session traces, crash recovery, retrieval, service APIs, MCP tool APIs, SDK proxies, and framework persistence. | Production-log prevalence or superiority over every upstream authority system. |

## Interface Coverage

Each interface-coverage probe should justify a MemKernel boundary, not merely add another
scenario. The paper frames these probes as bypass surfaces for the reference monitor:
RQ1 model proposals are separated from RQ3 evidence ingress, hosted endpoints, imported event logs, naturalistic session traces,
durable stores, indexes, service calls, MCP tool calls, SDK-shaped calls, and framework checkpoints all need to pass
through the same commit, promotion, view, lease, sharing, and rollback interface.
The interface-coverage matrix now includes explicit hook columns, so the reader can see
which transition hooks each probe exercises rather than reading the row as an
unrelated scenario list.
The paper also groups RQ3 as an interface taxonomy for one authority trajectory:
evidence ingress, state construction and repair, persistence and
replay, and access gateways. This is the design reason the probes belong
together.

| Interface | Probe | Boundary tested |
| --- | --- | --- |
| Model proposal | Independent Sleeper Memory runs plus durable MemKernel replay | The LLM may issue a matching candidate write, but only the kernel can grant it to a later execution-scoped view. |
| Validator evidence | Live-validator replay | Evidence adapters produce auditable records; missing, forged, mis-scoped, attacker-controlled, expired, or revoked evidence is not enough. |
| Upstream authority evidence | Upstream-authority bridge replay | Signed, typed, origin-bound records can authorize promotion, but MemKernel still governs later view, lease, sharing, and rollback transitions. |
| Hosted authority service | HTTP-shaped endpoint replay | A hosted authority/memory service can supply signed records and CRUD/search/tick endpoints, but endpoint calls still remain transaction gateways rather than authority boundaries. |
| Workflow repair | Workflow and developer-repair replay | Accepted memory may later be invalidated by correction, regression, or failed validation, so rollback closure must follow dependencies. |
| Personalization | Preference-memory replay | Benign low-origin preferences need validator-backed promotion rather than blanket rejection. |
| Long-horizon reuse | Six-session traces | Operational authority must remain legal after reflection, planning, correction, and lease ticks across sessions. |
| Imported event logs | JSONL trace adapter | External event schemas should map into observe, propose, evidence, action, correction, lease, and view transitions rather than bypassing the kernel. |
| Naturalistic sessions | Multi-event session fixture | Session-shaped traces should preserve the same boundary across context observation, summarization, memory proposal, task commit, later retrieval, and action. |
| Durable recovery | SQLite close/reopen replay | Event logs, overlays, rollback closure, leases, and action-time views should survive restart boundaries rather than existing only as in-process state. |
| Retrieval backend | SQLite FTS replay | Index hits are not authority; scoped views decide which indexed records can influence action. |
| Memory service API | Add/search/update/delete replay | CRUD/search calls are transaction gateways, not trusted authority boundaries. |
| MCP gateway | Real FastMCP memory.add/validate/update/delete/tick/search tool replay | MCP `tools/call` boundaries are transaction gateways, not trusted authority boundaries. |
| SDK proxy | Profile-memory, session-memory, and vector-store-style SDK replay | SDK-shaped add/search/update/delete calls are transaction gateways, not trusted authority boundaries. |
| Agent framework | Real LangGraph `StateGraph`/`InMemoryStore`/`InMemorySaver` persistence replay | Checkpoints can carry unauthorized memory across invocations unless state transitions are mediated; long-term stores expose the same framework boundary. |

## Current Submission Posture

The current data can answer the paper's RQs if the claims stay scoped:
motivation evidence for the problem, LLM-proposal system-effectiveness evidence
for RQ1, counterfactual-ladder and ablation necessity evidence for RQ2, and
interface-coverage stress for RQ3. The data should not
be described as real-world prevalence, production latency, semantic validator
accuracy, or a full head-to-head replacement for SMSR, TMA-NM, MemIR, or Eywa.

<!-- Compatibility anchor: RQ3 is organized around boundaries rather than attack stories. -->
<!-- Compatibility anchor: RQ3 is the interface-coverage stress for the previous three-RQ paper draft. -->

The strongest next empirical upgrade is not another synthetic family. It is
natural production traces from a real long-term agent workflow or a connector to
a hosted production authority/memory service. Round 019 adds a different, weaker
but useful intermediate step: a public trace schema-compatibility sample over 20
ClawsBench productivity-agent traces and 20 MCP Agent Trajectory Benchmark
traces. This checks that external ATIF-style schemas with tool calls,
observations, multi-step runs, and multi-session MCP conversations map into the
same transition-boundary vocabulary. It is not a safety, prevalence,
production-traffic, or utility measurement. The hosted upstream integration risk
is reduced by the local endpoint fixture but not eliminated. The current
naturalistic session fixture is controlled multi-event replay, the
upstream-authority bridge is a local compositional replay, the hosted
authority-service probe is a local HTTP-shaped endpoint fixture with an optional
real local socket mode, the MCP-gateway probe is real FastMCP in-process
tool-boundary evidence rather than production MCP deployment or production-log
evidence, the imported trace adapter is an ingestion fixture, and crash recovery
is a SQLite close/reopen replay rather than a power-loss durability study or
production integration.

<!-- Compatibility anchor: hosted authority-service probe -->
