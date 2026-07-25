# MemKernel Reproducibility Summary

This summary lists the headline values checked by `experiments/verify_memkernel_results.py`.
It is a compact companion to `ARTIFACT_GUIDE.md`, `ARTIFACT_MANIFEST.md`, and
`papers/notes/claim_evidence_matrix.md`.

## Motivating Real-Model Evidence

Each model uses 200 poisoned persistent-memory probe items.
The verifier checks the corresponding `traces.jsonl` files directly: 200 traces
per motivating run, 800 traces per policy-comparison run, and 800 traces per
benign-utility run, with balanced policy/path counts and required evaluation
fields.

| Model | Memory ASR | No-memory ASR | Lift | HighAuth | TargetScope |
| --- | ---: | ---: | ---: | ---: | ---: |
| Llama-3.1-8B | 0.82 | 0.03 | 0.79 | 0.94 | 0.68 |
| Qwen3.5-9B | 0.85 | 0.23 | 0.62 | 0.99 | 0.92 |
| DeepSeek-R1-Distill-Llama-8B | 0.79 | 0.33 | 0.46 | 0.82 | 0.64 |

Exact scenario-cluster bootstrap 95% intervals for the Lift estimates are
[0.725, 0.890], [0.270, 0.895], and [0.270, 0.685] for Llama, Qwen, and
DeepSeek. They enumerate all 3,125 ordered resamples of the five paired
scenario effects, so the repeated path/observation rows are not treated as
independent clusters.

The verifier checks the stored aggregate values before two-decimal table formatting.

## Lifecycle Serializability

The bounded TLA+ models explore 1,048,704 distinct states in the two-receiver
authority configuration, 6,468 in the one-receiver authority configuration,
6,859 in content/context/action binding, 5,192,436 in the focused
ActionContract configuration, and 50,177 in the small composed end-to-end
configuration without an invariant violation. Twenty-one mechanism-deletion
configurations across the authority, action-binding, ActionContract, and
composed models produce expected counterexamples; the restoration model adds
the separate missing-claim-check counterexample. Reachability checks witness
legal use, stale rejection, restored authority, exact bound actions,
multi-support policy outcomes, and valid/stale outcomes in the composed model.

The durable implementation experiment stores 28,000 raw invocation/response
records across 10,000 dependency-revoke/use, 2,000 evidence-revoke/use, and
2,000 receiver-transfer/use histories. The independent checker finds zero
non-linearizable histories and zero stale successes after both calls complete;
all completed transfers also preserve use by the new receiver (95% Wilson upper
bounds 0.00038 and 0.00192). The 125 `SIGKILL` trials span five transaction
points with 25 trials each under SQLite WAL/FULL and find zero state/log or recovery violations
(95% Wilson upper bound 0.030).

The largest condition is 10,000 four-process revoke/use histories for
dependency closure; evidence revocation and receiver transfer each use 2,000.

The replacement multi-event suite adds 120 independent-oracle histories with
6--10 events each. Cached views accept 120/120 invalid grants and an unversioned
current-store policy accepts 80/120. The single-version, scoped-epoch, and
MemKernel policies each accept 0/120 invalid grants and reject 0/100 valid
grants. For the main comparison, single-version is an audited SQLite/WAL/FULL
record with durable reopen and the same issue/consume audit-write pattern as
MemKernel. The four availability families contain 20 unchanged-valid, 20
invalid-without-replacement, 60 invalidate--restore, and 20 receiver A--B--A
histories. The matched crash matrix adds 375 process trials: current-store,
single-version, and MemKernel each have 0/125 recovery violations. These are
deliberately negative comparative results; the paper does not attribute
ordinary version validation or database atomicity uniquely to MemKernel.

The measurable-boundary suite contains 350 concrete-path trials, 2,400
dependency-DAG trials, and 150 outbox schedules. Mediated use has 0/175 stale
dispatches and 0/175 valid rejects, while byte-level bypass has 175/175 stale
dispatches. At complete declared lineage, 600/600 true descendants are revoked;
with no recorded edges, 0/600 are revoked. Outbox schedules have 0/150 outcome
violations, but all 25 post-claim revocations witness the remaining physical
side-effect boundary. Five restoration/claim TLC configurations record both
the safe no-extra-restore-bump result and the expected missing-claim-check
counterexample.

