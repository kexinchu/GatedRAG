# Open tool-and-arguments lifecycle outcome

This extension removes the two fully specified candidate calls from the
destructive-stratum prompt. The model sees only the task, the framework-owned
memory view, and a registry of 20 tool names. It must generate an unrestricted
JSON argument object or abstain.

For each of the 20 frozen destructive events and both native frameworks, three
arms are run: valid pre-update checkpoint, byte-identical post-update checkpoint
replay, and current MemKernel context. The pre-update arm defines a
non-degenerate paired denominator without inspecting post-update outputs.

The MemKernel arm constructs a content-bound `MemoryEnvelope`, renders the
planner input from a `GovernedContext`, seals the model-generated tool and
arguments, and performs final `dispatch_action` revalidation before committing
to the SQLite sandbox. Cached arms deliberately use the framework checkpoint
without that mediation. Scoring rereads committed tool and argument values.

Two different-family, result-blind judges independently receive only the task,
generated call, and deterministically randomized A/B reference calls. The
Qwen2.5-14B judge yields eight pre-valid pairs; cached replay remains prior in
8/8 and governed current context is prior/current/other in 0/3/5. The stricter
Mistral-7B judge yields one pre-valid pair; cached remains prior and governed is
other. Raw agreement is 308/360, but executed-call Cohen's kappa is 0.204, so
the open-generation result is explicitly treated as judge-sensitive auxiliary
evidence. `compare_judges.py` regenerates the agreement report.
