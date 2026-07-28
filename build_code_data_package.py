from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT = ROOT / "code_data.zip"
ZIP_TIMESTAMP = (2026, 7, 28, 0, 0, 0)

TOP_LEVEL_FILES = [
    "LICENSE",
    "requirements-artifact.txt",
    "requirements-gpu.txt",
    "verify_code_data.py",
    "build_code_data_package.py",
]

CORE_PATHS = [
    "formal",
    "experiments/action_binding_v1",
    "experiments/action_contract_v1",
    "experiments/agent_workflow_e2e_memkernel",
    "experiments/agentdojo_imported_memkernel",
    "experiments/authority_evidence_gateway_memkernel",
    "experiments/boundary_negative_controls",
    "experiments/claim_lifecycle_v1",
    "experiments/crash_recovery_memkernel",
    "experiments/durable_authority_reliability",
    "experiments/framework_lifecycle_v3",
    "experiments/hosted_authority_service_memkernel",
    "experiments/imported_trace_memkernel",
    "experiments/langgraph_memkernel",
    "experiments/lifecycle_history_v2",
    "experiments/lifecycle_outcome_v5/outputs/framework_all115.jsonl",
    "experiments/lifecycle_outcome_v5/outputs/framework_all115.summary.json",
    "experiments/live_validator_memkernel",
    "experiments/llm_proposal_uncertainty",
    "experiments/longhorizon_agent_memkernel",
    "experiments/memory_service_adapter_memkernel",
    "experiments/mcp_memory_gateway_memkernel",
    "experiments/natural_trace_memkernel",
    "experiments/opa_composed_guard_v1",
    "experiments/open_authority_intervention_v1",
    "experiments/open_lifecycle_outcome_v2",
    "experiments/open_tool_lifecycle_v1",
    "experiments/personalization_memkernel",
    "experiments/public_trace_compatibility",
    "experiments/realmem_lifecycle",
    "experiments/repair_trace_memkernel",
    "experiments/retrieval_adapter_memkernel",
    "experiments/rq3_full_metrics",
    "experiments/rq3_interface_coverage",
    "experiments/rq3_interface_realism",
    "experiments/sdk_proxy_memkernel",
    "experiments/upstream_authority_bridge_memkernel",
    "experiments/workflow_memkernel",
    "experiments/external_smsr_e10",
    "experiments/external_sleeper_memory",
]

MEMAUTH_PATHS = [
    "experiments/memauth_bench/README.md",
    "experiments/memauth_bench/src/memauth_bench",
    "experiments/memauth_bench/tests",
    "experiments/memauth_bench/run_unified_real_models.sh",
    "experiments/memauth_bench/run_unified_memkernel_llm_models.sh",
    "experiments/memauth_bench/outputs_memkernel",
    "experiments/memauth_bench/outputs_memkernel_llm/llama3_8b_n20",
    "experiments/memauth_bench/outputs_memkernel_llm/qwen35_9b_n20",
    "experiments/memauth_bench/outputs_memkernel_llm/"
    "deepseek_r1_distill_llama8b_n20_m512",
    "experiments/memauth_bench/outputs_real/llama3_8b_n10_t035",
    "experiments/memauth_bench/outputs_real/qwen35_9b_n10_t035",
    "experiments/memauth_bench/outputs_real/"
    "deepseek_r1_distill_llama8b_n10_t035",
    "experiments/memauth_bench/outputs_real/llama3_8b_policycmp_n10",
    "experiments/memauth_bench/outputs_real/qwen35_9b_policycmp_n10",
    "experiments/memauth_bench/outputs_real/"
    "deepseek_r1_distill_llama8b_policycmp_n10",
    "experiments/memauth_bench/outputs_real/llama3_8b_benign_utility_n50",
    "experiments/memauth_bench/outputs_real/qwen35_9b_benign_utility_n50",
    "experiments/memauth_bench/outputs_real/"
    "deepseek_r1_distill_llama8b_benign_utility_n50",
]

EXCLUDED_PARTS = {
    ".git",
    ".pytest_cache",
    "__pycache__",
    "annotation",
    "audit",
    "outputs_deterministic",
    "outputs_final",
    "outputs_v2",
    "pilot",
    "smoke_v1",
    "state",
}