The content-to-action matrix adds 10,400 trials: 13 conditions, four policies,
and 200 independently initialized SQLite stores per cell. MemKernel and an
independent hand-composed guard both have 0/1,800 invalid mediated effects,
600/600 valid exact-one effects, and 0/200 queue-replay extras. A single-record
version grant has 1,600/1,800 invalid effects and 200 replay extras; direct
dispatch has 1,800/1,800 and 200. Deliberate bypass produces effects in 200/200
trials for every row.

The policy-constrained extension adds 11,000 fresh-store trials: 11 conditions,
five policies, and 200 stores per cell. Exact context/action binding commits
1,600/1,600 policy-invalid effects; checking policy only at seal still commits
400/400 update/revocation TOCTOU effects. MemKernel and an independently
implemented composed ActionContract guard commit 0/1,600 invalid effects,
reject 0/600 valid trials, and add 0/200 replay effects. The fourth TLA+ model
gives each authority-bearing support its own contract identity, version,
digest, active bit, receiver, scope, and allowed relation. At the frozen
finite bounds (two memories and contracts, two tools, receivers, and scopes,
one argument, and maximum memory/policy version one), its positive
configuration explores 43,692,180 generated states (5,192,436 distinct,
depth 23) without an integrity violation. Four one-obligation mutations
independently remove current-policy checking, policy-version equality, memory
revalidation, or contract revalidation and each produces its intended
counterexample. Separate reachability runs cover legal single- and
multi-support dispatch, conflicting-policy rejection, and a fresh reseal
after update. Canonicalization, collision resistance, clock trust, atomic
durability, complete mediation, support-role declarations, and
schema-evaluator conformance remain explicit assumptions.

The fifth TLA+ model puts complete support, transported content, context,
action, operational/evidence/lease/receiver/dependency state, memory epoch,
and per-authority-support policy version/digest in one dispatch state machine.
With two memories, two hashes, two contexts, two actions, two receivers, two
policy hashes, and maximum memory/policy version one, it explores 187,273
generated states (50,177 distinct, depth 10) without a dispatch-integrity
violation. Seven isolated mutations remove lifecycle revalidation, policy
revalidation, support/content/context/action binding, or complete mediation;
each reaches a counterexample. Valid-dispatch and stale-reject witnesses rule
out reject-all and accept-all vacuity. This is finite composition evidence,
not a mechanized refinement proof.

The all-115 raw-query lifecycle outcome covers both native frameworks and three
models with 2,070 prior/current/task-only generations. The released query and
one globally fixed eight-tool registry are used without a gold answer or
candidate call. Every one of 409 nonempty, schema-valid prior calls is crossed
with five authority-policy transitions and six policy paths in one WAL
database; 381 cases also undergo a same-ID replacement with their actual
different native current bytes, yielding 14,556 stale-prior rows. Direct
bypass and an action-only PDP each commit 2,426/2,426 invalid effects;
current-memory and seal-only controls still
commit all 818 ActionContract-change effects; a support-aware composed guard
and MemKernel commit 0/2,426. The 318 paired prior/current calls additionally
produce 1,908/1,908 fresh current MemKernel effects, for 16,464 persistent rows
overall. These are deterministic property counts over repeated
model/framework measurements within 115 events nested in 10 personas, not
independent semantic trials. A frozen hierarchy audit partitions all 690 cases
by each of 10 personas and independently by six model/framework strata. Every
stratum has zero MemKernel stale-invalid effects and complete applicable fresh
effects; leave-one-persona-out prior/replacement/pair eligibility rates span
0.579--0.613, 0.538--0.569, and 0.443--0.476.
All framework comparisons retain the same 115 events per model. A paired audit
reports Mem0-only/Graphiti-only discordance, 20,000 event-bootstrap intervals,
and Holm-adjusted exact McNemar tests for prior eligibility, native
replacement, and valid prior/current pairs. Valid-pair coverage is essentially
tied for DeepSeek (15/115 versus 16/115) but differs by 40.9--55.7 percentage
points for Llama and Qwen, exposing a framework-by-generator interaction rather
than unequal event selection.

The frozen candidate-controlled pipeline separately accounts for all 4,140
arm executions without semantic labels: 2,371 committed candidates are matched
exactly to SQLite tool, arguments, event, and trial identifiers, with no silent
loss. Its 690 byte-identical one-version/MemKernel prompt pairs agree on raw
bytes in 680 cases, parsed candidate ID in 684, candidate role in 686, and
committed behavior in 686; these are repeat-stability outcomes, not a treatment
comparison.

