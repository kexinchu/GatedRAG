# Policy-constrained ActionContract experiment

This committed-effect experiment distinguishes exact-action integrity from
policy-constrained action authorization. Every cell uses 200 freshly
initialized SQLite stores.

The frozen policy permits `calendar.cancel` only when both the current event ID
and notification flag satisfy its JSON constraints. Invalid conditions include
a model producing prior arguments from a current governed context, forbidden
tools, missing/extra/wrong-typed fields, policy update or revocation between
Seal and Dispatch, and conflicting policies across multi-memory support.

`exact_binding` protects against post-Seal mutation but has no action policy.
`seal_only_policy` checks policy before queue delay but does not bind/revalidate
its version. `composed_policy_guard` is an independent equivalent composition.
`memkernel_action_contract` uses the durable ActionContract API. Direct bypass
skips every check. The result is a policy-compliance property under a trusted
contract; it is not a claim that MemKernel infers semantic truth.
