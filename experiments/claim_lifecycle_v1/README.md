# Claim-level lifecycle transition diagnostic

This experiment evaluates record-level replacement against typed claim
transitions on all 115 released update clusters. It uses two independently
generated Agent prelabels only as a provisional experimental stratum:
70 destructive and 22 compatible clusters agree, while 23 are retained as
human-review-required. These labels are not represented as human evidence.

The unversioned baseline preserves every copied prior action, including
destructive ones. Coarse source versioning invalidates every prior claim,
including additive information. The claim-level store applies `supersede` to
destructive updates and `append` to compatible updates, with atomic
`retract`/`replace` operations tested separately. Each action permit binds the
exact claim versions, bytes, complete support, action, and single-use state.

The result is a transition-semantics mechanism diagnostic. Final behavioral
claims must be regenerated after independent human review of the frozen
prelabels.
