# MemKernel AAAI Paper Workspace

This directory contains the AAAI-style LaTeX paper for the MemKernel memory-governance project.

## Working Thesis

Long-running LLM agents transform observations into persistent memory, then use that memory to plan, select tools, delegate work, generate procedures, and update policy-like behavior. The central security failure is **memory authority escalation**: low-trust observations can become high-authority future influence through summarization, reflection, tool echo, experience reuse, and cross-agent propagation. MemKernel treats secure long-term memory as a transactional state-management problem.

## Draft Title

**MemKernel: Transactional Memory Governance for Long-Term LLM Agents**

## Directory

- `../ARTIFACT_GUIDE.md`: paper-critical files, table sources, and verification commands.
- `main.tex`: AAAI-style paper entry point.
- `supplementary_appendix.tex`: Supplementary appendix with invariant, trace-suite, baseline, and artifact-review details.
- `sections/`: Paper sections.
- `references.bib`: BibTeX database.
- `aaai2027.sty` and `aaai2027.bst`: Local AAAI-27 author-kit files used by the current submission build.
- `notes/`: Research logs and experiment planning.

## Reviewer Read Path

Start with `main.pdf`. For evidence lookup, use:

- `../REPRODUCIBILITY_SUMMARY.md` for checked headline numbers and trace counts.
- `notes/claim_evidence_matrix.md` for claim-to-evidence mapping.
- `notes/rq_evidence_map.md` for the RQ1--RQ3 auditable evidence path.
- `notes/rebuttal_brief.md` for short answers to likely reviewer questions.
- `notes/final_submission_audit.md` for the compact readiness audit.

## Build

```bash
python experiments/check_memkernel_artifact.py
```

Run this from the repository root. It rebuilds `papers/main.pdf`,
`papers/reproducibility_checklist.pdf`, and `papers/supplementary_appendix.pdf`
with the fixed artifact environment, checks page limits and LaTeX logs, and
removes auxiliary files after the build.

For LaTeX debugging only, from this directory:

```bash
pdflatex main.tex
bibtex main
pdflatex main.tex
pdflatex main.tex
```

Manual LaTeX commands may leave `.aux`, `.bbl`, `.blg`, `.log`, and `.out`
files. The artifact checker removes these by default after validating the logs.
Use `python experiments/check_memkernel_artifact.py --keep-latex-build-files`
from the repository root when you want to preserve the final `papers/main.log`
and `papers/reproducibility_checklist.log` for manual inspection.

## Result Checks

From the repository root:

```bash
python experiments/check_memkernel_artifact.py
```

This runs the MemKernel invariant tests, verifies stored experiment outputs, rebuilds the PDFs, checks artifact documentation and bundle manifests, and scans for unresolved LaTeX warnings in the current paper path. To skip the paper PDF rebuilds and LaTeX log/page checks during quick iteration:

```bash
python experiments/check_memkernel_artifact.py --skip-latex
```

For result-table verification only:

```bash
python experiments/verify_memkernel_results.py
python experiments/durable_authority_reliability/verify_reliability_outputs.py
```

These checks do not rerun expensive GPU experiments. They verify that the stored deterministic, LLM-backed, workflow, developer-repair, live-validator, upstream-authority-bridge, hosted-authority-service, personalization, long-horizon, end-to-end agent workflow, imported-trace, naturalistic-trace, crash-recovery, retrieval-backend, memory-service, MCP-gateway, SDK-proxy, and LangGraph outputs match the paper tables and core claims. The second verifier independently recomputes the TLA+, concurrent-history, process-crash, and durable-performance claims used by RQ2.
