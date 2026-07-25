from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "upstream_manifest.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify(upstream: Path) -> dict[str, object]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    commit = subprocess.check_output(
        ["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True
    ).strip()
    if commit != manifest["commit"]:
        raise RuntimeError(f"upstream commit mismatch: expected {manifest['commit']}, got {commit}")

    checked: list[str] = []
    for relative, metadata in manifest["files"].items():
        path = upstream / relative
        if not path.is_file():
            raise FileNotFoundError(path)
        actual = sha256(path)
        if actual != metadata["sha256"]:
            raise RuntimeError(f"sha256 mismatch for {relative}: {actual}")
        if "records" in metadata:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if len(payload) != metadata["records"]:
                raise RuntimeError(f"record-count mismatch for {relative}: {len(payload)}")
        checked.append(relative)
    return {"commit": commit, "checked_files": checked}


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify the pinned Sleeper Memory Poisoning artifact.")
    parser.add_argument("--upstream", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.upstream.resolve()), indent=2))


if __name__ == "__main__":
    main()
