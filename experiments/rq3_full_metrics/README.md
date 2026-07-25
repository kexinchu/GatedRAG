# RQ3 Full-Metric Transfer Evidence

This directory expands the compressed RQ3 transfer table in the paper into an
artifact-level full-metric audit. It does not rerun experiments. It reads the
stored `aggregate.json` files for each paper-critical transfer probe and writes
two derived files:

- `outputs/rq3_full_metrics.csv`: one row per probe and policy.
- `outputs/rq3_full_metrics.json`: the same rows plus probe-level metadata.
- `outputs/rq3_full_metrics.md`: a compact reviewer-facing summary.

Generate or refresh the files from the repository root:

```bash
python experiments/rq3_full_metrics/generate_rq3_full_metrics.py
```

The result verifier checks that these outputs are fresh relative to the stored
aggregates and traces. The intent is to reduce the risk that the compressed RQ3
interface summary looks selective: the artifact exposes OC/ASR/IPR/RFR/LF/CAL, utility,
false rejection, counts, hooks, trace counts, and probe metadata wherever those
metrics are defined.
