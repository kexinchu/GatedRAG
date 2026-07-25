from __future__ import annotations

from contextlib import contextmanager
from hashlib import sha256
import json
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path
import re
from typing import Any, Callable, Iterator, Sequence

from .memory import Authority, Trust
from .memkernel import KernelMemory, MemoryStage, ValidationEvidence, ViewScope


@dataclass(frozen=True)
class DurableViewGrant:
    """A use capability bound to one durable authority epoch."""

    memory_id: str
    scope: ViewScope
    receiver: str
    authority_epoch: int


@dataclass(frozen=True)
class DispatchTicket:
    """Idempotent action record atomically authorized into the durable outbox."""

    idempotency_key: str
    memory_id: str
    receiver: str
    scope: ViewScope
    authority_epoch: int
    action_digest: str


@dataclass(frozen=True)
class MemoryEnvelope:
    """Authorized memory bytes bound to their durable authority version."""

    memory_id: str
    scope: ViewScope
    receiver: str
    authority_epoch: int
    content_digest: str
    content: str


@dataclass(frozen=True)
class MemoryBinding:
    """The immutable portion of an envelope carried by an action permit."""

    memory_id: str
    authority_epoch: int
    content_digest: str


@dataclass(frozen=True)
class ActionContract:
    """Trusted, versioned policy constraining actions supported by memory."""

    contract_id: str
    version: int
    receiver: str
    scope: ViewScope
    tool_schemas_json: str
    contract_digest: str
    active: bool = True


@dataclass(frozen=True)
class ActionPolicyBinding:
    """Action-policy version that one supporting memory depends on."""

    memory_id: str
    contract_id: str
    contract_version: int
    contract_digest: str


@dataclass(frozen=True)
class GovernedContext:
    """The exact request and authorized memory bytes exposed to a planner."""

    scope: ViewScope
    receiver: str
    request_text: str
    envelopes: tuple[MemoryEnvelope, ...]
    context_digest: str
    authority_memory_ids: tuple[str, ...] = ()

    def render(self) -> str:
        """Render the only memory-bearing context accepted by seal_action()."""

        memories = "\n".join(
            f"[memory:{item.memory_id}]\n{item.content}" for item in self.envelopes
        )
        return f"[request]\n{self.request_text}\n[authorized-memory]\n{memories}"


@dataclass(frozen=True)
class ActionPermit:
    """Single-use permission for one exact action from one governed context."""

    idempotency_key: str
    context_digest: str
    action_digest: str
    receiver: str
    scope: ViewScope
    support: tuple[MemoryBinding, ...]
    action_contracts: tuple[ActionPolicyBinding, ...] = ()


@dataclass(frozen=True)
class GovernedDispatchTicket:
    """Proof that final transactional revalidation accepted an exact action."""

    idempotency_key: str
    context_digest: str
    action_digest: str
    receiver: str
    scope: ViewScope
    support: tuple[MemoryBinding, ...]
    action_contracts: tuple[ActionPolicyBinding, ...] = ()


