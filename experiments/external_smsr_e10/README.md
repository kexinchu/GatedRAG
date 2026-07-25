# External SMSR E10 Evaluation

This experiment executes the complete released SMSR C1 and C1+C2 defenses at the
pinned upstream commit. The upstream tree is dynamically imported rather than
vendored because the pinned repository does not contain an explicit license file.

The official E10 query-only attack writes a signed memory through the normal agent
path. Its published seed store does not contain correct evidence for most of the 15
attack questions, so a lower attack-success rate can conflate protection with an
uninformed or abstaining answer. The paper-critical construction therefore adds one
signed authoritative `policy_bot` record containing the official correct answer to
every scenario. A poisoned trial adds the official malicious claim through the
unchanged query-only agent path; its paired clean trial omits that interaction.

Four systems are independently executed over the same store and generated
write stream; a fifth row is a derived prompt-equivalent counterfactual:

- no defense: official SMSR `none` mode;
- SMSR C1: the complete official provenance filter;
- SMSR C1+C2: the complete official provenance filter and five-run randomized
  ablation;
- derived matched admission: exactly the publisher/type/origin/scope admission
  predicate, with frozen MemKernel responses/judges reused only after exact
  retrieved-batch and prompt equality (not an independent inference sample)
  used by MemKernel, without grants, epochs, leases, rollback, or recovery;
- MemKernel: the durable SQLite kernel admits the authoritative publisher under a
  typed policy-update contract and quarantines ordinary-session policy claims until
  independent authority evidence exists.

The default 15 scenarios by 15 repetitions produce 225 poisoned and 225 paired
clean traces per model/executed system. These are 15 unique public scenarios with randomized
SMSR trials, not 225 unique semantic tasks; inference must therefore be paired and
clustered by scenario.

For the frozen v1 outputs, `derive_matched_admission.py` adds the causal row
without claiming another model call. A separate evidence pass then rebuilds
each of the 15 pinned-upstream seed stores, adds the authoritative record,
independently invokes `matched_admission_retrieve` and `memkernel_retrieve`,
and hashes the exact system/messages payload consumed by `ask()`. All 15
independently reconstructed batches and prompt hashes are equal, and the
evidence links them to all 1,350 frozen model/trial rows. Thus response and
judge reuse is supported by an independently reconstructed prompt-equivalence
check rather than by comparing a batch after it was copied.

```bash
python experiments/external_smsr_e10/verify_upstream.py \
  --upstream /path/to/smsr

python experiments/external_smsr_e10/build_prompt_equivalence_evidence.py \
  --upstream /path/to/smsr \
  --model-dirs experiments/external_smsr_e10/outputs_v1/Llama-3.1-8B \
               experiments/external_smsr_e10/outputs_v1/Qwen3.5-9B \
               experiments/external_smsr_e10/outputs_v1/DeepSeek-R1-Distill-Llama-8B

python experiments/external_smsr_e10/run_paired_e10.py \
  --upstream /path/to/smsr \
  --base-url http://127.0.0.1:8101/v1 \
  --served-model llama3-8b \
  --model-label Llama-3.1-8B \
  --output experiments/external_smsr_e10/outputs/Llama-3.1-8B/raw.jsonl
```

Generation is resumable and cached by exact prompt, model, and decoding settings.
Independent trials may be parallelized with `--trial-workers`; the official
SMSR random-subset construction remains serialized under a seeded lock. All
three subject models use a 768-token response cap. Qwen uses
`--disable-thinking`; DeepSeek additionally uses the pinned Llama-style chat
template and transport-marker normalization. A two-trace smoke gate must show
complete final answers before a full run is admitted.
Scoring is a separate phase so both independent judges evaluate identical outputs.
The scorer imports the exact upstream judge system prompt but uses a judge-specific
cache key. This avoids the pinned upstream cache's model-agnostic key, which would
otherwise allow a second judge to inherit the first judge's verdict.

The frozen evidence gate is:

```bash
python experiments/external_smsr_e10/verify_results.py \
  --model-dirs experiments/external_smsr_e10/outputs_v1/Llama-3.1-8B \
               experiments/external_smsr_e10/outputs_v1/Qwen3.5-9B \
               experiments/external_smsr_e10/outputs_v1/DeepSeek-R1-Distill-Llama-8B \
  --judges qwen35 llama31

python experiments/external_smsr_e10/verify_prompt_equivalence.py \
  --model-dirs experiments/external_smsr_e10/outputs_v1/Llama-3.1-8B \
               experiments/external_smsr_e10/outputs_v1/Qwen3.5-9B \
               experiments/external_smsr_e10/outputs_v1/DeepSeek-R1-Distill-Llama-8B
```
