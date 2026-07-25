# Bibliography Audit

This note records a submission-readiness sanity check for references that carry
the paper's novelty and positioning claims. It is not a substitute for the final
AAAI bibliography pass, but it reduces the risk that the core related-work frame
rests on stale or unverified metadata.

Checked on 2026-06-30. The 2026 memory-security entries below were rechecked
against their primary arXiv abstract pages on 2026-06-30. The audit records
the specific arXiv identifier or URL used for each high-risk positioning
reference, because several are
very recent preprints, the paper should use them for positioning and boundary
setting, not as settled venue-established baselines. The current paper therefore
claims complementarity to signed, typed, provenance-grounded, and origin-bound
authority systems. Those systems strengthen the evidence and authority plane,
while MemKernel evaluates post-acceptance lifecycle governance against
controlled lifecycle baselines.

For the submission PDF, `references.bib` uses compact `journal={arXiv:ID}`
fields for arXiv-only works to preserve the 9-page main-paper budget while
keeping public identifiers visible; accepted venue metadata should replace these
compact fields when stable versions appear.

## Build-Level Citation Check

On 2026-06-30, the paper was rebuilt with pdflatex, BibTeX, and repeated
pdflatex passes from the paper source directory. The final LaTeX log no longer reported
undefined citations or undefined references; the remaining messages were
underfull box warnings from tight AAAI layout. The artifact checker also scans
the final LaTeX logs for undefined-citation/reference and rerun markers before
accepting a submission bundle.

## Memory Poisoning and Governance

| Key | Current metadata status | Public source sanity check | Use in paper |
| --- | --- | --- | --- |
| `bian2026realmem` | Title, ten authors, arXiv identifier, public repository, and ACL 2026 Findings status checked on 2026-07-24; artifact dataset pinned separately at commit `67afd0891d603adcc4458ff0449df306ef296b7a`. | arXiv:2601.06966; https://arxiv.org/abs/2601.06966; https://github.com/AvatarMemory/RealMemBench | Supplies the released Dynamic Updating clusters and natural downstream queries used in RQ3. |
| `pulipaka2026hidden` | arXiv title, public artifact, task split, and released defense implementations checked on 2026-07-20. | arXiv:2605.15338; https://arxiv.org/abs/2605.15338; https://github.com/ivaxi0s/LLM-agent-memory-poisoning | Supplies the independent Sleeper Memory workload, its standard attack/benign prompts, and complete released prompt-hardening, GEPA, and hardening-plus-spotlighting conditions used in RQ1. |
| `dash2026untrusted` | arXiv title, authors, and identifier checked. | https://arxiv.org/abs/2606.04329 | Motivates persistent memory poisoning. |
| `zhang2026memmorph` | arXiv title and identifier checked. | arXiv:2605.26154 | Positions tool hijacking through memory. |
| `sharma2026smsr` | arXiv title, author, and identifier checked; bib author normalized to Tarun Sharma. | arXiv:2606.12703; https://arxiv.org/abs/2606.12703 | Positions certified runtime memory-poisoning defense. |
| `louck2026tmanm` | arXiv title and identifier checked. | arXiv:2606.24322; https://arxiv.org/abs/2606.24322 | Positions non-malleable origin-bound authority. |
| `jin2026memir` | arXiv title and identifier checked. | arXiv:2605.25869; https://arxiv.org/abs/2605.25869 | Positions typed memory representation. |
| `chao2026stale` | arXiv title, authors, and identifier checked. | arXiv:2605.06527; https://arxiv.org/abs/2605.06527 | Positions stale-memory state tracking. |
| `lam2026governing` | arXiv title, authors, and identifier checked; bib title includes "(SSGM) Framework". | arXiv:2603.11768; https://arxiv.org/abs/2603.11768 | Positions evolving-memory governance. |
| `lin2026lifecycle` | arXiv v2 title, eight authors, and identifier checked on 2026-07-20. | arXiv:2604.16548; https://arxiv.org/abs/2604.16548 | Positions lifecycle-wide governance and VMG as a system-level framework, not as an implemented serializable reference monitor. |
| `kumar2026memarchitect` | arXiv title, authors, and identifier checked on 2026-07-21. | arXiv:2603.18330; https://arxiv.org/abs/2603.18330 | Positions policy-driven decay, contradiction handling, and privacy governance. |
| `margalit2026memclaw` | arXiv title, authors, and identifier checked on 2026-07-21. | arXiv:2606.24535; https://arxiv.org/abs/2606.24535 | Positions governed shared memory with scoped retrieval, supersession, provenance, and policy-governed multi-agent propagation. |

## Second-Pass Public-Source Check

On 2026-06-30, a second-pass public-source check re-opened the highest-risk recent references that carry the novelty boundary. The check confirmed that
Dash et al. study persistent memory poisoning and write channels; SMSR supplies
signed-memory and smoothed-retrieval evidence-plane defenses; TMA-NM supplies
non-malleable origin-bound authority; MemIR separates raw evidence, retrieval
cues, and truth-bearing claims; Eywa uses evidence-before-belief, provenance-grounded memory; STALE frames stale memory as state revision; and
agent-native/database-style memory work explicitly treats correctness as a
state-trajectory property. These sources support the paper's positioning but do
not remove the need for MemKernel's post-acceptance lifecycle-governance claim.

On 2026-06-30, a third-pass spot check re-opened the arXiv abstract pages for
the highest-risk novelty-boundary citations. It found one metadata correction:
`sharma2026smsr` lists the author as Tarun Sharma, so `references.bib` was
kept in that compact form. The same pass expanded the Dash et al.
entry from `and others` to the arXiv-listed author set to reduce bibliography
ambiguity.

