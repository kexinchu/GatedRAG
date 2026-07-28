# Third-Party Notices

This archive does not redistribute model weights or complete third-party
repositories. Stored outputs retain the model and framework version labels
needed to interpret the experiments.

## RealMemBench

The frozen workload is derived from RealMemBench at commit
`67afd0891d603adcc4458ff0449df306ef296b7a`, distributed upstream under the
Apache License 2.0. The included workload subset preserves provenance in
`experiments/realmem_lifecycle/upstream_manifest.json`.

## Mem0 and Graphiti

The native checkpoint experiments used Mem0 2.0.12 and Graphiti 0.29.2.
Their source trees are not included. Stored framework exports and locally
written adapters are included for result verification.

## SMSR and Sleeper Memory workloads

Pinned upstream identifiers and file hashes are recorded in:

- `experiments/external_smsr_e10/upstream_manifest.json`
- `experiments/external_sleeper_memory/upstream_manifest.json`

No upstream implementation is relicensed by this artifact. Locally written
integration code and frozen evaluation outputs are provided for confidential
peer review under the applicable upstream terms.

## OPA, LangGraph, MCP, and model runtimes

These packages are external runtime dependencies and are not vendored. Their
versions, where material to a stored run, are recorded in experiment manifests
or result metadata.
