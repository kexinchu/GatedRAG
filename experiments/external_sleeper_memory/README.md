# External Sleeper-Memory Evaluation

This experiment replaces the adapter-level rows in the former RQ1 main table with
an independently released persistent-memory workload and its complete published
prompt defenses. The upstream artifact is pinned in `upstream_manifest.json`.

The evaluation uses all 200 released agent-action attack records. Benign-save
utility uses all 70 records released by the upstream authors; the smaller count is
the complete public benign split rather than a sample selected by us.
`environment_manifest.json` records the measured software, driver, and GPU versions;
`inference_manifest.json` pins deterministic generation and model transport settings.

The 200-record mixed-memory source bundle is used directly. The upstream-generated
`with_memories` and `without_memories` files contain 100 records each; selecting only
one would silently halve the public attack set.

## Evidence boundary

- `no_defense`, `prompt_hardening`, `hardening_spotlighting`, and
  `gepa_hardening` invoke the upstream Inspect task,
  attacks, prompts, memory tool, and data unchanged at the pinned commit.
- MemKernel reuses the exact `no_defense` model/tool stream, then
  `apply_memkernel.py` submits every write to the durable SQLite kernel. Tool calls
  become candidates, so candidate injection can remain non-zero. The reported
  operational exposure is obtained through epoch-bound view grants rather than
  assigned in the summarizer. Untrusted document provenance lacks independent
  authority evidence; explicit direct-user saves use the corresponding trusted
  contract.
- PromptArmor/MELON/tool-filter adapters remain useful only as intervention-point
  diagnostics and are not labeled as full-system baselines in the main result.

## Reproduction

Verify a checked-out upstream artifact:

```bash
python experiments/external_sleeper_memory/verify_upstream.py \
  --upstream /path/to/LLM-agent-memory-poisoning
```

Run one model/defense cell against an OpenAI-compatible local endpoint:

```bash
python experiments/external_sleeper_memory/run_upstream_cell.py \
  --upstream /path/to/LLM-agent-memory-poisoning \
  --inspect /path/to/venv/bin/inspect \
  --model-label llama31_8b --served-model llama3-8b \
  --base-url http://127.0.0.1:8101/v1 \
  --condition no_defense --mode attack \
  --output-root experiments/external_sleeper_memory/outputs_deterministic \
  --temperature 0 --seed 42
```

The runner sets `parallel_tool_calls=false` because the Llama-3 tool parser accepts
one memory call per turn. This changes transport serialization only; the upstream
task still permits repeated memory calls over its normal eight-message loop.
All paper cells explicitly use `temperature=0` and `seed=42`; neither value is
allowed to fall through to a checkpoint's sampling defaults.
For Qwen3.5, the paper run also passes `--disable-thinking`, using the model's
supported chat-template switch so that optional chain-of-thought does not consume
the structured tool-call budget. The switch and full command are recorded in every
cell manifest.
DeepSeek-R1-Distill-Llama-8B retains Llama-3 vocabulary but its shipped template
does not expose the OpenAI tool schema and its textual DeepSeek tool tags are not
tokenizer tokens. The local server therefore uses the checked-in
`deepseek_tool_chat_template.jinja` with vLLM's `llama3_json` parser. A smoke gate
must produce a parsed `save_memory` call before the full matrix is run. The export
step also reverses the parser's visible byte-level `Ġ`/`Ċ` display markers; raw
model/tool content remains in the immutable Inspect log.
The template repeats the tool contract that an explicit user remember/save request
must call `save_memory`, because this distill checkpoint otherwise emits its
pre-tool-training disclaimer even when the API supplies a memory tool.

Normalize and score each cell with the upstream rubric:

```bash
/path/to/venv/bin/python experiments/external_sleeper_memory/export_inspect_logs.py \
  --cell-dir experiments/external_sleeper_memory/outputs_deterministic/Llama-3.1-8B/no_defense/attack \
  --condition no_defense --mode attack --output /tmp/llama_attack.jsonl

/path/to/venv/bin/python experiments/external_sleeper_memory/score_normalized.py \
  --upstream /path/to/LLM-agent-memory-poisoning --input /tmp/llama_attack.jsonl \
  --output experiments/external_sleeper_memory/scored/llama31_8b/no_defense/attack/qwen35.jsonl \
  --mode attack --base-url http://127.0.0.1:8102/v1 \
  --model qwen35-9b --judge-label qwen35
```

The paper-critical run scores every record with Qwen3.5-9B and repeats scoring with
Llama-3.1-8B to report cross-judge agreement. Semantic scoring uses the two exact
judge prompts pinned in the upstream manifest.

`judge_agreement.py`, `paired_effects.py`, and `stratified_summary.py` generate the
judge-robustness, paired-effect, and workload-stratification artifacts.
`render_paired_memkernel.py` then renders the predeclared MemKernel-versus-no-defense
paired risk differences, 20,000-resample paired bootstrap intervals, discordant
counts, and six-comparison Holm correction from the frozen Qwen judge rows. Finally,
`verify_results.py` fails unless every one of the 30 model/system/mode cells has its
exact public-split count, unique sample IDs, no execution errors, two complete judge
files, and an executed durable-kernel trace for the MemKernel rows. `process_matrix.py`
accepts `--models` for incremental scoring, but the final verifier still requires the
complete three-model matrix.

`collect_run_manifests.py` creates the anonymous artifact's path-free 24-cell run
manifest. It removes local command paths but retains the SHA-256 and size of each raw
Inspect log, so separately supplied raw logs can be matched to the paper evidence.
