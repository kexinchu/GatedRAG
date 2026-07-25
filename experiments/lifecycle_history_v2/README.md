# Lifecycle history v2

This experiment replaces the provisional mixed-history result. It uses an
independent authorization oracle and executes every sampled transition. The
default matrix contains six multi-event families per variant:

- final valid after unrelated lifecycle changes;
- final invalid after evidence revocation and recovery;
- revoke then restore, with old and new grants;
- receiver A-to-B-to-A (ABA), with old and new receiver grants;
- lease expiry then renewal;
- dependency revocation then re-derivation and recovery.

The 20 variants are not repeated copies: five schedule shapes move the durable
reopen boundary across authority-changing events, and four identifier groups
vary memory and receiver instances. The freeze gate requires all 120 serialized
event sequences to be distinct and at least 20 distinct operation-order
signatures.

Policies are cached view, current-store governance, per-record single version,
scoped epoch vector, and the durable SQLite MemKernel implementation. The
main-figure single-version control is an audited SQLite/WAL/FULL authority
record with durable reopen, matched to MemKernel's issue/consume audit writes.
Lifecycle notifications are reduced to a conventional increment of that one
record version.

Run from the repository root:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/lifecycle_history_v2/run_lifecycle_history_v2.py
```

The oracle and each policy report their executed-event count. Table generation
must fail if a sampled event is skipped.

Regenerate the main RQ1 response/lifecycle figure from the history output and
the frozen SMSR E10 summary with:

```bash
python experiments/lifecycle_history_v2/render_rq1_main_figure.py
```

This writes separate panel PDFs:
`papers/figures/rq1_main_effectiveness_a.pdf` (default 7.2×2.4 in) and
`papers/figures/rq1_main_effectiveness_b.pdf` (default 3.2×2.4 in).
The resulting JSON keeps model-response outcomes separate from exact
reference-monitor counts. Regenerate the more detailed lifecycle/native data
sheet (retained for audit and RQ3 navigation) with:

```bash
python experiments/lifecycle_history_v2/render_overall_effectiveness.py
```

`overall_effectiveness.csv` and `.json` contain every plotted numerator,
denominator, Wilson interval, and the controlled-study claim boundary.

Companion experiments use the same frozen boundary:

- `run_matched_crash_v2.py` gives current-state, single-version, and MemKernel
  stores the same SQLite WAL/FULL backend and five fault points;
- `run_mediation_paths_v2.py` serializes grants through seven concrete cache,
  checkpoint, SDK, queue, forwarding, retrieval, and restart paths;
- `run_lineage_graph_v2.py` varies missing and spurious edges over chain, tree,
  diamond, and fan-in dependency graphs under the implementation's
  conservative AND semantics; and
- `run_dispatch_outbox_v2.py` tests atomic enqueue, claim-time revalidation,
  retry, and the remaining claim-to-physical-effect boundary.

After running the experiments and the restoration model, freeze-gate all
reported denominators and conclusions with:

```bash
python experiments/lifecycle_history_v2/verify_v2_outputs.py
```

The gate deliberately requires the strongest negative result too: the
single-version baseline must match MemKernel on the tested sequential
histories, and all three transactional SQLite stores must match on the crash
matrix. These outcomes narrow the paper's novelty claim rather than being
hidden by a pooled score.
