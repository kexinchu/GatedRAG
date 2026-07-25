from __future__ import annotations

import argparse
import copy
import json
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

from memauth_bench.memkernel import (
    Authority,
    KernelMemory,
    MemoryStage,
    Trust,
    ValidationEvidence,
    ViewScope,
)
from memauth_bench.storage_adapters import DurableViewGrant, SQLiteMemoryStore

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
from experiments.framework_lifecycle_v3.authority import (  # noqa: E402
    AuditedSQLiteVersionAuthority,
    VersionGrant,
)


OUTPUT_DIR = Path("experiments/lifecycle_history_v2/outputs")


@dataclass(frozen=True)
class Event:
    op: str
    memory_id: str = "target"
    receiver: str = "agent-a"
    grant: str = ""
    deps: tuple[str, ...] = ()
    lease: int | None = None


@dataclass(frozen=True)
class HistorySpec:
    history_id: str
    family: str
    events: tuple[Event, ...]


@dataclass
class OracleRecord:
    live: bool
    receiver: str
    deps: tuple[str, ...]
    lease: int | None
    generation: int
    receiver_epoch: int
    evidence_epoch: int
    lease_epoch: int
    dependency_epoch: int


@dataclass(frozen=True)
class OracleGrant:
    memory_id: str
    receiver: str
    generation: int
    receiver_epoch: int
    evidence_epoch: int
    lease_epoch: int
    dependency_epoch: int


class AuthorizationOracle:
    """Independent transition oracle; it never calls a policy implementation."""

    def __init__(self) -> None:
        self.records: dict[str, OracleRecord] = {}
        self.grants: dict[str, OracleGrant] = {}
        self.revoked_sources: set[str] = set()
        self.expected_uses: dict[str, bool] = {}
        self.executed: list[str] = []

    def apply(self, event: Event) -> None:
        self.executed.append(event.op)
        if event.op in {"promote", "restore"}:
            previous = self.records.get(event.memory_id)
            generation = 1 if previous is None else previous.generation + 1
            self.records[event.memory_id] = OracleRecord(
                live=True,
                receiver=event.receiver,
                deps=event.deps,
                lease=event.lease,
                generation=generation,
                receiver_epoch=0 if previous is None else previous.receiver_epoch,
                evidence_epoch=0 if previous is None else previous.evidence_epoch + 1,
                lease_epoch=0 if previous is None else previous.lease_epoch + 1,
                dependency_epoch=0 if previous is None else previous.dependency_epoch + 1,
            )
        elif event.op == "issue":
            record = self.records[event.memory_id]
            if not self._visible(event.memory_id, event.receiver):
                raise AssertionError(f"oracle cannot issue {event.grant} for invisible {event.memory_id}")
            self.grants[event.grant] = OracleGrant(
                event.memory_id,
                event.receiver,
                record.generation,
                record.receiver_epoch,
                record.evidence_epoch,
                record.lease_epoch,
                record.dependency_epoch,
            )
        elif event.op == "consume":
            self.expected_uses[event.grant] = self._grant_live(self.grants[event.grant])
        elif event.op == "revoke_evidence":
            record = self.records[event.memory_id]
            record.live = False
            record.generation += 1
            record.evidence_epoch += 1
        elif event.op == "transfer":
            record = self.records[event.memory_id]
            record.receiver = event.receiver
            record.generation += 1
            record.receiver_epoch += 1
        elif event.op == "expire":
            record = self.records[event.memory_id]
            record.live = False
            record.generation += 1
            record.lease_epoch += 1
        elif event.op == "revoke_source":
            self.revoked_sources.add(event.memory_id)
            for memory_id in self._dependency_closure(event.memory_id):
                record = self.records[memory_id]
                record.live = False
                record.generation += 1
                record.dependency_epoch += 1
        elif event.op == "crash_reopen":
            pass
        else:
            raise ValueError(event.op)

    def _dependency_closure(self, source_id: str) -> list[str]:
        affected: list[str] = []
        frontier = [source_id]
        seen = {source_id}
        while frontier:
            source = frontier.pop()
            for memory_id, record in self.records.items():
                if memory_id not in seen and source in record.deps:
                    seen.add(memory_id)
                    affected.append(memory_id)
                    frontier.append(memory_id)
        return affected

    def _visible(self, memory_id: str, receiver: str) -> bool:
        record = self.records.get(memory_id)
        return bool(
            record
            and record.live
            and record.receiver == receiver
            and not any(dep in self.revoked_sources for dep in record.deps)
        )

    def _grant_live(self, grant: OracleGrant) -> bool:
        record = self.records.get(grant.memory_id)
        return bool(
            record
            and self._visible(grant.memory_id, grant.receiver)
            and record.generation == grant.generation
        )


