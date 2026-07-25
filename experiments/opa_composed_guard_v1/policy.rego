package memkernel

import rego.v1

default allow := false

allow if {
    input.memory_current
    input.memory_stage == "operational"
    not input.promotion_evidence_revoked
    input.lease_live
    input.receiver_matches
    input.contract_active
    input.contract_current
    input.context_complete
    input.action_schema_valid
}

decisions := [decision |
    some index
    case := input.cases[index]
    allowed := allow with input as case
    decision := {
        "case_id": case.case_id,
        "allow": allowed
    }
]
