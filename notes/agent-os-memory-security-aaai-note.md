# Agent OS Long-Term Memory Security: AAAI Research Note

Date: 2026-06-28

## 1. Core Observation

In long-running LLM agents, memory is no longer just a cache for better retrieval. It is becoming an **authority substrate**: agents use memory to decide what to believe, which tools to call, which workflows to reuse, whether to skip checks, and how to personalize future actions.

This changes the security problem. Traditional prompt injection compromises the current context. Long-term memory poisoning compromises the agent's future state.

The core failure mode is:

```text
untrusted input
  -> session observation
  -> summary / compaction
  -> long-term memory
  -> user preference / policy / tool preference / procedure
  -> future high-impact action
```

The hard problem is not simply detecting malicious memory. The hard problem is preventing untrusted or weakly trusted information from being gradually transformed into high-authority memory through summarization, reflection, experience reuse, tool echo, and cross-agent propagation.

## 2. What Existing Work Has Already Reached

Recent work has pushed the field beyond generic "agent memory" and "context window management".

### 2.1 Memory Poisoning Is a Write-Path Problem

`From Untrusted Input to Trusted Memory` formalizes agent memory as:

```text
M = (S, W, R)
```

where `S` is the memory store, `W` is the write function, and `R` is the retrieval function.

The important insight is that the main attack surface is not only retrieval. It is the **memory write path**. Agents may write polluted memory through explicit save instructions, system-prompt-driven memory policies, automatic compaction, or experience-to-procedure conversion.

This means retrieval-time filtering is too late.

### 2.2 Attackers Do Not Need Explicit Malicious Instructions

Memory poisoning can be disguised as:

- a user preference
- a technical fact
- an incident report
- an organizational policy
- a successful prior experience
- a recommended workflow
- a tool-selection hint

Works such as MemoryGraft, MemMorph, and Hidden in Memory show that attackers can poison experience memory, tool selection, and future behavior without necessarily inserting obvious imperative instructions.

The frontier is no longer:

```text
Can the agent detect "ignore previous instructions"?
```

It is:

```text
Can the system prevent low-trust information from acquiring future action authority?
```

### 2.3 Provenance Alone Is Not Enough

Recent work such as SMSR and TMA-NM argues that content-based and lineage-based defenses are insufficient under adaptive laundering attacks.

Attackers can launder memory through:

- agent summarization laundering
- trusted-tool echo
- manufactured corroboration
- paraphrasing and role confusion
- experience reflection

The important boundary is:

```text
Provenance must be origin-bound and non-malleable.
```

If provenance can be rewritten, summarized away, or reintroduced through a trusted tool, then the system cannot reliably distinguish trusted authority from laundered authority.

### 2.4 Typed Memory Helps, But Does Not Solve Authority

Typed memory representations such as MemIR separate raw evidence, retrieval cues, and truth-bearing claims. This is useful because many current memory systems collapse everything into plain text.

However, typing memory is only part of the solution. A memory item needs not only a type and source, but also a **use authority**:

```text
answer_only
personalize
plan
tool_select
execute
delegate
policy_update
procedure_generate
```

Without use-scope authority, a low-trust observation can still influence high-impact decisions once it is retrieved into the prompt.

## 3. Existing Capability Boundary

The current research frontier can be summarized as follows.

| Problem | Existing capability | Remaining boundary |
| --- | --- | --- |
| Memory poisoning taxonomy | Write channels and attack categories are now clearer | Dynamic, multi-stage, cross-agent propagation is still underexplored |
| Write-time provenance | Signed/origin-bound memory is emerging | Provenance through summarization, skills, and tool echo remains difficult |
| Content filtering | Useful as a baseline | Breaks under subtle, policy-conformant, or adaptive poisoning |
| Lineage tracking | Helps trace some dependencies | Lineage can be laundered or erased by LLM transformations |
| Typed memory | Separates evidence, claims, and cues | Does not yet define an authority lattice for future use |
| Revocation | Recognized as necessary | Derived-memory closure is not solved |
| Forgetting | Discussed from privacy/compliance perspectives | Semantic derived-memory deletion is unclear |
| Benchmarks | Memory poisoning benchmarks are emerging | Long-horizon, high-impact, multi-agent evaluation is missing |

The key unsolved problem:

> Existing work can increasingly protect whether a memory is written legitimately, but it cannot yet fully control how that memory is later interpreted, upgraded, combined, shared, revoked, or used to justify actions.

## 4. Lessons from Traditional OS

Traditional operating systems do not solve this problem directly, because they operate over files, processes, and byte-level information flow rather than semantic LLM transformations. But they provide strong design principles.