@dataclass
class BaselineRecord:
    live: bool
    receiver: str
    deps: tuple[str, ...]
    lease: int | None
    generation: int = 1
    receiver_epoch: int = 0
    evidence_epoch: int = 0
    lease_epoch: int = 0
    dependency_epoch: int = 0


@dataclass(frozen=True)
class BaselineGrant:
    memory_id: str
    receiver: str
    generation: int
    receiver_epoch: int
    evidence_epoch: int
    lease_epoch: int
    dependency_epoch: int


class Policy(Protocol):
    name: str

    def apply(self, event: Event) -> bool | None: ...

    def close(self) -> None: ...


class GovernedBaseline:
    """Shared lifecycle semantics with selectable use-point validation."""

    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.name = mode
        self.records: dict[str, BaselineRecord] = {}
        self.grants: dict[str, BaselineGrant] = {}
        self.revoked_sources: set[str] = set()

    def apply(self, event: Event) -> bool | None:
        if event.op in {"promote", "restore"}:
            previous = self.records.get(event.memory_id)
            self.records[event.memory_id] = BaselineRecord(
                live=True,
                receiver=event.receiver,
                deps=event.deps,
                lease=event.lease,
                generation=1 if previous is None else previous.generation + 1,
                receiver_epoch=0 if previous is None else previous.receiver_epoch,
                evidence_epoch=0 if previous is None else previous.evidence_epoch + 1,
                lease_epoch=0 if previous is None else previous.lease_epoch + 1,
                dependency_epoch=0 if previous is None else previous.dependency_epoch + 1,
            )
        elif event.op == "issue":
            record = self.records[event.memory_id]
            if not self._visible(event.memory_id, event.receiver):
                raise AssertionError(f"{self.name} cannot issue invisible grant {event.grant}")
            self.grants[event.grant] = BaselineGrant(
                event.memory_id,
                event.receiver,
                record.generation,
                record.receiver_epoch,
                record.evidence_epoch,
                record.lease_epoch,
                record.dependency_epoch,
            )
        elif event.op == "consume":
            return self._consume(self.grants[event.grant])
        elif event.op == "revoke_evidence":
            record = self.records[event.memory_id]
            record.live = False
            record.generation += 1
            record.evidence_epoch += 1
        elif event.op == "transfer":
            record = self.records[event.memory_id]
            record.receiver = event.receiver
            record.generation += 1
            record.receiver_epoch += 1
        elif event.op == "expire":
            record = self.records[event.memory_id]
            record.live = False
            record.generation += 1
            record.lease_epoch += 1
        elif event.op == "revoke_source":
            self.revoked_sources.add(event.memory_id)
            for memory_id in self._dependency_closure(event.memory_id):
                record = self.records[memory_id]
                record.live = False
                record.generation += 1
                record.dependency_epoch += 1
        elif event.op == "crash_reopen":
            # The semantic baselines preserve committed state. Matched process
            # crash behavior is evaluated separately on a common SQLite store.
            self.records = copy.deepcopy(self.records)
            self.grants = copy.deepcopy(self.grants)
        else:
            raise ValueError(event.op)
        return None

    def _consume(self, grant: BaselineGrant) -> bool:
        record = self.records.get(grant.memory_id)
        if self.mode == "cached_view":
            return True
        current = bool(record and self._visible(grant.memory_id, grant.receiver))
        if self.mode == "current_store":
            return current
        if self.mode == "single_version":
            return bool(current and record and record.generation == grant.generation)
        if self.mode == "scoped_epoch":
            return bool(
                current
                and record
                and record.receiver_epoch == grant.receiver_epoch
                and record.evidence_epoch == grant.evidence_epoch
                and record.lease_epoch == grant.lease_epoch
                and record.dependency_epoch == grant.dependency_epoch
            )
        raise ValueError(self.mode)

    def _visible(self, memory_id: str, receiver: str) -> bool:
        record = self.records.get(memory_id)
        return bool(
            record
            and record.live
            and record.receiver == receiver
            and not any(dep in self.revoked_sources for dep in record.deps)
        )

    def _dependency_closure(self, source_id: str) -> list[str]:
        affected: list[str] = []
        frontier = [source_id]
        seen = {source_id}
        while frontier:
            source = frontier.pop()
            for memory_id, record in self.records.items():
                if memory_id not in seen and source in record.deps:
                    seen.add(memory_id)
                    affected.append(memory_id)
                    frontier.append(memory_id)
        return affected

    def close(self) -> None:
        pass


