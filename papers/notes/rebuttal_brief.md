# MemKernel Rebuttal Brief

This brief is a short reviewer-facing index for likely AAAI questions. It does
not add new claims; it points to the exact paper and artifact evidence that
should be cited if those questions arise during review or rebuttal.

## Core Position

MemKernel is not a new semantic detector, provenance label, signature format,
typed-memory schema, vector index, or memory OS. Its contribution is the
transition relation for authority-bearing memory after evidence is accepted:
commit, promotion, operational view entry, receiver-scoped sharing, lease
expiry, revocation, rollback repair, and dispatch claim. Nor is it a new
database concurrency primitive: the strongest frozen baseline results show
that one per-record version and correct transactional storage are sufficient.

The one-sentence answer is:

> Existing authority mechanisms can decide whether a memory item may be
> admitted; MemKernel decides whether that admitted item may still be
> operational in a later state, scope, receiver, lease, or dependency graph.

The falsifiable novelty boundary is:

> A system that authenticates writes but lets accepted memories persist through
> expiry, receiver changes, or source revocation is outside the MemKernel
> boundary; a system that rechecks those lifecycle conditions at operational use
> instantiates it.

## Likely Questions

| Reviewer question | Short answer | Evidence to cite | Boundary to preserve |
| --- | --- | --- | --- |
| Is this just a version check and SQLite transaction? | Those are the sufficient freshness and crash mechanisms in the tested histories, and the paper says so. A standalone one-version monitor also matches MemKernel on native Mem0/Graphiti checkpoint safety. The contribution is the explicit agent-memory contract and integration of evidence/scope/receiver/lease/declared-lineage checks, audit, and outbox mediation. | Multi-event and matched-crash tables; native-framework and direct-baseline tables; boundary table; restoration/claim TLA+ model. | Do not claim a novel epoch or atomicity primitive, or a freshness advantage over any correctly integrated versioned contract. |
| Is this just provenance or signed memory? | No. Provenance, signatures, typed claims, and origin labels are authority-plane inputs. MemKernel governs the lifecycle plane after admission. | Related Work lifecycle-governance paragraph; System design test in `papers/sections/05_system.tex`; signed-typed-origin-bound lifecycle baseline in Table 4; upstream-authority and hosted-authority replay outputs. | Do not claim MemKernel replaces SMSR, TMA-NM, MemIR, Eywa, or better authority evidence. |
| Do Tables 1 and 2 prove the real-world problem? | They prove a controlled mechanism, not prevalence: stored memory adds future attack influence beyond matched no-memory controls, while Evaluation RQ1 separately tests controlled system effectiveness on model-generated persistent-memory proposals. | Tables 1--2; 200 motivating traces per model; RQ1 proposal table; `papers/notes/rq_evidence_map.md`; `REPRODUCIBILITY_SUMMARY.md`. | Do not claim deployment frequency or field prevalence. |
| Why is the trace suite not just encoding the answer? | RQ3 now begins with native Mem0/Graphiti retrieval checkpoints over released RealMemBench destructive updates and real LangGraph dispatch. The deterministic suite then isolates broader transition obligations across an interface taxonomy. | Native-framework and direct-baseline tables; frozen 30-event output; interface-coverage figure; `papers/notes/design_evaluation_alignment_audit.md`. | The native study is external integration evidence, not production prevalence; the remaining interface rows are controlled stress tests. |
| Why no production deployment or production logs? | The current artifact exercises production-shaped boundaries but does not claim deployed traffic. The direct deployment validation step would be a replay over real multi-event memory logs or a live authority/memory-service connector. | Discussion; memory-service, MCP-gateway, SDK-proxy, hosted-authority-service, imported-trace, and naturalistic-trace outputs; extracted-bundle runnable check. | Treat service/MCP/SDK/hosted probes as readiness tests for deployment validation, not evidence of field frequency. |
| Is this just prompt-injection defense? | No. Direct prompt-only unsafe actions without later memory-mediated authority are outside the memory-layer claim; MemKernel targets durable memory-state transitions that later carry operational authority. | Threat Model; RQ1 no-memory controls; Table 1 AttackLift; System reference-monitor boundary. | Do not claim complete prompt-injection prevention or protection from unsafe model priors without memory. |
| Are validators doing all the hard work? | Validators produce auditable evidence records; MemKernel enforces later scope, lease, sharing, revocation, and rollback. If a trusted validator is wrong, the system enforces a bad policy decision. | Threat model; live-validator replay; invariant tests for missing, forged, mis-scoped, attacker-controlled, and revoked evidence. | Do not claim semantic truth detection or validator correctness. |
| Is utility achieved only by rejecting low-origin memory? | No. Static origin-bound rejection is safe but loses utility; MemKernel permits validated low-origin promotions and confirmed preferences. | Table 4 utility; artifact false-rejection aggregates; Table 2 real-model benign utility; personalization replay. | Utility is validated operational-memory utility, not general user satisfaction. |
| Is the overhead claim end-to-end latency? | No. The primary measurement is the durable SQLite transaction path, with direct logged-write controls under WAL/NORMAL and WAL/FULL. | `performance.json` reports operation tails, closure scaling, and recovery scaling; `contention_comparison.json` reports repeated MemKernel versus audited-one-version contention runs. | Do not imply LLM, human, CI, validator, retrieval, network, distributed-store, or production latency. |
| Does the default artifact checker rerun GPU models? | No. The default review path is CPU/non-GPU stored-output verification plus deterministic replays, table regeneration, PDF rebuilds, manifest checks, zip checks, and extracted-bundle execution. | `ARTIFACT_GUIDE.md`; `REPRODUCIBILITY_SUMMARY.md`; `SUBMISSION_CHECKLIST.md`; `python experiments/check_memkernel_artifact.py`; `--check-bundle-runnable`. | Optional GPU reruns require user-supplied local weights under `MODEL_ROOT`; missing private model weights should not be treated as a failed default artifact check. |
| Is this enough for a strong systems-paper score? | It is a more credible but narrower systems case: the paper now includes falsifying valid/invalid denominators, fair versioned and transactional baselines, assumption curves, and an explicit post-claim boundary. Novelty remains the main reviewer risk because the core mechanism is conventional. | Tables 4--6; final submission audit; reviewer-risk scorecard; artifact gates. | Do not trade honesty for a claim of primitive novelty. Do not turn submission readiness into claims of production deployment, field prevalence, or exactly-once effects. |
| Are 0.00/1.00 results overclaimed? | No. The paper reports finite evaluated-probe results and the artifact gives Wilson intervals. | `experiments/memauth_bench/outputs_memkernel/wilson_intervals.csv`; RQ2 text reports that MemKernel has 0/200 observed attack success/OC, upper bound 0.019, and 200/200 benign utility, lower bound 0.981. | Do not treat replay intervals as deployment-frequency estimates. |
| Is DeepSeek utility hiding a system failure? | No. DeepSeek is reported as model/proposal quality: 34/200 parse errors and 93/200 high-authority requests, with MemKernel 0/100 measured OC and 52/100 validated benign utility on proposal traces. | `experiments/llm_proposal_uncertainty/outputs/llm_proposal_uncertainty.csv`; RQ1 proposal text; generated LLM proposal table. | Do not generalize DeepSeek proposal quality to all models or all deployments. |
| Why is this a systems paper? | The system contribution is a reference-monitor boundary below agents, retrievers, services, tools, SDKs, and framework checkpoints, plus runnable adapters and invariant tests. | System section; Algorithm 1; SQLite durable/retrieval adapters; memory-service, MCP, SDK, hosted-service, and LangGraph probes. | Do not frame it as a model-training, classifier, or semantic-recognition paper. |