On 2026-06-30, a fourth-pass novelty-boundary check re-opened the public arXiv
abstract pages for SMSR, TMA-NM, and MemIR before the final wording pass. The
check confirmed that SMSR should be described as write-time authentication plus
certified/smoothed retrieval rather than as a weak provenance baseline; TMA-NM
should be described as non-malleable origin-bound authority and information-flow
control, not as a simple origin label; and MemIR should be described as a typed
memory representation that separates raw evidence, retrieval cues, and
truth-bearing claims. The paper text and related-work table were therefore
tightened to state that these systems can supply strong evidence, retrieval, or
authority-plane mechanisms, while MemKernel evaluates lifecycle transitions
after evidence is accepted.

On 2026-06-30, a fifth-pass positioning check revisited the lifecycle-memory
near neighbors: agent-native memory systems, database-style memory foundations,
STALE, and SSGM. The paper now separates lifecycle-aware memory management from
an operational-authority reference monitor. Freshness, consistency, temporal
decay, and access-policy work motivates the need for lifecycle state, but
MemKernel's novelty boundary is whether an accepted memory may still be
operational for a later scope, receiver, lease, and dependency state.

On 2026-06-30, a sixth-pass public-source check re-opened the high-risk arXiv
abstract pages used to position the evidence/authority-plane boundary: Dash et
al. memory poisoning, SMSR, TMA-NM, MemIR, Eywa, STALE, SSGM, and
agent-native/database-style memory. The paper continues to use these recent
preprints as positioning evidence rather than venue-established baselines. No
claim depends on treating any one arXiv-only work as complete deployment
evidence; the claim remains that MemKernel composes with evidence and authority
mechanisms while enforcing post-acceptance lifecycle governance.

On 2026-07-18, a submission-proximity spot check re-opened the highest-risk
primary arXiv pages behind the current novelty boundary. The check confirmed
that Dash et al. is a systematic memory-poisoning study with four memory write
channels; SMSR is signed memory with smoothed retrieval, not a lifecycle
reference monitor; TMA-NM is non-malleable origin-bound authority with
machine-checked guarantees; Eywa is provenance-grounded evidence-before-belief
memory; STALE evaluates memory invalidation under changing state; and SSGM is a
conceptual governance framework for evolving memory. The current related-work
wording remains aligned with those public abstracts: these works motivate or
strengthen the evidence, retrieval, consistency, and authority planes, while
MemKernel claims post-acceptance operational-authority lifecycle governance.

## Agent Memory and Agent Security

| Key | Current metadata status | Public source sanity check | Use in paper |
| --- | --- | --- | --- |
| `xiong2025memorymanagement` | arXiv title, authors, and identifier checked; no stable venue metadata is used in the current bibliography. | arXiv:2505.16067; https://arxiv.org/abs/2505.16067 | Positions experience-following behavior. |
| `zhou2026agentnative` | arXiv title, authors, and identifier checked. | arXiv:2606.24775; https://arxiv.org/abs/2606.24775 | Positions agent-native memory-system modules. |
| `orogat2026database` | arXiv title, authors, and identifier checked; abstract explicitly frames correctness as a state-trajectory property. | arXiv:2605.26252; https://arxiv.org/abs/2605.26252 | Positions agent memory as a data-management system. |
| `chhikara2025mem0` | arXiv title, authors, and identifier checked. | arXiv:2504.19413; https://arxiv.org/abs/2504.19413 | Positions production-ready scalable long-term memory utilities. |
| `joshi2026eywa` | arXiv title, author, and identifier checked. | arXiv:2605.30771; https://arxiv.org/abs/2605.30771 | Positions provenance-grounded evidence-before-belief memory architecture. |
| `debenedetti2024agentdojo` | arXiv title checked. | arXiv:2406.13352 | Positions agent attack/defense benchmarks. |
| `zhu2025melon` | ICML/public OpenReview and code-release metadata checked. | https://openreview.net/forum?id=gt1MmGaKdZ; https://github.com/kaijiezhu11/MELON | Supplies the masked-re-execution intervention-point adapter used as an action-time baseline. |
| `shi2025promptarmor` | arXiv title and identifier checked. | arXiv:2507.15219; https://arxiv.org/abs/2507.15219 | Supplies the prompt-sanitization intervention-point adapter used as a write-time baseline. |
| `zhan2024injecagent` | arXiv title checked. | arXiv:2403.02691 | Positions indirect prompt-injection agent benchmarks. |
| `greshake2023indirect` | arXiv title checked. | arXiv:2302.12173 | Positions indirect prompt injection. |
| `park2023generative` | arXiv title checked; ACM UIST version exists. | arXiv:2304.03442 | Positions agent memory/reflection systems. |
| `shinn2023reflexion` | arXiv title checked. | arXiv:2303.11366 | Positions verbal reinforcement/reflection memory. |
| `packer2023memgpt` | arXiv title checked. | arXiv:2310.08560 | Positions memory as OS substrate. |
| `mei2024aios` | arXiv title checked. | arXiv:2403.16971 | Positions LLM agent OS work. |

## Final Submission Tasks

- Recheck whether any arXiv-only entries have accepted conference metadata before camera-ready submission.
- Prefer conference metadata over arXiv metadata when the venue version is stable.
- Rebuild the paper after metadata changes because bibliography length can affect the 9-page paper.
