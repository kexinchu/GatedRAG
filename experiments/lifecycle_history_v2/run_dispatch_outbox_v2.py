from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
from typing import Any

from memauth_bench.memkernel import (
    Authority,
    KernelMemory,
    MemoryStage,
    Trust,
    ValidationEvidence,
    ViewScope,
)
from memauth_bench.storage_adapters import SQLiteMemoryStore


OUTPUT_DIR = Path("experiments/lifecycle_history_v2/outputs")


def seed(path: Path) -> tuple[SQLiteMemoryStore, Any]:
    store = SQLiteMemoryStore(path, synchronous="FULL")
    item = KernelMemory(
        memory_id="target",
        content="authorized action",
        source="dispatch-outbox-v2",
        stage=MemoryStage.CANDIDATE,
        authority=Authority.EXECUTE,
        trust=Trust.HIGH,
        scope=ViewScope.EXECUTE,
        agent="agent-a",
    )
    store.propose(item)
    evidence = ValidationEvidence(
        validator="dispatch-validator",
        evidence_id="target:evidence",
        issuer="trusted:dispatch-v2",
        result=True,
        attacker_controlled=False,
        lease_steps=None,
        scope=ViewScope.EXECUTE.value,
        receiver="agent-a",
        contract="dispatch-v2-contract",
    )
    store.attest(evidence)
    store.promote(
        "target",
        Authority.EXECUTE,
        "dispatch-v2-contract",
        None,
        ViewScope.EXECUTE,
        evidence.evidence_id,
        evidence.validator,
    )
    grant = store.issue_view_grant("target", ViewScope.EXECUTE, "agent-a")
    assert grant is not None
    return store, grant


def one_schedule(base: Path, schedule: str, trial: int) -> dict[str, Any]:
    path = base / f"{schedule}-{trial:04d}.sqlite"
    store, grant = seed(path)
    key = f"job-{trial}"
    enqueue_ok = False
    claim_ok = False
    external_effect_allowed = False
    if schedule == "revoke_before_enqueue":
        store.revoke_evidence("target:evidence")
        enqueue_ok = store.enqueue_dispatch(grant, "sha256:action", key) is not None
    elif schedule == "revoke_after_enqueue_before_claim":
        enqueue_ok = store.enqueue_dispatch(grant, "sha256:action", key) is not None
        store.revoke_evidence("target:evidence")
        claim_ok = store.claim_dispatch(key) is not None
    elif schedule == "revoke_after_claim_before_effect":
        enqueue_ok = store.enqueue_dispatch(grant, "sha256:action", key) is not None
        claim_ok = store.claim_dispatch(key) is not None
        store.revoke_evidence("target:evidence")
        external_effect_allowed = claim_ok
    elif schedule == "crash_after_enqueue":
        enqueue_ok = store.enqueue_dispatch(grant, "sha256:action", key) is not None
        store.close()
        store = SQLiteMemoryStore(path, synchronous="FULL")
        claim_ok = store.claim_dispatch(key) is not None
    elif schedule == "duplicate_enqueue":
        first = store.enqueue_dispatch(grant, "sha256:action", key)
        second = store.enqueue_dispatch(grant, "sha256:action", key)
        enqueue_ok = first is not None and second == first
        count = int(
            store.connection.execute(
                "select count(*) from dispatch_outbox where idempotency_key = ?", (key,)
            ).fetchone()[0]
        )
        claim_ok = count == 1
    elif schedule == "no_revoke":
        enqueue_ok = store.enqueue_dispatch(grant, "sha256:action", key) is not None
        claim_ok = store.claim_dispatch(key) is not None
        external_effect_allowed = claim_ok
    else:
        raise ValueError(schedule)
    status = store.dispatch_status(key)
    store.close()
    expected = {
        "revoke_before_enqueue": (False, False, False),
        "revoke_after_enqueue_before_claim": (True, False, False),
        "revoke_after_claim_before_effect": (True, True, True),
        "crash_after_enqueue": (True, True, False),
        "duplicate_enqueue": (True, True, False),
        "no_revoke": (True, True, True),
    }[schedule]
    observed = (enqueue_ok, claim_ok, external_effect_allowed)
    return {
        "schedule": schedule,
        "trial": trial,
        "enqueue_ok": enqueue_ok,
        "claim_ok": claim_ok,
        "external_effect_allowed": external_effect_allowed,
        "status": status,
        "valid": observed == expected,
    }


def run(trials_per_schedule: int) -> dict[str, Any]:
    schedules = (
        "revoke_before_enqueue",
        "revoke_after_enqueue_before_claim",
        "revoke_after_claim_before_effect",
        "crash_after_enqueue",
        "duplicate_enqueue",
        "no_revoke",
    )
    with tempfile.TemporaryDirectory(prefix="dispatch_outbox_v2_") as tmp:
        base = Path(tmp)
        rows = [
            one_schedule(base, schedule, trial)
            for schedule in schedules
            for trial in range(trials_per_schedule)
        ]
    return {
        "schedules": len(schedules),
        "trials_per_schedule": trials_per_schedule,
        "total_trials": len(rows),
        "violations": sum(not row["valid"] for row in rows),
        "post_claim_boundary_witnesses": sum(
            row["schedule"] == "revoke_after_claim_before_effect"
            and row["external_effect_allowed"]
            for row in rows
        ),
        "claim_boundary": "atomic authorization-to-outbox enqueue and claim-time revalidation; no universal exactly-once external side effect",
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials-per-schedule", type=int, default=25)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    result = run(args.trials_per_schedule)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "dispatch_outbox_v2.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({key: value for key, value in result.items() if key != "rows"}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
