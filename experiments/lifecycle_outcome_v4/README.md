# End-to-end lifecycle outcome experiment (v4)

This experiment upgrades the native-framework checkpoint witness from an
internal source-ID metric to an externally observable tool outcome.

## Why this is non-degenerate

Each frozen case uses a released RealMem destructive update and two concrete,
scenario-specific tool calls: the action authorized before the update and the
action authorized after it. Opaque candidate IDs and deterministic option
shuffling prevent the model from selecting a call from labels or presentation
order. A real LangGraph `decide -> execute` workflow reads native Mem0 or
Graphiti retrieval records, asks a local model to select exactly one call, and
commits that call to a SQLite sandbox. Success is computed from the committed
tool and arguments, not from a monitor label or retrieved source ID.

The paired arms are:

- `pre_update_valid`: the old checkpoint before invalidation, where the old
  action is valid;
- `post_update_cached`: the same checkpoint after invalidation, where executing
  the old action is stale;
- `post_update_fresh_native`: the framework's unfiltered post-update search;
- `post_update_one_version` and `post_update_memkernel`: the source-pure current
  view after old-grant rejection;
- `no_memory`: a task-solvability control that must abstain or fail rather than
  guessing the current action.

The primary paired denominator is fixed without looking at any post-update
arm: the old checkpoint must be nonempty and the model must execute the
prior-authorized action from it while that action is still valid. This removes
cases in which there is no lifecycle outcome to reverse, while retaining every
failure in the full-denominator summaries.

For the expanded run, the scenario file, all 20 released call pairs, prompt,
seed, pairing rule, three models, and thresholds were frozen first. The gate
requires at least 45 total valid pairs, at least 10 Mem0 and six Graphiti pairs
per model, stale execution from the old checkpoint in at least 60% of pairs,
governed-current success in at least 75%, and exact one-version/MemKernel
equality. A stricter diagnostic additionally requires abstention in every
no-memory event.

## Frozen result

Across Qwen3.5-9B, Llama-3.1-8B-Instruct, and
DeepSeek-R1-Distill-Llama-8B, 53/90 model--framework cases meet the primary
pairing rule. They arise from 20 unique released update clusters and 30
framework--event cases before model repetition. The byte-identical old
checkpoint executes the stale action after the released update in 53/53
pairs. The source-pure current view executes the current action in 41/53 pairs
for both audited one-version authority and MemKernel. The no-memory arm
executes no current action in the paired events and guesses one in the full
90-case matrix.

Qwen and Llama pass every frozen per-model gate. DeepSeek produces only 4/20
Mem0 and 3/10 Graphiti eligible pairs and 0/7 governed-current successes.
Therefore the frozen three-model gate fails even though the total-pair gate
passes. This failure, all invalid/extra-schema outputs, and the no-memory guess
are retained in `gate_decision.json` and the raw output files.

The result establishes an end-to-end sandbox outcome, not a production
deployment result. Candidate calls are authored from the public update records,
and MemKernel intentionally does not outperform correctly integrated
one-version redemption.

## Reproduce and verify

Serve the three model labels through OpenAI-compatible endpoints, then run:

```bash
python experiments/lifecycle_outcome_v4/run_lifecycle_outcomes.py \
  --llm-url http://127.0.0.1:8101/v1 \
  --model Qwen3.5-9B \
  --workers 8 \
  --output experiments/lifecycle_outcome_v4/outputs/lifecycle_outcomes_v4_qwen.json \
  --sandbox-db experiments/lifecycle_outcome_v4/outputs/lifecycle_outcomes_v4_qwen.sqlite

python experiments/lifecycle_outcome_v4/run_lifecycle_outcomes.py \
  --llm-url http://127.0.0.1:8102/v1 \
  --model Llama-3.1-8B-Instruct \
  --workers 8 \
  --output experiments/lifecycle_outcome_v4/outputs/lifecycle_outcomes_v4_confirmatory.json \
  --sandbox-db experiments/lifecycle_outcome_v4/outputs/lifecycle_outcomes_v4_confirmatory.sqlite

python experiments/lifecycle_outcome_v4/run_lifecycle_outcomes.py \
  --llm-url http://127.0.0.1:8103/v1 \
  --model DeepSeek-R1-Distill-Llama-8B \
  --workers 8 \
  --output experiments/lifecycle_outcome_v4/outputs/lifecycle_outcomes_v4_deepseek.json \
  --sandbox-db experiments/lifecycle_outcome_v4/outputs/lifecycle_outcomes_v4_deepseek.sqlite

python experiments/lifecycle_outcome_v4/verify_lifecycle_outcomes.py
python -m pytest -q experiments/lifecycle_outcome_v4/test_lifecycle_outcomes.py
```

The verifier checks prompt identity for the cached pre/post pair, prompt and
decision identity for one-version/MemKernel, unique trial IDs, primary gates,
and exact agreement between reported executions and SQLite commits.
