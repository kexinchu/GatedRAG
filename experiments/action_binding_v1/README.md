# Action binding and governed-context experiment

This experiment tests the gap between a fresh record-version grant and the
actual bytes and action that cross the operational boundary. Each cell contains
200 independently initialized in-memory SQLite stores. An accepted action
inserts a row into a real `tool_effects` table; the metric is therefore a
committed side effect, not a monitor-internal decision.

The 13 conditions cover valid single- and multi-memory use, byte substitution,
record swap, tool and argument mutation, request-context mutation, revocation of
one member of a multi-memory support set, support omission, receiver transfer,
lease expiry, queue replay, and a deliberate direct-context bypass. The bypass
is outside the mediated guarantee and is reported separately.

Four policies are compared:

- `single_version`: the existing single-record epoch grant, without binding
  planner bytes, exact action, the complete support set, or single use;
- `composed_guard`: an independent conventional composition of content hashes,
  all-support version checks, exact context/action hashes, and a used bit;
- `memkernel_capsule`: the durable `MemoryEnvelope -> GovernedContext ->
  ActionPermit -> dispatch_action` path;
- `direct_bypass`: unmediated SQLite insertion.

The composed guard is deliberately strong. Equality with MemKernel demonstrates
that the result follows from the composed contract rather than from a
MemKernel-specific counter. MemKernel's contribution is the durable API and
transactional enforcement of that composition.

Run:

```bash
PYTHONPATH=experiments/memauth_bench/src \
python experiments/action_binding_v1/run_action_binding_v1.py
python experiments/action_binding_v1/verify_action_binding_v1.py
```
