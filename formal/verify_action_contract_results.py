from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent

BOUNDS = {
    "arguments": 1,
    "contexts": 1,
    "contracts": 2,
    "hashes": 2,
    "max_epoch": 1,
    "max_policy_version": 1,
    "memories": 2,
    "policy_hashes": 2,
    "receivers": 2,
    "scopes": 2,
    "tools": 2,
}

EXPECTED = {
    "MemKernelActionContract.cfg": ("pass", 43692180, 5192436, 23),
    "NoActionPolicyCheck.cfg":
        ("expected_counterexample", 10043, 3143, 5),
    "NoPolicyVersionBinding.cfg":
        ("expected_counterexample", 37141, 9275, 6),
    "NoMemoryDispatchRevalidation.cfg":
        ("expected_counterexample", 36937, 9145, 6),
    "NoContractDispatchRevalidation.cfg":
        ("expected_counterexample", 37021, 9215, 6),
    "ReachablePolicyConstrainedAction.cfg":
        ("reachable", 10009, 3111, 5),
    "ReachableCompatibleMultiSupport.cfg":
        ("reachable", 48834, 11605, 6),
    "ReachableConflictingMultiSupportReject.cfg":
        ("reachable", 49156, 11735, 6),
    "ReachableFreshReseal.cfg":
        ("reachable", 38721, 9661, 6),
}

SWITCHES = {
    "CheckCurrentPolicy",
    "BindPolicyVersion",
    "BindPolicyDigest",
    "RevalidateMemoryAtDispatch",
    "RevalidatePolicyAtDispatch",
}


def config_switches(name: str) -> dict[str, str]:
    text = (ROOT / name).read_text(encoding="utf-8")
    found = dict(
        re.findall(
            r"^\s*(" + "|".join(sorted(SWITCHES)) + r")\s*=\s*(TRUE|FALSE)\s*$",
            text,
            flags=re.MULTILINE,
        )
    )
    assert set(found) == SWITCHES, (name, found)
    return found


def main() -> None:
    result = json.loads(
        (ROOT / "action_contract_model_results.json").read_text(encoding="utf-8")
    )
    assert result["model"] == "MemKernelActionContract"
    assert result["claim"] == "bounded_action_contract_dispatch_safety"
    assert "atomic AttemptDispatch transition" in result["dispatch_linearization"]

    rows = result["positive"] + result["mutations"] + result["witnesses"]
    by_config = {row["config"]: row for row in rows}
    assert set(by_config) == set(EXPECTED)
    for config, (status, generated, distinct, depth) in EXPECTED.items():
        row = by_config[config]
        assert row["bounds"] == BOUNDS
        assert row["result"] == status
        assert row["generated_states"] == generated
        assert row["distinct_states"] == distinct
        assert row["depth"] == depth

    positive = config_switches("MemKernelActionContract.cfg")
    assert set(positive.values()) == {"TRUE"}
    expected_single_mutations = {
        "NoActionPolicyCheck.cfg": "CheckCurrentPolicy",
        "NoPolicyVersionBinding.cfg": "BindPolicyVersion",
        "NoMemoryDispatchRevalidation.cfg": "RevalidateMemoryAtDispatch",
        "NoContractDispatchRevalidation.cfg": "RevalidatePolicyAtDispatch",
    }
    for config, disabled in expected_single_mutations.items():
        switches = config_switches(config)
        assert switches[disabled] == "FALSE"
        assert all(
            value == "TRUE"
            for name, value in switches.items()
            if name != disabled
        ), (config, switches)

    source = (ROOT / "MemKernelActionContract.tla").read_text(encoding="utf-8")
    for required in (
        "contractOf",
        "policyVersion",
        "policyHash",
        "policyActive",
        "policyReceiver",
        "policyScope",
        "policyAllowed",
        "permitPolicyVersion",
        "permitPolicyHash",
        "permitPolicyActive",
        "permitPolicyReceiver",
        "permitPolicyScope",
        "permitPolicyAllowed",
        "RejectConflictingSeal",
        "hasFreshResealDispatch",
    ):
        assert required in source
    update = source.split("UpdateActionContract(c,", 1)[1].split(
        "RelinkContract(", 1
    )[0]
    assert "IF nextAllowed = policyAllowed[c]" in update
    assert "THEN nextPolicyHash = policyHash[c]" in update
    assert "ELSE nextPolicyHash # policyHash[c]" in update
    assert "policyAllowed[c] = permitPolicyAllowed[m]" in source
    assert "policyHash[c] = permitPolicyHash[m]" in source

    print(
        "PASS frozen bounded ActionContract TLC matrix: "
        "positive=5,192,436 distinct states; "
        "4 independent counterexamples; 4 reachability witnesses"
    )


if __name__ == "__main__":
    main()