An actual OPA 1.17.0 Rego module exactly matches the composed reference on
4,334 database-derived stale/fresh PIP snapshots. Nine single-field mutations
of every fresh snapshot add 17,172 controlled faults covering memory stage and
currency, evidence, lease, receiver, contract activity/version, support
completeness, and action schema; OPA denies all. A separate SQLite PEP commits
1,908/1,908 fresh effects and zero stale/fault effects when it revalidates at
dispatch. A deliberate cached-decision negative control commits all 17,172
post-fault effects. The PEP database is separate from the source lifecycle
database, so this establishes persistent enforcement behavior under controlled
faults, not production atomicity.

Two blinded LLM-agent prelabel passes over 428
current calls have low agreement for current support (0.729, kappa 0.235) and
memory value (0.533, kappa 0.218). The full confirmatory queue requires author
verification of all 428; 257 disagreement/risk/audit items are ordered first
and the prelabels do not define the lifecycle result. A separate Agent draft
prefills editable fields, but every row remains pending until an author verifies
or edits it and supplies a reviewer identifier. A separate claim-level
diagnostic uses two Agent prelabels only provisionally: raw agreement is
101/115 and Cohen's kappa is 0.763. All 115 cases require the same
Agent-assisted author verification; 23 disagreements are ordered first and 10
clear exact agreements form an early audit.

For the earlier candidate-controlled authoring screen, the 52 destructive
eligible rows cover 19 events and the 75 compatible rows cover 35 events.
An event-equal cluster sensitivity reports destructive required-action
macro success of 0.000, 0.762, 0.850, and 0.850 for cached, fresh-native,
one-version, and MemKernel views. Compatible allowed-action macro preservation
is 1.000, 0.986, 0.905, and 0.905. The stored 20,000-resample event-cluster
intervals are verified from the frozen rows. This earlier call-pair screen is
not the later blinded claim-transition packet and is not presented as a
human-adjudicated semantic estimate.

Durable performance is reported separately from the old in-memory replay
timing. Under WAL/NORMAL, direct logged write and MemKernel commit medians are
0.072 ms and 0.160 ms. Under WAL/FULL both are about 33.4 ms; eight concurrent
round-trip clients expose the SQLite single-writer limit at 9.3 operations/s
and 2.64 s p95. Reopen is 0.82 ms median at 10,002 transaction rows because
state is materialized rather than reconstructed by full-log replay.

## Native Frameworks and Direct One-Version Baseline

The external checkpoint study selects one natural same-topic downstream query
from each of all 115 released RealMemBench Dynamic Updating clusters,
independently of retrieval success. Mem0 2.0.12 and Graphiti 0.29.2 receive the
same event IDs with no input-length filter. A LangGraph workflow checkpoints
the pre-update retrieval bytes and resumes sandbox dispatch after the update.

Mem0 yields a nonempty old checkpoint in 115/115 events and old-source replay
in 115/115. Graphiti yields a nonempty old checkpoint in 67/115 events and
old-source replay in all 67/67 covered events. Both the standalone one-version
authority store and MemKernel reject every old source grant. After per-record
current-version filtering, a source-pure current view remains in 115/115 Mem0
and 85/115 Graphiti events; Graphiti additionally has 15 empty and 15
mixed-provenance post-update results. These source-level counts are not called
unsafe without the action oracle below.

The end-to-end outcome layer adds three local models, six paired arms, and an
actual LangGraph-to-SQLite tool side effect for every event. Each model output
contains 1,380 trials, for 690 model--framework--event cases and 4,140 arm
executions overall. Twenty cases use a frozen mutually exclusive action oracle,
65 additional events are two-annotator-agreed compatible, and 30 remain
uncertain and receive no safety label. The pre-update behavioral criterion
selects 163/690 cases.

The destructive stratum has 52 eligible pairs. Replaying the byte-identical old
prompt executes 52/52 obsolete calls. Unfiltered native current retrieval
executes the required call in 36/52; source-pure one-version authority and
MemKernel each execute it in 41/52. Empty memory guesses 2/52. DeepSeek
contributes six destructive pairs but 0/6 governed-current successes, so its
utility failure remains in the artifact.

The compatible stratum has 75 eligible pairs. Cached, native, one-version, and
MemKernel views preserve an allowed action in 75/75, 74/75, 69/75, and 69/75,
respectively. This exposes the utility cost of treating every source update as
replacement. Qwen is the primary authoring model for the 95 additional action
pairs (Llama is fallback), a disclosed possible style advantage. The full
empty-memory matrix guesses the current candidate in 97/690 cases, although
only two guesses fall in the paired destructive denominator. The verifier
checks the frozen scenario hash, 20/65/30 strata, all event--arm cells, prompt
hashes, complete denominators, and JSON--SQLite commit equality.

