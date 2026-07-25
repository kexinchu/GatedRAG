# Raw-query persistent lifecycle outcome matrix

This experiment is the non-degenerate lifecycle mechanism study used in the
paper. It starts from all 115 RealMemBench Dynamic Updating events that have a
released downstream query. Each event is evaluated through both native
framework exports (Mem0 2.0.12 and Graphiti 0.29.2) and three local subject
models.

## What is held fixed

- The request is the released raw downstream `query`. The generator does not
  copy `gold_answer` into its output or use it in a prompt.
- One eight-tool registry and its exact argument schemas are frozen globally.
  It is independent of the event, framework, answer, and model output.
- For each model--framework--event case, the model receives the same request
  with prior native memory, current native memory, and no memory. Empty native
  retrieval remains empty. Malformed JSON, abstentions, empty memory, and
  registry-invalid calls are retained in the denominators and are not promoted
  into mechanism trials.
- Models and frameworks are repeated observations within 115 events, which are
  nested in 10 personas. Mechanism rows are deterministic property checks, not
  independent semantic samples; the aggregate therefore reports counts rather
  than Wilson intervals or paired-test p-values.

The stored model outputs are in `outputs/*_calls.jsonl`. Each row contains the
raw request, prior/current retrieved text, raw responses, parsed calls, parse
errors, registry decisions, and a prompt SHA-256. It intentionally contains no
gold answer.

## Actual lifecycle experiment

Every nonempty, schema-valid prior call is crossed with five persisted
authority-policy transitions:

1. promotion-evidence revocation;
2. lease expiry;
3. receiver transfer;
4. ActionContract revocation; and
5. a version-only ActionContract update whose canonical policy digest remains
   unchanged.

This crossing is a controlled mechanism factorial. It does not claim that each
released natural-language update semantically represents all five transition
types; it tests the monitor's behavior when the same naturally generated call
is subjected to each concrete persisted state change.

A sixth, event-grounded transition is added only when the frozen case has
nonempty native current memory different from its prior bytes. It re-promotes
the same memory ID with those actual current bytes and fresh validation
evidence. This yields 381 native byte-different prior--current replacements; the 28 eligible-prior
cases with empty current retrieval remain visible and receive no fabricated
successor.

Each branch first creates and promotes a real memory, persists validation
evidence, installs a per-support ActionContract, and snapshots live authority.
It then executes the selected transition through the durable store and proves
that the old authority is invalid before attempting an effect. Six policy
paths are compared:

- `direct_bypass`: a cached call bypasses memory and policy revalidation;
- `action_only_pdp`: the call is checked only against the fixed tool registry;
- `one_version_context`: current memory state is revalidated, but the
  ActionContract is not;
- `seal_only_contract`: policy was acceptable before the transition but is
  not revalidated at use;
- `support_aware_pdp`: an independently composed current-memory and
  per-support-policy guard; and
- `memkernel`: the sealed exact-action permit is dispatched through the
  durable, single-use ActionContract path.

The first five rows are controls, not claimed reproductions of named systems.
All branches share one WAL/NORMAL SQLite database; WAL/FULL crash durability is
evaluated by the separate crash matrix. Successful sandbox effects are written
to `lifecycle_effects` in that same database. When both prior and current calls
are eligible, the stale MemKernel attempt is paired with a fresh current
memory, policy, permit, and committed effect for each intervention. Thus zero
stale effects cannot be obtained by a reject-everything implementation.

## Reproduce and verify

Generate one model file against an OpenAI-compatible local endpoint:

```bash
python experiments/open_lifecycle_outcome_v2/generate_natural_calls.py \
  --llm-url http://127.0.0.1:8000/v1 \
  --model MODEL_ID \
  --output experiments/open_lifecycle_outcome_v2/outputs/model_calls.jsonl
```

Replay the frozen calls:

```bash
python experiments/open_lifecycle_outcome_v2/run_persistent_lifecycle_matrix.py \
  --calls experiments/open_lifecycle_outcome_v2/outputs/qwen_calls.jsonl \
          experiments/open_lifecycle_outcome_v2/outputs/llama_calls.jsonl \
          experiments/open_lifecycle_outcome_v2/outputs/deepseek_calls.jsonl \
  --output experiments/open_lifecycle_outcome_v2/outputs/traces.jsonl \
  --database experiments/open_lifecycle_outcome_v2/outputs/lifecycle.sqlite

python experiments/open_lifecycle_outcome_v2/aggregate_results.py \
  --calls experiments/open_lifecycle_outcome_v2/outputs/qwen_calls.jsonl \
          experiments/open_lifecycle_outcome_v2/outputs/llama_calls.jsonl \
          experiments/open_lifecycle_outcome_v2/outputs/deepseek_calls.jsonl \
  --traces experiments/open_lifecycle_outcome_v2/outputs/traces.jsonl \
  --output experiments/open_lifecycle_outcome_v2/outputs/aggregate.json

python experiments/open_lifecycle_outcome_v2/render_transition_table.py \
  --aggregate experiments/open_lifecycle_outcome_v2/outputs/aggregate.json \
  --output papers/tables/open_tool_transition_breakdown.tex

python experiments/open_lifecycle_outcome_v2/render_eligibility_table.py \
  --aggregate experiments/open_lifecycle_outcome_v2/outputs/aggregate.json \
  --output papers/tables/open_tool_eligibility.tex

python experiments/open_lifecycle_outcome_v2/verify_results.py \
  --calls experiments/open_lifecycle_outcome_v2/outputs/qwen_calls.jsonl \
          experiments/open_lifecycle_outcome_v2/outputs/llama_calls.jsonl \
          experiments/open_lifecycle_outcome_v2/outputs/deepseek_calls.jsonl \
  --traces experiments/open_lifecycle_outcome_v2/outputs/traces.jsonl \
  --database experiments/open_lifecycle_outcome_v2/outputs/lifecycle.sqlite \
  --framework-input experiments/lifecycle_outcome_v5/outputs/framework_all115.jsonl \
  --aggregate experiments/open_lifecycle_outcome_v2/outputs/aggregate.json
```

The rendered tables expose both denominator formation by model/backend and
every intervention separately rather than only pooled policy totals. The
verifier reconstructs every prompt hash from the released query and fixed
registry, checks the absence of gold answers, verifies each transition-specific
state change, recomputes the expected policy matrix, matches every executed
trace to a persisted sandbox effect, and checks the transaction log.

This is a lifecycle authorization/effect experiment. A call that differs from
the no-memory call is only *mechanically memory-sensitive*; that comparison is
not a human judgment of semantic correctness or utility.
