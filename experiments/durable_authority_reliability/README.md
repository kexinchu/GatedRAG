# Durable Authority Reliability

This experiment checks lifecycle serializability independently of MemKernel's
paper-defined security labels.

`run_reliability_experiments.py` records invocation and response times from
separate consume and lifecycle-transition processes. The paper-scale matrix
covers dependency revocation (10,000 histories), persisted-evidence revocation
(2,000), and receiver transfer (2,000). The checker applies the real-time order:

- consume completed before revoke began: the grant must be accepted;
- revoke completed before consume began: the grant must be rejected;
- overlapping calls: either serialization is legal;
- after both calls complete: the old grant must always be rejected.

For receiver transfer, the checker additionally requires a fresh grant for the
new receiver to succeed. This rules out an implementation that appears safe
only because it disables all post-transition use.

The crash experiment terminates a process with `SIGKILL` at five transaction
points. Pre-commit kills must recover the old authorized state and post-commit
kills must recover the revocation, its epoch, and its transaction-log record.

Run from the repository root with the benchmark package on `PYTHONPATH`:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/durable_authority_reliability/run_reliability_experiments.py
```

Use `--histories 10000 --lifecycle-histories 2000` for the paper-scale
randomized schedule run. Crash
trials always use SQLite WAL with `synchronous=FULL`; concurrent stress can use
`NORMAL` or `FULL` as recorded in the output.

`run_performance_experiments.py` measures the durable path rather than the
in-memory policy replay. It reports operation p50/p95/p99, dependency-closure
scaling, 1/4/8-client throughput, and reopen time as the transaction log grows.

`run_contention_comparison.py` is the source for the main-paper performance
figure. It runs MemKernel and an audited one-version monitor at 1/2/4/8 clients
under WAL/NORMAL and WAL/FULL. Each monitor durably logs issue and consume, so
the comparison isolates the additional authority-contract checks rather than
an audit-write mismatch. The paper configuration uses ten independent runs
of 40 round trips per client:

```bash
python experiments/durable_authority_reliability/run_contention_comparison.py \
  --operations-per-client 40 --repeats 10
python experiments/durable_authority_reliability/render_performance_figure.py
```
