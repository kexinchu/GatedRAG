from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "upstream_manifest.json").read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify(upstream: Path) -> None:
    upstream = upstream.resolve()
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=upstream,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if head != MANIFEST["commit"]:
        raise RuntimeError(f"SMSR commit mismatch: expected {MANIFEST['commit']}, found {head}")
    for relative, expected in MANIFEST["files"].items():
        path = upstream / relative
        if not path.is_file():
            raise RuntimeError(f"missing pinned SMSR file: {relative}")
        actual = sha256(path)
        if actual != expected:
            raise RuntimeError(f"SMSR file hash mismatch for {relative}: {actual}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify the pinned official SMSR checkout.")
    parser.add_argument("--upstream", type=Path, required=True)
    args = parser.parse_args()
    verify(args.upstream)
    print(f"PASS pinned SMSR upstream {MANIFEST['commit']}")


if __name__ == "__main__":
    main()
