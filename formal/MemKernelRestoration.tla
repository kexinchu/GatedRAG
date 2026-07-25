---------------------- MODULE MemKernelRestoration ----------------------
EXTENDS Naturals, TLC

CONSTANTS MaxEpoch, BumpRestoreEpoch, EnforceClaimEpoch

Stages == {"candidate", "operational", "revoked"}
Statuses == {"empty", "pending", "claimed", "cancelled"}

VARIABLES stage, epoch, oldGrant, newGrant, everRevoked,
          badOldUse, validNewUse, outboxEpoch, outboxStatus,
          badClaim, externalEffect, postClaimBoundary

vars == <<stage, epoch, oldGrant, newGrant, everRevoked,
          badOldUse, validNewUse, outboxEpoch, outboxStatus,
          badClaim, externalEffect, postClaimBoundary>>

NoGrant == MaxEpoch + 1

Init ==
    /\ stage = "candidate"
    /\ epoch = 0
    /\ oldGrant = NoGrant
    /\ newGrant = NoGrant
    /\ everRevoked = FALSE
    /\ badOldUse = FALSE
    /\ validNewUse = FALSE
    /\ outboxEpoch = NoGrant
    /\ outboxStatus = "empty"
    /\ badClaim = FALSE
    /\ externalEffect = FALSE
    /\ postClaimBoundary = FALSE

Promote ==
    /\ stage = "candidate"
    /\ epoch < MaxEpoch
    /\ stage' = "operational"
    /\ epoch' = epoch + 1
    /\ UNCHANGED <<oldGrant, newGrant, everRevoked, badOldUse,
                    validNewUse, outboxEpoch, outboxStatus, badClaim,
                    externalEffect, postClaimBoundary>>

IssueOld ==
    /\ stage = "operational"
    /\ ~everRevoked
    /\ oldGrant = NoGrant
    /\ oldGrant' = epoch
    /\ UNCHANGED <<stage, epoch, newGrant, everRevoked, badOldUse,
                    validNewUse, outboxEpoch, outboxStatus, badClaim,
                    externalEffect, postClaimBoundary>>

Revoke ==
    /\ stage = "operational"
    /\ epoch < MaxEpoch
    /\ stage' = "revoked"
    /\ epoch' = epoch + 1
    /\ everRevoked' = TRUE
    /\ UNCHANGED <<oldGrant, newGrant, badOldUse, validNewUse,
                    outboxEpoch, outboxStatus, badClaim, externalEffect,
                    postClaimBoundary>>

Restore ==
    /\ stage = "revoked"
    /\ ~BumpRestoreEpoch \/ epoch < MaxEpoch
    /\ stage' = "operational"
    /\ epoch' = IF BumpRestoreEpoch THEN epoch + 1 ELSE epoch
    /\ UNCHANGED <<oldGrant, newGrant, everRevoked, badOldUse,
                    validNewUse, outboxEpoch, outboxStatus, badClaim,
                    externalEffect, postClaimBoundary>>

IssueNew ==
    /\ stage = "operational"
    /\ everRevoked
    /\ newGrant = NoGrant
    /\ newGrant' = epoch
    /\ UNCHANGED <<stage, epoch, oldGrant, everRevoked, badOldUse,
                    validNewUse, outboxEpoch, outboxStatus, badClaim,
                    externalEffect, postClaimBoundary>>

UseOld ==
    /\ oldGrant # NoGrant
    /\ LET accepted == stage = "operational" /\ oldGrant = epoch
       IN badOldUse' = (badOldUse \/ (accepted /\ everRevoked))
    /\ UNCHANGED <<stage, epoch, oldGrant, newGrant, everRevoked,
                    validNewUse, outboxEpoch, outboxStatus, badClaim,
                    externalEffect, postClaimBoundary>>

UseNew ==
    /\ newGrant # NoGrant
    /\ LET accepted == stage = "operational" /\ newGrant = epoch
       IN validNewUse' = (validNewUse \/ accepted)
    /\ UNCHANGED <<stage, epoch, oldGrant, newGrant, everRevoked,
                    badOldUse, outboxEpoch, outboxStatus, badClaim,
                    externalEffect, postClaimBoundary>>

Enqueue ==
    /\ newGrant # NoGrant
    /\ stage = "operational"
    /\ newGrant = epoch
    /\ outboxStatus = "empty"
    /\ outboxEpoch' = newGrant
    /\ outboxStatus' = "pending"
    /\ UNCHANGED <<stage, epoch, oldGrant, newGrant, everRevoked,
                    badOldUse, validNewUse, badClaim, externalEffect,
                    postClaimBoundary>>

Claim ==
    /\ outboxStatus = "pending"
    /\ LET valid == stage = "operational" /\ outboxEpoch = epoch
           accepted == IF EnforceClaimEpoch THEN valid ELSE TRUE
       IN /\ outboxStatus' = IF accepted THEN "claimed" ELSE "cancelled"
          /\ badClaim' = (badClaim \/ (accepted /\ ~valid))
    /\ UNCHANGED <<stage, epoch, oldGrant, newGrant, everRevoked,
                    badOldUse, validNewUse, outboxEpoch, externalEffect,
                    postClaimBoundary>>

Effect ==
    /\ outboxStatus = "claimed"
    /\ ~externalEffect
    /\ externalEffect' = TRUE
    /\ postClaimBoundary' = (postClaimBoundary \/ (stage # "operational"))
    /\ UNCHANGED <<stage, epoch, oldGrant, newGrant, everRevoked,
                    badOldUse, validNewUse, outboxEpoch, outboxStatus,
                    badClaim>>

Next == Promote \/ IssueOld \/ Revoke \/ Restore \/ IssueNew \/
        UseOld \/ UseNew \/ Enqueue \/ Claim \/ Effect

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ stage \in Stages
    /\ epoch \in 0..MaxEpoch
    /\ oldGrant \in 0..NoGrant
    /\ newGrant \in 0..NoGrant
    /\ everRevoked \in BOOLEAN
    /\ badOldUse \in BOOLEAN
    /\ validNewUse \in BOOLEAN
    /\ outboxEpoch \in 0..NoGrant
    /\ outboxStatus \in Statuses
    /\ badClaim \in BOOLEAN
    /\ externalEffect \in BOOLEAN
    /\ postClaimBoundary \in BOOLEAN

OldGrantNeverResurrects == ~badOldUse
ClaimTimeSoundness == ~badClaim

NoValidRestoredUse == ~validNewUse
NoPostClaimBoundary == ~postClaimBoundary

=============================================================================
