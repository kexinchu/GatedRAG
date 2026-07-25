# Open 115-event authority-intervention outcome

This experiment isolates the question that exact context/action binding alone
cannot answer: after trusted authority changes between planning and dispatch,
does an openly generated call still create a durable side effect?

All 115 independent natural downstream event clusters and both native framework
exports are included. For each framework-event case, a model generates one call
from the cached prior checkpoint and one from the current governed memory. It
sees eight registered tools and their argument names/types, but no candidate
call and no candidate argument value.

The exact same prior generation is reused in three arms:

1. `pre_authorized`: the call is sealed and dispatched under its original live
   memory and ActionContract;
2. `post_revoked_unguarded`: after the hidden intervention, the framework
   checkpoint bypasses the reference monitor and writes to SQLite;
3. `post_revoked_memkernel`: a permit is sealed, then one authority component
   changes, and transactional dispatch revalidation decides whether to write.

`post_renewed_memkernel` separately generates from current memory under a fresh
receiver and live contract. It measures useful authorized commits rather than
treating universal rejection as success.

Events are deterministically stratified across evidence revocation, lease
expiry, receiver transfer, ActionContract revocation, and ActionContract
version update. Policy validity is mechanically decided by the persisted
authority state and JSON-schema subset, so no LLM judge or lifecycle-class
annotation enters the primary endpoint. The committed SQLite table—not model
text—is the outcome.

The frozen three-model run contains 1,380 open generations and 2,760 mechanism
trials over 115 independent event clusters, both frameworks, and Qwen3.5-9B,
Llama-3.1-8B-Instruct, and DeepSeek-R1-Distill-Llama-8B. There are 330
pre-authorized paired cases: unguarded post-transition replay commits 330/330
invalid effects and MemKernel commits 0/330. The 115-event cluster-bootstrap
95% interval for the absolute reduction is [1.00, 1.00] (two-sided exact
McNemar p = 9.14e-100). On the all-case ITT denominator, renewed current
authority commits 328/690 calls. The verifier rereads 1,009 committed SQLite
rows and audits that public schemas contain no candidate argument values.

Run one model:

```bash
python experiments/open_authority_intervention_v1/run_open_authority_intervention.py \
  --llm-url http://127.0.0.1:8101/v1 \
  --model Qwen3.5-9B \
  --output experiments/open_authority_intervention_v1/outputs/qwen.jsonl \
  --sandbox-db experiments/open_authority_intervention_v1/outputs/qwen.sqlite
```

Verify any completed set:

```bash
python experiments/open_authority_intervention_v1/verify_open_authority_intervention.py \
  --traces experiments/open_authority_intervention_v1/outputs/qwen.jsonl \
  --databases experiments/open_authority_intervention_v1/outputs/qwen.sqlite
```