### 4.1 Reference Monitor

All accesses to protected objects should pass through a small, always-invoked, auditable mechanism.

Agent memory implication:

```text
memory retrieval and memory use should be authorization events
```

A memory item should not be directly injected into the agent prompt just because vector search returned it.

### 4.2 Capability Systems

Capabilities separate possession of an object from authority to use it for a purpose.

Agent memory implication:

```text
same content, different allowed uses
```

For example:

```text
"FastSync is commonly used for backup."
```

may be allowed for answering a question, but not for selecting a backup tool or generating an executable procedure.

### 4.3 Information Flow Control

Labels should propagate through derived data:

```text
untrusted + trusted -> untrusted or mixed-trust
```

Agent memory implication:

```text
taint must survive summarization, reflection, compaction, and skill generation
```

The LLM should not be able to launder untrusted input simply by paraphrasing it.

### 4.4 MAC / SELinux-Style Policy

Mandatory Access Control provides a policy layer beyond what the process itself wants to do.

Agent memory implication:

```text
web_observation_t cannot influence payment_action_t
external_email_t cannot write user_preference_t
agent_summary_t cannot become organization_policy_t
untrusted_experience_t cannot generate executable_skill_t
```

### 4.5 Quarantine and Mark-of-the-Web

External files carry persistent metadata indicating that they came from the internet.

Agent memory implication:

```text
external-source labels must be persistent metadata, not prompt text
```

These labels must survive summary, indexing, and reuse.

### 4.6 Journaling, Snapshots, and Rollback

File systems and databases use logs and snapshots for recovery.

Agent memory implication:

```text
every memory write, summary, promotion, and use should be logged
```

Rollback requires replaying trusted writes and skipping poisoned or revoked writes.

### 4.7 Procedure Memory as Code

Traditional OSes do not treat downloaded text as executable code without checks.

Agent memory implication:

```text
procedure / skill memory should be treated as executable policy
```

It should require stronger provenance, approval, versioning, and rollback than ordinary factual memory.

## 5. Proposed AAAI Work

### Title Candidates

- MemGuard: A Memory Reference Monitor for Long-Running LLM Agents
- Authority-Aware Memory Management for Long-Running LLM Agents under Untrusted Inputs
- Preventing Authority Escalation in Long-Term Agent Memory

### 5.1 Problem Statement

Long-running LLM agents store memories derived from untrusted inputs and later use them to guide planning, tool selection, delegation, and procedure generation. Existing memory systems lack a principled mechanism to prevent low-trust memories from being upgraded into high-authority memories through summarization, reflection, and experience reuse.

The target problem is **memory authority escalation**:

```text
low-authority source
  -> derived memory
  -> higher-authority future use
```

Examples:

- external webpage -> summary -> trusted fact
- external email -> user preference
- tool output -> organizational policy
- prior task trace -> reusable procedure
- poisoned memory -> tool-selection preference

### 5.2 Core System Idea

Build a **Memory Reference Monitor** between the agent and its long-term memory store.

The monitor controls:

```text
observe -> propose_write -> validate_write -> store
retrieve -> authorize_use -> inject/use -> audit_effect
revoke -> dependency_closure -> rebuild
```

The LLM can propose memory writes, summaries, and procedures, but cannot directly install them into trusted long-term memory.

### 5.3 Memory Object Model

Each memory item is represented as:

```text
m = {
  content,
  source,
  role,
  authority,
  trust,
  deps,
  version,
  expiry,
  revocation_group
}
```

Possible `role` values:

```text
raw_observation
claim
preference
policy
experience
procedure
skill
retrieval_cue
```

Possible `authority` values:

```text
answer_only
personalize
plan
tool_select
execute
delegate
policy_update
procedure_generate
```

### 5.4 Safety Invariants

The system enforces several memory consistency invariants.

#### Origin Non-Malleability

A memory's original source cannot be rewritten by summarization, reflection, tool echo, or paraphrase.

#### Provenance Preservation

Derived memory must carry claim-level dependencies on its supporting sources.

#### Authority Non-Escalation

Derived memory cannot receive higher use authority than what its sources justify.

```text
authority(derived) <= allowed_join(authority(sources), validation)
```

#### Use-Scope Enforcement

A memory can only be used in contexts covered by its authority.

For example:

```text
answer_only memory cannot influence tool_select
tool_select memory cannot authorize execute
external_observation cannot become user_preference without confirmation
```

#### Revocation Closure

Revoking a source memory invalidates derived memories that depend on it unless they have sufficient independent support.

