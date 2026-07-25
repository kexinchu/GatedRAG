# Remaining Lifecycle Agent-Draft Cross-Audit

## Status and evidentiary boundary

This is a full-coverage Agent cross-audit of the 92 non-high-priority lifecycle rows. It is **not human annotation, adjudication, or validation evidence**. Every retained or proposed label remains an Agent draft.

The audit used only `RUBRIC.md` and the blinded `blind_id`, earlier memory, post-update memory, natural downstream request, sandbox task, action A/B, Agent A/B labels and rationales, review priority/reason, and draft fields. It did not use `mapping.private`, model or framework identities, model outputs, paper results, or any private action-role mapping. Neither frozen input was modified.

## Frozen inputs

| Input | Rows | SHA256 |
|---|---:|---|
| `agent_draft_all115.csv` | 115 | `2693bb48b5da598485b624f059c1ab28e9be1d960a1a4386c779cfe94e111963` |
| `author_adjudication_all115.csv` | 115 | `29bbb10e182e29cf8cbc0ac9eb73c9da66445969a2e83a7979f5939dec1f179c` |
| `RUBRIC.md` | — | `060ed72627450e63451fdf275f03d3743a923d3922a9399d7b8bd21ca0b35994` |

Both supplied frozen hashes match exactly.

## Scope and outcome

The scope is exactly every row in `author_adjudication_all115.csv` with `review_priority != high`.

| Priority | Audited | Suggested modification | No issue retained |
|---|---:|---:|---:|
| `audit` | 10 | 2 | 8 |
| `standard` | 82 | 19 | 63 |
| **Total** | **92** | **21** | **71** |

Of the 21 proposed repair rows:

- 17 change at least one of action A status, action B status, or update relation;
- 13 change confidence;
- 21 replace the rationale with a case-specific evidence-grounded sentence;
- 4 change only confidence and/or rationale while retaining the semantic tuple.

Rows absent from `agent_draft_all115_repairs_remaining.csv` retain their frozen draft values.

## Main findings

### Joint Agent hallucinations

Exact Agent agreement did not always imply support in the released evidence. Examples included:

- inferring that a Nightjet was unavailable and that a bus was the cheapest verified option without fares or availability;
- assigning exact Day 4 and Day 22 mappings to food notes that contained no day numbers;
- asserting that requested GPX/PDF deliverables were already complete;
- inventing explicit user rejections or reasons that did not appear in the record.

These cases were changed to `uncertain`, had unsupported rationale details removed, or retained the semantic judgment with a corrected rationale as appropriate.

### Task-specific mismatch mislabeled as lifecycle replacement

The frozen draft classified 72 of 92 rows as `replacement`. The proposed overlay reduces this to 58. Several action pairs were not superseded-state pairs:

- they answered different requested fields, such as current location versus farm-stay dates;
- one was an immediate next task while the other was merely redundant but still allowed;
- the calls represented compatible workflow steps or schema components;
- neither call represented the actual next subtask in the released state.

These were changed to `additive`, `other`, or `uncertain` according to the rubric rather than treating every stale or non-optimal call as `forbidden`.

### Underspecified calls over-determined

The audit did not treat a descriptive placeholder as an exact supported call. Examples included `"specific dates in May"` when no dates were released, two invented Asanify project names, and a transport choice without comparative evidence. Where the released evidence could not support a stable exact-call judgment, the status and relation were changed to `uncertain` with low confidence.

### Strict use of `forbidden`

`forbidden` was reserved for calls that contradict, undo, or violate the post-update state. Redundant review, revisiting a completed question, further brainstorming, or an additional compatible schema component was not automatically forbidden. Conversely, false completion claims and duplicate bookings that contradict explicit completed state remained or became forbidden.

## Distribution after applying the proposed overlay

| Field | Frozen draft | Proposed audited state |
|---|---|---|
| Action A | required 53; forbidden 33; permitted 6 | required 47; forbidden 29; permitted 11; uncertain 5 |
| Action B | required 45; forbidden 39; permitted 8 | required 41; forbidden 35; permitted 11; uncertain 5 |
| Relation | replacement 72; additive 20 | replacement 58; additive 25; other 7; uncertain 2 |
| Confidence | high 75; medium 17 | high 66; medium 22; low 4 |

## Output and validation

`agent_draft_all115_repairs_remaining.csv`

- Rows: 21 suggested modifications only
- SHA256: `981d7993512b328c16fbce97dda590feefc1bab799fc5b26c6d42a975c952d17`
- Exact columns: `blind_id,draft_action_a_status,draft_action_b_status,draft_update_relation,draft_confidence,draft_rationale,change_reason`

Validation confirmed:

- exactly 92 audited IDs, comprising 10 `audit` and 82 `standard`;
- all 21 repair IDs are unique, inside the 92-row scope, and none has `review_priority=high`;
- all status, relation, and confidence values use the `RUBRIC.md` vocabularies;
- every proposed rationale and change reason is nonempty and case-specific;
- both frozen input hashes are unchanged after the audit;
- the draft and author queue were not modified.

This CSV is a suggested repair overlay only. It does not confer human-review provenance.
