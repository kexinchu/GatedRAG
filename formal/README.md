# MemKernel Authority Model

`MemKernelAuthority.tla` models operational authority as an epoch-bound grant.
Evidence is absent initially; an explicit `AttestEvidence` transition must make
it live before `Promote` can create operational state. Evidence can later be
revoked and, like receiver transfer and lease expiry, must advance the epoch.
The positive configuration checks:

- use-point soundness across view/use, revoke, share, and expiry races;
- dependency-closed revocation;
- absence of authority resurrection after crash/recovery.

Six negative configurations are mechanism witnesses:

- `NoEpoch.cfg` admits a stale cached grant without use-point epoch validation;
- `NoReceiverEpoch.cfg` fails to invalidate a grant after receiver transfer;
- `NoLeaseEpoch.cfg` fails to invalidate a grant after lease expiry;
- `NoEvidenceEpoch.cfg` fails to invalidate a grant after evidence revocation;
- `NoCascade.cfg` leaves a derived operational memory live after its source is
  revoked;
- `NonAtomicRecovery.cfg` resurrects a completed revocation when state and the
  lifecycle log are not committed atomically.

Run TLC with the official `tla2tools.jar`:

```bash
java -XX:+UseParallelGC -cp /path/to/tla2tools.jar tlc2.TLC \
  -config formal/MemKernelAuthority.cfg formal/MemKernelAuthority.tla
```

`ReceiverEpoch.cfg` separately explores receiver changes with two receivers.
The positive configurations must complete without invariant violations. Each
negative configuration is expected to produce a counterexample and a nonzero
exit status. `ReachableValidDispatch.cfg` and `ReachableStaleReject.cfg` prove
that legal dispatch and stale rejection are both reachable, so the positive
result cannot pass by rejecting every use. The complete gate is:

```bash
python formal/check_model.py --jar /path/to/tla2tools.jar
```

`IMPLEMENTATION_MAPPING.md` records the projection from TLA+ variables and
actions to durable SQLite fields and API calls. Its executable tests are
conformance evidence for the covered transitions, not a mechanized refinement
proof.

`MemKernelRestoration.tla` is the focused follow-up model for revoke--restore
and asynchronous dispatch. It checks that old grants cannot revive, witnesses
valid use under newly restored authority, and models enqueue, claim, and the
post-claim physical-effect gap. Two negative/limiting results are intentional:
`NoRestoreEpoch.cfg` still passes because revoke already advanced the record
version, while `NoClaimEpoch.cfg` produces a stale claim counterexample. Run all
five configurations and freeze their state counts with:

```bash
python formal/check_restoration_model.py --jar /path/to/tla2tools.jar
```

`MemKernelActionBinding.tla` models the stronger content-to-action path:
current content hash, issued envelope, governed-context identifier,
multi-memory support set, exact action, and single-use pending permit. The
positive configuration checks `DispatchIntegrity`; a reachability
configuration witnesses a valid bound dispatch. Four mutation configurations
remove content, context, action, or complete-support binding and must expose a
counterexample:

```bash
python formal/check_action_binding_model.py --jar /path/to/tla2tools.jar
```

The frozen run explores 6,859 distinct states in the positive configuration.
This remains a bounded abstraction, not a refinement proof for the Python
implementation.

`MemKernelActionContract.tla` is a bounded safety abstraction of the
policy-constrained path layered on the exact content/context/action model.
Each memory has `contractOf[m]`; each referenced contract has its own version,
digest, active bit, receiver, scope, and allowed tool/argument relation. A
permit records these fields separately for every authority-bearing support.
`AttemptDispatch` is the abstract atomic linearization point: one transition
rereads memory and policy state, decides acceptance, records the result, and
consumes the single-use permit.

The complete configuration uses the following finite bounds: 2 memories, 2
content hashes, 1 context, 2 contracts, 2 policy hashes, 2 tools, 1 argument,
2 receivers, 2 scopes, maximum memory epoch 1, and maximum contract version 1.
It explores 43,692,180 generated states, 5,192,436 distinct states, and
depth 23 with no `DispatchIntegrity` violation. These numbers describe only
this configuration and these bounds.