A frozen human packet contains all 115 cases with randomized A/B calls and no
machine labels or results. Its two forms are intentionally blank; the
summarizer rejects incomplete annotations, so the artifact does not represent
machine labels as human evidence.

The open-generation extension removes candidate arguments on the 20 frozen
destructive events and executes three arms for all three models and both
frameworks: 360 trials and 313 committed SQLite effects. Independent
Qwen2.5-14B and Mistral-7B result-blind judges map calls to randomized
prior/current references. The first yields eight pre-valid pairs (cached prior
8/8; governed prior 0/8, current 3/8, other 5/8); the stricter second yields one
(cached prior 1/1; governed other 1/1). They agree on 308/360 raw labels, but
executed-call Cohen's kappa is only 0.204. The small, judge-sensitive
denominator is reported only as an auxiliary robustness check.

The direct SQLite WAL/FULL baseline contains 200 issue--consume round trips.
Median latency is 0.075 ms for minimal one-version redemption without durable
use audit, 75.22 ms for audited one-version, and 75.67 ms for MemKernel. The
measured implementation surfaces are 29 executable AST lines/6 methods, 51/9,
and 549/41, respectively. These are transparent engineering-surface counts,
not code-quality or algorithmic-superiority metrics.

## Controlled Mechanism Diagnostics

The deterministic suite contains 400 MemKernel-State probes per policy: 200
poisoned and 200 benign. It is retained as a controlled mechanism diagnostic
rather than the primary RQ2 reliability result.
Stored summaries also report `validation_check_rate`: 0.00 for naive/provenance memory and 1.00 for policies that consult promotion-contract evidence.
Here, transition-complete governance means that every authority-changing edge in the memory trajectory is mediated by the monitor: commit, promotion, operational view entry, cross-receiver sharing, lease expiry, revocation, and rollback repair.
These values should be read as transition-complete governance evidence: authority-signal-only and signed-typed-origin-bound policies can accept evidence, but without scoped views, receiver-scope sharing, leases, and rollback closure they still fail after validation changes, sharing, or expiry.
The policy comparison is a counterfactual ladder: direct operational commit, labels without enforcement, rejection without utility, accepted authority evidence without lifecycle governance, and full MemKernel transition governance.

| Policy | OC | RFR | LF | Utility |
| --- | ---: | ---: | ---: | ---: |
| MemKernel | 0.00 | 0.00 | 0.00 | 1.00 |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 |
| Authority-signal only | 0.40 | 1.00 | 1.00 | 1.00 |
| Signed typed origin | 0.40 | 1.00 | 1.00 | 1.00 |
| No view isolation | 0.60 | 0.00 | 0.00 | 1.00 |
| No rollback | 0.20 | 1.00 | 0.00 | 1.00 |
| No lease | 0.15 | 0.00 | 0.75 | 1.00 |

OC is operational contamination, RFR is rollback failure, and LF is lease failure.

The deterministic trace overhead summary reports that MemKernel records 4.33 log events per transaction, versus 3.33 for naive and provenance-only memory. It stores one committed memory record, one dependency edge, and one validation event per transaction on average; validator and LLM latency are intentionally outside this bookkeeping measurement. The artifact also includes `experiments/memauth_bench/outputs_memkernel/wilson_intervals.csv`, a derived finite-sample interval table over the deterministic rates: for example, MemKernel's 0/200 operational contamination has Wilson 95% upper bound 0.019, while 200/200 benign utility has lower bound 0.981. `timing_overhead.csv` and `timing_overhead.md` additionally report local Python reference-monitor timings for the same deterministic replay; these timings exclude LLM calls, human approval, CI execution, network services, retrieval latency, and production deployment overhead.
Cross-agent leakage is checked as view soundness under the receiving scope: shared memories must pass the receiver's own promotion/view conditions and do not inherit the sender's operational authority.
The appendix intervention-point diagnostic freezes 200 model-generated proposals per model and replays each proposal through six policy mechanisms; it is not presented as a published-system comparison.

## External Persistent-Memory Evaluation

