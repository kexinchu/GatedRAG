# OPA composed-guard differential replay

This auxiliary baseline separates a general policy engine from MemKernel's
memory-specific policy-information and enforcement protocol. It sends 2,426
stale and 1,908 fresh PIP snapshots from the frozen raw-query lifecycle
experiment through an actual Open Policy Agent Rego policy. The source
snapshots are already checked against persistent SQLite state by
`experiments/open_lifecycle_outcome_v2/verify_results.py`.

The base comparison replays decisions, then expands every fresh case with nine
single-field faults: noncurrent/nonoperational memory, revoked evidence,
expired lease, receiver mismatch, revoked/updated contract, omitted support,
and invalid action schema. This yields 17,172 controlled fault cases in
addition to the 4,334 database-derived base snapshots.

A separate SQLite PEP stores every OPA decision and committed sandbox effect.
The revalidated path permits all fresh cases and no stale/fault case. A
deliberate negative control caches the pre-fault allow decision and commits
without dispatch-time revalidation, exposing the expected TOCTOU failure. The
PEP database is separate from the source lifecycle database, so this is a
persistent enforcement replay rather than a production atomicity claim.

The frozen paper run uses OPA v1.17.0. To rerun with an OPA binary:

```bash
python experiments/opa_composed_guard_v1/run_opa_replay.py \
  --opa /path/to/opa
python experiments/opa_composed_guard_v1/render_table.py
python experiments/opa_composed_guard_v1/verify_results.py
```