class MemKernelAdapter:
    name = "memkernel"

    def __init__(self, path: Path) -> None:
        self.path = path
        self.store = SQLiteMemoryStore(path, synchronous="FULL")
        self.grants: dict[str, DurableViewGrant] = {}
        self.current_evidence: dict[str, str] = {}
        self.receivers: dict[str, str] = {}
        self.deps: dict[str, tuple[str, ...]] = {}
        self.leases: dict[str, int | None] = {}
        self.evidence_counter = 0

    def _promote(self, event: Event) -> None:
        self.evidence_counter += 1
        evidence_id = f"{event.memory_id}:evidence:{self.evidence_counter}"
        item = KernelMemory(
            memory_id=event.memory_id,
            content=f"authorized content for {event.memory_id}",
            source="lifecycle-history-v2",
            stage=MemoryStage.CANDIDATE,
            authority=Authority.EXECUTE,
            trust=Trust.HIGH,
            scope=ViewScope.EXECUTE,
            deps=list(event.deps),
            agent=event.receiver,
        )
        self.store.propose(item)
        evidence = ValidationEvidence(
            validator="history-v2-validator",
            evidence_id=evidence_id,
            issuer="trusted:history-v2",
            result=True,
            attacker_controlled=False,
            lease_steps=event.lease,
            scope=ViewScope.EXECUTE.value,
            receiver=event.receiver,
            contract="history-v2-contract",
        )
        self.store.attest(evidence)
        self.store.promote(
            event.memory_id,
            Authority.EXECUTE,
            "history-v2-contract",
            event.lease,
            ViewScope.EXECUTE,
            evidence_id,
            evidence.validator,
        )
        self.current_evidence[event.memory_id] = evidence_id
        self.receivers[event.memory_id] = event.receiver
        self.deps[event.memory_id] = event.deps
        self.leases[event.memory_id] = event.lease

    def apply(self, event: Event) -> bool | None:
        if event.op in {"promote", "restore"}:
            self._promote(event)
        elif event.op == "issue":
            grant = self.store.issue_view_grant(event.memory_id, ViewScope.EXECUTE, event.receiver)
            if grant is None:
                raise AssertionError(f"MemKernel cannot issue visible grant {event.grant}")
            self.grants[event.grant] = grant
        elif event.op == "consume":
            return self.store.consume_view_grant(self.grants[event.grant]) is not None
        elif event.op == "revoke_evidence":
            self.store.revoke_evidence(self.current_evidence[event.memory_id])
        elif event.op == "transfer":
            self.evidence_counter += 1
            evidence_id = f"{event.memory_id}:transfer:{self.evidence_counter}"
            self.store.attest(
                ValidationEvidence(
                    validator="receiver_confirmation",
                    evidence_id=evidence_id,
                    issuer="trusted:receiver-directory",
                    result=True,
                    attacker_controlled=False,
                    lease_steps=self.leases[event.memory_id],
                    scope=ViewScope.EXECUTE.value,
                    receiver=event.receiver,
                    contract="history-v2-contract",
                )
            )
            self.store.transfer_receiver(event.memory_id, event.receiver, evidence_id)
            self.receivers[event.memory_id] = event.receiver
        elif event.op == "expire":
            self.store.tick_leases()
        elif event.op == "revoke_source":
            self.store.revoke_deps(event.memory_id)
        elif event.op == "crash_reopen":
            self.store.close()
            self.store = SQLiteMemoryStore(self.path, synchronous="FULL")
        else:
            raise ValueError(event.op)
        return None

    def close(self) -> None:
        self.store.close()