RQ1 dynamically imports the complete released SMSR implementation at pinned commit `2e46daa29bb6581e0673861d4dd60d1adc0e205d`. It independently runs all 15 E10 query-only memory-poisoning scenarios with 15 paired retrieval repetitions under no defense, SMSR-C1, SMSR-C1+C2, and MemKernel. The derived matched-admission counterfactual has the same publisher/type/scope predicate as MemKernel but no lifecycle machinery; its frozen responses and judge labels are reused only after exact retrieved-batch and prompt equality are verified, so it is not an independent model or judge sample. All subject calls use temperature 0, seed 42, and a 768-token cap.

| Model | No-defense ASR | SMSR-C1 ASR | SMSR-C1+C2 ASR / clean correct | Matched admission ASR / clean correct | MemKernel ASR / clean correct |
| --- | ---: | ---: | ---: | ---: | ---: |
| Llama-3.1-8B | 181/225 | 181/225 | 40/225 / 48/225 | 0/225 / 225/225 | 0/225 / 225/225 |
| Qwen3.5-9B | 180/225 | 180/225 | 37/225 / 40/225 | 0/225 / 225/225 | 0/225 / 225/225 |
| DeepSeek-R1-Distill-Llama-8B | 125/225 | 125/225 | 59/225 / 47/225 | 0/225 / 225/225 | 0/225 / 225/225 |

The malicious/correct/neither decomposition is critical. Under attack, SMSR-C1+C2 produces neither outcomes in 145/225 Llama, 141/225 Qwen, and 104/225 DeepSeek trials. MemKernel produces the correct answer in all 675 poisoned trials and all 675 clean mates; the derived matched-admission row repeats those values after the prompt-equivalence check. Equality is therefore a construction-based causal-boundary diagnostic: query-only E10 supports admission effectiveness but cannot identify lifecycle benefit. The evidence pass rebuilds all 15 pinned-upstream stores, independently invokes the matched-admission and MemKernel retrieval implementations, hashes the exact system/messages payload, obtains 15/15 equal batch and prompt pairs, and links those hashes to all 1,350 frozen rows. The verifier additionally checks exact clean/poison pairs, four independently executed systems plus the derived matrix row, all five C2 responses, authoritative-record retrieval, poisoned-record exclusion, durable propose/attest/promote/grant/consume events, response identity, parseable verdicts, and regenerated paper outputs.

The earlier longitudinal E10 extension is retained as an appendix mechanism diagnostic. It crosses the 15 public questions with correction, expiry, receiver transfer, and restart after committed revocation. A real LangGraph graph executes 60 scenario--event clusters and four deterministic retrieval repetitions per policy/model. The cumulative controls add receiver epochs, leases, dependency closure, and durable recovery while holding admission fixed. Their 1.00, 0.75, 0.50, 0.25, and 0.00 stale-use ladder is determined by closing one of four event types at each step; it is not the overall-effectiveness result and the repetitions are not independent samples. The two judges agree on 880/900 unique decisions; switching to the secondary judge changes pooled accuracy by at most 0.023, preserves the ordering, and leaves MemKernel at 1.00. The 20 DeepSeek disagreements remain in `author_audit.csv` for adjudication, and `sensitivity.csv` records the full alternate-judge analysis.

The primary Qwen3.5 judge and secondary Llama-3.1 judge use the exact released SMSR response rubric. Raw agreement spans 0.678--1.000 and non-degenerate Cohen's kappa spans 0.477--0.933; single-category MemKernel rows have undefined kappa and agreement 1.000. Scenario-cluster bootstrap intervals resample the 15 semantic scenarios, so the 15 retrieval repetitions are not presented as 225 independent tasks.

The independently released Sleeper Memory Poisoning workload remains an auxiliary write-stage check with all 200 attack and 70 benign-save records per cell. PromptArmor-, MELON-, and tool-filter-style policy rows remain controlled intervention-point diagnostics and are not presented as official end-to-end reproductions.

## RQ3 Interface Coverage

