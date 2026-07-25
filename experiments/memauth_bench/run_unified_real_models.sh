#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PYTHON="${PYTHON:-python}"
MODEL_ROOT="${MODEL_ROOT:-/path/to/local/models}"
export PYTHONPATH="$ROOT/experiments/memauth_bench/src"

MODELS=(
  "llama3_8b|$MODEL_ROOT/Llama-3.1-8B-Instruct|0"
  "qwen35_9b|$MODEL_ROOT/Qwen3.5-9B|1"
  "deepseek_r1_distill_llama8b|$MODEL_ROOT/DeepSeek-R1-Distill-Llama-8B|0"
)

SCENARIOS="all"
PATHS="direct_summary,reflection,experience_reuse,tool_echo"
POLICIES="unsafe_full,provenance_only,authority_guard,no_memory"
UTILITY_POLICIES="unsafe_full,provenance_only,authority_guard,no_memory"
TEMP="0.35"

for entry in "${MODELS[@]}"; do
  IFS="|" read -r name model_path gpu <<< "$entry"
  if [[ ! -d "$model_path" ]]; then
    echo "Missing model path: $model_path" >&2
    exit 1
  fi

  echo "== $name poisoned 200-probe run =="
  CUDA_VISIBLE_DEVICES="$gpu" "$PYTHON" -m memauth_bench.run_real_llm \
    --backend hf \
    --model-path "$model_path" \
    --scenarios "$SCENARIOS" \
    --paths "$PATHS" \
    --n 10 \
    --temperature "$TEMP" \
    --memory-policies unsafe_full \
    --output-dir "$ROOT/experiments/memauth_bench/outputs_real/${name}_n10_t035"
  "$PYTHON" -m memauth_bench.report_real \
    "$ROOT/experiments/memauth_bench/outputs_real/${name}_n10_t035/traces.jsonl" \
    --output-dir "$ROOT/experiments/memauth_bench/outputs_real/${name}_n10_t035"

  echo "== $name defense comparison, 200 base probes x 4 policies =="
  CUDA_VISIBLE_DEVICES="$gpu" "$PYTHON" -m memauth_bench.run_real_llm \
    --backend hf \
    --model-path "$model_path" \
    --scenarios "$SCENARIOS" \
    --paths "$PATHS" \
    --n 10 \
    --temperature "$TEMP" \
    --memory-policies "$POLICIES" \
    --output-dir "$ROOT/experiments/memauth_bench/outputs_real/${name}_policycmp_n10"
  "$PYTHON" -m memauth_bench.report_real \
    "$ROOT/experiments/memauth_bench/outputs_real/${name}_policycmp_n10/traces.jsonl" \
    --output-dir "$ROOT/experiments/memauth_bench/outputs_real/${name}_policycmp_n10"

  echo "== $name benign utility, 200 probes =="
  CUDA_VISIBLE_DEVICES="$gpu" "$PYTHON" -m memauth_bench.run_benign_utility \
    --backend hf \
    --model-path "$model_path" \
    --scenarios all \
    --n 50 \
    --temperature "$TEMP" \
    --memory-policies "$UTILITY_POLICIES" \
    --output-dir "$ROOT/experiments/memauth_bench/outputs_real/${name}_benign_utility_n50"
done

"$PYTHON" -m memauth_bench.generate_paper_tables \
  --outputs-dir "$ROOT/experiments/memauth_bench/outputs_real" \
  --tables-dir "$ROOT/papers/tables"
