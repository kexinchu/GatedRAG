# MemKernel Submission Checklist

This checklist separates machine-verified artifact readiness from human submission steps.

## Official AAAI-27 Baseline

Baseline refreshed on 2026-07-28 from the AAAI-27 Main Technical Track call,
Submission Instructions, Supplementary Material page, and Author Kit 27.

Pinned official files:

- Author Kit ZIP SHA-256:
  `e28c6ac9bc6eb3b4e2d849547d2cefb5162610ee39d0a12e0dc62d1126b44a7d`.
- `aaai2027.sty` SHA-256:
  `391bce82815bf698b8e382dd3ae7e30c75d7ab46df140cb295b1266016bc8623`.
- `aaai2027.bst` SHA-256:
  `5db7765ba99de5c1e4686f9b3940a0add9c5e702f2164514462bec130ccb6e3c`.
- Unanswered official reproducibility-checklist template SHA-256:
  `06a3459158089bf1c64b738986118f1d1566e816da4b710c6397561e33c3d5e6`.

Official review-submission requirements applied here:

- The main PDF is anonymous, US Letter, two-column AAAI-27 submission style,
  at most 9 pages, with no more than 7 pages of non-reference content.
- Pages 8--9 contain references only; acknowledgments are omitted.
- The PDF uses version 1.5 or later, is not encrypted, embeds every font, and
  contains no Type 3, CID/Identity-H, embedded-link, or bookmark objects.
- The required AAAI preamble is preserved, including `\def\UrlFont{\rm}`;
  official style and bibliography files are byte-for-byte pinned above.
- Main-paper source contains no disallowed layout commands, negative caption or
  section spacing, whole-table resizing, or LaTeX-side figure cropping.
- Figure labels are at least 9pt, drawing strokes are at least 0.5pt, and
  colored text/lines use at least 4.5:1 contrast. Tables use 9pt or 10pt type.
- The main submission contains no pointer to web-hosted supplementary material,
  including anonymous repositories. Supplementary document and code/data ZIP
  are uploaded separately and the main paper remains self-contained.
- The official reproducibility checklist is uploaded separately. Its template
  is unchanged except for the 31 permitted response fields.
- Only the main PDF is required during review; a single-source camera-ready
  archive is a post-acceptance requirement and is not this code/data package.

Human-only policy checks remain outside automation: author/reviewer
registration, the ten-submission cap, absence of simultaneous archival review,
overlap with other submissions, ethical declarations, and final OpenReview
field contents.

## Machine-Verified Gates

Run from the repository root:

```bash
python experiments/check_memkernel_artifact.py
```

The default gate verifies:

- MemKernel invariant tests and workflow/developer-repair/live-validator/upstream-authority-bridge/hosted-authority-service/end-to-end-agent-workflow/imported-trace/naturalistic-trace/crash-recovery/personalization/retrieval-backend/memory-service/MCP-gateway/SDK-proxy replay checks pass.
- The replay suite covers transaction-boundary bypass surfaces across validators, upstream and hosted authority records, workflows, imported and naturalistic traces, durable recovery, personalization, retrieval, service APIs, MCP tools, SDK-shaped calls, and framework persistence.
- SQLite durable store adapter tests pass for persisted scoped views, lease expiry, and rollback closure.
- SQLite FTS retrieval adapter tests pass for indexed text filtered through MemKernel scoped views.
- Long-horizon agent trace replay passes for six-session observation, validation, reflection, planning, correction/expiry, retrieval, and final-action traces.
- Imported-trace replay passes for external JSONL event-schema ingestion into MemKernel transaction replay.
- Personalization replay passes for confirmed low-origin preference utility and third-party preference quarantine.
- Memory-service replay passes for production-shaped add/search/update/delete API governance.
- MCP-gateway replay passes for real FastMCP in-process `memory.add/validate/update/delete/tick/search` tool-call governance.
- SDK-proxy replay passes for profile-memory, session-memory, and vector-store-style SDK-shaped add/search/update/delete API governance.
- Hosted authority-service replay passes for signed authority-record and memory-service endpoint governance.
- Stored numeric outputs match paper tables and core claims.
- Headline numeric claims in prose match the verifier's checked phrases.
- Paper-critical tables match their generators or rendering functions.
- Paper-critical manifest paths exist.
- The checker's paper-critical path list matches `ARTIFACT_MANIFEST.md`.
- `ARTIFACT_BUNDLE_MANIFEST.tsv` matches current paper-critical file sizes and SHA-256 hashes.
- The generated paper-critical file list excludes research-history logs and exploratory outputs.
- Paper-critical stored-output directories contain the expected non-empty files.
- Non-GPU reproduction CLI commands pass smoke checks in temporary directories.
- The default artifact review path remains CPU/non-GPU stored-output
  verification plus deterministic replays, regenerated tables, PDF rebuilds,
  manifest checks, zip checks, and extracted-bundle execution.
