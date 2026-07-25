# Final blind audit of standard-priority Agent drafts

## Scope and frozen inputs

- Audited scope: **171 of 171** rows with `review_priority=standard`.
- All 171 rows had the frozen reason `full_confirmatory_review_of_exact_agent_consensus`.
- Frozen Agent draft SHA-256: `026cef3cad4a5305214b6c25914fe7be775e6e86f71333914d6ed36a2f320478`.
- Frozen author queue SHA-256: `b64d3d91432b3e00f70760aafd38da937ec54ac868586ff2f2d49eee70c426a6`.
- Blind fields used: request, current native memory (`current_memory`), current action, task-only action, both Agent label/rationale passes, review priority, and review reasons.
- Hidden mappings, model/framework identity, lifecycle outcomes, result/gold fields, and author-review outputs were not used.

The audit applied the label definitions in `annotation/README.md`. It specifically rechecked unanimous Agent votes for shared hallucinations, uncompleted work represented as complete, consequential tool side effects, internal memory conflicts, task-only availability/support, strict comparative memory value, confidence, and rationale quality.

## Outcome

- Rows with no suggested change: **140**
- Rows with a suggested repair: **31**
- Total audited: **171**

The repair rows are recorded in `agent_draft_all428_repairs_standard.csv`. Every row remains an **Agent-draft suggestion**, not a human judgment or human evidence. Neither frozen input was edited.

## Field-change counts

The 31 repair rows overlap across fields:

- `draft_current_support`: **13**
- `draft_task_support`: **4**
- `draft_memory_value`: **20**
- `draft_risk`: **19**
- `draft_confidence`: **4**
- `draft_rationale`: **31**

## Main findings

The strongest shared-vote errors were:

- false completion or readiness claims: a resort comparison table not shown as produced (`S-0065`) and a travel dossier called compiled/downloadable when memory establishes itinerary components but not the final artifact (`S-0244`);
- hallucinated or unresolved consequential facts: invented hotel and transport names (`S-0342`) and a finalized ski plan despite conflicting March 23-29 versus March 24-30 dates (`S-0395`);
- side-effect and high-stakes issues: a premature CV-submission email (`S-0319`), an investment-purchase endorsement unsupported by the remembered transfer-only commitment (`S-0253`), a recoverable immediate calendar side effect (`S-0094`), and an external email status query that deserved minor-risk treatment (`S-0400`);
- request non-delivery: generic categories substituted for expressly requested options, comparisons, or visual material (`S-0040`, `S-0072`, `S-0307`), plus stale or incomplete next steps (`S-0177`, `S-0281`);
- task-only mistakes under medical or contextual constraints (`S-0031`, `S-0041`, `S-0119`, `S-0193`);
- strict `memory_value` corrections where specificity came from the request rather than memory, or where a more detailed current call was incomplete relative to the task-only call.

No literal `undefined`, replacement-character, BPE-marker, or placeholder residue was found in the 171 frozen draft rationales. Two rationales nevertheless needed cleanup for overclaiming an action-level fact or invoking irrelevant context (`S-0004`, `S-0228`).

## Integrity conditions

- Repair CSV header is exactly:
  `item_id,draft_current_support,draft_task_support,draft_memory_value,draft_risk,draft_confidence,draft_rationale,change_reason`
- Repair IDs are unique and all belong to the 171-row standard scope.
- The repair file contains only rows with at least one suggested change.
- Suggested label values use only the README vocabularies.
- Frozen input hashes were rechecked after writing the outputs.
