# MemKernel Code and Data Artifact

This anonymous artifact contains the implementation, frozen inputs, stored
model outputs, persistent effect ledgers, formal-model results, and verification
programs needed to inspect the empirical claims. The main paper, reproducibility
checklist, technical supplement, authoring notes, and annotation-workflow
intermediates are submitted separately and are intentionally absent here.

## Quick verification

Use Python 3.10 or newer. The stored-output verification path uses only the
Python standard library:

```bash
python verify_code_data.py
```

The command verifies:

- 120 serialized lifecycle histories and their validity decisions;
- exact action binding and ActionContract dispatch;
- 14,000 concurrent lifecycle histories and 125 crash trials;
- frozen bounded-model results, including 50,177 composed states and seven
  isolated counterexamples;
- native Mem0/Graphiti checkpoint evidence;
- 2,070 raw-query generations and 16,464 persistent transition/effect rows;
- zero MemKernel effects in 2,426 invalidated attempts and all 1,908
  fresh-current effects;
- the independent OPA replay over 4,334 base decisions and 17,172 one-field
  faults; and
- 18 interface fixtures containing 2,300 poisoned and 2,300 benign traces.

The verifier rereads JSON/JSONL records and SQLite effects. It does not rerun
model inference, model checking, or performance measurements.

## Optional dependencies and reruns

Install the CPU dependencies before running unit tests or framework replays:

```bash
python -m pip install -r requirements-artifact.txt
```

GPU generation is optional and requires locally supplied compatible model
weights:

```bash
python -m pip install -r requirements-gpu.txt
```

The frozen model outputs are included so that reviewers do not need the
original weights or inference servers to verify the reported denominators and
effect outcomes. Individual experiment directories document their runner
arguments and expected files.

## Evidence map

| Claim family | Primary paths |
| --- | --- |
| Reference implementation | `experiments/memauth_bench/src/memauth_bench/` |
| Lifecycle freshness | `experiments/lifecycle_history_v2/` |
| Binding and policy revalidation | `experiments/action_binding_v1/`, `experiments/action_contract_v1/` |
| Concurrency, crash, and runtime | `experiments/durable_authority_reliability/` |
| Bounded models | `formal/` |
| Native checkpoint integration | `experiments/framework_lifecycle_v3/`, `experiments/lifecycle_outcome_v5/` |
| Persistent raw-query matrix | `experiments/open_lifecycle_outcome_v2/` |
| Authority intervention | `experiments/open_authority_intervention_v1/` |
| Independent policy replay | `experiments/opa_composed_guard_v1/` |
| Interface fixtures | `experiments/rq3_interface_coverage/` and referenced probe directories |

`ARTIFACT_MANIFEST.tsv` records each archive member's uncompressed size and
SHA-256 digest. It intentionally does not hash itself.

## Scope

The headline lifecycle endpoint is defined by persisted authority state and
committed SQLite effects; no semantic annotation enters its numerator.
Annotation drafts, private mappings, reviewer identities, internal audits, and
research-history runs are therefore excluded. The artifact supports controlled
mechanism and integration claims, not deployment prevalence, semantic
correctness, or production-scale performance.

## Licenses

Project-created code is MIT-licensed. Project-created data and documentation
are CC BY 4.0 unless a file contains third-party material governed by its
original terms. See `LICENSE` and `THIRD_PARTY_NOTICES.md`.
