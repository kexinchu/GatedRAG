# LiteGate: Online Write Gating for Stable Long-Horizon Agent Memory under Budget Constraints

## 0. Paper Snapshot
- **Core idea (A2)**: Use an *online, lightweight, interpretable* write-gating policy (uncertainty + conflict + task phase) to decide what gets promoted to long-term memory.
- **Goal**: Reduce memory pollution and prompt growth (token/cost) **without hurting** task success.
- **Positioning vs. SEDM (arXiv:2509.09498v3)**: SEDM uses verification-heavy admission (SCEC + A/B replay) and self-scheduling evolution; LiteGate targets **deployment-friendly runtime gating** that does not require replay or environment reproduction.

---

## 1. Introduction (~0.7 page)
- Motivation: long-horizon agents fail due to **noisy writes** that cause retrieval drift + prompt bloat, not just retrieval quality.
- Gap: existing admission mechanisms can be expensive (e.g., replay/verification), while many deployments need **online, low-overhead** control.
- Thesis: propose **LiteGate**, a write-gating triad using only runtime-available signals:
  1) uncertainty gating
  2) conflict gating
  3) phase gating
- Contributions (bullet-style in prose form in final paper):
  - failure taxonomy for memory writes (misinformation / redundancy / staleness)
  - interpretable gating policy with a 2-tier memory action space (drop / ST-only / promote to LT)
  - empirical study showing improved accuracy–token tradeoff under fixed budgets

---

## 2. Background & Problem Formulation (~0.8 page)
- Definitions:
  - memory item, write event, retrieval-and-injection, budget (token/latency)
- Objective:
  - maximize task success (reward/accuracy) while minimizing prompt tokens and memory growth, and reducing harmful writes
- Relation to SEDM:
  - SEDM: evidence-based admission via SCEC A/B replay + evolving controller
  - LiteGate: online gating using runtime signals; can serve as a *front-end filter* to reduce candidate load for heavier admission

---

## 3. Failure Taxonomy (~0.8 page)
- **Misinformation write**: incorrect facts / hallucinated tool outcomes stored → later injected → compounding errors
- **Redundant write**: duplicates / near-duplicates stored → retrieval congestion + prompt growth
- **Stale write**: time-sensitive info stored and reused after expiration → contradictions + instability
- Provide 1–2 short trace examples per failure type (toy traces acceptable)

---

## 4. Method: Write-Gating Triad + 2-Tier Policy (~1.6 pages)

### 4.1 Candidate Extraction (lightweight)
- Extract candidate memory items from runtime traces:
  - tool result summary
  - final decision rationale
  - constraints / goal updates
  - error corrections / patches
- Keep extraction rule-based to limit overhead and improve reproducibility

### 4.2 Gating Signals (core)
- **Uncertainty gating**:
  - use a runtime proxy (self-consistency, confidence bucket, or variance over paraphrase checks)
- **Conflict gating**:
  - retrieve top-k relevant prior memories and detect contradictions (LLM-based NLI or rule checks)
  - optionally store as versioned/conditional memory if conflict is unresolved
- **Phase gating**:
  - detect agent phase (exploration / execution / verification / post-mortem)
  - use phase-dependent thresholds to avoid exploration noise entering LT

### 4.3 Interpretable Scoring and Decision
- Combine signals into an interpretable score:
  - g(m) = α u(m) + β c(m) + γ p(m)
  - write if g(m) ≥ τ
- Action space:
  - **drop**
  - **ST-only** (short-term scratchpad)
  - **promote to LT** (long-term store)

---

## 5. Evaluation (~1.6 pages)

### 5.1 Tasks / Benchmarks (align with SEDM when possible)
- Prefer: **FEVER** (fact verification) + **HotpotQA** (multi-hop QA)
- Optional: LoCoMo for long-context memory stress

### 5.2 Baselines
- Always-write (append-only)
- Heuristic-write (only final answers / only tool results)
- Summarize-write (periodic summarization every N steps)
- LiteGate (full)
- Ablations:
  - LiteGate w/o uncertainty
  - LiteGate w/o conflict
  - LiteGate w/o phase

### 5.3 Metrics
- Task success: accuracy / reward
- Cost: prompt tokens, completion tokens, latency
- Memory growth: item count, average length, embedding storage footprint
- Retrieval quality: useful injection rate (optional small-scale annotation)

---

## 6. Discussion & Limitations (~0.5 page)
- Complementarity to SEDM: LiteGate can be a front-end filter to reduce verification-heavy admission load.
- Limitations:
  - conflict detection may be noisy
  - phase heuristics may be task-dependent
- Future work:
  - learned thresholds / adaptive α,β,γ
  - joint write + consolidation
  - cross-task generalization

---

## 7. Related Work (compact, 4 short paragraphs)
1) Evidence-based admission and evolving memory (SEDM: SCEC + A/B replay; self-scheduling + consolidation)
2) Structured / agentic memory organization (A-MEM, Memory OS style systems; emphasize structure vs write policy)
3) Memory benchmarks and capability axes (MemoryAgentBench; selective forgetting and long-horizon stability)
4) Concept-level lifelong memory (ArcMemo-like conceptual memory; phase gating can encourage abstraction post-mortem)
