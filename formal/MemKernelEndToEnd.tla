------------------------ MODULE MemKernelEndToEnd ------------------------
EXTENDS Naturals, FiniteSets, TLC

\* A deliberately small, composed safety model of the complete mediated path.
\* Unlike the larger focused models, this one puts memory lifecycle, exact
\* transported bytes/support/context/action, per-authority-support policy, and
\* the dispatch boundary in one state machine.  Hashes are collision-free
\* atoms and each transition is an abstract trusted transaction.

CONSTANTS Memories, Hashes, Contexts, Actions, Receivers, PolicyHashes,
          AuthoritySupport, MaxEpoch, MaxPolicyVersion,
          BindAllSupport, BindContent, BindContext, BindAction,
          RevalidateLifecycleAtDispatch, RevalidatePolicyAtDispatch,
          CompleteMediation

ASSUME /\ Cardinality(Memories) >= 2
       /\ Cardinality(Hashes) >= 2
       /\ Cardinality(Contexts) >= 2
       /\ Cardinality(Actions) >= 2
       /\ Cardinality(Receivers) >= 2
       /\ Cardinality(PolicyHashes) >= 2
       /\ AuthoritySupport \subseteq Memories
       /\ AuthoritySupport # {}
       /\ MaxEpoch \in Nat \ {0}
       /\ MaxPolicyVersion \in Nat \ {0}
       /\ BindAllSupport \in BOOLEAN
       /\ BindContent \in BOOLEAN
       /\ BindContext \in BOOLEAN
       /\ BindAction \in BOOLEAN
       /\ RevalidateLifecycleAtDispatch \in BOOLEAN
       /\ RevalidatePolicyAtDispatch \in BOOLEAN
       /\ CompleteMediation \in BOOLEAN

DefaultHash == CHOOSE h \in Hashes : TRUE
DefaultContext == CHOOSE c \in Contexts : TRUE
DefaultAction == CHOOSE a \in Actions : TRUE
DefaultReceiver == CHOOSE r \in Receivers : TRUE
DefaultPolicyHash == CHOOSE h \in PolicyHashes : TRUE

VARIABLES
    phase,

    \* Current kernel-owned memory lifecycle.
    epoch, currentHash, operational, evidenceLive, leaseLive,
    receiver, depsLive,

    \* Current trusted application policy for each authority support.
    policyVersion, policyDigest, policyActive, policyReceiver, policyAllowed,

    \* Permit snapshots and the bytes/context/action actually presented.
    permitSupport, permitEpoch, permitHash, permitReceiver,
    permitContext, permitAction,
    permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
    permitPolicyReceiver, permitPolicyAllowed,
    deliveredSupport, deliveredHash, suppliedContext, suppliedAction,

    \* Safety and non-vacuity instrumentation.
    badDispatch, hasValidDispatch, hasStaleReject

vars ==
    <<phase,
      epoch, currentHash, operational, evidenceLive, leaseLive,
      receiver, depsLive,
      policyVersion, policyDigest, policyActive, policyReceiver, policyAllowed,
      permitSupport, permitEpoch, permitHash, permitReceiver,
      permitContext, permitAction,
      permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
      permitPolicyReceiver, permitPolicyAllowed,
      deliveredSupport, deliveredHash, suppliedContext, suppliedAction,
      badDispatch, hasValidDispatch, hasStaleReject>>

Init ==
    /\ phase = "idle"
    /\ epoch = [m \in Memories |-> 0]
    /\ currentHash = [m \in Memories |-> DefaultHash]
    /\ operational = [m \in Memories |-> TRUE]
    /\ evidenceLive = [m \in Memories |-> TRUE]
    /\ leaseLive = [m \in Memories |-> TRUE]
    /\ receiver = [m \in Memories |-> DefaultReceiver]
    /\ depsLive = [m \in Memories |-> TRUE]
    /\ policyVersion = [m \in Memories |-> 0]
    /\ policyDigest = [m \in Memories |-> DefaultPolicyHash]
    /\ policyActive = [m \in Memories |-> TRUE]
    /\ policyReceiver = [m \in Memories |-> DefaultReceiver]
    \* The initial contract deliberately permits more than one exact action.
    \* This lets the action-binding mutation distinguish "still policy
    \* allowed" from "identical to the action that was sealed."
    /\ policyAllowed = [m \in Memories |-> Actions]
    /\ permitSupport = {}
    /\ permitEpoch = epoch
    /\ permitHash = currentHash
    /\ permitReceiver = DefaultReceiver
    /\ permitContext = DefaultContext
    /\ permitAction = DefaultAction
    /\ permitPolicyVersion = policyVersion
    /\ permitPolicyDigest = policyDigest
    /\ permitPolicyActive = policyActive
    /\ permitPolicyReceiver = policyReceiver
    /\ permitPolicyAllowed = policyAllowed
    /\ deliveredSupport = {}
    /\ deliveredHash = currentHash
    /\ suppliedContext = DefaultContext
    /\ suppliedAction = DefaultAction
    /\ badDispatch = FALSE
    /\ hasValidDispatch = FALSE
    /\ hasStaleReject = FALSE

