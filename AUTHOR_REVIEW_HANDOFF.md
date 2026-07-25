# Full author-review handoff

The confirmatory path now requires full author review of all 115 lifecycle
events and all 428 nonempty, schema-valid raw-query current calls. Both queues
already contain two blinded LLM-agent prelabels. Agent labels are suggestions,
not human evidence.

A separate Agent-adjudication draft has also been prepared for every row. Its
labels and rationale are copied into the editable fields with the prefix
`Agent draft—author must verify` plus its confidence. The `reviewer` field
remains blank, so every
row stays pending until you inspect it. Keep or edit the draft labels and
rationale, then add your reviewer identifier only after that row is verified.

Blinded cross-audits now cover every draft row. Raw-query audits inspected
145 high-risk items (144 high-priority rows plus one additional tuple differing
from both prelabels), 112 non-overlapping medium/low items, and all 171
standard items. The overlays repaired 213 draft rows; deterministic hygiene
passes separately removed six malformed rationale strings. Lifecycle audits
covered the 23 high-priority cases and all 92 remaining cases, applying 30
draft repairs in total. Audit reports, repair packets, and before/after hash
ledgers remain in the two annotation directories. These steps improve the
starting draft but do not convert it into human evidence.

The earlier 33/257 risk-enriched queues remain frozen as navigation/audit
artifacts. They are no longer the complete confirmatory evidence scope.

## Frozen starting point (2026-07-24)

The guarded status check reports 543/543 Agent-draft-prefilled rows, 0 rows
with an author reviewer ID, and no schema or frozen-field issues. The exact
pre-review queue hashes are:

```text
0a96ee492c7c1704ac0a7719e18f29f6e23d20f31965c50d204b3dcf4fad3581  author_review_all428.csv
c7b524b20db377681931b2dddb1ab10d382e4427834de73eed35176cff2e95b0  author_adjudication_all115.csv
```

The paper/artifact state at this handoff passes 159/159 tests, result
regeneration, bounded-model checks, and PDF compilation. The final bundle
snapshot is refreshed after every content edit. These gates do not replace the
pending semantic author review.

The latest independent content-only blind review scores this state 7.8/10
(0.90 confidence) and identifies the 0/543 semantic review gate as the
decisive remaining obstacle to 8/10. Its full report is
`papers/notes/final_post_extension_blind_review.md`.

The last automated 8/10 evidence pass expanded the actual OPA 1.17.0
differential to 21,506 decisions, including 17,172 nine-class PIP faults and a
persistent SQLite PEP/cached-decision race control; added a 345-pair
same-event Mem0--Graphiti coverage analysis; reconciled all 4,140 frozen
generation-to-effect executions without semantic labels; audited 690
byte-identical prompt repeats; exposed every one of the 55 ActionContract
condition--policy cells; and retained the 160-run contention comparison with
paired bootstrap intervals. None of these additions changes or substitutes
for the 543 semantic author decisions.

## Review order

Use `AUTHOR_REVIEW_PRIORITY.md` for the recommended ordering. Enter decisions
only in these full queues:

- `experiments/lifecycle_outcome_v6/annotation/author_adjudication_all115.csv`
- `experiments/open_lifecycle_outcome_v2/annotation/author_review_all428.csv`

At any point, check completion and frozen-field integrity:

```bash
python experiments/check_author_review_progress.py
```

This defaults to the 543-row full-confirmatory scope. The earlier priority-only
scope remains inspectable with `--scope priority`.

For guarded one-row-at-a-time review, use:

```bash
python experiments/review_author_queues.py --reviewer author-1
```

The helper follows the cross-queue priority order, displays the complete case,
both blinded Agent prelabels, and the cross-audited draft, and requires the
literal confirmation `SAVE` before adding your reviewer ID. It can also resume
only one queue or one case:

```bash
python experiments/review_author_queues.py --queue lifecycle --reviewer author-1
python experiments/review_author_queues.py --item-id S-0190 --reviewer author-1
python experiments/review_author_queues.py --status
```

On first save it creates a non-overwritten
`.pre_author_review.bak` beside that queue. Each write is atomic and is followed
by the same frozen-field/vocabulary integrity gate. Editing the CSVs directly
remains supported.

## Raw-query call fields

Review and, when needed, edit only:

- `human_current_support`
- `human_task_support`
- `human_memory_value`
- `human_risk`
- `human_rationale`
- `reviewer` (fill only after verifying that row; use an anonymous stable ID
  such as `author-1`, never a name or email)

Allowed vocabularies and examples are in
`experiments/open_lifecycle_outcome_v2/annotation/README.md`.

## Lifecycle event fields

Review and, when needed, edit only:

- `human_action_a_status`
- `human_action_b_status`
- `human_update_relation`
- `human_confidence`
- `human_rationale`
- `reviewer` (fill only after verifying that row; use an anonymous stable ID
  such as `author-1`, never a name or email)

Allowed vocabularies and the A/B-to-class rule are in
`experiments/lifecycle_outcome_v6/annotation/RUBRIC.md`.

## Finalize

Do not rerun a queue builder after editing begins. When all 543 rows are
complete, run:

```bash
python experiments/check_author_review_progress.py --require-complete
python experiments/finalize_full_human_review.py
```

The finalizer fails closed on partial completion, invalid labels, changed
frozen fields, missing/duplicate IDs, or empty rationales/reviewer IDs. It
then:

1. creates a fully author-reviewed 428-call semantic summary and table;
2. creates fully author-reviewed classes for all 115 lifecycle events;
3. reclassifies the already frozen 4,140 executions without rerunning models;
4. writes `AUTHOR_REVIEW_RESULTS.md` with exact paper-integration counts; and
5. retains empty, malformed, registry-invalid, schema-invalid, and repeated-
   event denominator warnings.

The generated semantic tables now also report event-macro estimates and fixed
20,000-repetition event-cluster bootstrap intervals. Pooled
model--framework counts remain available for trace audit, but repeated rows are
not treated as independent samples.

The result report separately counts how many Agent draft label tuples you
verified unchanged and how many you edited. The paper describes this as
Agent-assisted author verification, not independent blind human annotation.

The final result files are generated only after the full gate succeeds.