- Python sources compile.
- The optional GPU rerun script is executable, has valid shell syntax, and points to the three paper-critical 8B/9B-class model directories under `MODEL_ROOT`.
- The paper PDF rebuilds with BibTeX under the official AAAI-27 submission style.
- `papers/main.pdf` is checked at the 9-page submission limit, with Conclusion
  complete by page 7 and later pages restricted to the bibliography.
- US Letter size, PDF 1.5+, no encryption, embedded Type 1 fonts, clean identity
  metadata, and absence of link/bookmark objects are checked.
- The official `aaai2027.sty` and `aaai2027.bst` SHA-256 values are checked.
- Final LaTeX logs contain no unresolved citations, unresolved references, or overfull boxes.
- The reproducibility-checklist PDF rebuilds under the official AAAI-27 submission style.
- `papers/reproducibility_checklist.pdf` is checked at the 2-page reproducibility-checklist limit.
- The supplementary appendix PDF rebuilds under the official AAAI-27 submission style.
- `papers/supplementary_appendix.pdf` is a separate technical-appendix submission; the artifact uses a 20-page runaway guard rather than asserting an unofficial five-page limit.
- The LaTeX log has no warning markers scanned by the checker.
- Paper source uses official AAAI-27 submission mode and avoids machine-checkable AAAI-disallowed packages, commands, and manual bibliography-style overrides.
- The reproducibility checklist contains exactly 31 answers and reconstructs
  byte-for-byte to the official template after those response fields are reset.
- LaTeX auxiliary files are removed after the log and page-count checks unless explicitly preserved for debugging.
- `papers/main.tex` remains in anonymous-submission form.
- `papers/main.pdf` text and metadata remain anonymous and have no stale markers or local path markers scanned by the checker.
- `papers/main.pdf` text has no visible unresolved citation/reference forms such as `??`, `(?)`, `[?]`, `Table ??`, or `Section ??`.
- Paper-critical text has no stale project markers scanned by the checker.
- Paper-critical artifact files and stored outputs have no local user path markers scanned by the checker.
- Official `aaai2027.sty` and `aaai2027.bst` files are included in the paper-critical artifact list.
- `papers/reproducibility_checklist.tex` and `.pdf` are included in the paper-critical artifact list.
- `LICENSE` is included in the artifact bundle and states reuse terms for code, trace-suite data, stored outputs, and paper artifact files.

After final edits, run the bundle-specific gates:

```bash
python experiments/check_memkernel_artifact.py --write-bundle-manifest
python experiments/check_memkernel_artifact.py --write-bundle-zip
python experiments/check_memkernel_artifact.py --check-bundle-zip
python experiments/check_memkernel_artifact.py --check-bundle-runnable
```

These bundle-specific gates verify:

- `memkernel_artifact_bundle.zip` is generated with fixed entry timestamps and matches the current paper-critical file list.
- `memkernel_artifact_bundle.zip` can be extracted to a temporary directory and pass the full artifact checker from that extracted copy.

## Human Submission Steps

Before submitting to AAAI:

- Confirm `papers/aaai2027.sty` and `papers/aaai2027.bst` still match the current official AAAI-27 author kit.
- Rebuild `papers/main.pdf`, `papers/reproducibility_checklist.pdf`, and `papers/supplementary_appendix.pdf` under the official style and rerun the artifact gate.
- For manual final-log inspection, rerun `python experiments/check_memkernel_artifact.py --keep-latex-build-files`; the default gate validates LaTeX logs before cleanup, while this mode preserves `papers/main.log` and `papers/reproducibility_checklist.log`.
- Confirm the final AAAI package still passes the automated text, metadata, anonymization, and local-path scans.
- Confirm the official-template reproducibility checklist answers still match
  the final artifact, GPU rerun path, and deterministic replay framing.