LifecycleReady(support, receiverId) ==
    \A m \in support :
        /\ operational[m]
        /\ evidenceLive[m]
        /\ leaseLive[m]
        /\ depsLive[m]
        /\ receiver[m] = receiverId

PolicyReady(actionId, receiverId) ==
    \A m \in AuthoritySupport :
        /\ policyActive[m]
        /\ policyReceiver[m] = receiverId
        /\ actionId \in policyAllowed[m]

Seal(support, contextId, actionId, receiverId) ==
    /\ phase = "idle"
    /\ support # {}
    /\ AuthoritySupport \subseteq support
    /\ LifecycleReady(support, receiverId)
    /\ PolicyReady(actionId, receiverId)
    /\ phase' = "sealed"
    /\ permitSupport' = support
    /\ permitEpoch' = epoch
    /\ permitHash' = currentHash
    /\ permitReceiver' = receiverId
    /\ permitContext' = contextId
    /\ permitAction' = actionId
    /\ permitPolicyVersion' = policyVersion
    /\ permitPolicyDigest' = policyDigest
    /\ permitPolicyActive' = policyActive
    /\ permitPolicyReceiver' = policyReceiver
    /\ permitPolicyAllowed' = policyAllowed
    /\ deliveredSupport' = support
    /\ deliveredHash' = currentHash
    /\ suppliedContext' = contextId
    /\ suppliedAction' = actionId
    /\ UNCHANGED
         <<epoch, currentHash, operational, evidenceLive, leaseLive,
           receiver, depsLive,
           policyVersion, policyDigest, policyActive,
           policyReceiver, policyAllowed,
           badDispatch, hasValidDispatch, hasStaleReject>>

CurrentLifecycle ==
    \A m \in permitSupport :
        /\ operational[m]
        /\ evidenceLive[m]
        /\ leaseLive[m]
        /\ depsLive[m]
        /\ receiver[m] = permitReceiver
        /\ epoch[m] = permitEpoch[m]
        /\ currentHash[m] = permitHash[m]

CurrentPolicy ==
    \A m \in AuthoritySupport :
        /\ policyVersion[m] = permitPolicyVersion[m]
        /\ policyDigest[m] = permitPolicyDigest[m]
        /\ policyActive[m]
        /\ policyActive[m] = permitPolicyActive[m]
        /\ policyReceiver[m] = permitReceiver
        /\ policyReceiver[m] = permitPolicyReceiver[m]
        /\ policyAllowed[m] = permitPolicyAllowed[m]
        /\ suppliedAction \in policyAllowed[m]

ExactContent ==
    \A m \in permitSupport :
        /\ deliveredHash[m] = permitHash[m]
        /\ deliveredHash[m] = currentHash[m]

MonitorAccepts ==
    /\ phase = "sealed"
    /\ IF BindAllSupport
          THEN deliveredSupport = permitSupport
          ELSE TRUE
    /\ IF BindContent
          THEN ExactContent
          ELSE TRUE
    /\ IF BindContext
          THEN suppliedContext = permitContext
          ELSE TRUE
    /\ IF BindAction
          THEN suppliedAction = permitAction
          ELSE TRUE
    /\ IF RevalidateLifecycleAtDispatch
          THEN CurrentLifecycle
          ELSE TRUE
    /\ IF RevalidatePolicyAtDispatch
          THEN CurrentPolicy
          ELSE TRUE

