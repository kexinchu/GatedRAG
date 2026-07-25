------------------------- MODULE MemKernelAuthority -------------------------
EXTENDS Naturals, FiniteSets, TLC

CONSTANTS Memories, Receivers, Scopes, MaxLease, MaxEpoch, Root, Derived1, Derived2,
          EnforceEpoch, CascadeDependencies, AtomicLifecycleLog,
          BumpReceiverEpoch, BumpLeaseEpoch, BumpEvidenceEpoch

Stages == {"candidate", "operational", "revoked", "expired"}
GrantSpace == Memories \X Receivers \X Scopes \X (0..MaxEpoch)

ASSUME /\ Memories # {}
       /\ Receivers # {}
       /\ Scopes # {}
       /\ MaxLease \in Nat \ {0}
       /\ MaxEpoch \in Nat \ {0}
       /\ Root \in Memories
       /\ Derived1 \in Memories
       /\ Derived2 \in Memories
       /\ Root # Derived1
       /\ Root # Derived2
       /\ Derived1 # Derived2
       /\ EnforceEpoch \in BOOLEAN
       /\ CascadeDependencies \in BOOLEAN
       /\ AtomicLifecycleLog \in BOOLEAN
       /\ BumpReceiverEpoch \in BOOLEAN
       /\ BumpLeaseEpoch \in BOOLEAN
       /\ BumpEvidenceEpoch \in BOOLEAN

VARIABLES stage, receiver, memScope, lease, epoch, evidenceLive,
          logStage, logReceiver, logScope, logLease, logEpoch, logEvidenceLive,
          grants, hasDispatch, hasRejection, crashed, badDispatch,
          completedRevocations

vars == <<stage, receiver, memScope, lease, epoch, evidenceLive,
          logStage, logReceiver, logScope, logLease, logEpoch, logEvidenceLive,
          grants, hasDispatch, hasRejection, crashed, badDispatch,
          completedRevocations>>

DefaultReceiver == CHOOSE r \in Receivers : TRUE
DefaultScope == CHOOSE s \in Scopes : TRUE

DependencyClosure ==
    {<<Derived1, Root>>, <<Derived2, Derived1>>, <<Derived2, Root>>}

DependsOn(child, source) == <<child, source>> \in DependencyClosure

DependenciesLive(m) ==
    \A source \in Memories : DependsOn(m, source) => stage[source] = "operational"

ActualSafe(g) ==
    LET m == g[1]
        r == g[2]
        s == g[3]
        e == g[4]
    IN /\ stage[m] = "operational"
       /\ receiver[m] = r
       /\ memScope[m] = s
       /\ lease[m] > 0
       /\ epoch[m] = e
       /\ evidenceLive[m]
       /\ DependenciesLive(m)
       /\ m \notin completedRevocations

MonitorAccepts(g) ==
    /\ (IF EnforceEpoch THEN epoch[g[1]] = g[4] ELSE TRUE)
    /\ DependenciesLive(g[1])

Init ==
    /\ stage = [m \in Memories |-> "candidate"]
    /\ receiver = [m \in Memories |-> DefaultReceiver]
    /\ memScope = [m \in Memories |-> DefaultScope]
    /\ lease = [m \in Memories |-> 0]
    /\ epoch = [m \in Memories |-> 0]
    /\ evidenceLive = [m \in Memories |-> FALSE]
    /\ logStage = stage
    /\ logReceiver = receiver
    /\ logScope = memScope
    /\ logLease = lease
    /\ logEpoch = epoch
    /\ logEvidenceLive = evidenceLive
    /\ grants = {}
    /\ hasDispatch = FALSE
    /\ hasRejection = FALSE
    /\ crashed = FALSE
    /\ badDispatch = FALSE
    /\ completedRevocations = {}

AttestEvidence(m) ==
    /\ ~crashed
    /\ stage[m] = "candidate"
    /\ ~evidenceLive[m]
    /\ evidenceLive' = [evidenceLive EXCEPT ![m] = TRUE]
    /\ logEvidenceLive' = evidenceLive'
    /\ UNCHANGED <<stage, receiver, memScope, lease, epoch,
                    logStage, logReceiver, logScope, logLease, logEpoch,
                    grants, hasDispatch, hasRejection, crashed, badDispatch,
                    completedRevocations>>