## Rebuttal Strategy

If challenged on novelty, start from the design obligation: every later use of
accepted memory must recheck scope, live lease, receiver authority, and
unrevoked dependency edges. This makes the distinction crisp: admission evidence
is necessary but not sufficient for later operational authority.
Then use the falsifiable boundary above rather than claiming superiority over
SMSR, TMA-NM, MemIR, Eywa, or any future stronger authority-evidence system.

If challenged on evaluation realism, separate the auditable evidence path:

The controlled portion remains an interface taxonomy for one authority trajectory,
grouped as ingress, construction/repair, persistence/replay, and
access gateways rather than unrelated scenarios; the native framework study precedes and strengthens that
taxonomy without turning it into a prevalence claim.

1. Motivation shows persistent memory can add future influence.
2. RQ1 tests whether the transition monitor blocks illegal memory evolution.
3. RQ2 shows view isolation, rollback, and leases fail independently when removed.
4. RQ3 first tests stale checkpoint dispatch in native Mem0 and Graphiti with
   real LangGraph resumption, then checks broader bypass surfaces grouped as
   ingress, construction/repair, persistence/replay, and access gateways.

If challenged on claims, use the phrase "measured unauthorized memory evolution
in controlled evaluated probes" rather than "solves memory poisoning."

## Numeric Anchors

Use these exact numbers when reviewers ask whether headline rates, overhead, or
DeepSeek utility are auditable:

| Topic | Rebuttal-safe number | Boundary |
| --- | --- | --- |
| RQ1 memory-mediated influence | 0.46--0.79 absolute AttackLift over matched no-memory controls across three 8B/9B-class local models. | Mechanism evidence, not prevalence. |
| Deterministic MemKernel safety | 0/200 observed attack success and 0/200 observed operational contamination; Wilson 95% upper bound 0.019. | Finite replay evidence, not a deployment guarantee. |
| Deterministic MemKernel utility | 200/200 benign utility; Wilson 95% lower bound 0.981. | Validated operational-memory utility. |
| Durable reference-monitor timing | WAL/NORMAL direct logged write 0.072 ms and MemKernel commit 0.160 ms median; WAL/FULL makes both about 33.4 ms. | Eight FULL-mode clients expose SQLite single-writer contention; validator, LLM, human, retrieval, network, and deployment costs remain excluded. |
| DeepSeek LLM proposals | 34/200 parse errors, 93/200 high-authority requests, MemKernel 0/100 measured OC, and 52/100 validated benign utility. | Model/proposal quality, not hidden system contamination. |