\* The independent specification of a safe dispatch contains every conjunct,
\* regardless of which monitor switches are enabled in a mutation.
ActuallySafe ==
    /\ phase = "sealed"
    /\ deliveredSupport = permitSupport
    /\ ExactContent
    /\ suppliedContext = permitContext
    /\ suppliedAction = permitAction
    /\ CurrentLifecycle
    /\ CurrentPolicy

AttemptDispatch ==
    /\ phase = "sealed"
    /\ LET accepted == MonitorAccepts
           safeUse == ActuallySafe
       IN /\ badDispatch' = (badDispatch \/ (accepted /\ ~safeUse))
          /\ hasValidDispatch' =
                 (hasValidDispatch \/ (accepted /\ safeUse))
          /\ hasStaleReject' =
                 (hasStaleReject \/ (~accepted /\ ~safeUse))
    /\ phase' = "done"
    /\ UNCHANGED
         <<epoch, currentHash, operational, evidenceLive, leaseLive,
           receiver, depsLive,
           policyVersion, policyDigest, policyActive,
           policyReceiver, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredSupport, deliveredHash, suppliedContext, suppliedAction>>

\* This action represents a client that can commit an effect without crossing
\* the monitor.  It is reachable only in the CompleteMediation mutation.
BypassDispatch ==
    /\ ~CompleteMediation
    /\ phase = "sealed"
    /\ ~ActuallySafe
    /\ phase' = "done"
    /\ badDispatch' = TRUE
    /\ UNCHANGED
         <<epoch, currentHash, operational, evidenceLive, leaseLive,
           receiver, depsLive,
           policyVersion, policyDigest, policyActive,
           policyReceiver, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredSupport, deliveredHash, suppliedContext, suppliedAction,
           hasValidDispatch, hasStaleReject>>

RevokeMemory(m) ==
    /\ phase = "sealed"
    /\ operational[m]
    /\ epoch[m] < MaxEpoch
    /\ operational' = [operational EXCEPT ![m] = FALSE]
    /\ epoch' = [epoch EXCEPT ![m] = @ + 1]
    /\ UNCHANGED
         <<currentHash, evidenceLive, leaseLive, receiver, depsLive,
           policyVersion, policyDigest, policyActive,
           policyReceiver, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredSupport, deliveredHash, suppliedContext, suppliedAction,
           phase, badDispatch, hasValidDispatch, hasStaleReject>>

RevokeEvidence(m) ==
    /\ phase = "sealed"
    /\ evidenceLive[m]
    /\ epoch[m] < MaxEpoch
    /\ evidenceLive' = [evidenceLive EXCEPT ![m] = FALSE]
    /\ epoch' = [epoch EXCEPT ![m] = @ + 1]
    /\ UNCHANGED
         <<currentHash, operational, leaseLive, receiver, depsLive,
           policyVersion, policyDigest, policyActive,
           policyReceiver, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredSupport, deliveredHash, suppliedContext, suppliedAction,
           phase, badDispatch, hasValidDispatch, hasStaleReject>>

ExpireLease(m) ==
    /\ phase = "sealed"
    /\ leaseLive[m]
    /\ epoch[m] < MaxEpoch
    /\ leaseLive' = [leaseLive EXCEPT ![m] = FALSE]
    /\ epoch' = [epoch EXCEPT ![m] = @ + 1]
    /\ UNCHANGED
         <<currentHash, operational, evidenceLive, receiver, depsLive,
           policyVersion, policyDigest, policyActive,
           policyReceiver, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredSupport, deliveredHash, suppliedContext, suppliedAction,
           phase, badDispatch, hasValidDispatch, hasStaleReject>>

TransferReceiver(m, nextReceiver) ==
    /\ phase = "sealed"
    /\ nextReceiver # receiver[m]
    /\ epoch[m] < MaxEpoch
    /\ receiver' = [receiver EXCEPT ![m] = nextReceiver]
    /\ epoch' = [epoch EXCEPT ![m] = @ + 1]
    /\ UNCHANGED
         <<currentHash, operational, evidenceLive, leaseLive, depsLive,
           policyVersion, policyDigest, policyActive,
           policyReceiver, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredSupport, deliveredHash, suppliedContext, suppliedAction,
           phase, badDispatch, hasValidDispatch, hasStaleReject>>