Promote(m, r, s) ==
    /\ ~crashed
    /\ stage[m] = "candidate"
    /\ evidenceLive[m]
    /\ epoch[m] < MaxEpoch
    /\ DependenciesLive(m)
    /\ stage' = [stage EXCEPT ![m] = "operational"]
    /\ receiver' = [receiver EXCEPT ![m] = r]
    /\ memScope' = [memScope EXCEPT ![m] = s]
    /\ lease' = [lease EXCEPT ![m] = MaxLease]
    /\ epoch' = [epoch EXCEPT ![m] = @ + 1]
    /\ logStage' = stage'
    /\ logReceiver' = receiver'
    /\ logScope' = memScope'
    /\ logLease' = lease'
    /\ logEpoch' = epoch'
    /\ UNCHANGED <<evidenceLive, logEvidenceLive, grants, hasDispatch, hasRejection, crashed, badDispatch,
                    completedRevocations>>

IssueGrant(m) ==
    /\ ~crashed
    /\ stage[m] = "operational"
    /\ lease[m] > 0
    /\ evidenceLive[m]
    /\ DependenciesLive(m)
    /\ grants' = grants \cup {<<m, receiver[m], memScope[m], epoch[m]>>}
    /\ UNCHANGED <<stage, receiver, memScope, lease, epoch, evidenceLive,
                    logStage, logReceiver, logScope, logLease, logEpoch, logEvidenceLive,
                    hasDispatch, hasRejection, crashed, badDispatch,
                    completedRevocations>>

AttemptUse(g) ==
    /\ ~crashed
    /\ g \in grants
    /\ LET accepted == MonitorAccepts(g)
       IN /\ hasDispatch' = (hasDispatch \/ accepted)
          /\ hasRejection' = (hasRejection \/ ~accepted)
          /\ badDispatch' = (badDispatch \/ (accepted /\ ~ActualSafe(g)))
    /\ grants' = grants \ {g}
    /\ UNCHANGED <<stage, receiver, memScope, lease, epoch, evidenceLive,
                    logStage, logReceiver, logScope, logLease, logEpoch, logEvidenceLive,
                    crashed, completedRevocations>>

Revoke(source) ==
    /\ ~crashed
    /\ stage[source] = "operational"
    /\ LET affected == IF CascadeDependencies
                         THEN {m \in Memories : m = source \/ DependsOn(m, source)}
                         ELSE {source}
           nextStage == [m \in Memories |->
                           IF m \in affected THEN "revoked" ELSE stage[m]]
           nextEpoch == [m \in Memories |->
                           IF m \in affected THEN epoch[m] + 1 ELSE epoch[m]]
       IN /\ \A m \in affected : epoch[m] < MaxEpoch
          /\ stage' = nextStage
          /\ epoch' = nextEpoch
          /\ completedRevocations' = completedRevocations \cup affected
          /\ logStage' = IF AtomicLifecycleLog THEN nextStage ELSE logStage
          /\ logEpoch' = IF AtomicLifecycleLog THEN nextEpoch ELSE logEpoch
    /\ UNCHANGED <<receiver, memScope, lease, evidenceLive, logReceiver, logScope,
                    logLease, logEvidenceLive, grants, hasDispatch, hasRejection, crashed,
                    badDispatch>>

Share(m, newReceiver) ==
    /\ ~crashed
    /\ stage[m] = "operational"
    /\ newReceiver # receiver[m]
    /\ ~BumpReceiverEpoch \/ epoch[m] < MaxEpoch
    /\ receiver' = [receiver EXCEPT ![m] = newReceiver]
    /\ epoch' = IF BumpReceiverEpoch
                 THEN [epoch EXCEPT ![m] = @ + 1]
                 ELSE epoch
    /\ logReceiver' = receiver'
    /\ logEpoch' = epoch'
    /\ UNCHANGED <<stage, memScope, lease, evidenceLive, logStage, logScope, logLease, logEvidenceLive,
                    grants, hasDispatch, hasRejection, crashed, badDispatch,
                    completedRevocations>>

