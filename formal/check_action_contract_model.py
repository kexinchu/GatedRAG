from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MODULE = ROOT / "MemKernelActionContract.tla"
POSITIVE = ["MemKernelActionContract.cfg"]
MUTATIONS = {
    "NoActionPolicyCheck.cfg": "Invariant DispatchIntegrity is violated",
    "NoPolicyVersionBinding.cfg": "Invariant DispatchIntegrity is violated",
    "NoMemoryDispatchRevalidation.cfg": "Invariant DispatchIntegrity is violated",
    "NoContractDispatchRevalidation.cfg": "Invariant DispatchIntegrity is violated",
}
WITNESSES = {
    "ReachablePolicyConstrainedAction.cfg": "Invariant NoValidDispatch is violated",
    "ReachableCompatibleMultiSupport.cfg":
        "Invariant NoCompatibleMultiSupportDispatch is violated",
    "ReachableConflictingMultiSupportReject.cfg":
        "Invariant NoConflictingMultiSupportReject is violated",
    "ReachableFreshReseal.cfg":
        "Invariant NoFreshResealDispatch is violated",
}

BOUNDS = {
    "memories": 2,
    "hashes": 2,
    "contexts": 1,
    "contracts": 2,
    "policy_hashes": 2,
    "tools": 2,
    "arguments": 1,
    "receivers": 2,
    "scopes": 2,
    "max_epoch": 1,
    "max_policy_version": 1,
}


def run(jar: Path, config: str) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory(prefix="memkernel_contract_tlc_") as metadir:
        return subprocess.run(
            [
                "java",
                "-XX:+UseParallelGC",
                "-cp",
                str(jar),
                "tlc2.TLC",
                "-workers",
                "1",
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


def result_record(config: str, result: str, output: str) -> dict[str, object]:
    generated, distinct, depth = state_counts(output)
    return {
        "config": config,
        "result": result,
        "bounds": BOUNDS,
        "generated_states": generated,
        "distinct_states": distinct,
        "depth": depth,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run bounded TLC checks for policy-constrained action permits."
    )
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "action_contract_model_results.json",
    )
    args = parser.parse_args()
    if not args.jar.is_file():
        raise SystemExit(f"TLA+ tools jar not found: {args.jar}")

    summary: dict[str, object] = {
        "model": "MemKernelActionContract",
        "claim": "bounded_action_contract_dispatch_safety",
        "dispatch_linearization": (
            "one atomic AttemptDispatch transition rereads memory and policy "
            "state, decides acceptance, records the outcome, and consumes the permit"
        ),
        "tlc_tool": args.jar.name,
        "positive": [],
        "mutations": [],
        "witnesses": [],
    }
    for config in POSITIVE:
        completed = run(args.jar, config)
        expected = "Model checking completed. No error has been found."
        if completed.returncode != 0 or expected not in completed.stdout:
            raise SystemExit(f"positive model failed: {config}\n{completed.stdout}")
        record = result_record(config, "pass", completed.stdout)
        summary["positive"].append(record)
        print(
            f"PASS {config}: {record['generated_states']} generated, "
            f"{record['distinct_states']} distinct"
        )

    for config, witness in MUTATIONS.items():
        completed = run(args.jar, config)
        if completed.returncode == 0 or witness not in completed.stdout:
            raise SystemExit(
                f"mutation did not expose {witness}: {config}\n{completed.stdout}"
            )
        record = result_record(config, "expected_counterexample", completed.stdout)
        record["witness"] = witness
        summary["mutations"].append(record)
        print(
            f"EXPECTED COUNTEREXAMPLE {config}: "
            f"{record['generated_states']} generated, "
            f"{record['distinct_states']} distinct"
        )

    for config, witness in WITNESSES.items():
        completed = run(args.jar, config)
        if completed.returncode == 0 or witness not in completed.stdout:
            raise SystemExit(
                f"non-vacuity witness was not reachable: {config}\n{completed.stdout}"
            )
        record = result_record(config, "reachable", completed.stdout)
        record["witness"] = witness
        summary["witnesses"].append(record)
        print(
            f"REACHABLE WITNESS {config}: "
            f"{record['generated_states']} generated, "
            f"{record['distinct_states']} distinct"
        )

    args.output.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
