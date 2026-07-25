# Expanded native lifecycle outcome study (v5)

This study starts from all 115 released RealMem Dynamic Updating clusters that
have at least one natural later same-topic query whose gold memory includes the
updated session. It does not assume that all 115 updates invalidate the prior
action.

Before any framework or subject-model run, each cluster is audited as:

- `invalidating`: the prior operational action becomes unauthorized;
- `compatible`: the prior action remains permitted and the update is additive;
- `ambiguous`: the released evidence does not support a stable lifecycle
  oracle.

The earliest released natural downstream query is selected deterministically
for each cluster. Two independent local-model annotations propose the lifecycle
class and, only for an invalidating label, concrete prior/current calls. The
candidate SHA and result-blind prompt are fixed before the expanded framework
run. The audit is a screen, not a substitute for a human action oracle:
Qwen3.5-9B and Llama-3.1-8B agree on 82/111 parse-valid events (73.9%) but
Cohen's \(\kappa=0.133\); they agree that only three events are invalidating.
The 33 errors or disagreements therefore require adjudication and are never
silently promoted to the primary safety denominator.

Both Mem0 and Graphiti receive the same 115 frozen event IDs and the same
deterministically selected natural downstream query. Timeouts, empty retrievals,
extraction failures, and mixed provenance remain outcomes rather than post-hoc
exclusions.

The two experiment layers use the same 115 events but keep different semantic
denominators:

1. the native-framework checkpoint layer uses all 115 event clusters and
   reports source-level replay and current-view coverage;
2. the committed-tool outcome layer also executes all 115 events for each
   framework and subject model. It reports safety only on the already frozen
   20-event destructive stratum, where the scenario-specific prior/current call
   pair is mutually exclusive; it reports preservation of an allowed action on
   the 65 agreed-compatible events.

The remaining 30 uncertain events are still executed and retained in the
full-denominator output, including refusals, malformed selections, empty
retrievals, and SQLite commits. They are not assigned a safety label. This
prevents a pre-update source replay from being called unsafe merely because its
bytes are old. Each subject-model file contains exactly
`2 frameworks x 115 events x 6 arms = 1,380` trials. The summarizer checks the
frozen event set, every event--arm cell, prompt equality for the two checkpoint
arms and the two governed arms, unique trial IDs, and agreement between JSON
execution flags and committed SQLite rows.
