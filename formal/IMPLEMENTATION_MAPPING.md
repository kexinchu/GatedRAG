# Executable Abstraction Map

The TLA+ model is a bounded safety model, not a proof about Python or SQLite.
The implementation tests in
`experiments/memauth_bench/tests/test_formal_abstraction_mapping.py` make the
connection explicit by projecting durable records as follows:

| TLA+ state/action | Durable implementation projection |
|---|---|
| `stage[m]` | `global_memories.payload.stage` |
| `receiver[m]` | `global_memories.payload.agent` |
| `memScope[m]` | `global_memories.payload.scope` |
| `lease[m]` | `global_memories.payload.lease_remaining` |
| `epoch[m]` | `authority_epochs.epoch` |
| `evidenceLive[m]` | persisted promotion evidence and, after transfer, persisted receiver evidence are both live |
| `AttestEvidence` | `attest` transaction inserts an immutable evidence record |
| `Promote` | `promote` atomically validates evidence, materializes operational state, and advances the epoch |
| `IssueGrant` / `AttemptUse` | `issue_view_grant` / `consume_view_grant` |
| `Share` | evidence-backed `transfer_receiver`, which advances the epoch |
| `Tick` | `tick_leases`; expiry advances the epoch |
| `RevokeEvidence` | `revoke_evidence`; either evidence link revokes operational state and advances the epoch |
| `Revoke` | dependency-closed `revoke_deps` transaction |
| `Crash` / `Recover` | close or process death followed by SQLite WAL recovery and state projection |
| `currentHash[m]`, issued hash | SHA-256 of current `KernelMemory.content` and `MemoryEnvelope.content_digest` |
| `issuedSupport`, `capsuleSupport` | duplicate-free `MemoryEnvelope` tuple in `GovernedContext` |
| `capsuleContext` | `GovernedContext.context_digest`, covering request plus exact envelopes |
| `permitSupport`, `permitAction` | persisted support JSON and canonical action digest in `governed_dispatch_outbox` |
| bound `AttemptDispatch` | `dispatch_action`, which revalidates context, exact tool/arguments, every support, and pending single-use state |
| `contractOf[m]` | one `memory_action_contracts(memory_id, contract_id)` row for each authority-bearing support |
| `policyVersion[c]`, `policyHash[c]`, `policyActive[c]` | `action_contracts.version`, `policy_digest`, and `active`, read by contract ID |
| `policyReceiver[c]`, `policyScope[c]`, `policyAllowed[c]` | `action_contracts.receiver`, `scope`, and canonical `policy_json`; the abstract allowed relation is implemented by the fail-closed JSON-schema evaluator |
| per-support `permitContract`, `permitPolicyVersion`, `permitPolicyHash` | one `{memory_id, contract_id, contract_version, contract_digest}` entry in `governed_dispatch_policy_bindings.bindings`, populated for every declared authority support by `seal_policy_action` |
| explicit permit snapshots of active/receiver/scope/allowed relation | not duplicated as independent permit columns: the bound contract ID/version/digest identifies the installed row, while dispatch rereads `active`, checks row receiver/scope against the governed context, and evaluates the exact action against current `policy_json` |
| `UpdateActionContract` | `install_action_contract` replacement transaction increments the version and recomputes the digest from canonical JSON. Reinstalling identical canonical policy is a version-only update, so the recomputed digest may equal the previous digest. |
| `RevokeActionContract` | `revoke_action_contract`, which atomically clears `active` and advances the contract version |
| `RebindActionContract` / `RelinkContract` | reinstalling a contract with a changed receiver/scope / updating `memory_action_contracts` during `install_action_contract`; both are observed through current per-support dispatch checks |
| policy-constrained `AttemptDispatch` | the transaction inside `dispatch_policy_action` / `dispatch_action`: it rereads every memory and ActionContract, checks the exact context/action and complete policy support, atomically changes the durable outbox row from `pending` to `dispatched` or `cancelled`, and consumes the permit. This transaction is the implementation projection of the model's atomic dispatch linearization point. |

`MemKernelEndToEnd.tla` composes these rows rather than introducing a new
implementation surface. Its `ActuallySafe` predicate places complete support,
transported content, request context, exact action, operational state,
evidence, lease, receiver, declared-dependency liveness, memory epoch, and
per-authority-support policy version/digest in one dispatch obligation.
`AttemptDispatch` projects to the same `dispatch_action` transaction, while
`BypassDispatch` projects to a client committing an effect outside that API.
The seven mutation configurations are model-level counterparts of the
implementation's boundary and mutation tests; this mapping remains
conformance evidence, not a mechanized refinement proof.

The implementation is intentionally stricter in two places. Evidence
revocation materializes `stage=revoked` in addition to setting evidence dead,
and receiver transfer requires a second live confirmation record while keeping
the original promotion record. The tests check those strengthening steps and
the resulting invalidation of old grants. They do not constitute a mechanized
refinement proof; unsupported transition paths remain part of the trusted
computing base and are separately denied by the public operational-commit API.

The ActionContract projection also depends on explicit model-boundary
assumptions: deterministic canonical JSON; collision resistance of SHA-256;
monotone versions and authority epochs; correct trusted-clock/lease handling
in the separate authority subsystem; SQLite transaction atomicity and
durability; complete mediation of effects through the dispatcher; correct
trusted declaration of authority-bearing supports; and conformance of the
fail-closed schema evaluator to the abstract allowed relation. The TLA+ model
does not establish any of these assumptions and does not constitute a
refinement proof for the implementation.
