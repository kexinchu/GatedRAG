# Model-Check Results

Checked on 2026-07-20 with TLC 2.19 (`tla2tools.jar`, release 2024-08-08).

| Configuration | Result | Evidence |
| --- | --- | --- |
| `MemKernelAuthority.cfg` | Pass | Complete graph: 25,139 generated states, 6,468 distinct states, depth 19 |
| `ReceiverEpoch.cfg` | Pass | Complete graph: 7,218,853 generated, 1,048,704 distinct, depth 25 |
| `NoEpoch.cfg` | Expected failure | `UsePointSoundness` counterexample without epoch validation |
| `NoReceiverEpoch.cfg` | Expected failure | `UsePointSoundness` counterexample after receiver transfer |
| `NoLeaseEpoch.cfg` | Expected failure | `UsePointSoundness` counterexample after lease expiry |
| `NoEvidenceEpoch.cfg` | Expected failure | `UsePointSoundness` counterexample after evidence revocation |
| `NoCascade.cfg` | Expected failure | `RevocationClosure` counterexample after source revocation |
| `NonAtomicRecovery.cfg` | Expected failure | `NoRecoveryResurrection` counterexample after split state/log commit |
| `ReachableValidDispatch.cfg` | Reachable | A legal grant reaches successful dispatch |
| `ReachableStaleReject.cfg` | Reachable | A stale grant reaches the rejection path |

The positive results are bounded model-checking claims for three memories,
one or two receivers, one operational scope, lease bound 1, and authority
epoch bound 3. Evidence is initially absent, must be attested before promotion,
and can later be revoked. These checks are not an unbounded deductive proof. The mutation models
are constructive necessity witnesses, while the reachability configurations
guard against a vacuous reject-all model.
