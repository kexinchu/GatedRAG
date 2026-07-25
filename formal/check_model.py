from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
POSITIVE = ["MemKernelAuthority.cfg", "ReceiverEpoch.cfg"]
NEGATIVE = {
    "NoEpoch.cfg": "Invariant UsePointSoundness is violated",
    "NoReceiverEpoch.cfg": "Invariant UsePointSoundness is violated",
    "NoLeaseEpoch.cfg": "Invariant UsePointSoundness is violated",
    "NoEvidenceEpoch.cfg": "Invariant UsePointSoundness is violated",
    "NoCascade.cfg": "Invariant RevocationClosure is violated",
    "NonAtomicRecovery.cfg": "Invariant NoRecoveryResurrection is violated",
}
WITNESSES = {
    "ReachableValidDispatch.cfg": "Invariant NoSuccessfulDispatch is violated",
    "ReachableStaleReject.cfg": "Invariant NoStaleRejection is violated",
}


def run(jar: Path, config: str) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory(prefix="memkernel_tlc_") as metadir:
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
                str(ROOT / "MemKernelAuthority.tla"),
            ],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Check MemKernel's TLA+ authority model.")
    parser.add_argument("--jar", type=Path, required=True, help="Path to the official tla2tools.jar")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "model_check_results.json",
        help="Machine-readable result summary",
    )
    args = parser.parse_args()
    if not args.jar.is_file():
        raise SystemExit(f"TLA+ tools jar not found: {args.jar}")

    summary: dict[str, object] = {
        "tlc_tool": args.jar.name,
        "positive": [],
        "mutations": [],
        "witnesses": [],
    }
    for config in POSITIVE:
        result = run(args.jar, config)
        if result.returncode != 0 or "Model checking completed. No error has been found." not in result.stdout:
            raise SystemExit(f"positive model failed: {config}\n{result.stdout}")
        state_matches = re.findall(
            r"([0-9,]+) states generated, ([0-9,]+) distinct states found", result.stdout
        )
        depth_matches = re.findall(r"depth of the complete state graph search is ([0-9]+)", result.stdout)
        generated, distinct = state_matches[-1] if state_matches else ("0", "0")
        row = {
            "config": config,
            "result": "pass",
            "generated_states": int(generated.replace(",", "")),
            "distinct_states": int(distinct.replace(",", "")),
            "depth": int(depth_matches[-1]) if depth_matches else 0,
        }
        cast_rows = summary["positive"]
        assert isinstance(cast_rows, list)
        cast_rows.append(row)
        print(f"PASS {config}: {row['generated_states']} generated, {row['distinct_states']} distinct")

    for config, witness in NEGATIVE.items():
        result = run(args.jar, config)
        if result.returncode == 0 or witness not in result.stdout:
            raise SystemExit(f"negative model did not expose {witness}: {config}\n{result.stdout}")
        print(f"EXPECTED COUNTEREXAMPLE {config}: {witness}")
        mutation_rows = summary["mutations"]
        assert isinstance(mutation_rows, list)
        mutation_rows.append({"config": config, "result": "expected_counterexample", "witness": witness})

    for config, witness in WITNESSES.items():
        result = run(args.jar, config)
        if result.returncode == 0 or witness not in result.stdout:
            raise SystemExit(f"non-vacuity witness was not reachable: {config}\n{result.stdout}")
        print(f"REACHABLE WITNESS {config}: {witness}")
        witness_rows = summary["witnesses"]
        assert isinstance(witness_rows, list)
        witness_rows.append({"config": config, "result": "reachable", "witness": witness})

    args.output.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
