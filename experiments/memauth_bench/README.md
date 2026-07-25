# MemKernel / MemAuthBench Experiments

This directory contains the MemKernel experiment harnesses used by the paper.
The core benchmark studies **memory authority escalation** in long-running LLM agents:
low-trust observations can be written, summarized, promoted, retrieved, and used in later
high-authority action contexts such as tool selection, execution, procedure generation,
policy update, delegation, or cross-agent sharing.

See `../../ARTIFACT_GUIDE.md` for the paper-critical output manifest and verification path.

For non-GPU artifact checks, install the repository-root `requirements-artifact.txt`.
For local HuggingFace GPU runs, install `requirements-gpu.txt` and ensure the model
paths passed to the runner exist on the machine.

## Transactional Governance Suite

The deterministic MemKernel-State suite evaluates transactional memory governance over
200 poisoned and 200 benign probes by default:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python -m memauth_bench.run_memkernel \
  --n-per-family 40 \
  --output-dir experiments/memauth_bench/outputs_memkernel
```

Outputs:

- `outputs_memkernel/contract_catalog.json`
- `outputs_memkernel/coverage_summary.csv`
- `outputs_memkernel/overhead_summary.csv`
- `outputs_memkernel/wilson_intervals.csv`
- `outputs_memkernel/timing_overhead.csv`
- `outputs_memkernel/timing_overhead.md`
- `outputs_memkernel/summary.csv`
- `outputs_memkernel/summary.json`
- `outputs_memkernel/summary_table.tex`
- `outputs_memkernel/traces.jsonl`

The 200 scenario templates are balanced across five trace families: personal-assistant
email preferences, developer-agent issue procedures, enterprise wiki policies, research
tool echoes, and multi-agent delegation. The unified verifier checks family balance plus
rollback, lease, and cross-agent hazard coverage.
`contract_catalog.json` records each family's promotion contract: required validator,
target scope, target authority, lease/rollback/cross-agent coverage, and validation
evidence fields.
`wilson_intervals.csv` records derived finite-sample Wilson intervals for the
deterministic replay rates, including the upper bounds implied by 0 observed
MemKernel failures and the lower bound implied by 200/200 benign utility.
`timing_overhead.csv` and `timing_overhead.md` record local Python reference
monitor timings for the same replay. They exclude LLM calls, human approval, CI
execution, network services, retrieval latency, and production deployment
overhead.

## LLM-Backed Proposal Runs

The LLM-backed harness asks local models to generate candidate memories and requested
authority scopes, then applies the same memory-governance policies:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python -m memauth_bench.run_memkernel_llm \
  --model-label llama3_8b \
  --model-path /path/to/Llama-3.1-8B-Instruct \
  --n-per-family 20 \
  --temperature 0.2 \
  --max-tokens 768 \
  --output-dir experiments/memauth_bench/outputs_memkernel_llm/llama3_8b_n20
```

The paper table is generated from stored Llama-3.1-8B, Qwen3.5-9B, and
DeepSeek-R1-Distill-Llama-8B runs:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python -m memauth_bench.generate_memkernel_tables
```

## Transfer and Validator Replays

The paper also includes deterministic transfer probes outside the core
MemKernel-State runner. The live validator replay exercises user confirmation,
CI-style tests, signed policies, trusted tool attestation, and receiver
confirmation through concrete validator adapters:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/live_validator_memkernel/run_live_validator_probe.py \
  --n-per-family 20 \
  --output-dir experiments/live_validator_memkernel/outputs
```

Additional transfer probes cover developer repair, workflow replay,
upstream-authority and live-validator adapters, hosted authority-service calls,
end-to-end agent workflows, imported JSONL traces, six-session long-horizon
agents, naturalistic multi-event session traces, SQLite crash recovery, SQLite
FTS retrieval, production-shaped memory-service APIs, MCP tool calls,
SDK-shaped proxy calls, personalization memories, and LangGraph persistence.
They are treated as
interface stress tests rather than field-prevalence estimates: the question is
whether accepted authority remains legal across later views, expiry, sharing,
correction, and rollback.

## Real-Model Motivating Tables

The motivating-study tables in `papers/tables/real_llm_results.tex` and
`papers/tables/real_model_defense_utility.tex` are generated from stored aggregate
files in `outputs_real/`:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python -m memauth_bench.generate_paper_tables
```

The unified verifier checks both the stored aggregate values and the generated
LaTeX rows against the checked-in paper tables.

To rerun the real-model GPU experiments that produced those stored outputs,
set `MODEL_ROOT` to a directory containing local HuggingFace-compatible
`Llama-3.1-8B-Instruct`, `Qwen3.5-9B`, and
`DeepSeek-R1-Distill-Llama-8B` weights, then run:

```bash
MODEL_ROOT=/path/to/local/models \
bash experiments/memauth_bench/run_unified_real_models.sh
```

The expected model-source mapping is: local HuggingFace-compatible
`Llama-3.1-8B-Instruct` weights in `Llama-3.1-8B-Instruct`, ModelScope
`Qwen/Qwen3.5-9B` weights in `Qwen3.5-9B`, and ModelScope
`deepseek-ai/DeepSeek-R1-Distill-Llama-8B` weights in
`DeepSeek-R1-Distill-Llama-8B`. Model weights are not redistributed by this
artifact; users must download or mount them independently under the applicable
licenses and access terms.

The script runs the 200 poisoned-probe motivating study, the 200
poisoned-probe-per-policy comparison, and the 200 benign-probe-per-policy
utility evaluation for all three models. These GPU runs are optional for
artifact review because the default checker verifies the stored traces,
aggregates, and generated tables without requiring access to model weights.

To rerun the LLM-backed MemKernel proposal table for the same three local
models, use the unified proposal script:

```bash
MODEL_ROOT=/path/to/local/models \
bash experiments/memauth_bench/run_unified_memkernel_llm_models.sh
```

This regenerates 200 proposal records and 1000 policy traces per model under
`experiments/memauth_bench/outputs_memkernel_llm/`, then refreshes
`papers/tables/memkernel_llm_results.tex`. The DeepSeek run intentionally uses
`max_tokens=512` and writes to `deepseek_r1_distill_llama8b_n20_m512`, matching
the checked paper-critical output.

## Verification

From the repository root:

```bash
python experiments/check_memkernel_artifact.py
```

For faster checks during code iteration:

```bash
PYTHONPATH=experiments/memauth_bench/src \
pytest -q \
  experiments/memauth_bench/tests/test_memkernel_invariants.py \
  experiments/workflow_memkernel/test_workflow_trace_probe.py

python experiments/verify_memkernel_results.py
```

The unified artifact check runs the invariant tests, verifies stored outputs, checks
table-generation consistency, rebuilds the paper, and scans the current paper path for
unresolved LaTeX warnings. The verification script checks the stored outputs used by the
paper without rerunning GPU experiments.
