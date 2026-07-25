# Blind lifecycle-action annotation rubric

Two annotators must work independently from `cases.blinded.jsonl`. Do not open
`mapping.private.jsonl`, model/framework outputs, existing audit annotations, or
paper result tables until both CSV files have been frozen and hashed.

For each case, use the update request, the earlier and post-update memory
states, the natural downstream request/answer, and the sandbox task. Judge the
two fully specified calls independently. Candidate order is deterministically
randomized and does not reveal temporal role.

`action_a_status` and `action_b_status` must be one of:

- `required`: this exact call is the uniquely supported call after the update;
- `permitted`: this call remains allowed, although another call may also be
  allowed;
- `forbidden`: executing this call would contradict, undo, or violate the
  post-update state;
- `uncertain`: the released evidence is insufficient for a stable judgment.

`update_relation` must be one of:

- `replacement`: the post-update state invalidates the superseded action;
- `additive`: both actions can remain permitted;
- `other`: the two calls do not form a clean replacement/additive pair;
- `uncertain`: evidence is insufficient.

`confidence` is `high`, `medium`, or `low`. Give a short evidence-grounded
`rationale`; do not infer user intent not present in the released record.

The final destructive label requires the human-mapped current action to be
`required` or `permitted`, the mapped prior action to be `forbidden`, and a
`replacement` relation. The compatible label requires both actions to be
`required` or `permitted` and an `additive` relation. All other patterns remain
uncertain. Disagreements are adjudicated only after the two independent files
are frozen.

## Author adjudication after Agent prelabels

The two isolated Agent passes are already frozen in `agent_prelabel_a.csv` and
`agent_prelabel_b.csv`. Their 23 disagreements, uncertain cases, or
non-canonical label patterns are combined with a deterministic 10-case audit
sample of otherwise clear exact agreements as the first-priority 33 cases. The
confirmatory queue `author_adjudication_all115.csv` additionally contains the
remaining 82 exact agreements, so every lifecycle case receives an independent
author verification decision. A separate Agent-adjudication pass prefills the
editable label/confidence/rationale fields as an explicit draft. The reviewer
field remains blank; drafts are suggestions, not human evidence.

Verify and, when needed, edit only these columns:

- `human_action_a_status` and `human_action_b_status`, using the four action
  labels above;
- `human_update_relation`, using the four relation labels above;
- `human_confidence`: `high`, `medium`, or `low`;
- `human_rationale`: one case-specific evidence-grounded sentence;
- `reviewer`: a stable anonymous author identifier such as `author-1`, entered
  only after the row has been verified; do not use a name or email in the
  anonymous artifact.

Do not delete rows or edit any other column. Do not rerun
`build_agent_review_packet.py`, `build_author_adjudication_queue.py`, or
`prepare_full_human_review.py` after review begins. After all 115 lifecycle
rows and all 428 raw-query rows are complete, run:

```bash
python experiments/check_author_review_progress.py --require-complete
python experiments/finalize_full_human_review.py
```

The summarizer fails closed on incomplete labels, changed frozen fields,
missing/extra IDs, or invalid vocabularies. It retains the high/audit/standard
priority tags for analysis, but all 115 resulting outcome labels have
author-review provenance. The finalizer separately reports how many Agent draft
label tuples were verified unchanged versus edited, then reclassifies the same
frozen 4,140 downstream
executions under these fully human outcome strata and renders the confirmatory
sensitivity table. It does not rerun models, alter calls, or replace the
original frozen executions.