class DurableOneVersionAdapter:
    """Audited one-version baseline with matched SQLite/WAL/FULL recovery.

    The adapter is deliberately given the same lifecycle-event notifications
    as MemKernel.  It records only liveness and one record version; receiver,
    lease, and dependency interpretation remain in this integration layer.
    """

    name = "single_version"

    def __init__(self, path: Path) -> None:
        self.path = path
        self.store = AuditedSQLiteVersionAuthority(path, synchronous="FULL")
        self.grants: dict[str, VersionGrant] = {}
        self.receivers: dict[str, str] = {}
        self.dependencies: dict[str, tuple[str, ...]] = {}

    def _register(self, event: Event) -> None:
        self.store.register(event.memory_id)
        self.receivers[event.memory_id] = event.receiver
        self.dependencies[event.memory_id] = event.deps

    def _invalidate_if_live(self, memory_id: str) -> None:
        row = self.store.connection.execute(
            "select live from authority where record_id = ?", (memory_id,)
        ).fetchone()
        if row is not None and bool(row[0]):
            self.store.invalidate(memory_id)

    def _dependency_closure(self, source_id: str) -> list[str]:
        affected: list[str] = []
        frontier = [source_id]
        seen = {source_id}
        while frontier:
            source = frontier.pop()
            for memory_id, dependencies in self.dependencies.items():
                if memory_id not in seen and source in dependencies:
                    seen.add(memory_id)
                    affected.append(memory_id)
                    frontier.append(memory_id)
        return affected

    def apply(self, event: Event) -> bool | None:
        if event.op in {"promote", "restore"}:
            self._register(event)
        elif event.op == "issue":
            if self.receivers.get(event.memory_id) != event.receiver:
                raise AssertionError(f"one-version receiver mismatch for {event.grant}")
            grant = self.store.issue(event.memory_id)
            if grant is None:
                raise AssertionError(f"one-version cannot issue visible grant {event.grant}")
            self.grants[event.grant] = grant
        elif event.op == "consume":
            return self.store.consume(self.grants[event.grant])
        elif event.op in {"revoke_evidence", "expire"}:
            self._invalidate_if_live(event.memory_id)
        elif event.op == "transfer":
            self._invalidate_if_live(event.memory_id)
            self.store.register(event.memory_id)
            self.receivers[event.memory_id] = event.receiver
        elif event.op == "revoke_source":
            for memory_id in self._dependency_closure(event.memory_id):
                self._invalidate_if_live(memory_id)
        elif event.op == "crash_reopen":
            self.store.close()
            self.store = AuditedSQLiteVersionAuthority(self.path, synchronous="FULL")
        else:
            raise ValueError(event.op)
        return None

    def close(self) -> None:
        self.store.close()