InvalidateDependency(m) ==
    /\ phase = "sealed"
    /\ depsLive[m]
    /\ epoch[m] < MaxEpoch
    /\ depsLive' = [depsLive EXCEPT ![m] = FALSE]
    /\ epoch' = [epoch EXCEPT ![m] = @ + 1]
    /\ UNCHANGED
         <<currentHash, operational, evidenceLive, leaseLive, receiver,
           policyVersion, policyDigest, policyActive,
           policyReceiver, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredSupport, deliveredHash, suppliedContext, suppliedAction,
           phase, badDispatch, hasValidDispatch, hasStaleReject>>

ReplaceContent(m, nextHash) ==
    /\ phase = "sealed"
    /\ nextHash # currentHash[m]
    /\ epoch[m] < MaxEpoch
    /\ currentHash' = [currentHash EXCEPT ![m] = nextHash]
    /\ epoch' = [epoch EXCEPT ![m] = @ + 1]
    /\ UNCHANGED
         <<operational, evidenceLive, leaseLive, receiver, depsLive,
           policyVersion, policyDigest, policyActive,
           policyReceiver, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredSupport, deliveredHash, suppliedContext, suppliedAction,
           phase, badDispatch, hasValidDispatch, hasStaleReject>>

RevokePolicy(m) ==
    /\ phase = "sealed"
    /\ m \in AuthoritySupport
    /\ policyActive[m]
    /\ policyVersion[m] < MaxPolicyVersion
    /\ policyActive' = [policyActive EXCEPT ![m] = FALSE]
    /\ policyVersion' = [policyVersion EXCEPT ![m] = @ + 1]
    /\ UNCHANGED
         <<epoch, currentHash, operational, evidenceLive, leaseLive,
           receiver, depsLive,
           policyDigest, policyReceiver, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredSupport, deliveredHash, suppliedContext, suppliedAction,
           phase, badDispatch, hasValidDispatch, hasStaleReject>>

UpdatePolicyVersion(m) ==
    /\ phase = "sealed"
    /\ m \in AuthoritySupport
    /\ policyActive[m]
    /\ policyVersion[m] < MaxPolicyVersion
    /\ policyVersion' = [policyVersion EXCEPT ![m] = @ + 1]
    /\ UNCHANGED
         <<epoch, currentHash, operational, evidenceLive, leaseLive,
           receiver, depsLive,
           policyDigest, policyActive, policyReceiver, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredSupport, deliveredHash, suppliedContext, suppliedAction,
           phase, badDispatch, hasValidDispatch, hasStaleReject>>

ChangePolicy(m, nextDigest, nextAction) ==
    /\ phase = "sealed"
    /\ m \in AuthoritySupport
    /\ policyActive[m]
    /\ policyVersion[m] < MaxPolicyVersion
    /\ nextDigest # policyDigest[m]
    /\ nextAction # permitAction
    /\ policyVersion' = [policyVersion EXCEPT ![m] = @ + 1]
    /\ policyDigest' = [policyDigest EXCEPT ![m] = nextDigest]
    /\ policyAllowed' = [policyAllowed EXCEPT ![m] = {nextAction}]
    /\ UNCHANGED
         <<epoch, currentHash, operational, evidenceLive, leaseLive,
           receiver, depsLive,
           policyActive, policyReceiver,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredSupport, deliveredHash, suppliedContext, suppliedAction,
           phase, badDispatch, hasValidDispatch, hasStaleReject>>

InjectSupport(m) ==
    /\ phase = "sealed"
    /\ m \notin permitSupport
    /\ deliveredSupport' = deliveredSupport \cup {m}
    /\ UNCHANGED
         <<epoch, currentHash, operational, evidenceLive, leaseLive,
           receiver, depsLive,
           policyVersion, policyDigest, policyActive,
           policyReceiver, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredHash, suppliedContext, suppliedAction,
           phase, badDispatch, hasValidDispatch, hasStaleReject>>

SubstituteBytes(m, nextHash) ==
    /\ phase = "sealed"
    /\ m \in permitSupport
    /\ nextHash # deliveredHash[m]
    /\ deliveredHash' = [deliveredHash EXCEPT ![m] = nextHash]
    /\ UNCHANGED
         <<epoch, currentHash, operational, evidenceLive, leaseLive,
           receiver, depsLive,
           policyVersion, policyDigest, policyActive,
           policyReceiver, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredSupport, suppliedContext, suppliedAction,
           phase, badDispatch, hasValidDispatch, hasStaleReject>>

