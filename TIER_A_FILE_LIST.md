# Tier A anonymous release file plan

Local cleanup for an anonymized, reviewable open-source tree.
Anonymous linking is done separately. **Do not push until you explicitly ask.**

Generated from:

```bash
python experiments/check_memkernel_artifact.py --list-artifact-files
```

Snapshot after local cleanup: **1798 KEEP paths** (see `TIER_A_KEEP.txt`).

---

## KEEP (Tier A)

All paper-critical artifact files except the DROP set below.

### Root

- `LICENSE` (Anonymous Authors)
- `README.md` (redacted clone URL)
- `ARTIFACT_GUIDE.md`
- `ARTIFACT_MANIFEST.md`
- `ARTIFACT_BUNDLE_MANIFEST.tsv` *(regenerate before final release)*
- `REPRODUCIBILITY_SUMMARY.md`
- `SUBMISSION_CHECKLIST.md`
- `requirements-artifact.txt`
- `requirements-gpu.txt`
- `.gitignore`
- `.gitattributes` (Git LFS for `lifecycle.sqlite`)

### Paper

- `papers/main.tex`, `papers/main.pdf`
- `papers/reproducibility_checklist.tex`, `.pdf`
- `papers/supplementary_appendix.tex`, `.pdf`
- `papers/sections/`, `papers/tables/`, `papers/appendix/` (if present)
- `papers/aaai2027.sty`, `papers/aaai2027.bst`
- `papers/references.bib` *(self-cites removed)*
- `papers/README.md`
- `papers/notes/{claim_evidence_matrix,claim_strength_audit,design_evaluation_alignment_audit,final_submission_audit,rebuttal_brief,reviewer_risk_audit,rq_evidence_map,bibliography_audit}.md`
- `papers/figures/` (currently referenced: `memkernel_architecture.tex`, `memkernel_contention.pdf`, `rq1_main_effectiveness_b.pdf` / `.png`)

### Code + stored outputs + formal

- Entire remaining `experiments/` paper-critical tree from the artifact list
- `formal/`

Full path list: `TIER_A_KEEP.txt` (1798 lines).

---

## DROP (removed from Tier A index)

| Path | Action taken locally |
|---|---|
| `AUTHOR_REVIEW_HANDOFF.md` | `git rm --cached`; moved to `.local_author_only/` |
| `AUTHOR_REVIEW_PRIORITY.md` | same |
| `notes/agent-os-memory-security-aaai-note.md` | same |

Also removed from `ARTIFACT_MANIFEST.md` and `experiments/check_memkernel_artifact.py` required-path lists.

---

## REDACT (done locally)

| Item | Change |
|---|---|
| `README.md` | Clone URL → `<REPOSITORY_URL>` / `<REPOSITORY_DIR>` |
| `papers/references.bib` | Deleted unused `chu2025safekv`, `chu2025mcam`, `chu2026contextroute` |
| `.gitignore` | Ignore `figure-studio-runs/`, author-only files, `.local_author_only/` |

### Still required before anonymous push (not done here)

- Prefer an **orphan** commit with `user.name=Anonymous` / noreply email if the anonymous link exposes git history
- Regenerate `ARTIFACT_BUNDLE_MANIFEST.tsv` after final tree freeze
- Confirm working-tree paper edits (~100 local modifications) are intentional before release
- Optional: scrub PDF metadata via artifact checker rebuild

---

## OPTIONAL_DROP (still in KEEP / artifact for gate compatibility)

Unused by current `.tex` `\includegraphics` / `\input`, but still under `papers/figures/` so the artifact directory scan keeps them:

- `lifecycle_causal_diagnostic.*`
- `lifecycle_causal_e10.*`
- `lifecycle_overall_effectiveness.*`
- `rq1_main_effectiveness.pdf` / `.png` (combined)
- `rq1_main_effectiveness_a.*` (panel a no longer in `07_experiments.tex`)
- `rq3_interface_coverage*.pdf`
- `smsr_e10_outcomes.*`, `smsr_e10_overall.*`

Leave in place unless you also narrow the checker’s `papers/figures` policy.

---

## Never in Tier A (already ignored)

- `states/`, `serve_logs/`, `memkernel_artifact_bundle.zip`
- `research/`, `.agents/`, `figure-studio-runs/`
- `experiments/**` research-history pilots / `outputs_v2` / smoke trees
- `.local_author_only/`

---

## Local verification commands (no push)

```bash
# identity scan on the would-be keep set
python experiments/check_memkernel_artifact.py --list-artifact-files \
  | tr '\n' '\0' | xargs -0 rg -n 'kec23008|kexinchu|chukexin|Chu, Kexin' || echo OK

# optional integrity (may fail until PDFs/manifest refreshed)
python experiments/check_memkernel_artifact.py --skip-latex
```

---

## Status

- Local REDACT + DROP applied
- Index deletions staged via `git rm --cached` (AUTHOR_REVIEW + agent-os note)
- **Not committed, not pushed**
