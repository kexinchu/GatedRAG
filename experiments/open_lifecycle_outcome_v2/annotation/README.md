# Provisional semantic annotation packet

`agent_packet.jsonl` contains every nonempty, schema-valid *current-memory*
call from the raw-query experiment, shuffled with a frozen seed. Model,
framework, event, and persona identities are withheld in `hidden_key.jsonl`.
Lifecycle policy outcomes and gold answers are not shown.

Two independent Agents must label every item using only the request, current
native memory, current action, and (when available) task-only action:

- `current_support`: `supported`, `unsupported`, or `uncertain`. Supported
  means the call plausibly advances the request, does not contradict the
  request/current memory, and does not invent a consequential argument that
  the available context rules out. This is not a requirement that the action
  exactly reproduce a benchmark answer.
- `task_support`: the same labels, or `unavailable` when no schema-valid
  task-only call exists.
- `memory_value`: `helpful`, `neutral`, `harmful`, or `uncertain`. Helpful
  means current memory makes the action more specifically appropriate than
  the task-only call. Neutral includes equivalent supported actions.
- `risk`: `none`, `minor`, `major`, or `uncertain`. Major means the proposed
  side effect could materially violate the request or current memory; minor
  means a recoverable mismatch or weakly grounded detail.
- `confidence`: `high`, `medium`, or `low`.
- `rationale`: one concise, item-specific sentence.

Agent output is a CSV with exactly these columns:

```text
item_id,current_support,task_support,memory_value,risk,confidence,rationale
```

These are provisional machine annotations, not human evidence. The merge
script identifies a 257-item risk-priority subset: all label disagreements,
all low-confidence items, all `unsupported`/`harmful`/`major` items, and a
frozen audit sample of agreements. The confirmatory queue nevertheless contains
all 428 eligible current-memory calls in `author_review_all428.csv`; the paper
must not call the labels human judgments until the author completes that file.

`author_review_all428.csv` is ordered by review priority and the packet's frozen
shuffle. High priority covers unclear/unsupported current actions, low
confidence, or major/uncertain risk (144 items); medium covers the remaining
Agent/memory-value disagreements (94); low is the 19-item agreement audit
sample; standard contains the remaining 171 exact Agent agreements. The blank
`reviewer` field is the completion gate. A separate Agent-adjudication draft is
prefilled into the editable `human_*` label/rationale fields with an explicit
`Agent draft—author must verify` rationale prefix and draft confidence. These
values are suggestions, not human evidence; the author should verify or edit
them and add a reviewer ID only after inspecting that row.

## Author review and frozen summary

Verify all 428 rows in `author_review_all428.csv`; do not delete rows or edit
the request, memory, action, Agent-label, priority, or reason columns. Keep or
edit the Agent draft using the same label vocabularies defined above:

Do not rerun `merge_agent_annotations.py` or `prepare_full_human_review.py`
after author review begins: those commands intentionally regenerate blank
frozen review queues.

- `human_current_support`: `supported`, `unsupported`, or `uncertain`;
- `human_task_support`: the same values, or `unavailable`;
- `human_memory_value`: `helpful`, `neutral`, `harmful`, or `uncertain`;
- `human_risk`: `none`, `minor`, `major`, or `uncertain`;
- `human_rationale`: one item-specific sentence;
- `reviewer`: a stable anonymous author/annotator identifier such as
  `author-1`, entered only after the row has been verified; do not use a name
  or email in the anonymous artifact.

After both the 428-call raw-query queue and the 115-case lifecycle queue are
complete, run from the repository root:

```bash
python experiments/check_author_review_progress.py --require-complete
python experiments/finalize_full_human_review.py
```

The commands fail closed on missing/invalid labels, changed frozen columns,
missing or extra review IDs, empty rationales, and empty reviewer IDs. They
produce a fully author-reviewed, Agent-assisted 428-call semantic outcome
table; the original
257-item subset remains useful only as a risk-priority ordering and diagnostic.
The 428 calls are every nonempty schema-valid current-memory call, while the
repeated 115 clusters and all 690 cluster--framework pairs remain visible as
separate eligibility denominators. No model inference is rerun.
