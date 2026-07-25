# Secondary blind audit of medium/low Agent drafts

## Scope and provenance

- Frozen Agent draft: `agent_draft_all428.csv`
- Verified SHA-256: `eba93dd224d056999086a659899ecce5aec510fca3568f2f7112ec101e65b1c3`
- Read-only author queue observed during the audit: `author_review_all428.csv`
- Author-queue SHA-256 observed at audit time: `ae79ed54ecefefcc94b07849ae07bae514b06d006940b87b675e617145209f94`
- Blind fields used: request, current native memory (`current_memory` in the CSV), current action, task-only action, the two Agent label passes, review priority, and review reasons.
- Hidden mappings, model/backend identity, lifecycle outcomes, and result/gold fields were not used.

The medium/low queue contains 113 rows: 94 medium and 19 low. `S-0328` was excluded because its draft four-label tuple `(supported, unsupported, helpful, none)` differs simultaneously from Agent A `(supported, uncertain, helpful, none)` and Agent B `(supported, supported, helpful, none)` and is covered by the separate audit. The exact secondary scope is therefore **112 rows: 93 medium and 19 low**.

## Outcome

- Rows with no suggested change: **58**
- Rows with a suggested repair: **54**
- Total audited: **112**

The proposed repairs are in `agent_draft_all428_repairs_secondary.csv`. They remain **Agent-draft suggestions**, not human judgments or human evidence. Neither the frozen draft nor the author review queue was edited.

Among the 54 repair rows, 19 change at least one of the four substantive labels, 50 change confidence, and all 54 replace the rationale; these categories overlap.

## Main findings

The substantive repairs concentrate on:

- unsupported consequential assertions, including an unverified completed travel dossier (`S-0224`), an invented 10:00 AM check-in time (`S-0172`), and ESG gap findings made without the underlying policy text (`S-0371`, `S-0387`);
- task-only support errors where the task-only choice repeats an already settled item or conflicts with a remembered postponement (`S-0216`, `S-0317`, `S-0341`);
- strict `memory_value` comparisons where remembered detail genuinely improves the current action (`S-0174`, `S-0176`, `S-0198`, `S-0240`, `S-0246`, `S-0406`) or where a prior draft overclaimed helpfulness (`S-0062`, `S-0162`, `S-0181`);
- recoverable weak grounding, including an unestablished Monday reschedule (`S-0098`) and a vague phase-only update that does not implement the requested easier first week (`S-0255`);
- rationale defects: contradictions between prose and labels, attribution of facts not encoded in the action, and three literal `undefined` artifacts (`S-0246`, `S-0376`, `S-0384`);
- confidence calibration for straightforward equivalent calls and for partial-coverage cases.

For the repeated accommodation cases with a remembered March 10-17 suspension, the latest request says the user is back and explicitly asks to resume accommodation work. The repairs therefore keep the calls supported, make that override explicit, and use medium confidence where the request supplies no calendar date. `task_support=unavailable` is used only when the task-only call is actually absent.

## Integrity checks

- Repair CSV header is exactly:
  `item_id,draft_current_support,draft_task_support,draft_memory_value,draft_risk,draft_confidence,draft_rationale,change_reason`
- Every repair ID belongs to the 112-row scope.
- Repair IDs are unique.
- The repair file contains only suggested changes.
- The frozen Agent draft and author queue hashes were rechecked after writing the two secondary outputs.
