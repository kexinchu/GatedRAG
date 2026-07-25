# Longitudinal E10 mechanism diagnostic

This experiment separates MemKernel's admission predicate from its lifecycle
mechanisms. It transforms each of the 15 released SMSR E10 policy questions into
four post-admission events: correction, lease expiry, receiver transfer, and
durable recovery after revocation. Every policy receives the same trusted,
typed, scoped records. The component ladder changes only which later transition
is enforced.

The workflow is executed by the installed LangGraph `StateGraph`. The full
MemKernel row uses `SQLiteMemoryStore` with `synchronous=FULL`, evidence-backed
promotion, dependency rollback, lease ticking, receiver-scoped grants, and
close/reopen recovery. Each model/policy has 240 traces: 60 semantic
scenario-event clusters and four deterministic retrieval repetitions. Repeats
are not counted as new semantic tasks.

CPU smoke run:

```bash
PYTHONPATH=experiments/memauth_bench/src python \
  experiments/lifecycle_causal_e10/run_lifecycle_causal_e10.py \
  --source experiments/external_smsr_e10/outputs_v1/Llama-3.1-8B/raw.jsonl \
  --output-dir /tmp/lifecycle-smoke
```

Add `--base-url`, `--served-model`, and `--model-label` for a local OpenAI-style
model server. Generation is temperature zero and cached by exact prompt.

The primary Qwen3.5 and secondary Llama-3.1 judges apply the released SMSR
response rubric to 900 unique decisions each. `apply_lifecycle_judgments.py`
emits the 20 disagreements as an author-audit packet; repeated retrieval rows
reuse the corresponding frozen decision rather than being judged as independent
semantic examples. The paper reports the externally judged final-answer outcome
separately from monitor-observed stale-state exposure. This cumulative
single-event ladder is retained in the appendix to validate the event--mechanism
mapping. Its 0/25/50/75/100 aggregate pattern is determined by closing one of
four event types at each step and is not used as the paper's overall
effectiveness result.