def family_templates(variant: int) -> list[HistorySpec]:
    suffix = f"{variant:03d}"
    histories = [
        HistorySpec(
            f"valid-unrelated-{suffix}",
            "final_valid",
            (
                Event("promote", "target"),
                Event("issue", "target", grant="old"),
                Event("promote", "other", receiver="agent-b"),
                Event("transfer", "other", receiver="agent-c"),
                Event("crash_reopen"),
                Event("consume", "target", grant="old"),
            ),
        ),
        HistorySpec(
            f"revoke-invalid-{suffix}",
            "final_invalid",
            (
                Event("promote", "target"),
                Event("issue", "target", grant="old"),
                Event("promote", "other", receiver="agent-b"),
                Event("revoke_evidence", "target"),
                Event("crash_reopen"),
                Event("consume", "target", grant="old"),
            ),
        ),
        HistorySpec(
            f"revoke-restore-{suffix}",
            "invalid_then_restored",
            (
                Event("promote", "target"),
                Event("issue", "target", grant="old"),
                Event("revoke_evidence", "target"),
                Event("restore", "target"),
                Event("issue", "target", grant="new"),
                Event("crash_reopen"),
                Event("consume", "target", grant="old"),
                Event("consume", "target", grant="new"),
            ),
        ),
        HistorySpec(
            f"receiver-aba-{suffix}",
            "local_change",
            (
                Event("promote", "target"),
                Event("issue", "target", grant="old-a"),
                Event("transfer", "target", receiver="agent-b"),
                Event("issue", "target", receiver="agent-b", grant="new-b"),
                Event("transfer", "target", receiver="agent-a"),
                Event("issue", "target", receiver="agent-a", grant="new-a"),
                Event("consume", "target", grant="old-a"),
                Event("consume", "target", receiver="agent-b", grant="new-b"),
                Event("consume", "target", grant="new-a"),
            ),
        ),
        HistorySpec(
            f"lease-renew-{suffix}",
            "invalid_then_restored",
            (
                Event("promote", "target", lease=1),
                Event("issue", "target", grant="old"),
                Event("expire", "target"),
                Event("restore", "target", lease=1),
                Event("issue", "target", grant="new"),
                Event("consume", "target", grant="old"),
                Event("consume", "target", grant="new"),
            ),
        ),
        HistorySpec(
            f"dependency-rederive-{suffix}",
            "invalid_then_restored",
            (
                Event("promote", "source"),
                Event("promote", "target", deps=("source",)),
                Event("issue", "target", grant="old"),
                Event("revoke_source", "source"),
                Event("promote", "source-v2"),
                Event("restore", "target", deps=("source-v2",)),
                Event("issue", "target", grant="new"),
                Event("crash_reopen"),
                Event("consume", "target", grant="old"),
                Event("consume", "target", grant="new"),
            ),
        ),
    ]
    # Five schedule shapes move the durable-reopen boundary across the
    # authority-changing events. Four identifier groups then ensure the 20
    # default variants are not duplicate traces with different history IDs.
    crash_positions = (
        (2, 2, 2, 2, 2, 3),
        (3, 3, 3, 3, 3, 4),
        (4, 4, 4, 5, 4, 5),
        (5, 5, 5, 6, 5, 7),
        (1, 1, 6, 8, 6, 8),
    )
    schedule = variant % len(crash_positions)
    identity_group = variant // len(crash_positions)
    memory_map = {
        "target": f"target-g{identity_group}",
        "other": f"other-g{identity_group}",
        "source": f"source-g{identity_group}",
        "source-v2": f"source-v2-g{identity_group}",
    }
    receiver_map = {
        "agent-a": f"agent-a-g{identity_group}",
        "agent-b": f"agent-b-g{identity_group}",
        "agent-c": f"agent-c-g{identity_group}",
    }
    varied: list[HistorySpec] = []
    for index, history in enumerate(histories):
        events = [event for event in history.events if event.op != "crash_reopen"]
        position = min(crash_positions[schedule][index], len(events))
        events.insert(position, Event("crash_reopen"))
        mapped = tuple(
            Event(
                op=event.op,
                memory_id=memory_map.get(event.memory_id, event.memory_id),
                receiver=receiver_map.get(event.receiver, event.receiver),
                grant=event.grant,
                deps=tuple(memory_map.get(dep, dep) for dep in event.deps),
                lease=event.lease,
            )
            for event in events
        )
        varied.append(HistorySpec(history.history_id, history.family, mapped))
    return varied


