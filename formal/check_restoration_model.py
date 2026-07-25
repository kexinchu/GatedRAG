from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def run(jar: Path, config: str) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory(prefix="memkernel_restoration_tlc_") as metadir:
        return subprocess.run(
            [
                "java",
                "-XX:+UseParallelGC",
                "-cp",
                str(jar),
                "tlc2.TLC",
                "-workers",
                "auto",
                "-metadir",
                metadir,
                "-config",
                str(ROOT / config),
                str(ROOT / "MemKernelRestoration.tla"),
            ],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )


def states(output: str) -> dict[str, int]:
    matches = re.findall(r"([0-9,]+) states generated, ([0-9,]+) distinct states found", output)
    generated, distinct = matches[-1]
    return {
        "generated_states": int(generated.replace(",", "")),
        "distinct_states": int(distinct.replace(",", "")),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "restoration_model_results.json")
    args = parser.parse_args()
    rows = []
    for config in ("MemKernelRestoration.cfg", "NoRestoreEpoch.cfg"):
        positive = run(args.jar, config)
        if positive.returncode != 0 or "No error has been found" not in positive.stdout:
            raise SystemExit(positive.stdout)
        rows.append({"config": config, "result": "pass", **states(positive.stdout)})
    expected = {
        "NoClaimEpoch.cfg": "Invariant ClaimTimeSoundness is violated",
        "ReachableRestoredUse.cfg": "Invariant NoValidRestoredUse is violated",
        "ReachablePostClaimBoundary.cfg": "Invariant NoPostClaimBoundary is violated",
    }
    for config, witness in expected.items():
        result = run(args.jar, config)
        if result.returncode == 0 or witness not in result.stdout:
            raise SystemExit(f"missing expected witness {config}:\n{result.stdout}")
        rows.append({"config": config, "result": "expected_witness", "witness": witness, **states(result.stdout)})
    output = {"model": "MemKernelRestoration", "rows": rows}
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(output, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