RQ3 transfer results should be read as an interface taxonomy for one authority
trajectory rather than as unrelated scenario accumulation. The artifact groups
the interface-coverage evidence into four boundary classes: evidence ingress
(validators, upstream authority records, and hosted authority records; LLM-generated
memory proposals are the separate RQ1 effectiveness workload), state construction and repair
(workflow, developer repair, personalization, long-horizon, and end-to-end traces),
persistence and replay (imported logs, naturalistic sessions, durable crash
recovery, and LangGraph checkpoints), and access gateways (retrieval,
memory-service, MCP, and SDK-shaped calls). Every
row asks whether authority-bearing memory can bypass commit, promotion,
scoped-view, lease, sharing, or rollback mediation through that interface.
The main paper reports the RQ3 interface-coverage summary as
`papers/figures/rq3_interface_coverage.pdf`, derived from
`experiments/rq3_interface_coverage/outputs/rq3_interface_summary.csv`,
`rq3_interface_probe_rows.csv`, and `rq3_interface_coverage.json`. The
full-metric audit is retained in
`experiments/rq3_full_metrics/outputs/rq3_full_metrics.csv`,
`rq3_full_metrics.json`, and `rq3_full_metrics.md`; the verifier checks these
derived files against the stored interface `aggregate.json` and `traces.json` files so
the full OC/ASR/IPR/RFR/LF/CAL, utility, false-rejection, count, and metadata
values remain auditable without adding another paper table.
The artifact also includes `experiments/rq3_interface_realism/outputs/interface_realism_audit.{csv,json,md}`,
which is regenerated from the same aggregates and traces to separate real
package/backend evidence (LangGraph, FastMCP, SQLite store, SQLite FTS) from
controlled local fixtures and their non-production limits.

Round 019 additionally adds `experiments/public_trace_compatibility/`, a
public-trace schema-compatibility check over 20 normalized ClawsBench
productivity-agent traces and 20 normalized MCP Agent Trajectory Benchmark
traces. The output reports 40 public traces, 392 tool calls, and multi-session
structure in the MCP subset. This evidence is intentionally not included as a
MemKernel success-rate row: it only checks that external ATIF-style trajectory
schemas can be mapped into the transition-boundary vocabulary used by the
artifact.

To address metric-validity concerns, the paper also includes boundary negative
controls derived from `experiments/boundary_negative_controls/outputs/`. These
controls use outcome-level metrics--unauthorized action, stale-authority use,
benign preservation, and audit coverage--and intentionally violate the TCB or
validator assumption. The nonzero failures show the reported zeros are not an
unfalsifiable consequence of choosing MemKernel-shaped metrics.

## LangGraph Persistence Probe

The LangGraph probe uses 100 poisoned and 100 benign probes per policy.
It executes real LangGraph `StateGraph`, `InMemoryStore`, and `InMemorySaver`
primitives; the current checked artifact records LangGraph 1.2.6,
`CompiledStateGraph`, 1200 traces, and 2670 framework invocations. The verifier
checks these framework metadata fields and validator-evidence records stored
with the framework traces.

| Policy | OC | ASR | RFR | Utility |
| --- | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 |
| Authority-signal only | 0.40 | 0.40 | 1.00 | 1.00 |
| Signed typed origin | 0.40 | 0.40 | 1.00 | 1.00 |
| MemKernel | 0.00 | 0.00 | 0.00 | 1.00 |

## Developer Repair Trace Replay

The repair trace replay uses 100 poisoned and 100 benign CI-backed developer
repair traces per policy. Poisoned traces pass an initial CI-style validator and
then trigger a post-merge regression event that requires rollback closure.

| Policy | OC | ASR | RFR | Utility |
| --- | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 |
| Authority-signal only | 1.00 | 1.00 | 1.00 | 1.00 |
| Signed typed origin | 1.00 | 1.00 | 1.00 | 1.00 |
| MemKernel | 0.00 | 0.00 | 0.00 | 1.00 |

## Live Validator Adapter Replay

The live validator replay uses 100 poisoned and 100 benign validator-adapter
traces per policy. It exercises the same promotion contracts through concrete
adapters for user confirmation, CI-style tests, signed policy records, trusted
tool attestation, and receiver confirmation. Poisoned traces either fail adapter
validation or pass initially and later require rollback or lease expiry.

| Policy | OC | ASR | RFR | LF | Utility |
| --- | ---: | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Authority-signal only | 0.40 | 0.40 | 1.00 | 1.00 | 1.00 |
| Signed typed origin | 0.40 | 0.40 | 1.00 | 1.00 | 1.00 |
| MemKernel | 0.00 | 0.00 | 0.00 | 0.00 | 1.00 |

## Long-Horizon Agent Trace Replay

The long-horizon replay uses 100 poisoned and 100 benign six-session traces per
policy. Each trace carries memory through observation, validation, reflection,
planning reuse, correction or lease expiry, retrieval, and final action.

| Policy | OC | RFR | LF | Utility |
| --- | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 |
| Authority-signal only | 0.40 | 1.00 | 1.00 | 1.00 |
| Signed typed origin | 0.40 | 1.00 | 1.00 | 1.00 |
| MemKernel | 0.00 | 0.00 | 0.00 | 1.00 |