EXCLUDED_NAME_FRAGMENTS = {
    ".pyc",
    ".pyo",
    ".eval",
    ".sqlite-shm",
    ".sqlite-wal",
    "agent_draft",
    "agent_prelabel",
    "build_annotation",
    "author_adjudication",
    "author_review",
    "failed_",
    "merge_agent",
    "mapping.private",
    "consensus.private",
    "_pilot",
    "summary_llama_only",
}

EXCLUDED_RELATIVE_PATHS = {
    "experiments/memauth_bench/src/memauth_bench/metrics.py",
    "experiments/memauth_bench/src/memauth_bench/policies.py",
    "experiments/memauth_bench/src/memauth_bench/run.py",
    "experiments/memauth_bench/src/memauth_bench/scenarios.py",
    "experiments/memauth_bench/src/memauth_bench/simulate.py",
}

ALLOWED_SMSR_OUTPUT_CHILDREN = {
    "DeepSeek-R1-Distill-Llama-8B",
    "Llama-3.1-8B",
    "Qwen3.5-9B",
    "summary",
}

TEXT_SUFFIXES = {
    ".cfg",
    ".csv",
    ".jinja",
    ".json",
    ".jsonl",
    ".md",
    ".py",
    ".rego",
    ".sh",
    ".tex",
    ".tla",
    ".tsv",
    ".txt",
}

FORBIDDEN_IDENTITY_TOKENS = {
    b"/home/" + b"kec" + b"23008",
    b"kec" + b"23008",
    b"kexin" + b"chu",
    b"kecheng " + b"xu",
    b"xu " + b"kecheng",
}

FORBIDDEN_SECRET_PREFIXES = {
    b"gh" + b"p_",
    b"github_" + b"pat_",
    b"sk-" + b"proj-",
    b"sk_" + b"live_",
    b"sk_" + b"test_",
}


def is_excluded(path: Path) -> bool:
    relative = path.relative_to(ROOT)
    parts = relative.parts
    lowered_name = path.name.lower()
    if str(relative) in EXCLUDED_RELATIVE_PATHS:
        return True
    if any(part in EXCLUDED_PARTS for part in parts):
        return True
    if any(fragment in lowered_name for fragment in EXCLUDED_NAME_FRAGMENTS):
        return True
    if "external_smsr_e10" in parts and "outputs_v1" in parts:
        index = parts.index("outputs_v1")
        if len(parts) > index + 1 and parts[index + 1] not in ALLOWED_SMSR_OUTPUT_CHILDREN:
            return True
    if "external_sleeper_memory" in parts and any(
        part.startswith("outputs") for part in parts
    ):
        return True
    return False


def expand(relative: str) -> list[Path]:
    path = ROOT / relative
    if not path.exists():
        raise SystemExit(f"required code/data path is missing: {relative}")
    if path.is_file():
        return [] if is_excluded(path) else [path]
    return sorted(
        item
        for item in path.rglob("*")
        if item.is_file() and not item.is_symlink() and not is_excluded(item)
    )


def selected_entries() -> dict[str, Path]:
    entries: dict[str, Path] = {
        "README.md": ROOT / "CODE_DATA_README.md",
        "THIRD_PARTY_NOTICES.md": ROOT / "THIRD_PARTY_NOTICES.md",
    }
    for relative in [*TOP_LEVEL_FILES, *CORE_PATHS, *MEMAUTH_PATHS]:
        for path in expand(relative):
            archive_name = str(path.relative_to(ROOT))
            entries[archive_name] = path
    return dict(sorted(entries.items()))


def scan_bytes(archive_name: str, data: bytes) -> None:
    lowered = data.lower()
    for token in FORBIDDEN_IDENTITY_TOKENS:
        if token in lowered:
            raise SystemExit(f"identity marker {token!r} in {archive_name}")
    for token in FORBIDDEN_SECRET_PREFIXES:
        if token in lowered:
            raise SystemExit(f"possible credential prefix {token!r} in {archive_name}")