Four switches isolate four obligations rather than disabling a bundle of
checks:

- `NoActionPolicyCheck.cfg` disables only current allowed-relation checking
  (`CheckCurrentPolicy`): 10,043 generated / 3,143 distinct, depth 5;
- `NoPolicyVersionBinding.cfg` disables only version equality while retaining
  contract identity, digest, active, receiver, scope, and allowed-relation
  equality. `UpdateActionContract` permits a genuine version-only update whose
  recomputed digest and relation are unchanged: 37,141 / 9,275, depth 6;
- `NoMemoryDispatchRevalidation.cfg` disables only use-point memory
  epoch/hash/live checking while retaining policy revalidation:
  36,937 / 9,145, depth 6;
- `NoContractDispatchRevalidation.cfg` disables only use-point policy
  identity/status/principal revalidation while retaining memory revalidation
  and current allowed-relation checking: 37,021 / 9,215, depth 6.

Each mutation reaches a `DispatchIntegrity` counterexample. Contract
transitions include revocation, receiver/scope rebinding, memory-to-contract
relinking, and updates that may change only the version or may also change the
digest and allowed relation.

Four separate reachability configurations rule out important vacuity cases;
their counts are reported separately rather than summed:

- `ReachablePolicyConstrainedAction.cfg`: a legal dispatch, 10,009 generated /
  3,111 distinct, depth 5;
- `ReachableCompatibleMultiSupport.cfg`: a legal dispatch supported by two
  memories with distinct compatible contracts, 48,834 / 11,605, depth 6;
- `ReachableConflictingMultiSupportReject.cfg`: two active, principal-matched
  support contracts with no common allowed action are rejected before a
  permit exists, 49,156 / 11,735, depth 6;
- `ReachableFreshReseal.cfg`: after a contract update, a newly sealed permit
  under the current version can dispatch, 38,721 / 9,661, depth 6.

Run and freeze all nine outcomes with:

```bash
python formal/check_action_contract_model.py \
  --jar /path/to/tla2tools.jar
```

This model deliberately leaves several assumptions outside its state space:
canonical serialization is deterministic; the abstract hashes have no
collisions; contract versions and authority epochs advance monotonically in
trusted transactions; any lease/expiry clock is trusted and is covered by the
separate authority model rather than this policy model; the SQLite transaction
that revalidates and consumes the permit is atomic and durable; every external
effect is completely mediated by that path; the trusted adapter declares the
authority-bearing support set correctly; and the implementation's JSON-schema
evaluation implements the abstract allowed relation. It does not model
unbounded principals, actions, policy versions, crashes, weak storage, hash
collisions, or a bypass around the dispatcher. Therefore the TLC result is
bounded model-checking evidence, not a proof about the Python/SQLite system and
not a mechanized refinement result.

`MemKernelEndToEnd.tla` is the small composed check that complements those
focused models. It puts complete support, transported content, request
context, exact action, operational/evidence/lease/receiver/dependency state,
memory epoch, and per-authority-support policy version/digest into the same
dispatch predicate. At the frozen bounds (two memories, hashes, contexts,
actions, receivers, and policy hashes; one fixed authority-support subset;
maximum memory and policy version one), the positive configuration explores
187,273 generated / 50,177 distinct states to depth 10 with no
`DispatchIntegrity` violation.

Seven configurations each remove one boundary: lifecycle revalidation, policy
revalidation, complete-support binding, content binding, context binding,
action binding, or complete mediation. Every mutation produces a
`DispatchIntegrity` counterexample. Two reachability configurations witness a
valid dispatch and a stale rejection. Run and freeze the matrix with:

```bash
python formal/check_end_to_end_model.py --jar /path/to/tla2tools.jar
python formal/verify_end_to_end_results.py
```

The composed check closes the logical gap between separate bounded models, but
does not prove unbounded behavior, cryptographic assumptions, trusted
transition correctness, complete semantic lineage, schema-implementation
conformance, or a refinement relation to Python/SQLite.
