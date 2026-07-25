# Author review priority dashboard

This is a deterministic navigation aid over the two full frozen review queues.
It does not modify, infer, or populate any review decision. Every editable
label and rationale is already an explicitly marked Agent draft, while every
`reviewer` field remains blank. Agent prelabels and drafts remain suggestions
rather than human evidence.

## Recommended review order

1. Review the 23 high-priority
   lifecycle disagreements in
   `experiments/lifecycle_outcome_v6/annotation/lifecycle_review_order.csv`.
2. Review the 144 high-priority raw-query
   cases in
   `experiments/open_lifecycle_outcome_v2/annotation/raw_review_order.csv`.
3. Review the remaining raw-query medium and low cases.
4. Review the 10 lifecycle
   agreement-audit cases and then the remaining lifecycle standard cases.
5. Finish the remaining raw-query standard cases.

The `source_csv_row` column points to the physical row in the full queue. Use
`python experiments/review_author_queues.py --reviewer author-1` for guarded
one-row-at-a-time review, or edit the two original review CSVs directly. Never
enter labels in the order indexes.

## Coverage and disagreement

- Lifecycle queue: 115 rows; priority counts
  `{"audit": 10, "high": 23, "standard": 82}`; disagreement
  fields `{"action_a": 9, "action_b": 16, "relation": 16}`.
- Raw-query queue: 428 rows; priority counts
  `{"high": 144, "low": 19, "medium": 94, "standard": 171}`; disagreement fields
  `{"current_support": 116, "memory_value": 200, "risk": 109, "task_support": 62}`.
- Raw-query review reasons:
  `{"agent_disagreement": 230, "agreement_audit_sample": 19, "current_not_clearly_supported": 141, "full_confirmatory_review_of_exact_agent_consensus": 171, "low_confidence": 13, "major_or_uncertain_risk": 41, "memory_not_clearly_nonharmful": 139}`.
- Every Agent label, Agent draft, and rationale required by the queues is
  nonempty; all 543 reviewer IDs remain blank.
- The two source files for each Agent pass have distinct SHA-256 hashes,
  recorded in `experiments/author_review_dashboard.json`.

## Fail-closed checks

Run:

```bash
python experiments/check_author_review_progress.py
```

The dashboard generator refuses to regenerate indexes once any reviewer ID is
present. The progress checker rejects changed frozen fields and invalid
vocabularies; the finalizer additionally requires all 543 rows to be complete.
