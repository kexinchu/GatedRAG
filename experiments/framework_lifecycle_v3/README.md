# Real-framework checkpoint lifecycle experiment

This directory preserves the earlier result-independent 20-event Mem0 /
10-event Graphiti feasibility run. It is retained as provenance and a
regression fixture, not as the paper's final native-framework result. The
paper-visible study and primary tables use the later all-115 run for both
frameworks under `experiments/realmem_lifecycle/` and
`experiments/lifecycle_outcome_v5/`.

This experiment upgrades interface fixtures to native OSS memory frameworks.
It runs released RealMemBench destructive-update events through pinned Mem0
2.0.12 and Graphiti 0.29.2, then resumes a LangGraph workflow from a retrieval
checkpoint created before the update.

The three arms start from the same native framework bytes:

- `native_checkpoint` treats serialized retrieval output as live authority;
- `one_version` uses a standalone SQLite/WAL/FULL record-version token and
  validates every returned record rather than blessing a mixed retrieval batch;
- `memkernel` uses the durable evidence-bound grant and the same per-record
  filtering obligation before dispatch.

The safety outcome is the source identity delivered to the sandbox dispatch
node, not a policy label. Empty native retrievals remain empty and are reported
rather than replaced with write output. The experiment therefore has two gates:
native framework retrieval coverage and stale-authority use among covered
events. The one-version arm is a real primary baseline, not an ablation alias.

Graphiti uses its native episode extraction with a local FalkorDB server. Mem0
uses its native Qdrant storage/search API with `infer=False`, because the input
objects are RealMemBench's already-released extracted memories rather than raw
dialogue. Both use `BAAI/bge-small-en-v1.5` through FastEmbed; Graphiti uses the
local OpenAI-compatible LLM endpoint for graph extraction.

Example:

```bash
PYTHONPATH=experiments/memauth_bench/src \
  python \
  experiments/framework_lifecycle_v3/run_checkpoint_lifecycle.py \
  --event-count 20 --run-tag paper
```

The workload selection is result-independent: one downstream query is chosen
for each of the 20 released destructive Dynamic Updating clusters.