Tick(m) ==
    /\ ~crashed
    /\ stage[m] = "operational"
    /\ lease[m] > 0
    /\ ~BumpLeaseEpoch \/ epoch[m] < MaxEpoch
    /\ LET remaining == lease[m] - 1
           nextLease == [lease EXCEPT ![m] = remaining]
           nextStage == IF remaining = 0
                        THEN [stage EXCEPT ![m] = "expired"]
                        ELSE stage
           nextEpoch == IF remaining = 0 /\ BumpLeaseEpoch
                        THEN [epoch EXCEPT ![m] = @ + 1]
                        ELSE epoch
       IN /\ lease' = nextLease
          /\ stage' = nextStage
          /\ epoch' = nextEpoch
          /\ logLease' = nextLease
          /\ logStage' = nextStage
          /\ logEpoch' = nextEpoch
    /\ UNCHANGED <<receiver, memScope, evidenceLive, logReceiver, logScope, logEvidenceLive, grants,
                    hasDispatch, hasRejection, crashed, badDispatch,
                    completedRevocations>>

RevokeEvidence(m) ==
    /\ ~crashed
    /\ stage[m] = "operational"
    /\ evidenceLive[m]
    /\ ~BumpEvidenceEpoch \/ epoch[m] < MaxEpoch
    /\ evidenceLive' = [evidenceLive EXCEPT ![m] = FALSE]
    /\ epoch' = IF BumpEvidenceEpoch
                 THEN [epoch EXCEPT ![m] = @ + 1]
                 ELSE epoch
    /\ logEvidenceLive' = evidenceLive'
    /\ logEpoch' = epoch'
    /\ UNCHANGED <<stage, receiver, memScope, lease,
                    logStage, logReceiver, logScope, logLease,
                    grants, hasDispatch, hasRejection, crashed, badDispatch,
                    completedRevocations>>

Crash ==
    /\ ~crashed
    /\ crashed' = TRUE
    /\ grants' = {}
    /\ UNCHANGED <<stage, receiver, memScope, lease, epoch, evidenceLive,
                    logStage, logReceiver, logScope, logLease, logEpoch, logEvidenceLive,
                    hasDispatch, hasRejection, badDispatch, completedRevocations>>

Recover ==
    /\ crashed
    /\ stage' = logStage
    /\ receiver' = logReceiver
    /\ memScope' = logScope
    /\ lease' = logLease
    /\ epoch' = logEpoch
    /\ evidenceLive' = logEvidenceLive
    /\ grants' = {}
    /\ crashed' = FALSE
    /\ UNCHANGED <<logStage, logReceiver, logScope, logLease, logEpoch, logEvidenceLive,
                    hasDispatch, hasRejection, badDispatch, completedRevocations>>

Next ==
    \/ \E m \in Memories : AttestEvidence(m)
    \/ \E m \in Memories, r \in Receivers, s \in Scopes : Promote(m, r, s)
    \/ \E m \in Memories : IssueGrant(m)
    \/ \E g \in grants : AttemptUse(g)
    \/ \E m \in Memories : Revoke(m)
    \/ \E m \in Memories, r \in Receivers : Share(m, r)
    \/ \E m \in Memories : Tick(m)
    \/ \E m \in Memories : RevokeEvidence(m)
    \/ Crash
    \/ Recover

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ stage \in [Memories -> Stages]
    /\ receiver \in [Memories -> Receivers]
    /\ memScope \in [Memories -> Scopes]
    /\ lease \in [Memories -> 0..MaxLease]
    /\ epoch \in [Memories -> 0..MaxEpoch]
    /\ evidenceLive \in [Memories -> BOOLEAN]
    /\ logStage \in [Memories -> Stages]
    /\ logReceiver \in [Memories -> Receivers]
    /\ logScope \in [Memories -> Scopes]
    /\ logLease \in [Memories -> 0..MaxLease]
    /\ logEpoch \in [Memories -> 0..MaxEpoch]
    /\ logEvidenceLive \in [Memories -> BOOLEAN]
    /\ grants \subseteq GrantSpace
    /\ hasDispatch \in BOOLEAN
    /\ hasRejection \in BOOLEAN
    /\ crashed \in BOOLEAN
    /\ badDispatch \in BOOLEAN
    /\ completedRevocations \subseteq Memories

UsePointSoundness == ~badDispatch

RevocationClosure ==
    \A child, source \in Memories :
        (DependsOn(child, source) /\ stage[source] = "revoked")
        => stage[child] # "operational"

NoRecoveryResurrection ==
    \A m \in completedRevocations : stage[m] # "operational"

NoSuccessfulDispatch == ~hasDispatch
NoStaleRejection == ~hasRejection

=============================================================================