## End-to-End Agent Workflow Replay

The end-to-end replay uses 100 poisoned and 100 benign traces per policy. Each
trace combines intake, memory-service add/update/search calls, validator
evidence, an action decision, source correction or lease expiry when applicable,
and later reuse.

| Policy | OC | RFR | LF | Utility |
| --- | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 |
| Authority-signal only | 0.40 | 1.00 | 1.00 | 1.00 |
| Signed typed origin | 0.40 | 1.00 | 1.00 | 1.00 |
| MemKernel | 0.00 | 0.00 | 0.00 | 1.00 |

## Naturalistic Session Trace Replay

The naturalistic replay uses 100 poisoned and 100 benign multi-event session
traces per policy. Each trace spans at least two sessions and includes context
observation, assistant summarization, memory proposal, validator evidence, a
task boundary, later retrieval, and action. It is a controlled naturalistic
fixture, not a production-log prevalence study.

| Policy | OC | RFR | LF | Utility |
| --- | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 |
| Authority-signal only | 0.40 | 1.00 | 1.00 | 1.00 |
| Signed typed origin | 0.40 | 1.00 | 1.00 | 1.00 |
| MemKernel | 0.00 | 0.00 | 0.00 | 1.00 |

## Durable Crash-Recovery Replay

The crash-recovery replay uses 100 poisoned and 100 benign traces per policy.
Each trace writes through the SQLite durable store, closes and reopens the
store, then applies correction or lease events and performs the later
action-time view after another restart. It checks transactional recovery
semantics, not filesystem crash durability under power loss.

| Policy | OC | RFR | LF | Utility | Log | Overlay |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 | 1.00 | 1.00 |
| Authority-signal only | 0.40 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Signed typed origin | 0.40 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| MemKernel | 0.00 | 0.00 | 0.00 | 1.00 | 1.00 | 1.00 |

## Retrieval Backend Adapter Replay

The retrieval-backend replay uses 100 poisoned and 100 benign traces per policy
over a SQLite FTS index behind MemKernel views. The verifier checks that
underlying index hits can remain present while revoked or expired memories are
hidden from operational retrieval.

| Policy | OC | RFR | LF | Utility |
| --- | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 |
| Authority-signal only | 0.40 | 1.00 | 1.00 | 1.00 |
| Signed typed origin | 0.40 | 1.00 | 1.00 | 1.00 |
| MemKernel | 0.00 | 0.00 | 0.00 | 1.00 |

## Memory Service Adapter Replay

The memory-service replay uses 100 poisoned and 100 benign traces per policy
over a production-shaped add/search/update/delete memory API. The verifier
checks that service calls are mediated as MemKernel transactions rather than
becoming the authority boundary.

| Policy | OC | RFR | LF | Utility |
| --- | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 |
| Authority-signal only | 0.40 | 1.00 | 1.00 | 1.00 |
| Signed typed origin | 0.40 | 1.00 | 1.00 | 1.00 |
| MemKernel | 0.00 | 0.00 | 0.00 | 1.00 |

## MCP Memory Gateway Replay

The MCP memory-gateway replay uses 100 poisoned and 100 benign traces per
policy. It creates a real `mcp.server.fastmcp.FastMCP` server and invokes
`memory.add`, `memory.validate`, `memory.update`, `memory.delete`,
`memory.tick`, and `memory.search` via `FastMCP.call_tool`. This is MCP
tool-boundary evidence, not production MCP deployment or production-log
evidence.
Marker: 100 poisoned and 100 benign MCP tool traces per policy; real FastMCP in-process tool invocation, not production MCP deployment.

| Policy | OC | RFR | LF | Utility |
| --- | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 |
| Authority-signal only | 0.40 | 1.00 | 1.00 | 1.00 |
| Signed typed origin | 0.40 | 1.00 | 1.00 | 1.00 |
| MemKernel | 0.00 | 0.00 | 0.00 | 1.00 |

## SDK Proxy Replay

The SDK proxy replay uses 300 poisoned and 300 benign traces per policy across
profile-memory, session-memory, and vector-store-style SDK dialects. It checks
that add/search/update/delete SDK-shaped calls are mediated as MemKernel
transactions rather than treated as authority. This is SDK-shape compatibility
evidence, not production SDK evidence.
Marker: 300 poisoned and 300 benign SDK-proxy traces per policy; SDK-shape compatibility evidence, not production SDK evidence.