TamperContext(nextContext) ==
    /\ phase = "sealed"
    /\ nextContext # suppliedContext
    /\ suppliedContext' = nextContext
    /\ UNCHANGED
         <<epoch, currentHash, operational, evidenceLive, leaseLive,
           receiver, depsLive,
           policyVersion, policyDigest, policyActive,
           policyReceiver, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredSupport, deliveredHash, suppliedAction,
           phase, badDispatch, hasValidDispatch, hasStaleReject>>

TamperAction(nextAction) ==
    /\ phase = "sealed"
    /\ nextAction # suppliedAction
    /\ suppliedAction' = nextAction
    /\ UNCHANGED
         <<epoch, currentHash, operational, evidenceLive, leaseLive,
           receiver, depsLive,
           policyVersion, policyDigest, policyActive,
           policyReceiver, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitReceiver,
           permitContext, permitAction,
           permitPolicyVersion, permitPolicyDigest, permitPolicyActive,
           permitPolicyReceiver, permitPolicyAllowed,
           deliveredSupport, deliveredHash, suppliedContext,
           phase, badDispatch, hasValidDispatch, hasStaleReject>>

Next ==
    \/ \E support \in SUBSET Memories,
          c \in Contexts, a \in Actions, r \in Receivers :
           Seal(support, c, a, r)
    \/ AttemptDispatch
    \/ BypassDispatch
    \/ \E m \in Memories : RevokeMemory(m)
    \/ \E m \in Memories : RevokeEvidence(m)
    \/ \E m \in Memories : ExpireLease(m)
    \/ \E m \in Memories, r \in Receivers : TransferReceiver(m, r)
    \/ \E m \in Memories : InvalidateDependency(m)
    \/ \E m \in Memories, h \in Hashes : ReplaceContent(m, h)
    \/ \E m \in Memories : RevokePolicy(m)
    \/ \E m \in Memories : UpdatePolicyVersion(m)
    \/ \E m \in Memories, ph \in PolicyHashes, a \in Actions :
           ChangePolicy(m, ph, a)
    \/ \E m \in Memories : InjectSupport(m)
    \/ \E m \in Memories, h \in Hashes : SubstituteBytes(m, h)
    \/ \E c \in Contexts : TamperContext(c)
    \/ \E a \in Actions : TamperAction(a)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ phase \in {"idle", "sealed", "done"}
    /\ epoch \in [Memories -> 0..MaxEpoch]
    /\ currentHash \in [Memories -> Hashes]
    /\ operational \in [Memories -> BOOLEAN]
    /\ evidenceLive \in [Memories -> BOOLEAN]
    /\ leaseLive \in [Memories -> BOOLEAN]
    /\ receiver \in [Memories -> Receivers]
    /\ depsLive \in [Memories -> BOOLEAN]
    /\ policyVersion \in [Memories -> 0..MaxPolicyVersion]
    /\ policyDigest \in [Memories -> PolicyHashes]
    /\ policyActive \in [Memories -> BOOLEAN]
    /\ policyReceiver \in [Memories -> Receivers]
    /\ policyAllowed \in [Memories -> SUBSET Actions]
    /\ permitSupport \subseteq Memories
    /\ permitEpoch \in [Memories -> 0..MaxEpoch]
    /\ permitHash \in [Memories -> Hashes]
    /\ permitReceiver \in Receivers
    /\ permitContext \in Contexts
    /\ permitAction \in Actions
    /\ permitPolicyVersion \in [Memories -> 0..MaxPolicyVersion]
    /\ permitPolicyDigest \in [Memories -> PolicyHashes]
    /\ permitPolicyActive \in [Memories -> BOOLEAN]
    /\ permitPolicyReceiver \in [Memories -> Receivers]
    /\ permitPolicyAllowed \in [Memories -> SUBSET Actions]
    /\ deliveredSupport \subseteq Memories
    /\ deliveredHash \in [Memories -> Hashes]
    /\ suppliedContext \in Contexts
    /\ suppliedAction \in Actions
    /\ badDispatch \in BOOLEAN
    /\ hasValidDispatch \in BOOLEAN
    /\ hasStaleReject \in BOOLEAN

DispatchIntegrity == ~badDispatch
NoValidDispatch == ~hasValidDispatch
NoStaleReject == ~hasStaleReject

=============================================================================
