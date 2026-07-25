# LLM Proposal Uncertainty Evidence

This directory contains derived, CPU-only evidence for the LLM-backed proposal
experiments in Table 4 of the paper. The generator reads the stored
`experiments/memauth_bench/outputs_memkernel_llm/*` summaries and proposal
records; it does not rerun any model.

Generated outputs:

- `outputs/llm_proposal_uncertainty.csv`
- `outputs/llm_proposal_uncertainty.json`
- `outputs/llm_proposal_uncertainty.md`

The rows report exact counts and Wilson 95% intervals for proposal-quality
rates such as high-authority request and parse error, plus policy-outcome rates
such as operational contamination and MemKernel benign utility. These intervals
are finite-sample summaries for the stored 200-proposal runs, not repeated-seed
or production-prevalence estimates.
