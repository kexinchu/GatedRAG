# MemKernel (AAAI-27 Artifact)

Anonymous AAAI-27 submission artifact for **MemKernel**: transactional memory governance for long-term LLM agents.

This repository is organized around the paper and its paper-critical verification path. Default review does **not** rerun GPU experiments; it checks stored outputs, deterministic replays, regenerated tables, and rebuilt PDFs.

## Clone note

One paper-critical stored database exceeds GitHub's 100&nbsp;MB blob limit and is
tracked with **Git LFS**:

`experiments/open_lifecycle_outcome_v2/outputs/lifecycle.sqlite`

```bash
git lfs install
git clone git@github.com:kexinchu/RAP-AAAI27.git
cd RAP-AAAI27
git lfs pull
```

## Quick start

```bash
python -m pip install -r requirements-artifact.txt
python experiments/verify_memkernel_results.py
python experiments/check_memkernel_artifact.py --skip-latex
```

With a local TeX/Poppler toolchain:

```bash
python experiments/check_memkernel_artifact.py
```

## Paper entry points

| File | Role |
|---|---|
| `papers/main.pdf` | Anonymous AAAI-27 main paper |
| `papers/reproducibility_checklist.pdf` | AAAI reproducibility checklist |
| `papers/supplementary_appendix.pdf` | Technical appendix |
| `ARTIFACT_GUIDE.md` | Reviewer verification path and claim map |
| `ARTIFACT_MANIFEST.md` | Paper-critical vs research-history split |
| `REPRODUCIBILITY_SUMMARY.md` | Headline numbers checked by the verifier |
| `SUBMISSION_CHECKLIST.md` | Machine gates and human upload steps |

## Repository layout

- `papers/` — LaTeX sources, figures, tables, and built PDFs
- `experiments/` — harnesses, stored outputs, and verifiers
- `formal/` — formal/model-checking related artifact files
- `requirements-artifact.txt` — CPU/non-GPU review dependencies
- `requirements-gpu.txt` — optional GPU rerun dependencies

## What is tracked

Git tracks the paper-critical file list produced by:

```bash
python experiments/check_memkernel_artifact.py --list-artifact-files
```

Large regenerable or local-only paths such as `states/`, `serve_logs/`, and `memkernel_artifact_bundle.zip` are ignored. Rebuild the upload bundle when needed:

```bash
python experiments/check_memkernel_artifact.py --write-bundle-manifest
python experiments/check_memkernel_artifact.py --write-bundle-zip
python experiments/check_memkernel_artifact.py --check-bundle-zip
```

## License

See `LICENSE` for reuse terms covering code, trace-suite data, stored outputs, and paper artifact files.
