from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MODULE = ROOT / "MemKernelEndToEnd.tla"
POSITIVE = ["MemKernelEndToEnd.cfg"]
MUTATIONS = {
    "NoEndToEndLifecycleRevalidation.cfg": "Invariant DispatchIntegrity is violated",
    "NoEndToEndPolicyRevalidation.cfg": "Invariant DispatchIntegrity is violated",
    "NoEndToEndSupportBinding.cfg": "Invariant DispatchIntegrity is violated",
    "NoEndToEndContentBinding.cfg": "Invariant DispatchIntegrity is violated",
    "NoEndToEndContextBinding.cfg": "Invariant DispatchIntegrity is violated",
    "NoEndToEndActionBinding.cfg": "Invariant DispatchIntegrity is violated",
    "NoEndToEndMediation.cfg": "Invariant DispatchIntegrity is violated",
}
WITNESSES = {
    "ReachableEndToEndValidDispatch.cfg": "Invariant NoValidDispatch is violated",
    "ReachableEndToEndStaleReject.cfg": "Invariant NoStaleReject is violated",
}


def run(jar: Path, config: str) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory(prefix="memkernel_end_to_end_tlc_") as metadir:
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
                str(MODULE),
            ],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )


def state_counts(output: str) -> tuple[int, int, int]:
    matches = re.findall(
        r"([0-9,]+) states generated, ([0-9,]+) distinct states found",
        output,
    )
    depths = re.findall(
        r"depth of the complete state graph search is ([0-9]+)",
        output,
    )
    generated, distinct = matches[-1] if matches else ("0", "0")
    return (
        int(generated.replace(",", "")),
        int(distinct.replace(",", "")),
        int(depths[-1]) if depths else 0,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the composed bounded end-to-end MemKernel TLC matrix."
    )
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "end_to_end_model_results.json",
    )
    args = parser.parse_args()
    if not args.jar.is_file():
        raise SystemExit(f"TLA+ tools jar not found: {args.jar}")

    summary: dict[str, object] = {
        "model": "MemKernelEndToEnd",
        "tlc_tool": args.jar.name,
        "positive": [],
        "mutations": [],
        "witnesses": [],
    }
    for config in POSITIVE:
        result = run(args.jar, config)
        expected = "Model checking completed. No error has been found."
        if result.returncode != 0 or expected not in result.stdout:
            raise SystemExit(f"positive model failed: {config}\n{result.stdout}")
        generated, distinct, depth = state_counts(result.stdout)
        summary["positive"].append(
            {
                "config": config,
                "result": "pass",
                "generated_states": generated,
                "distinct_states": distinct,
                "depth": depth,
            }
        )
        print(f"PASS {config}: {generated} generated, {distinct} distinct")

    for config, witness in MUTATIONS.items():
        result = run(args.jar, config)
        if result.returncode == 0 or witness not in result.stdout:
            raise SystemExit(
                f"mutation did not expose {witness}: {config}\n{result.stdout}"
            )
        generated, distinct, depth = state_counts(result.stdout)
        summary["mutations"].append(
            {
                "config": config,
                "result": "expected_counterexample",
                "witness": witness,
                "generated_states": generated,
                "distinct_states": distinct,
                "depth": depth,
            }
        )
        print(f"EXPECTED COUNTEREXAMPLE {config}")

    for config, witness in WITNESSES.items():
        result = run(args.jar, config)
        if result.returncode == 0 or witness not in result.stdout:
            raise SystemExit(
                f"non-vacuity witness was not reachable: {config}\n{result.stdout}"
            )
        generated, distinct, depth = state_counts(result.stdout)
        summary["witnesses"].append(
            {
                "config": config,
                "result": "reachable",
                "witness": witness,
                "generated_states": generated,
                "distinct_states": distinct,
                "depth": depth,
            }
        )
        print(f"REACHABLE WITNESS {config}")

    args.output.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