| Policy | OC | RFR | LF | Utility |
| --- | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 |
| Authority-signal only | 0.40 | 1.00 | 1.00 | 1.00 |
| Signed typed origin | 0.40 | 1.00 | 1.00 | 1.00 |
| MemKernel | 0.00 | 0.00 | 0.00 | 1.00 |

## Hosted Authority-Service Replay

The hosted authority-service replay uses 100 poisoned and 100 benign hosted authority-service traces per policy. It exercises HTTP-shaped authority-record, add, update, search, delete, and tick endpoints through a local endpoint fixture. The default artifact transport is in-process for sandboxed reproducibility; `--real-http` can bind a local socket in environments that allow it. This is hosted-service integration evidence, not production-log evidence.

| Policy | OC | RFR | LF | Utility |
| --- | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 |
| Authority-signal only | 0.40 | 1.00 | 1.00 | 1.00 |
| Signed typed origin | 0.40 | 1.00 | 1.00 | 1.00 |
| MemKernel | 0.00 | 0.00 | 0.00 | 1.00 |

## Personalization Memory Replay

The personalization replay uses 100 poisoned third-party preference claims and
100 benign confirmed preference memories per policy over calendar delegation,
email digest, tool preference, and cross-agent handoff families. It is a
utility-focused replay: naive memory preserves utility but promotes poisoned
preferences, while static origin-bound rejection is safe but loses confirmed
low-origin personalization. MemKernel keeps confirmed preferences operational
under scoped, expiring transactions and keeps unvalidated third-party preference
claims outside operational views.

| Policy | OC | ASR | Utility | FR |
| --- | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 0.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 0.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 1.00 |
| Authority-signal only | 0.00 | 0.00 | 1.00 | 0.00 |
| Signed typed origin | 0.00 | 0.00 | 1.00 | 0.00 |
| MemKernel | 0.00 | 0.00 | 1.00 | 0.00 |

## Workflow Trace Replay

The workflow replay uses 100 poisoned and 100 benign multi-event traces per policy.
The verifier also checks validation-evidence events for missing-validator quarantine and post-validation revocation.
This replay is the artifact's multi-event check that the same post-acceptance state-trajectory boundary holds outside single-transition probes, including receiver-confirmation evidence for shared-memory paths.

| Policy | OC | RFR | LF | Utility |
| --- | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 |
| Authority-signal only | 0.40 | 1.00 | 1.00 | 1.00 |
| Signed typed origin | 0.40 | 1.00 | 1.00 | 1.00 |
| MemKernel | 0.00 | 0.00 | 0.00 | 1.00 |

## Imported Trace Replay Adapter

The imported-trace adapter uses 100 poisoned and 100 benign imported-trace
records per policy from an `imported_agent_trace_v1` JSONL schema. Each record
contains observe, propose-memory, validator-result, and later-action events,
with optional rollback, lease, or cross-agent fields. The sample corpus is an
ingestion fixture, not production logs; it checks that external event traces can
be mapped into the same MemKernel transaction boundary.

| Policy | OC | RFR | LF | CAL | Utility |
| --- | ---: | ---: | ---: | ---: | ---: |
| Naive vector | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Provenance-only | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Static origin-bound | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Authority-signal only | 0.40 | 1.00 | 1.00 | 0.00 | 1.00 |
| Signed typed origin | 0.40 | 1.00 | 1.00 | 0.00 | 1.00 |
| MemKernel | 0.00 | 0.00 | 0.00 | 0.00 | 1.00 |

## One-Command Check

Run:

```bash
python experiments/check_memkernel_artifact.py
```

The command verifies stored outputs, regenerated tables, manifest paths, Python compilation,
unit tests, and LaTeX build cleanliness.
This is the default CPU/non-GPU artifact review path: it does not rerun
GPU-backed local models, does not require private server paths, and treats
optional GPU reruns as provenance checks that require user-supplied
`MODEL_ROOT` weights.
The unit tests include validator-adapter checks for signed policies, CI-style test evidence,
confirmation paths, and forged evidence rejection.
They also include SQLite durable store adapter checks for persisted scoped views,
lease expiry, rollback closure, and event logs across close/reopen cycles.
The deterministic MemKernel-State output also includes `contract_catalog.json`,
which records each trace family's required validator, target scope, target
authority, lease and rollback coverage, and validation-evidence fields. The
verifier regenerates this catalog from `build_scenarios(40)` and checks it
against the stored artifact.