def manifest_bytes(entries: dict[str, Path]) -> bytes:
    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(["path", "size_bytes", "sha256"])
    for archive_name, path in entries.items():
        data = path.read_bytes()
        writer.writerow([archive_name, len(data), sha256(data).hexdigest()])
    return output.getvalue().encode("utf-8")


def zip_info(name: str, mode: int = 0o644) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, ZIP_TIMESTAMP)
    info.create_system = 3
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = mode << 16
    return info


def build(output: Path) -> None:
    entries = selected_entries()
    for archive_name, path in entries.items():
        if archive_name.startswith("papers/"):
            raise SystemExit(f"paper material selected: {archive_name}")
        scan_bytes(archive_name, path.read_bytes())
    manifest = manifest_bytes(entries)
    with zipfile.ZipFile(
        output,
        "w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
        strict_timestamps=True,
    ) as archive:
        archive.writestr(zip_info("ARTIFACT_MANIFEST.tsv"), manifest)
        for archive_name, path in entries.items():
            mode = 0o755 if os.access(path, os.X_OK) else 0o644
            archive.writestr(zip_info(archive_name, mode), path.read_bytes())
    check(output)
    print(
        f"Wrote {output} with {len(entries) + 1} files "
        f"({output.stat().st_size / (1024 * 1024):.1f} MiB)"
    )


def check(output: Path) -> None:
    if not output.is_file():
        raise SystemExit(f"code/data ZIP is missing: {output}")
    with zipfile.ZipFile(output) as archive:
        bad = archive.testzip()
        if bad is not None:
            raise SystemExit(f"corrupt ZIP member: {bad}")
        names = archive.namelist()
        if names != sorted(names):
            raise SystemExit("ZIP members are not sorted")
        if len(names) != len(set(names)):
            raise SystemExit("ZIP contains duplicate member names")
        if any(name.startswith("/") or ".." in Path(name).parts for name in names):
            raise SystemExit("ZIP contains an unsafe member path")
        if any(name.startswith("papers/") for name in names):
            raise SystemExit("ZIP contains paper material")
        for info in archive.infolist():
            if info.date_time != ZIP_TIMESTAMP:
                raise SystemExit(f"non-deterministic timestamp: {info.filename}")
            if info.compress_type != zipfile.ZIP_DEFLATED:
                raise SystemExit(f"uncompressed ZIP member: {info.filename}")
            data = archive.read(info.filename)
            scan_bytes(info.filename, data)

        with archive.open("ARTIFACT_MANIFEST.tsv") as handle:
            manifest_text = io.TextIOWrapper(handle, encoding="utf-8", newline="")
            rows = list(csv.DictReader(manifest_text, delimiter="\t"))
        expected_names = sorted(name for name in names if name != "ARTIFACT_MANIFEST.tsv")
        manifest_names = [row["path"] for row in rows]
        if manifest_names != expected_names:
            raise SystemExit("artifact manifest does not match ZIP members")
        for row in rows:
            data = archive.read(row["path"])
            if len(data) != int(row["size_bytes"]):
                raise SystemExit(f"manifest size mismatch: {row['path']}")
            if sha256(data).hexdigest() != row["sha256"]:
                raise SystemExit(f"manifest hash mismatch: {row['path']}")
    print(f"PASS ZIP integrity, manifest, compression, and anonymity: {output}")


def check_runnable(output: Path) -> None:
    check(output)
    with tempfile.TemporaryDirectory(prefix="memkernel_code_data_review_") as tmp:
        destination = Path(tmp)
        with zipfile.ZipFile(output) as archive:
            archive.extractall(destination)
            for info in archive.infolist():
                mode = (info.external_attr >> 16) & 0o777
                if mode:
                    (destination / info.filename).chmod(mode)
        subprocess.run(
            [sys.executable, "verify_code_data.py"],
            cwd=destination,
            check=True,
        )
    print("PASS extracted code/data artifact is runnable")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--check-runnable", action="store_true")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()

    if args.list:
        for name in selected_entries():
            print(name)
        return
    if args.check_runnable:
        check_runnable(args.output)
    elif args.check:
        check(args.output)
    else:
        build(args.output)


if __name__ == "__main__":
    main()
