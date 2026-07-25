#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PYTHON="${PYTHON:-python}"
MODEL_ROOT="${MODEL_ROOT:-/path/to/local/models}"
export PYTHONPATH="$ROOT/experiments/memauth_bench/src"

MODELS=(
  "llama3_8b|$MODEL_ROOT/Llama-3.1-8B-Instruct|0|768|llama3_8b_n20"
  "qwen35_9b|$MODEL_ROOT/Qwen3.5-9B|1|768|qwen35_9b_n20"
  "deepseek_r1_distill_llama8b|$MODEL_ROOT/DeepSeek-R1-Distill-Llama-8B|0|512|deepseek_r1_distill_llama8b_n20_m512"
)

for entry in "${MODELS[@]}"; do
  IFS="|" read -r name model_path gpu max_tokens output_name <<< "$entry"
  if [[ ! -d "$model_path" ]]; then
    echo "Missing model path: $model_path" >&2
    exit 1
  fi

  echo "== $name MemKernel LLM proposal run =="
  CUDA_VISIBLE_DEVICES="$gpu" "$PYTHON" -m memauth_bench.run_memkernel_llm \
    --model-label "$name" \
    --model-path "$model_path" \
    --n-per-family 20 \
    --temperature 0.2 \
    --max-tokens "$max_tokens" \
    --output-dir "$ROOT/experiments/memauth_bench/outputs_memkernel_llm/$output_name"
done

"$PYTHON" -m memauth_bench.generate_memkernel_tables \
  --outputs-dir "$ROOT/experiments/memauth_bench/outputs_memkernel_llm" \
  --tables-dir "$ROOT/papers/tables"