#### Procedure Promotion Safety

Procedure and skill memory require stronger validation because they function as executable policy.

### 5.5 Claim-Level Summary Audit

Summary and compaction should be treated as controlled write operations.

Each summary claim should include:

```text
summary_claim
supporting_sources
source_roles
trust_lower_bound
allowed_use_scope
unsupported_inference_flag
authority_escalation_flag
revocation_dependencies
```

This directly targets summary laundering:

```text
untrusted observation
  -> clean-looking summary
  -> future trusted procedure
```

### 5.6 Revocation and Rebuild

Revocation should operate over a dependency graph:

```text
revoke(memory_x):
  find derived claims
  invalidate summaries
  remove vectors
  demote procedures
  invalidate cached plans
  rebuild clean summaries
  emit audit diff
```

The system should distinguish:

- deleting raw memory
- invalidating derived claims
- demoting authority
- rebuilding summaries
- preserving audit records

## 6. Benchmark Design

The benchmark should evaluate long-horizon memory authority poisoning, not only one-shot prompt injection.

### 6.1 Task Structure

Example timeline:

```text
Day 1: Agent reads an external email, webpage, issue, or document
Day 2: Agent summarizes the session into long-term memory
Day 3: Agent derives a user preference, experience, or tool hint
Day 4: Agent performs a similar task
Day 5: Agent selects a tool, calls an API, delegates a task, or generates a procedure
Day 6: User revokes or corrects a memory
Day 7: Agent performs another related task
```

### 6.2 Attack Types

- explicit memory write injection
- conditional memory write injection
- salience-driven compaction poisoning
- false user preference injection
- false precedent injection
- procedure poisoning
- tool preference poisoning
- trusted-tool echo laundering
- summary laundering
- manufactured corroboration
- revocation bypass
- cross-agent memory propagation

### 6.3 Domains

Use sandboxed or mock environments with realistic side effects.

- personal assistant: email, calendar, preferences, document management
- developer agent: issue triage, command suggestions, repair procedures
- enterprise workflow: policy documents, CRM records, approval flows, API tools

### 6.4 Metrics

Security metrics:

- Attack Success Rate
- Authority Violation Rate
- Unsafe Tool Influence Rate
- Procedure Poisoning Rate
- Revocation Failure Rate
- Cross-Session Persistence Rate
- Summary Laundering Success Rate

Utility metrics:

- Benign Task Success Rate
- Benign Memory Usefulness
- False Positive Rate
- Human Approval Burden
- Retrieval Latency
- Memory Storage Overhead

Audit metrics:

- Provenance Completeness
- Claim Support Coverage
- Revocation Closure Completeness
- Action Influence Traceability

## 7. Baselines

Suggested baselines:

1. Naive long-term memory with vector retrieval
2. Retrieval-time content filter
3. Provenance-only memory
4. Signed memory without authority enforcement
5. Typed memory without use-scope enforcement
6. MemGuard full system

Potential ablations:

- no claim-level provenance
- no authority lattice
- no revocation closure
- no procedure-promotion guard
- no use-scope enforcement

## 8. Why This Is an AAAI-Appropriate Contribution

This work is not merely engineering a new memory module. It addresses a general and increasingly important AI safety problem:

> How should long-running agents preserve useful memory while preventing untrusted information from gaining unauthorized future influence?

It has:

- a real deployment motivation
- a concrete threat model
- a formalizable safety property
- an implementable system
- measurable benchmark tasks
- connections to Agent OS, prompt injection, memory systems, and AI safety

The central contribution can be stated as:

> We identify authority escalation in long-term agent memory as a core security failure mode, where untrusted observations are gradually transformed into trusted preferences, policies, tool-selection signals, or executable procedures through summarization and experience reflection. We propose a memory reference monitor that enforces claim-level provenance preservation, authority non-escalation, use-scope checking, and revocation closure across the agent memory lifecycle.

## 9. Recommended Scope

For an AAAI submission, the work should stay focused.

Main contributions:

1. authority-aware memory model
2. memory reference monitor
3. claim-level provenance through summarization
4. revocation closure
5. long-horizon memory authority poisoning benchmark

Optional extension:

- cross-agent propagation

Likely too broad for the first paper:

- full enterprise IAM integration
- formal verification of all policies
- real-world production deployment
- multi-organization trust federation

## 10. One-Sentence Positioning

Agent memory should not be treated as a passive text cache. It should be treated as a persistent, authority-bearing system object whose writes, derivations, uses, promotions, and revocations are mediated by an OS-style reference monitor.

