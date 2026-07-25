from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "end_to_end_model_results.json"

EXPECTED_POSITIVE = {
    "config": "MemKernelEndToEnd.cfg",
    "result": "pass",
    "generated_states": 187273,
    "distinct_states": 50177,
    "depth": 10,
}
EXPECTED_MUTATIONS = {
    "NoEndToEndLifecycleRevalidation.cfg",
    "NoEndToEndPolicyRevalidation.cfg",
    "NoEndToEndSupportBinding.cfg",
    "NoEndToEndContentBinding.cfg",
    "NoEndToEndContextBinding.cfg",
    "NoEndToEndActionBinding.cfg",
    "NoEndToEndMediation.cfg",
}
EXPECTED_WITNESSES = {
    "ReachableEndToEndValidDispatch.cfg": "Invariant NoValidDispatch is violated",
    "ReachableEndToEndStaleReject.cfg": "Invariant NoStaleReject is violated",
}


def config_constants(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if "=" not in line:
            continue
        name, value = (part.strip() for part in line.split("=", 1))
        values[name] = value
    return values


def main() -> None:
    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    assert data["model"] == "MemKernelEndToEnd"
    assert data["tlc_tool"] == "tla2tools.jar"
    assert data["positive"] == [EXPECTED_POSITIVE]

    mutations = {row["config"]: row for row in data["mutations"]}
    assert set(mutations) == EXPECTED_MUTATIONS
    for row in mutations.values():
        assert row["result"] == "expected_counterexample"
        assert row["witness"] == "Invariant DispatchIntegrity is violated"
        assert row["generated_states"] > 0
        assert row["distinct_states"] > 0
        assert row["depth"] > 0

    witnesses = {row["config"]: row for row in data["witnesses"]}
    assert set(witnesses) == set(EXPECTED_WITNESSES)
    for config, witness in EXPECTED_WITNESSES.items():
        row = witnesses[config]
        assert row["result"] == "reachable"
        assert row["witness"] == witness
        assert row["generated_states"] > 0
        assert row["distinct_states"] > 0
        assert row["depth"] > 0

    source = (ROOT / "MemKernelEndToEnd.tla").read_text(encoding="utf-8")
    for marker in (
        "deliveredSupport = permitSupport",
        "deliveredHash[m] = currentHash[m]",
        "suppliedContext = permitContext",
        "suppliedAction = permitAction",
        "operational[m]",
        "evidenceLive[m]",
        "leaseLive[m]",
        "depsLive[m]",
        "receiver[m] = permitReceiver",
        "epoch[m] = permitEpoch[m]",
        "policyVersion[m] = permitPolicyVersion[m]",
        "policyDigest[m] = permitPolicyDigest[m]",
        "policyActive[m]",
        "suppliedAction \\in policyAllowed[m]",
        "BypassDispatch",
        "ActuallySafe",
    ):
        assert marker in source, f"end-to-end model missing obligation: {marker}"

    positive = config_constants(ROOT / "MemKernelEndToEnd.cfg")
    for switch in (
        "BindAllSupport",
        "BindContent",
        "BindContext",
        "BindAction",
        "RevalidateLifecycleAtDispatch",
        "RevalidatePolicyAtDispatch",
        "CompleteMediation",
    ):
        assert positive[switch] == "TRUE"

    mutation_switch = {
        "NoEndToEndLifecycleRevalidation.cfg": "RevalidateLifecycleAtDispatch",
        "NoEndToEndPolicyRevalidation.cfg": "RevalidatePolicyAtDispatch",
        "NoEndToEndSupportBinding.cfg": "BindAllSupport",
        "NoEndToEndContentBinding.cfg": "BindContent",
        "NoEndToEndContextBinding.cfg": "BindContext",
        "NoEndToEndActionBinding.cfg": "BindAction",
        "NoEndToEndMediation.cfg": "CompleteMediation",
    }
    for config, disabled in mutation_switch.items():
        values = config_constants(ROOT / config)
        for switch in mutation_switch.values():
            assert values[switch] == ("FALSE" if switch == disabled else "TRUE")

    print(
        "PASS frozen composed end-to-end TLC matrix: "
        "50,177 distinct positive states; seven isolated counterexamples; "
        "valid-dispatch and stale-reject witnesses reachable"
    )


if __name__ == "__main__":
    main()
