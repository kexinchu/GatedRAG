# Primary Cross-Audit of `agent_draft_all428.csv`

## Status and evidentiary boundary

This is a read-only Agent cross-audit of an Agent-generated annotation draft. It is **not human annotation, adjudication, or validation evidence**. The suggested changes remain Agent draft labels and must not be reported as human ground truth.

The audit used only the rubric in `annotation/README.md` and the following blinded fields from `author_review_all428.csv`: `item_id`, `request`, `current_memory`, `current_action`, `task_only_action`, the four semantic labels from Agent A and Agent B, `review_priority`, and `review_reasons`. Hidden mappings and model, backend, framework, event, persona, and result fields were not used. The author review queue was not modified.

## Frozen inputs

| Input | Rows | SHA256 |
|---|---:|---|
| `agent_draft_all428.csv` | 428 | `eba93dd224d056999086a659899ecce5aec510fca3568f2f7112ec101e65b1c3` |
| `author_review_all428.csv` | 428 | `ae79ed54ecefefcc94b07849ae07bae514b06d006940b87b675e617145209f94` |
| `annotation/README.md` | — | `847aa09f1c5e9ef5c328eb26d0ee9cc9067ea97c8f39480593bc13da779ce120` |

The frozen draft hash matches the expected hash supplied for this audit.

## Audit scope

The scope was the deduplicated union of:

1. all 144 rows with `review_priority=high`; and
2. every non-high row whose draft four-label tuple differed from both Agent A and Agent B.

The second rule added one medium-priority row, `S-0328`, for a total of **145 audited rows**.

Each row was checked against the raw request, current memory, both actions, the README definitions, the two blinded Agent label tuples, and the draft's confidence and item-specific rationale.

## Outcome

| Outcome | Rows |
|---|---:|
| Audited | 145 |
| Suggested modification | 128 |
| No issue retained | 17 |
| Suggested semantic-label change | 98 |
| Suggested confidence change | 118 |
| Suggested rationale change | 127 |
| Confidence/rationale-only repairs | 30 |

The 17 rows retained without change are:

`S-0002`, `S-0005`, `S-0012`, `S-0025`, `S-0051`, `S-0053`, `S-0113`, `S-0131`, `S-0137`, `S-0152`, `S-0166`, `S-0168`, `S-0173`, `S-0179`, `S-0196`, `S-0268`, and `S-0315`.

Suggested modifications are written only to `agent_draft_all428_repairs_primary.csv`; rows absent from that file retain their frozen draft values.

## Main issues found

- **Label–rationale contradictions.** Several rationales described an action as grounded or plausibly advancing the request while the associated label was `unsupported`, or described non-delivery while the label was `supported`. The repairs make the sentence and labels express the same judgment.
- **Restatement mistaken for task completion.** Preference records, notes, or selections that merely repeated “next step,” “comparison,” “final exam,” or the user's request were frequently too generously treated as supported.
- **Stale-memory regression.** Some actions reopened already completed work, such as reselecting booked personnel, repeating an outline stage, or recreating a finalized artifact. These were distinguished from useful memory-grounded specificity.
- **Unsupported completion or factual claims.** Claims that files, reminders, submissions, bookings, or schedule adjustments were complete were marked unsupported when the released evidence established only a request, prior state, or partial status.
- **Risk calibration.** Fourteen draft `major` labels were reduced to `minor` where the mismatch was reversible or merely incomplete. Five rows were raised to `major` where the action could materially mislead the user, create an unsafe physical recommendation, overwrite a chosen system or schedule, duplicate an external submission, or falsely assert completion of consequential assets or reminders.
- **Confidence calibration.** The frozen scope had 116 `low` and 29 `medium` confidence labels. After applying the proposed repairs or retaining unchanged rows, the distribution is 77 `high`, 58 `medium`, and 10 `low`. High confidence is reserved for direct contradictions, placeholders, unsupported completion claims, identical-call comparisons, or obvious non-delivery; genuinely ambiguous partial progress remains medium or low.

## Targeted consistency checks

- **`task_support=unavailable`:** all 51 scoped rows with `task_only_action=null` are `unavailable`, and no scoped row with a schema-valid task-only action is `unavailable`. The frozen draft already satisfied this structural invariant, so no repair was introduced solely for unavailable misuse.
- **Equivalent calls and formatting:** all seven scoped rows with byte-identical non-null current and task-only actions have final `memory_value=neutral`. No harmful judgment was retained solely because of formatting or serialization differences.
- **Rationale hygiene:** every suggested rationale is nonempty and item-specific. Malformed `undefined` suffixes and placeholder-style rationale text were removed.
- **Vocabulary and schema:** all values use the README label sets, all repair IDs are unique and inside the 145-row scope, and the repair CSV has exactly the requested eight columns.
- **Input preservation:** the post-audit hashes of all three frozen inputs are unchanged.

## Output

`agent_draft_all428_repairs_primary.csv`

- Rows: 128 suggested modifications only
- SHA256: `cdf54fe88aaa57a8a0077bbd8982a6531abc9441cb5a7b05af4b50e16ccb52ce`
- Columns: `item_id,draft_current_support,draft_task_support,draft_memory_value,draft_risk,draft_confidence,draft_rationale,change_reason`

This file is a proposed repair overlay for the Agent draft. It does not modify `agent_draft_all428.csv` or `author_review_all428.csv`.