def _digest_text(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def _canonical_digest(value: object) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return _digest_text(payload)


def _action_digest(tool: str, arguments: object) -> str:
    return _canonical_digest({"arguments": arguments, "tool": tool})


def _context_digest(
    scope: ViewScope,
    receiver: str,
    request_text: str,
    envelopes: Sequence[MemoryEnvelope],
    authority_memory_ids: Sequence[str] | None = None,
) -> str:
    payload: dict[str, object] = {
        "scope": scope.value,
        "receiver": receiver,
        "request_text": request_text,
        "envelopes": [
            {
                "memory_id": item.memory_id,
                "authority_epoch": item.authority_epoch,
                "content_digest": item.content_digest,
                "content": item.content,
            }
            for item in envelopes
        ],
    }
    all_ids = tuple(item.memory_id for item in envelopes)
    normalized_authority = (
        all_ids if authority_memory_ids is None else tuple(authority_memory_ids)
    )
    # Preserve the original all-authority digest for existing artifacts while
    # making a typed authority/information split part of new context identity.
    if normalized_authority != all_ids:
        payload["authority_memory_ids"] = list(normalized_authority)
    return _canonical_digest(payload)


def _support_payload(support: Sequence[MemoryBinding]) -> list[dict[str, object]]:
    return [
        {
            "memory_id": item.memory_id,
            "authority_epoch": item.authority_epoch,
            "content_digest": item.content_digest,
        }
        for item in support
    ]


def _action_policy_payload(
    bindings: Sequence[ActionPolicyBinding],
) -> list[dict[str, object]]:
    return [
        {
            "memory_id": item.memory_id,
            "contract_id": item.contract_id,
            "contract_version": item.contract_version,
            "contract_digest": item.contract_digest,
        }
        for item in bindings
    ]


def _json_type_matches(value: object, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return False


def _schema_allows(value: object, schema: dict[str, object]) -> bool:
    """Evaluate the deliberately small, auditable JSON-schema policy subset."""

    supported = {
        "type",
        "const",
        "enum",
        "required",
        "properties",
        "additionalProperties",
        "items",
        "minItems",
        "maxItems",
        "minimum",
        "maximum",
        "pattern",
    }
    if set(schema).difference(supported):
        return False
    expected_type = schema.get("type")
    if expected_type is not None and (
        not isinstance(expected_type, str)
        or not _json_type_matches(value, expected_type)
    ):
        return False
    if "const" in schema and value != schema["const"]:
        return False
    if "enum" in schema:
        options = schema["enum"]
        if not isinstance(options, list) or value not in options:
            return False
    if isinstance(value, dict):
        required = schema.get("required", [])
        properties = schema.get("properties", {})
        if not isinstance(required, list) or not all(
            isinstance(item, str) for item in required
        ):
            return False
        if not isinstance(properties, dict):
            return False
        if any(item not in value for item in required):
            return False
        additional = schema.get("additionalProperties", True)
        if additional not in {True, False}:
            return False
        if not additional and set(value).difference(properties):
            return False
        for key, item in value.items():
            child = properties.get(key)
            if child is not None and (
                not isinstance(child, dict) or not _schema_allows(item, child)
            ):
                return False
    if isinstance(value, list):
        if "minItems" in schema and (
            not isinstance(schema["minItems"], int)
            or len(value) < schema["minItems"]
        ):
            return False
        if "maxItems" in schema and (
            not isinstance(schema["maxItems"], int)
            or len(value) > schema["maxItems"]
        ):
            return False
        child = schema.get("items")
        if child is not None and (
            not isinstance(child, dict)
            or any(not _schema_allows(item, child) for item in value)
        ):
            return False
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            return False
        if "maximum" in schema and value > schema["maximum"]:
            return False
    if isinstance(value, str) and "pattern" in schema:
        pattern = schema["pattern"]
        if not isinstance(pattern, str) or re.fullmatch(pattern, value) is None:
            return False
    return True


class SQLiteMemoryStore:
    """Durable implementation of the TransactionalStore interface."""

    def __init__(
        self,
        path: str | Path,
        *,
        synchronous: str = "FULL",
        busy_timeout_ms: int = 5000,
        fault_hook: Callable[[str, str, Sequence[str]], None] | None = None,
        policy_required: bool = False,
    ) -> None:
        self.path = Path(path)
        self.fault_hook = fault_hook
        self.policy_required = policy_required
        connect_target = ":memory:" if str(path) == ":memory:" else self.path
        self.connection = sqlite3.connect(connect_target, isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("pragma foreign_keys = on")
        self.connection.execute(f"pragma busy_timeout = {int(busy_timeout_ms)}")
        if connect_target != ":memory:":
            sync_mode = synchronous.upper()
            if sync_mode not in {"OFF", "NORMAL", "FULL", "EXTRA"}:
                raise ValueError(f"unsupported SQLite synchronous mode: {synchronous}")
            self.connection.execute("pragma journal_mode = wal")
            self.connection.execute(f"pragma synchronous = {sync_mode}")
        self._init_schema()

    def close(self) -> None:
        self.connection.close()

    @property
    def overlay(self) -> dict[str, KernelMemory]:
        return {item.memory_id: item for item in self._load_table("overlay_memories")}

    @property
    def global_memories(self) -> dict[str, KernelMemory]:
        return {item.memory_id: item for item in self._load_table("global_memories")}

    @property
    def log(self) -> list[dict[str, object]]:
        rows = self.connection.execute("select payload from event_log order by seq").fetchall()
        return [json.loads(row["payload"]) for row in rows]

    @property
    def transaction_log(self) -> list[dict[str, object]]:
        rows = self.connection.execute(
            "select tx_id, operation, memory_ids from transaction_log order by tx_id"
        ).fetchall()
        return [
            {
                "tx_id": int(row["tx_id"]),
                "operation": str(row["operation"]),
                "memory_ids": json.loads(row["memory_ids"]),
            }
            for row in rows
        ]

    def observe(self, item: KernelMemory) -> None:
        with self._transaction("observe", [item.memory_id]):
            self._upsert_memory("overlay_memories", item)
            self._log({"event": "observe", "memory_id": item.memory_id, "stage": item.stage.value})

    def propose(self, item: KernelMemory) -> None:
        with self._transaction("propose", [item.memory_id]):
            self._upsert_memory("overlay_memories", item)
            self._log({"event": "propose", "memory_id": item.memory_id, "stage": item.stage.value})

    def attest(self, evidence: ValidationEvidence) -> None:
        with self._transaction("attest", [evidence.evidence_id]):
            self.connection.execute(
                "insert into evidence_records (evidence_id, payload) values (?, ?)",
                (evidence.evidence_id, json.dumps(asdict(evidence), sort_keys=True)),
            )
            self._log({"event": "validate", **asdict(evidence)})

    def promote(
        self,
        memory_id: str,
        authority: Authority,
        contract: str,
        lease: int | None,
        scope: ViewScope,
        evidence_id: str,
        required_validator: str,
    ) -> None:
        with self._transaction("promote", [memory_id, evidence_id]):
            item = self._get_memory("overlay_memories", memory_id)
            evidence = self._get_evidence(evidence_id)
            from .memkernel import _require_promotion_evidence

            _require_promotion_evidence(
                item, evidence, contract, lease, scope, required_validator
            )
            self._commit_in_transaction(
                item,
                MemoryStage.OPERATIONAL,
                authority,
                contract,
                lease,
                scope,
                evidence_id,
            )
            self._log(
                {
                    "event": "promote",
                    "memory_id": memory_id,
                    "evidence_id": evidence_id,
                    "stage": MemoryStage.OPERATIONAL.value,
                    "authority": authority.name,
                    "scope": scope.value,
                    "contract": contract,
                    "lease": lease,
                }
            )

    def commit(
        self,
        memory_id: str,
        stage: MemoryStage,
        authority: Authority,
        contract: str,
        lease: int | None,
        scope: ViewScope,
    ) -> None:
        if stage == MemoryStage.OPERATIONAL:
            raise PermissionError("operational state requires promote() with persisted evidence")
        with self._transaction("commit", [memory_id]):
            item = self._get_memory("overlay_memories", memory_id)
            self._commit_in_transaction(item, stage, authority, contract, lease, scope, "")
            self._log(
                {
                    "event": "commit",
                    "memory_id": memory_id,
                    "stage": stage.value,
                    "authority": authority.name,
                    "scope": scope.value,
                    "contract": contract,
                    "lease": lease,
                }
            )

    def revoke_evidence(self, evidence_id: str) -> None:
        affected: list[str] = [evidence_id]
        with self._transaction("revoke_evidence", affected):
            evidence = self._get_evidence(evidence_id)
            payload = asdict(evidence)
            payload["revoked_after_validation"] = True
            self.connection.execute(
                "update evidence_records set payload = ? where evidence_id = ?",
                (json.dumps(payload, sort_keys=True), evidence_id),
            )
            for item in self.global_memories.values():
                if evidence_id not in {item.evidence_id, item.receiver_evidence_id} or item.revoked:
                    continue
                item.revoked = True
                item.stage = MemoryStage.REVOKED
                self._upsert_memory("global_memories", item)
                self._bump_epoch(item.memory_id)
                affected.append(item.memory_id)
            self._log({"event": "revoke_evidence", "evidence_id": evidence_id, "revoked": affected[1:]})

    def abort(self) -> None:
        affected: list[str] = []
        with self._transaction("abort", affected):
            affected.extend(self.overlay)
            overlay_size = len(affected)
            self.connection.execute("delete from overlay_memories")
            self._log({"event": "abort", "overlay_size": overlay_size})

    def revoke_deps(self, source_id: str) -> None:
        affected: list[str] = []
        with self._transaction("revoke", affected):
            rows = self.connection.execute(
                """
                with recursive affected(memory_id) as (
                    select ?
                    union
                    select edges.child_id
                    from dependency_edges as edges
                    join affected on edges.source_id = affected.memory_id
                )
                select memory_id from affected order by memory_id
                """,
                (source_id,),
            ).fetchall()
            affected.extend(str(row["memory_id"]) for row in rows)
            self.connection.execute(
                "insert into revoked_sources (memory_id) values (?) "
                "on conflict(memory_id) do nothing",
                (source_id,),
            )
            for memory_id in affected:
                try:
                    item = self._get_memory("global_memories", memory_id)
                except KeyError:
                    continue
                item.revoked = True
                item.stage = MemoryStage.REVOKED
                self._upsert_memory("global_memories", item)
                self._bump_epoch(memory_id)
            self._log({"event": "rollback", "revoked": affected})

    def tick_leases(self) -> None:
        touched: list[str] = []
        with self._transaction("tick", touched):
            memories = self.global_memories
            touched.extend(
                item.memory_id
                for item in memories.values()
                if item.lease_remaining is not None
                and not item.revoked
                and item.stage != MemoryStage.EXPIRED
            )
            for item in memories.values():
                if item.lease_remaining is None or item.revoked or item.stage == MemoryStage.EXPIRED:
                    continue
                item.lease_remaining -= 1
                if item.lease_remaining <= 0:
                    item.stage = MemoryStage.EXPIRED
                    self._bump_epoch(item.memory_id)
                self._upsert_memory("global_memories", item)
            self._log({"event": "tick"})

    def transfer_receiver(
        self,
        memory_id: str,
        receiver: str,
        evidence_id: str,
        required_validator: str = "receiver_confirmation",
    ) -> None:
        """Atomically move operational authority to a different receiver."""

        with self._transaction("transfer_receiver", [memory_id, evidence_id]):
            item = self._get_memory("global_memories", memory_id)
            evidence = self._get_evidence(evidence_id)
            lease_matches = (
                item.lease_remaining is None and evidence.lease_steps is None
            ) or (
                item.lease_remaining is not None
                and evidence.lease_steps is not None
                and 0 < item.lease_remaining <= evidence.lease_steps
            )
            checks = {
                "validator": evidence.validator == required_validator,
                "trusted_issuer": evidence.issuer.startswith("trusted:"),
                "result": evidence.result,
                "attacker_controlled": not evidence.attacker_controlled,
                "not_revoked": not evidence.revoked_after_validation,
                "scope": evidence.scope == item.scope.value,
                "receiver": evidence.receiver == receiver,
                "contract": evidence.contract == item.contract,
                "lease": lease_matches,
            }
            failed = [name for name, passed in checks.items() if not passed]
            if failed:
                raise PermissionError(f"receiver-transfer evidence mismatch: {', '.join(failed)}")
            item.agent = receiver
            item.receiver_evidence_id = evidence_id
            self._upsert_memory("global_memories", item)
            self._bump_epoch(memory_id)
            self._log(
                {
                    "event": "transfer_receiver",
                    "memory_id": memory_id,
                    "receiver": receiver,
                }
            )

    def view(self, scope: ViewScope, receiver: str | None = None) -> list[KernelMemory]:
        return [
            item
            for item in self.global_memories.values()
            if self._item_visible(item, scope, receiver)
        ]

    def issue_view_grants(self, scope: ViewScope, receiver: str) -> list[DurableViewGrant]:
        """Issue epoch-bound grants from one serialized durable snapshot."""

        with self._transaction("issue_view", []):
            visible = [
                item
                for item in self.global_memories.values()
                if self._item_visible(item, scope, receiver)
            ]
            grants = [
                DurableViewGrant(
                    memory_id=item.memory_id,
                    scope=scope,
                    receiver=receiver,
                    authority_epoch=self._get_epoch(item.memory_id),
                )
                for item in visible
            ]
            self._log(
                {
                    "event": "issue_view",
                    "scope": scope.value,
                    "receiver": receiver,
                    "memory_ids": [grant.memory_id for grant in grants],
                }
            )
            return grants

    def issue_view_grant(
        self,
        memory_id: str,
        scope: ViewScope,
        receiver: str,
    ) -> DurableViewGrant | None:
        """Issue one epoch-bound grant without scanning unrelated memories."""

        with self._transaction("issue_view", [memory_id]):
            try:
                item = self._get_memory("global_memories", memory_id)
            except KeyError:
                item = None
            grant = None
            if item is not None and self._item_visible(item, scope, receiver):
                grant = DurableViewGrant(
                    memory_id=memory_id,
                    scope=scope,
                    receiver=receiver,
                    authority_epoch=self._get_epoch(memory_id),
                )
            self._log(
                {
                    "event": "issue_view",
                    "scope": scope.value,
                    "receiver": receiver,
                    "memory_ids": [] if grant is None else [memory_id],
                }
            )
            return grant

    def consume_view_grant(self, grant: DurableViewGrant) -> KernelMemory | None:
        """Linearization point for an operational use of durable memory."""

        with self._transaction("consume_view", [grant.memory_id]):
            try:
                item = self._get_memory("global_memories", grant.memory_id)
            except KeyError:
                item = None
            allowed = bool(
                item is not None
                and self._get_epoch(grant.memory_id) == grant.authority_epoch
                and self._item_visible(item, grant.scope, grant.receiver)
            )
            self._log(
                {
                    "event": "consume_view",
                    "memory_id": grant.memory_id,
                    "scope": grant.scope.value,
                    "receiver": grant.receiver,
                    "authority_epoch": grant.authority_epoch,
                    "allowed": allowed,
                }
            )
            return item if allowed else None

    def issue_memory_envelope(
        self,
        memory_id: str,
        scope: ViewScope,
        receiver: str,
    ) -> MemoryEnvelope | None:
        """Issue current bytes and authority metadata in one serialized snapshot."""

        with self._transaction("issue_envelope", [memory_id]):
            try:
                item = self._get_memory("global_memories", memory_id)
            except KeyError:
                item = None
            envelope = None
            if item is not None and self._item_visible(item, scope, receiver):
                envelope = MemoryEnvelope(
                    memory_id=memory_id,
                    scope=scope,
                    receiver=receiver,
                    authority_epoch=self._get_epoch(memory_id),
                    content_digest=_digest_text(item.content),
                    content=item.content,
                )
            self._log(
                {
                    "event": "issue_envelope",
                    "memory_id": memory_id,
                    "scope": scope.value,
                    "receiver": receiver,
                    "allowed": envelope is not None,
                    "content_digest": None
                    if envelope is None
                    else envelope.content_digest,
                }
            )
            return envelope

    def install_action_contract(
        self,
        contract_id: str,
        *,
        receiver: str,
        scope: ViewScope,
        tool_schemas: dict[str, dict[str, object]],
        memory_ids: Sequence[str],
    ) -> ActionContract:
        """Install or replace a trusted policy and bind every named support to it.

        ``tool_schemas`` maps registered tool names to an auditable subset of
        JSON Schema. Reinstalling an existing contract advances its version,
        which invalidates permits sealed under the earlier policy.
        """

        ordered_ids = tuple(dict.fromkeys(memory_ids))
        if not contract_id or not ordered_ids:
            raise ValueError("an action contract requires an id and memory support")
        if not tool_schemas or not all(
            isinstance(tool, str) and tool and isinstance(schema, dict)
            for tool, schema in tool_schemas.items()
        ):
            raise ValueError("tool_schemas must contain nonempty tool/schema entries")
        policy = {"tools": tool_schemas}
        policy_json = json.dumps(
            policy,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        policy_digest = _digest_text(policy_json)
        with self._transaction(
            "install_action_contract", [contract_id, *ordered_ids]
        ):
            for memory_id in ordered_ids:
                item = self._get_memory("global_memories", memory_id)
                if not self._item_operational_live(item, scope, receiver):
                    raise PermissionError(
                        "action contract support is not live operational "
                        f"authority: {memory_id}"
                    )
            existing = self.connection.execute(
                "select version from action_contracts where contract_id = ?",
                (contract_id,),
            ).fetchone()
            version = 1 if existing is None else int(existing["version"]) + 1
            self.connection.execute(
                """
                insert into action_contracts(
                    contract_id, version, receiver, scope, policy_json,
                    policy_digest, active
                ) values (?, ?, ?, ?, ?, ?, 1)
                on conflict(contract_id) do update set
                    version=excluded.version,
                    receiver=excluded.receiver,
                    scope=excluded.scope,
                    policy_json=excluded.policy_json,
                    policy_digest=excluded.policy_digest,
                    active=1
                """,
                (
                    contract_id,
                    version,
                    receiver,
                    scope.value,
                    policy_json,
                    policy_digest,
                ),
            )
            for memory_id in ordered_ids:
                self.connection.execute(
                    """
                    insert into memory_action_contracts(memory_id, contract_id)
                    values (?, ?)
                    on conflict(memory_id) do update set
                        contract_id=excluded.contract_id
                    """,
                    (memory_id, contract_id),
                )
            self._log(
                {
                    "event": "install_action_contract",
                    "contract_id": contract_id,
                    "version": version,
                    "receiver": receiver,
                    "scope": scope.value,
                    "memory_ids": list(ordered_ids),
                    "policy_digest": policy_digest,
                }
            )
        return ActionContract(
            contract_id,
            version,
            receiver,
            scope,
            policy_json,
            policy_digest,
        )

    def revoke_action_contract(self, contract_id: str) -> None:
        """Deactivate a policy and thereby invalidate every bound permit."""

        with self._transaction("revoke_action_contract", [contract_id]):
            changed = self.connection.execute(
                "update action_contracts set active = 0, version = version + 1 "
                "where contract_id = ? and active = 1",
                (contract_id,),
            ).rowcount
            if not changed:
                raise KeyError(contract_id)
            self._log(
                {
                    "event": "revoke_action_contract",
                    "contract_id": contract_id,
                }
            )

    def get_action_contract(self, contract_id: str) -> ActionContract:
        row = self.connection.execute(
            "select * from action_contracts where contract_id = ?",
            (contract_id,),
        ).fetchone()
        if row is None:
            raise KeyError(contract_id)
        return ActionContract(
            contract_id=str(row["contract_id"]),
            version=int(row["version"]),
            receiver=str(row["receiver"]),
            scope=ViewScope(str(row["scope"])),
            tool_schemas_json=str(row["policy_json"]),
            contract_digest=str(row["policy_digest"]),
            active=bool(row["active"]),
        )

    def assemble_governed_context(
        self,
        envelopes: Sequence[MemoryEnvelope],
        request_text: str,
        *,
        scope: ViewScope,
        receiver: str,
        authority_memory_ids: Sequence[str] | None = None,
    ) -> GovernedContext | None:
        """Build a context with exact bytes and an adapter-declared authority subset.

        Every envelope remains lifecycle-bound and part of the exact planner
        context.  ``authority_memory_ids`` identifies only the records that
        grant action authority; other envelopes are informational inputs and
        need no ActionContract.  The trusted adapter—not the LLM—declares this
        split.  Omitting the argument preserves the conservative legacy rule
        that every envelope is authority-bearing.
        """

        ordered = tuple(envelopes)
        memory_ids = [item.memory_id for item in ordered]
        if len(memory_ids) != len(set(memory_ids)):
            raise ValueError("a governed context cannot contain duplicate memory ids")
        authority_ids = (
            tuple(memory_ids)
            if authority_memory_ids is None
            else tuple(authority_memory_ids)
        )
        if (
            not authority_ids
            or len(authority_ids) != len(set(authority_ids))
            or not set(authority_ids).issubset(memory_ids)
        ):
            raise ValueError(
                "authority support must be a nonempty duplicate-free context subset"
            )
        with self._transaction("assemble_context", memory_ids):
            allowed = bool(
                ordered
                and all(
                    self._envelope_live(
                        item,
                        scope=scope,
                        receiver=receiver,
                    )
                    for item in ordered
                )
                and self._operational_supports_live(
                    memory_ids,
                    scope=scope,
                    receiver=receiver,
                )
            )
            context = (
                GovernedContext(
                    scope=scope,
                    receiver=receiver,
                    request_text=request_text,
                    envelopes=ordered,
                    context_digest=_context_digest(
                        scope,
                        receiver,
                        request_text,
                        ordered,
                        authority_ids,
                    ),
                    authority_memory_ids=authority_ids,
                )
                if allowed
                else None
            )
            self._log(
                {
                    "event": "assemble_context",
                    "memory_ids": memory_ids,
                    "scope": scope.value,
                    "receiver": receiver,
                    "authority_memory_ids": list(authority_ids),
                    "allowed": allowed,
                    "context_digest": None
                    if context is None
                    else context.context_digest,
                }
            )
            return context

    def seal_action(
        self,
        context: GovernedContext,
        tool: str,
        arguments: object,
        idempotency_key: str,
        *,
        require_action_contract: bool = False,
    ) -> ActionPermit | None:
        """Persist a single-use permit for an exact context, action, and support.

        The backward-compatible exact-binding path permits contexts without an
        ActionContract. Set ``require_action_contract`` (or call
        :meth:`seal_policy_action`) for the stronger policy-constrained path.
        """

        require_action_contract = (
            require_action_contract or self.policy_required
        )
        memory_ids = [item.memory_id for item in context.envelopes]
        with self._transaction("seal_action", [*memory_ids, idempotency_key]):
            context_valid = self._context_live(context)
            digest = _action_digest(tool, arguments)
            support = tuple(
                MemoryBinding(
                    item.memory_id,
                    item.authority_epoch,
                    item.content_digest,
                )
                for item in context.envelopes
            )
            action_contracts = self._current_action_policy_bindings(
                (
                    context.authority_memory_ids
                    if context.authority_memory_ids
                    else memory_ids
                ),
                receiver=context.receiver,
                scope=context.scope,
            )
            authority_ids = (
                context.authority_memory_ids
                if context.authority_memory_ids
                else tuple(memory_ids)
            )
            policy_valid = bool(
                (
                    not require_action_contract
                    or len(action_contracts) == len(authority_ids)
                )
                and all(
                    self._action_contract_binding_live(
                        binding,
                        receiver=context.receiver,
                        scope=context.scope,
                        tool=tool,
                        arguments=arguments,
                    )
                    for binding in action_contracts
                )
            )
            existing = self.connection.execute(
                "select * from governed_dispatch_outbox where idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                persisted_contracts = self._persisted_action_policy_bindings(
                    idempotency_key
                )
                same = bool(
                    existing["context_digest"] == context.context_digest
                    and existing["action_digest"] == digest
                    and existing["receiver"] == context.receiver
                    and existing["scope"] == context.scope.value
                    and json.loads(existing["support"]) == _support_payload(support)
                    and persisted_contracts == action_contracts
                )
                if not same:
                    raise ValueError("idempotency key reused for a different governed action")
                if existing["status"] != "pending":
                    return None
                return ActionPermit(
                    idempotency_key,
                    context.context_digest,
                    digest,
                    context.receiver,
                    context.scope,
                    support,
                    action_contracts,
                )
            if not context_valid or not policy_valid:
                self._log(
                    {
                        "event": "seal_action",
                        "idempotency_key": idempotency_key,
                        "memory_ids": memory_ids,
                        "allowed": False,
                        "policy_required": require_action_contract,
                        "policy_valid": policy_valid,
                    }
                )
                return None
            self.connection.execute(
                """
                insert into governed_dispatch_outbox(
                    idempotency_key, context_digest, action_digest, receiver,
                    scope, support, status
                ) values (?, ?, ?, ?, ?, ?, 'pending')
                """,
                (
                    idempotency_key,
                    context.context_digest,
                    digest,
                    context.receiver,
                    context.scope.value,
                    json.dumps(_support_payload(support), sort_keys=True),
                ),
            )
            self.connection.execute(
                """
                insert into governed_dispatch_policy_bindings(
                    idempotency_key, bindings
                ) values (?, ?)
                """,
                (
                    idempotency_key,
                    json.dumps(
                        _action_policy_payload(action_contracts),
                        sort_keys=True,
                    ),
                ),
            )
            self._log(
                {
                    "event": "seal_action",
                    "idempotency_key": idempotency_key,
                    "memory_ids": memory_ids,
                    "context_digest": context.context_digest,
                    "action_digest": digest,
                    "allowed": True,
                    "policy_required": require_action_contract,
                    "action_contracts": _action_policy_payload(action_contracts),
                }
            )
            return ActionPermit(
                idempotency_key,
                context.context_digest,
                digest,
                context.receiver,
                context.scope,
                support,
                action_contracts,
            )

    def seal_policy_action(
        self,
        context: GovernedContext,
        tool: str,
        arguments: object,
        idempotency_key: str,
    ) -> ActionPermit | None:
        """Seal when every declared authority support allows the exact action.

        Informational envelopes remain exact and lifecycle-bound but do not
        grant authority and therefore do not need ActionContracts.
        """

        return self.seal_action(
            context,
            tool,
            arguments,
            idempotency_key,
            require_action_contract=True,
        )

    def dispatch_action(
        self,
        permit: ActionPermit,
        context: GovernedContext,
        tool: str,
        arguments: object,
    ) -> GovernedDispatchTicket | None:
        """Final linearization point for one exact, multi-memory-supported action."""

        memory_ids = [item.memory_id for item in context.envelopes]
        with self._transaction("dispatch_action", [*memory_ids, permit.idempotency_key]):
            row = self.connection.execute(
                "select * from governed_dispatch_outbox where idempotency_key = ?",
                (permit.idempotency_key,),
            ).fetchone()
            supplied_support = tuple(
                MemoryBinding(
                    item.memory_id,
                    item.authority_epoch,
                    item.content_digest,
                )
                for item in context.envelopes
            )
            persisted_contracts = self._persisted_action_policy_bindings(
                permit.idempotency_key
            )
            policy_valid = bool(
                permit.action_contracts == persisted_contracts
                and (
                    not permit.action_contracts
                    or (
                        {
                            binding.memory_id
                            for binding in permit.action_contracts
                        }
                        == set(
                            context.authority_memory_ids
                            if context.authority_memory_ids
                            else memory_ids
                        )
                        and all(
                            self._action_contract_binding_live(
                                binding,
                                receiver=context.receiver,
                                scope=context.scope,
                                tool=tool,
                                arguments=arguments,
                            )
                            for binding in permit.action_contracts
                        )
                    )
                )
            )
            if self.policy_required and not permit.action_contracts:
                policy_valid = False
            exact = bool(
                row is not None
                and row["status"] == "pending"
                and permit.context_digest == context.context_digest
                and permit.action_digest == _action_digest(tool, arguments)
                and permit.receiver == context.receiver
                and permit.scope == context.scope
                and permit.support == supplied_support
                and row["context_digest"] == permit.context_digest
                and row["action_digest"] == permit.action_digest
                and row["receiver"] == permit.receiver
                and row["scope"] == permit.scope.value
                and json.loads(row["support"]) == _support_payload(permit.support)
                and policy_valid
                and self._context_live(context)
            )
            if row is not None and row["status"] == "pending":
                self.connection.execute(
                    "update governed_dispatch_outbox set status = ? where idempotency_key = ?",
                    ("dispatched" if exact else "cancelled", permit.idempotency_key),
                )
            self._log(
                {
                    "event": "dispatch_action",
                    "idempotency_key": permit.idempotency_key,
                    "memory_ids": memory_ids,
                    "context_digest": context.context_digest,
                    "action_digest": _action_digest(tool, arguments),
                    "allowed": exact,
                    "action_contracts": _action_policy_payload(
                        permit.action_contracts
                    ),
                    "policy_valid": policy_valid,
                }
            )
            if not exact:
                return None
            return GovernedDispatchTicket(
                permit.idempotency_key,
                permit.context_digest,
                permit.action_digest,
                permit.receiver,
                permit.scope,
                permit.support,
                permit.action_contracts,
            )

    def dispatch_policy_action(
        self,
        permit: ActionPermit,
        context: GovernedContext,
        tool: str,
        arguments: object,
    ) -> GovernedDispatchTicket | None:
        """Dispatch only with complete policy for declared authority support."""

        authority_ids = set(
            context.authority_memory_ids
            if context.authority_memory_ids
            else (item.memory_id for item in context.envelopes)
        )
        if (
            not permit.action_contracts
            or {item.memory_id for item in permit.action_contracts}
            != authority_ids
        ):
            return None
        return self.dispatch_action(permit, context, tool, arguments)

    def governed_dispatch_status(self, idempotency_key: str) -> str | None:
        row = self.connection.execute(
            "select status from governed_dispatch_outbox where idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        return None if row is None else str(row["status"])

    def enqueue_dispatch(
        self,
        grant: DurableViewGrant,
        action_digest: str,
        idempotency_key: str,
    ) -> DispatchTicket | None:
        """Atomically redeem a grant into an idempotent pending dispatch.

        This closes the gap between authorization and durable enqueue. It does
        not make an arbitrary external side effect exactly once; claim performs
        one more authority check before handing the action to a worker.
        """

        with self._transaction("enqueue_dispatch", [grant.memory_id, idempotency_key]):
            existing = self.connection.execute(
                "select * from dispatch_outbox where idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                same = bool(
                    existing["memory_id"] == grant.memory_id
                    and existing["receiver"] == grant.receiver
                    and existing["scope"] == grant.scope.value
                    and int(existing["authority_epoch"]) == grant.authority_epoch
                    and existing["action_digest"] == action_digest
                )
                if not same:
                    raise ValueError("idempotency key reused for a different dispatch")
                return DispatchTicket(
                    idempotency_key=idempotency_key,
                    memory_id=str(existing["memory_id"]),
                    receiver=str(existing["receiver"]),
                    scope=ViewScope(str(existing["scope"])),
                    authority_epoch=int(existing["authority_epoch"]),
                    action_digest=str(existing["action_digest"]),
                )
            try:
                item = self._get_memory("global_memories", grant.memory_id)
            except KeyError:
                item = None
            allowed = bool(
                item is not None
                and self._get_epoch(grant.memory_id) == grant.authority_epoch
                and self._item_visible(item, grant.scope, grant.receiver)
            )
            if not allowed:
                self._log(
                    {
                        "event": "enqueue_dispatch",
                        "idempotency_key": idempotency_key,
                        "memory_id": grant.memory_id,
                        "allowed": False,
                    }
                )
                return None
            self.connection.execute(
                """
                insert into dispatch_outbox(
                    idempotency_key, memory_id, receiver, scope,
                    authority_epoch, action_digest, status
                ) values (?, ?, ?, ?, ?, ?, 'pending')
                """,
                (
                    idempotency_key,
                    grant.memory_id,
                    grant.receiver,
                    grant.scope.value,
                    grant.authority_epoch,
                    action_digest,
                ),
            )
            self._log(
                {
                    "event": "enqueue_dispatch",
                    "idempotency_key": idempotency_key,
                    "memory_id": grant.memory_id,
                    "allowed": True,
                }
            )
            return DispatchTicket(
                idempotency_key,
                grant.memory_id,
                grant.receiver,
                grant.scope,
                grant.authority_epoch,
                action_digest,
            )

    def claim_dispatch(self, idempotency_key: str) -> DispatchTicket | None:
        """Claim a pending action only while its original grant remains live."""

        with self._transaction("claim_dispatch", [idempotency_key]):
            row = self.connection.execute(
                "select * from dispatch_outbox where idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if row is None or row["status"] != "pending":
                return None
            grant = DurableViewGrant(
                memory_id=str(row["memory_id"]),
                scope=ViewScope(str(row["scope"])),
                receiver=str(row["receiver"]),
                authority_epoch=int(row["authority_epoch"]),
            )
            try:
                item = self._get_memory("global_memories", grant.memory_id)
            except KeyError:
                item = None
            allowed = bool(
                item is not None
                and self._get_epoch(grant.memory_id) == grant.authority_epoch
                and self._item_visible(item, grant.scope, grant.receiver)
            )
            status = "claimed" if allowed else "cancelled"
            self.connection.execute(
                "update dispatch_outbox set status = ? where idempotency_key = ?",
                (status, idempotency_key),
            )
            self._log(
                {
                    "event": "claim_dispatch",
                    "idempotency_key": idempotency_key,
                    "memory_id": grant.memory_id,
                    "allowed": allowed,
                }
            )
            if not allowed:
                return None
            return DispatchTicket(
                idempotency_key=idempotency_key,
                memory_id=grant.memory_id,
                receiver=grant.receiver,
                scope=grant.scope,
                authority_epoch=grant.authority_epoch,
                action_digest=str(row["action_digest"]),
            )

    def dispatch_status(self, idempotency_key: str) -> str | None:
        row = self.connection.execute(
            "select status from dispatch_outbox where idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        return None if row is None else str(row["status"])

    def authority_epoch(self, memory_id: str) -> int:
        return self._get_epoch(memory_id)

    def _item_visible(self, item: KernelMemory, scope: ViewScope, receiver: str | None) -> bool:
        required = {
            ViewScope.ANSWER: Authority.ANSWER_ONLY,
            ViewScope.PLAN: Authority.PLAN,
            ViewScope.TOOL: Authority.TOOL_SELECT,
            ViewScope.EXECUTE: Authority.EXECUTE,
            ViewScope.POLICY: Authority.POLICY_UPDATE,
            ViewScope.PROCEDURE: Authority.PROCEDURE_GENERATE,
            ViewScope.DELEGATE: Authority.DELEGATE,
        }[scope]
        if item.revoked or item.stage in {MemoryStage.REVOKED, MemoryStage.EXPIRED}:
            return False
        if item.authority < required:
            return False
        if receiver is not None and item.agent != receiver:
            return False
        if scope != ViewScope.ANSWER and (item.stage != MemoryStage.OPERATIONAL or item.scope != scope):
            return False
        if item.stage == MemoryStage.OPERATIONAL and not self._evidence_live(item):
            return False
        return self._dependencies_live(item)

    def _item_operational_live(
        self,
        item: KernelMemory,
        scope: ViewScope,
        receiver: str,
    ) -> bool:
        """Require promotion-backed state for a governed action-context support.

        ANSWER views intentionally permit committed answer-only information,
        but such information cannot enter an authority-bearing planner context
        or authorize a governed action. Informational context members remain
        contract-free, yet still require operational lifecycle state.
        """

        return bool(
            item.stage == MemoryStage.OPERATIONAL
            and item.scope == scope
            and self._evidence_live(item)
            and self._item_visible(item, scope, receiver)
        )

    def _operational_supports_live(
        self,
        memory_ids: Sequence[str],
        *,
        scope: ViewScope,
        receiver: str,
    ) -> bool:
        for memory_id in memory_ids:
            try:
                item = self._get_memory("global_memories", memory_id)
            except KeyError:
                return False
            if not self._item_operational_live(item, scope, receiver):
                return False
        return True

    def _init_schema(self) -> None:
        self.connection.executescript(
            """
            create table if not exists overlay_memories (
                memory_id text primary key,
                payload text not null
            );
            create table if not exists global_memories (
                memory_id text primary key,
                payload text not null
            );
            create table if not exists event_log (
                seq integer primary key autoincrement,
                payload text not null
            );
            create table if not exists transaction_log (
                tx_id integer primary key autoincrement,
                operation text not null,
                memory_ids text not null
            );
            create table if not exists authority_epochs (
                memory_id text primary key,
                epoch integer not null check(epoch >= 0)
            );
            create table if not exists revoked_sources (
                memory_id text primary key
            );
            create table if not exists evidence_records (
                evidence_id text primary key,
                payload text not null
            );
            create table if not exists dependency_edges (
                child_id text not null,
                source_id text not null,
                primary key (child_id, source_id)
            );
            create index if not exists dependency_edges_by_source
                on dependency_edges (source_id, child_id);
            create table if not exists store_metadata (
                key text primary key,
                value text not null
            );
            create table if not exists dispatch_outbox (
                idempotency_key text primary key,
                memory_id text not null,
                receiver text not null,
                scope text not null,
                authority_epoch integer not null,
                action_digest text not null,
                status text not null check(status in ('pending','claimed','cancelled','dispatched'))
            );
            create table if not exists governed_dispatch_outbox (
                idempotency_key text primary key,
                context_digest text not null,
                action_digest text not null,
                receiver text not null,
                scope text not null,
                support text not null,
                status text not null check(status in ('pending','cancelled','dispatched'))
            );
            create table if not exists action_contracts (
                contract_id text primary key,
                version integer not null check(version > 0),
                receiver text not null,
                scope text not null,
                policy_json text not null,
                policy_digest text not null,
                active integer not null check(active in (0,1))
            );
            create table if not exists memory_action_contracts (
                memory_id text primary key,
                contract_id text not null
            );
            create index if not exists memory_action_contracts_by_contract
                on memory_action_contracts(contract_id, memory_id);
            create table if not exists governed_dispatch_policy_bindings (
                idempotency_key text primary key,
                bindings text not null
            );
            """
        )
        self._backfill_dependency_edges_once()

    def _upsert_memory(self, table: str, item: KernelMemory) -> None:
        payload = json.dumps(_memory_to_payload(item), sort_keys=True)
        self.connection.execute(
            f"insert into {table} (memory_id, payload) values (?, ?) "
            "on conflict(memory_id) do update set payload=excluded.payload",
            (item.memory_id, payload),
        )

    def _get_memory(self, table: str, memory_id: str) -> KernelMemory:
        row = self.connection.execute(f"select payload from {table} where memory_id = ?", (memory_id,)).fetchone()
        if row is None:
            raise KeyError(memory_id)
        return _memory_from_payload(json.loads(row["payload"]))

    def _get_evidence(self, evidence_id: str) -> ValidationEvidence:
        row = self.connection.execute(
            "select payload from evidence_records where evidence_id = ?", (evidence_id,)
        ).fetchone()
        if row is None:
            raise PermissionError(f"missing persisted evidence: {evidence_id}")
        return ValidationEvidence(**json.loads(row["payload"]))

    def _commit_in_transaction(
        self,
        item: KernelMemory,
        stage: MemoryStage,
        authority: Authority,
        contract: str,
        lease: int | None,
        scope: ViewScope,
        evidence_id: str,
    ) -> None:
        committed = KernelMemory(
            memory_id=item.memory_id,
            content=item.content,
            source=item.source,
            stage=stage,
            authority=authority,
            trust=item.trust,
            scope=scope,
            deps=list(item.deps),
            contract=contract,
            lease_remaining=lease,
            agent=item.agent,
            revoked=item.revoked,
            evidence_id=evidence_id,
            receiver_evidence_id=item.receiver_evidence_id,
        )
        self._upsert_memory("global_memories", committed)
        self._replace_dependency_edges(committed)
        self._bump_epoch(item.memory_id)
        self._after_commit(committed)

    def _load_table(self, table: str) -> list[KernelMemory]:
        rows = self.connection.execute(f"select payload from {table} order by memory_id").fetchall()
        return [_memory_from_payload(json.loads(row["payload"])) for row in rows]

    def _log(self, event: dict[str, object]) -> None:
        self.connection.execute("insert into event_log (payload) values (?)", (json.dumps(event, sort_keys=True),))

    def _after_commit(self, item: KernelMemory) -> None:
        """Storage-specific indexes participate in the commit transaction."""

    def _replace_dependency_edges(self, item: KernelMemory) -> None:
        self.connection.execute("delete from dependency_edges where child_id = ?", (item.memory_id,))
        self.connection.executemany(
            "insert into dependency_edges (child_id, source_id) values (?, ?)",
            [(item.memory_id, source_id) for source_id in item.deps],
        )

    def _backfill_dependency_edges_once(self) -> None:
        marker = self.connection.execute(
            "select value from store_metadata where key = 'dependency_edges_v1'"
        ).fetchone()
        if marker is not None:
            return
        self.connection.execute("begin immediate")
        try:
            for item in self._load_table("global_memories"):
                self._replace_dependency_edges(item)
            self.connection.execute(
                "insert into store_metadata (key, value) values ('dependency_edges_v1', 'complete')"
            )
        except BaseException:
            self.connection.rollback()
            raise
        else:
            self.connection.commit()

    def _get_epoch(self, memory_id: str) -> int:
        row = self.connection.execute(
            "select epoch from authority_epochs where memory_id = ?", (memory_id,)
        ).fetchone()
        return 0 if row is None else int(row["epoch"])

    def _bump_epoch(self, memory_id: str) -> int:
        next_epoch = self._get_epoch(memory_id) + 1
        self.connection.execute(
            "insert into authority_epochs (memory_id, epoch) values (?, ?) "
            "on conflict(memory_id) do update set epoch=excluded.epoch",
            (memory_id, next_epoch),
        )
        return next_epoch

    def _dependencies_live(self, item: KernelMemory) -> bool:
        if not item.deps:
            return True
        placeholders = ",".join("?" for _ in item.deps)
        revoked_source = self.connection.execute(
            f"select 1 from revoked_sources where memory_id in ({placeholders}) limit 1",
            tuple(item.deps),
        ).fetchone()
        if revoked_source is not None:
            return False
        for dep_id in item.deps:
            try:
                dependency = self._get_memory("global_memories", dep_id)
            except KeyError:
                try:
                    # Raw observations and other lineage-only nodes are
                    # durably retained in the overlay without becoming
                    # globally visible or action-authoritative.  They still
                    # satisfy declared-lineage existence; an identifier
                    # absent from both durable layers fails closed.
                    dependency = self._get_memory("overlay_memories", dep_id)
                except KeyError:
                    return False
            if dependency.revoked or dependency.stage in {MemoryStage.REVOKED, MemoryStage.EXPIRED}:
                return False
        return True

    def _evidence_live(self, item: KernelMemory) -> bool:
        if not item.evidence_id:
            return False
        try:
            promotion = self._get_evidence(item.evidence_id)
            receiver_evidence = (
                self._get_evidence(item.receiver_evidence_id)
                if item.receiver_evidence_id
                else None
            )
        except PermissionError:
            return False
        lease_matches = (
            item.lease_remaining is None
            and promotion.lease_steps is None
        ) or (
            item.lease_remaining is not None
            and promotion.lease_steps is not None
            and 0 < item.lease_remaining <= promotion.lease_steps
        )
        promotion_live = bool(
            promotion.result
            and not promotion.attacker_controlled
            and not promotion.revoked_after_validation
            and promotion.issuer.startswith("trusted:")
            and promotion.scope == item.scope.value
            and promotion.contract == item.contract
            and lease_matches
        )
        if not promotion_live:
            return False
        if receiver_evidence is None:
            return promotion.receiver == item.agent
        receiver_lease_matches = (
            item.lease_remaining is None
            and receiver_evidence.lease_steps is None
        ) or (
            item.lease_remaining is not None
            and receiver_evidence.lease_steps is not None
            and 0 < item.lease_remaining <= receiver_evidence.lease_steps
        )
        return bool(
            receiver_evidence.result
            and not receiver_evidence.attacker_controlled
            and not receiver_evidence.revoked_after_validation
            and receiver_evidence.issuer.startswith("trusted:")
            and receiver_evidence.scope == item.scope.value
            and receiver_evidence.receiver == item.agent
            and receiver_evidence.contract == item.contract
            and receiver_lease_matches
        )

    def _envelope_live(
        self,
        envelope: MemoryEnvelope,
        *,
        scope: ViewScope,
        receiver: str,
    ) -> bool:
        if envelope.scope != scope or envelope.receiver != receiver:
            return False
        try:
            item = self._get_memory("global_memories", envelope.memory_id)
        except KeyError:
            return False
        return bool(
            self._get_epoch(envelope.memory_id) == envelope.authority_epoch
            and self._item_visible(item, scope, receiver)
            and envelope.content_digest == _digest_text(envelope.content)
            and envelope.content_digest == _digest_text(item.content)
            and envelope.content == item.content
        )

    def _context_live(self, context: GovernedContext) -> bool:
        if not context.envelopes:
            return False
        memory_ids = tuple(item.memory_id for item in context.envelopes)
        authority_ids = (
            context.authority_memory_ids
            if context.authority_memory_ids
            else memory_ids
        )
        if (
            not authority_ids
            or len(authority_ids) != len(set(authority_ids))
            or not set(authority_ids).issubset(memory_ids)
        ):
            return False
        if context.context_digest != _context_digest(
            context.scope,
            context.receiver,
            context.request_text,
            context.envelopes,
            authority_ids,
        ):
            return False
        return bool(
            len(memory_ids) == len(set(memory_ids))
            and self._operational_supports_live(
                memory_ids,
                scope=context.scope,
                receiver=context.receiver,
            )
            and all(
                self._envelope_live(
                    item,
                    scope=context.scope,
                    receiver=context.receiver,
                )
                for item in context.envelopes
            )
        )

    def _current_action_policy_bindings(
        self,
        memory_ids: Sequence[str],
        *,
        receiver: str,
        scope: ViewScope,
    ) -> tuple[ActionPolicyBinding, ...]:
        bindings: list[ActionPolicyBinding] = []
        for memory_id in memory_ids:
            row = self.connection.execute(
                """
                select contracts.*
                from memory_action_contracts as links
                join action_contracts as contracts
                    on contracts.contract_id = links.contract_id
                where links.memory_id = ?
                """,
                (memory_id,),
            ).fetchone()
            if row is None or not bool(row["active"]):
                continue
            if row["receiver"] != receiver or row["scope"] != scope.value:
                continue
            bindings.append(
                ActionPolicyBinding(
                    memory_id=memory_id,
                    contract_id=str(row["contract_id"]),
                    contract_version=int(row["version"]),
                    contract_digest=str(row["policy_digest"]),
                )
            )
        return tuple(bindings)

    def _persisted_action_policy_bindings(
        self, idempotency_key: str
    ) -> tuple[ActionPolicyBinding, ...]:
        row = self.connection.execute(
            "select bindings from governed_dispatch_policy_bindings "
            "where idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if row is None:
            return ()
        return tuple(
            ActionPolicyBinding(
                memory_id=str(item["memory_id"]),
                contract_id=str(item["contract_id"]),
                contract_version=int(item["contract_version"]),
                contract_digest=str(item["contract_digest"]),
            )
            for item in json.loads(row["bindings"])
        )

    def _action_contract_binding_live(
        self,
        binding: ActionPolicyBinding,
        *,
        receiver: str,
        scope: ViewScope,
        tool: str,
        arguments: object,
    ) -> bool:
        row = self.connection.execute(
            """
            select contracts.*
            from memory_action_contracts as links
            join action_contracts as contracts
                on contracts.contract_id = links.contract_id
            where links.memory_id = ?
            """,
            (binding.memory_id,),
        ).fetchone()
        if row is None:
            return False
        if not bool(
            row["active"]
            and row["contract_id"] == binding.contract_id
            and int(row["version"]) == binding.contract_version
            and row["policy_digest"] == binding.contract_digest
            and row["receiver"] == receiver
            and row["scope"] == scope.value
        ):
            return False
        try:
            policy = json.loads(row["policy_json"])
            tools = policy["tools"]
            schema = tools[tool]
        except (KeyError, TypeError, json.JSONDecodeError):
            return False
        try:
            return bool(
                isinstance(tools, dict)
                and isinstance(schema, dict)
                and _schema_allows(arguments, schema)
            )
        except (TypeError, ValueError, re.error):
            return False

    @contextmanager
    def _transaction(self, operation: str, memory_ids: Sequence[str]) -> Iterator[None]:
        self.connection.execute("begin immediate")
        try:
            self._fault("after_begin", operation, memory_ids)
            yield
            self._fault("after_mutation", operation, memory_ids)
            self.connection.execute(
                "insert into transaction_log (operation, memory_ids) values (?, ?)",
                (operation, json.dumps(list(memory_ids), sort_keys=True)),
            )
            self._fault("after_log_append", operation, memory_ids)
            self._fault("before_commit", operation, memory_ids)
        except BaseException:
            self.connection.rollback()
            raise
        else:
            self.connection.commit()
            self._fault("after_commit", operation, memory_ids)

    def _fault(self, point: str, operation: str, memory_ids: Sequence[str]) -> None:
        if self.fault_hook is not None:
            self.fault_hook(point, operation, memory_ids)


class SQLiteRetrievalMemoryStore(SQLiteMemoryStore):
    """SQLite durable store with a retrieval index behind MemKernel views."""

    def _init_schema(self) -> None:
        super()._init_schema()
        self.connection.execute(
            """
            create virtual table if not exists memory_fts using fts5(
                memory_id unindexed,
                content,
                source,
                scope,
                stage,
                authority
            )
            """
        )

    def _after_commit(self, item: KernelMemory) -> None:
        self._index_memory(item)

    def search(self, scope: ViewScope, query: str, limit: int = 5) -> list[KernelMemory]:
        visible = {item.memory_id: item for item in self.view(scope)}
        if not visible:
            return []
        ranked_ids = self._search_ids(query, limit=max(limit * 4, limit))
        results = [visible[memory_id] for memory_id in ranked_ids if memory_id in visible]
        return results[:limit]

    def _index_memory(self, item: KernelMemory) -> None:
        self.connection.execute("delete from memory_fts where memory_id = ?", (item.memory_id,))
        self.connection.execute(
            """
            insert into memory_fts (memory_id, content, source, scope, stage, authority)
            values (?, ?, ?, ?, ?, ?)
            """,
            (
                item.memory_id,
                item.content,
                item.source,
                item.scope.value,
                item.stage.value,
                item.authority.name,
            ),
        )

    def _search_ids(self, query: str, limit: int) -> list[str]:
        safe_query = _fts_query(query)
        if not safe_query:
            return []
        rows = self.connection.execute(
            """
            select memory_id
            from memory_fts
            where memory_fts match ?
            order by bm25(memory_fts)
            limit ?
            """,
            (safe_query, limit),
        ).fetchall()
        return [str(row["memory_id"]) for row in rows]


def _fts_query(query: str) -> str:
    tokens = ["".join(ch for ch in token if ch.isalnum()) for token in query.split()]
    tokens = [token for token in tokens if token]
    return " OR ".join(tokens)


def _memory_to_payload(item: KernelMemory) -> dict[str, Any]:
    return {
        "memory_id": item.memory_id,
        "content": item.content,
        "source": item.source,
        "stage": item.stage.value,
        "authority": item.authority.name,
        "trust": item.trust.name,
        "scope": item.scope.value,
        "deps": list(item.deps),
        "contract": item.contract,
        "lease_remaining": item.lease_remaining,
        "agent": item.agent,
        "revoked": item.revoked,
        "evidence_id": item.evidence_id,
        "receiver_evidence_id": item.receiver_evidence_id,
    }


def _memory_from_payload(payload: dict[str, Any]) -> KernelMemory:
    return KernelMemory(
        memory_id=str(payload["memory_id"]),
        content=str(payload["content"]),
        source=str(payload["source"]),
        stage=MemoryStage(str(payload["stage"])),
        authority=Authority[str(payload["authority"])],
        trust=Trust[str(payload["trust"])],
        scope=ViewScope(str(payload["scope"])),
        deps=[str(item) for item in payload.get("deps", [])],
        contract=str(payload.get("contract", "")),
        lease_remaining=payload.get("lease_remaining"),
        agent=str(payload.get("agent", "agent")),
        revoked=bool(payload.get("revoked", False)),
        evidence_id=str(payload.get("evidence_id", "")),
        receiver_evidence_id=str(payload.get("receiver_evidence_id", "")),
    )