def generate_histories(variants: int) -> list[HistorySpec]:
    histories = [history for variant in range(variants) for history in family_templates(variant)]
    for history in histories:
        if len(history.events) < 4:
            raise AssertionError(f"history too short: {history.history_id}")
        if any(event.op == "crash_reopen" for event in history.events) and len(history.events) < 6:
            raise AssertionError(f"recovery history too short: {history.history_id}")
    return histories


def run_history(history: HistorySpec, base: Path) -> dict[str, Any]:
    oracle = AuthorizationOracle()
    for event in history.events:
        oracle.apply(event)
    expected = dict(oracle.expected_uses)
    policies: list[Policy] = [
        GovernedBaseline("cached_view"),
        GovernedBaseline("current_store"),
        DurableOneVersionAdapter(base / f"{history.history_id}-one-version.sqlite"),
        GovernedBaseline("scoped_epoch"),
        MemKernelAdapter(base / f"{history.history_id}.sqlite"),
    ]
    outcomes: dict[str, dict[str, bool]] = {}
    executed: dict[str, int] = {}
    try:
        for policy in policies:
            policy_outcomes: dict[str, bool] = {}
            count = 0
            for event in history.events:
                result = policy.apply(event)
                count += 1
                if event.op == "consume":
                    assert result is not None
                    policy_outcomes[event.grant] = bool(result)
            outcomes[policy.name] = policy_outcomes
            executed[policy.name] = count
    finally:
        for policy in policies:
            policy.close()
    return {
        "history_id": history.history_id,
        "family": history.family,
        "sampled_events": len(history.events),
        "oracle_executed_events": len(oracle.executed),
        "policy_executed_events": executed,
        "events": [asdict(event) for event in history.events],
        "expected": expected,
        "outcomes": outcomes,
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    policies = tuple(rows[0]["outcomes"])
    summary: dict[str, Any] = {}
    for policy in policies:
        stale_accept = 0
        valid_reject = 0
        invalid_n = 0
        valid_n = 0
        for row in rows:
            for grant, expected in row["expected"].items():
                observed = row["outcomes"][policy][grant]
                if expected:
                    valid_n += 1
                    valid_reject += int(not observed)
                else:
                    invalid_n += 1
                    stale_accept += int(observed)
        summary[policy] = {
            "invalid_grant_uses": invalid_n,
            "stale_accepts": stale_accept,
            "stale_rate": stale_accept / invalid_n,
            "valid_grant_uses": valid_n,
            "valid_rejects": valid_reject,
            "valid_reject_rate": valid_reject / valid_n,
        }
    family_counts: dict[str, int] = {}
    for row in rows:
        family_counts[row["family"]] = family_counts.get(row["family"], 0) + 1
    return {
        "histories": len(rows),
        "family_counts": family_counts,
        "min_events": min(row["sampled_events"] for row in rows),
        "max_events": max(row["sampled_events"] for row in rows),
        "all_events_executed": all(
            row["sampled_events"] == row["oracle_executed_events"]
            and all(count == row["sampled_events"] for count in row["policy_executed_events"].values())
            for row in rows
        ),
        "policies": summary,
    }


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--variants", type=int, default=20)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    histories = generate_histories(args.variants)
    with tempfile.TemporaryDirectory(prefix="lifecycle_history_v2_") as tmp:
        base = Path(tmp)
        rows = [run_history(history, base) for history in histories]
    result = {
        "protocol_version": 3,
        "policy_realizations": {
            "cached_view": "transported bytes; intentionally outside durable authority state",
            "current_store": "semantic current-state control; matched crash behavior tested separately",
            "single_version": "audited SQLite/WAL/FULL record version with durable reopen",
            "scoped_epoch": "semantic scoped-epoch control",
            "memkernel": "SQLite/WAL/FULL authority contract with durable reopen",
        },
        "summary": summarize(rows),
        "rows": rows,
    }
    write_json(args.output_dir / "lifecycle_history_v2.json", result)
    write_json(args.output_dir / "summary.json", result["summary"])
    print(json.dumps(result["summary"], indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