- Recheck bibliography metadata for recently updated arXiv or conference versions, especially high-risk recent arXiv references that carry the novelty boundary.
- Review `papers/notes/bibliography_audit.md` before finalizing references.
- Confirm the second-pass public-source check in `papers/notes/bibliography_audit.md` still matches the cited authority-plane and memory-governance papers used to position MemKernel.
- Re-read `papers/notes/reviewer_risk_audit.md` and confirm whether any optional external-validity additions are available before submission.
- Re-read `papers/notes/rebuttal_brief.md` and confirm the short reviewer responses still match the final paper, tables, and artifact scope.
- Inspect `python experiments/check_memkernel_artifact.py --list-artifact-files` before packaging the artifact.
- Refresh `ARTIFACT_BUNDLE_MANIFEST.tsv` with `python experiments/check_memkernel_artifact.py --write-bundle-manifest` after final edits.
- Generate the upload bundle with `python experiments/check_memkernel_artifact.py --write-bundle-zip`.
- Validate the upload bundle with `python experiments/check_memkernel_artifact.py --check-bundle-zip`.
- Validate reviewer-style bundle execution with `python experiments/check_memkernel_artifact.py --check-bundle-runnable`.
- Confirm optional GPU-backed rerun instructions still point to `experiments/memauth_bench/run_unified_real_models.sh` and `experiments/memauth_bench/run_unified_memkernel_llm_models.sh`, while the default artifact path remains stored-output verification.
- Confirm ModelScope model-source pointers for `Qwen/Qwen3.5-9B` and `deepseek-ai/DeepSeek-R1-Distill-Llama-8B`, plus the local `MODEL_ROOT` directory names, before any public artifact or camera-ready release.
- Confirm the camera-ready public release uses the intended code/data license terms from `LICENSE`.

## Portal Upload Envelope

Use this envelope as the final human handoff after all machine gates pass.

Primary upload files:

- `papers/main.pdf`: anonymous AAAI-27 submission paper, currently checked at 9 pages.
- `papers/reproducibility_checklist.pdf`: AAAI reproducibility checklist, currently checked at 2 pages.
- `papers/supplementary_appendix.pdf`: supplementary appendix with invariant, trace-construction, and baseline/negative-control details.
- `memkernel_artifact_bundle.zip`: generated artifact bundle with fixed zip entry timestamps and verified extracted-bundle execution.
- `ARTIFACT_BUNDLE_MANIFEST.tsv`: SHA-256/size ledger for paper-critical files, useful as an auxiliary audit record if the portal allows supplementary metadata.

Do not upload as paper-critical evidence:

- `serve_logs/`
- `MotivationTest/`
- exploratory smoke/pilot outputs listed under "Research History" in `ARTIFACT_MANIFEST.md`
- local model weights or private `MODEL_ROOT` directories
- LaTeX auxiliary files such as `.aux`, `.bbl`, `.blg`, `.log`, and `.out`

Final terminal-side hash check:

```bash
sha256sum papers/main.pdf papers/reproducibility_checklist.pdf ARTIFACT_BUNDLE_MANIFEST.tsv memkernel_artifact_bundle.zip
```

For a complete supplement-aware local ledger, also record:

```bash
sha256sum papers/supplementary_appendix.pdf
```

After any edit to the paper, notes, verifier, checker, stored outputs, manifest,
or artifact guide, regenerate the manifest and zip and rerun reviewer-style
bundle execution before upload.

## Current Residual Risks

- Trace realism remains the main external-validity risk. The artifact covers live-validator, upstream-authority-bridge, hosted-authority-service, end-to-end-agent-workflow, imported-trace, naturalistic-trace, crash-recovery, personalization, retrieval-backend, memory-service, MCP-gateway, SDK-proxy, framework-persistence, and six-session long-horizon traces in addition to the core MemKernel-State suite, but these are still controlled probes. Imported and naturalistic traces are fixtures rather than production logs; hosted authority-service replay uses a local HTTP-shaped endpoint fixture rather than a production upstream service; MCP-gateway replay is real FastMCP in-process invocation rather than production MCP deployment or production-log evidence; SDK-proxy replay is SDK-shape compatibility evidence rather than production SDK evidence; and crash recovery is a SQLite close/reopen replay rather than a power-loss durability study.
- Validators are modeled as trusted external inputs; deployments must instantiate domain-specific validators.
- Signed, typed, and origin-bound systems are positioned as complementary inputs rather than fully reimplemented baselines.
- MemKernel is a governance layer for memory-state transitions, not a replacement for memory OS resource management, vector indexing, context compression, tool sandboxing, or ordinary access control.
- PDF metadata currently passes the artifact checker; final portal-side metadata cleaning may still be required by AAAI instructions.
