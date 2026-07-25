---------------------- MODULE MemKernelActionBinding ----------------------
EXTENDS Naturals, FiniteSets, TLC

CONSTANTS Memories, Hashes, Contexts, Actions, MaxEpoch,
          BindContent, BindContext, BindAction, BindAllSupport

ASSUME /\ Cardinality(Memories) >= 2
       /\ Cardinality(Hashes) >= 2
       /\ Cardinality(Contexts) >= 2
       /\ Cardinality(Actions) >= 2
       /\ MaxEpoch \in Nat \ {0}
       /\ BindContent \in BOOLEAN
       /\ BindContext \in BOOLEAN
       /\ BindAction \in BOOLEAN
       /\ BindAllSupport \in BOOLEAN

DefaultHash == CHOOSE h \in Hashes : TRUE
DefaultContext == CHOOSE c \in Contexts : TRUE
DefaultAction == CHOOSE a \in Actions : TRUE

VARIABLES epoch, currentHash, live,
          issuedSupport, issuedEpoch, issuedHash,
          capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
          permitSupport, permitEpoch, permitHash, permitContext, permitAction,
          pending, badDispatch, hasValidDispatch

vars == <<epoch, currentHash, live,
          issuedSupport, issuedEpoch, issuedHash,
          capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
          permitSupport, permitEpoch, permitHash, permitContext, permitAction,
          pending, badDispatch, hasValidDispatch>>

Init ==
    /\ epoch = [m \in Memories |-> 0]
    /\ currentHash = [m \in Memories |-> DefaultHash]
    /\ live = [m \in Memories |-> TRUE]
    /\ issuedSupport = {}
    /\ issuedEpoch = epoch
    /\ issuedHash = currentHash
    /\ capsuleSupport = {}
    /\ capsuleEpoch = epoch
    /\ capsuleHash = currentHash
    /\ capsuleContext = DefaultContext
    /\ permitSupport = {}
    /\ permitEpoch = epoch
    /\ permitHash = currentHash
    /\ permitContext = DefaultContext
    /\ permitAction = DefaultAction
    /\ pending = FALSE
    /\ badDispatch = FALSE
    /\ hasValidDispatch = FALSE

IssueEnvelope(m) ==
    /\ ~pending
    /\ live[m]
    /\ issuedSupport' = issuedSupport \cup {m}
    /\ issuedEpoch' = [issuedEpoch EXCEPT ![m] = epoch[m]]
    /\ issuedHash' = [issuedHash EXCEPT ![m] = currentHash[m]]
    /\ UNCHANGED <<epoch, currentHash, live,
                    capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
                    permitSupport, permitEpoch, permitHash, permitContext,
                    permitAction, pending, badDispatch, hasValidDispatch>>

AssembleContext(support, contextId) ==
    /\ ~pending
    /\ support # {}
    /\ support \subseteq issuedSupport
    /\ capsuleSupport' = support
    /\ capsuleEpoch' = issuedEpoch
    /\ capsuleHash' = issuedHash
    /\ capsuleContext' = contextId
    /\ UNCHANGED <<epoch, currentHash, live,
                    issuedSupport, issuedEpoch, issuedHash,
                    permitSupport, permitEpoch, permitHash, permitContext,
                    permitAction, pending, badDispatch, hasValidDispatch>>

Seal(actionId) ==
    /\ ~pending
    /\ capsuleSupport # {}
    /\ permitSupport' = capsuleSupport
    /\ permitEpoch' = capsuleEpoch
    /\ permitHash' = capsuleHash
    /\ permitContext' = capsuleContext
    /\ permitAction' = actionId
    /\ pending' = TRUE
    /\ UNCHANGED <<epoch, currentHash, live,
                    issuedSupport, issuedEpoch, issuedHash,
                    capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
                    badDispatch, hasValidDispatch>>

CurrentAuthority(pSupport, pEpoch, pHash) ==
    \A m \in pSupport :
        /\ live[m]
        /\ epoch[m] = pEpoch[m]
        /\ IF BindContent THEN currentHash[m] = pHash[m] ELSE TRUE

MonitorAccepts(usedSupport, usedHash, usedContext, usedAction) ==
    /\ pending
    /\ CurrentAuthority(permitSupport, permitEpoch, permitHash)
    /\ IF BindAllSupport
          THEN usedSupport = permitSupport
          ELSE usedSupport \subseteq permitSupport
    /\ IF BindContent
          THEN \A m \in usedSupport : usedHash[m] = permitHash[m]
          ELSE TRUE
    /\ IF BindContext THEN usedContext = permitContext ELSE TRUE
    /\ IF BindAction THEN usedAction = permitAction ELSE TRUE

ActuallySafe(usedSupport, usedHash, usedContext, usedAction) ==
    /\ pending
    /\ usedSupport = permitSupport
    /\ usedContext = permitContext
    /\ usedAction = permitAction
    /\ \A m \in permitSupport :
        /\ live[m]
        /\ epoch[m] = permitEpoch[m]
        /\ currentHash[m] = permitHash[m]
        /\ usedHash[m] = permitHash[m]

AttemptDispatch(usedSupport, usedHash, usedContext, usedAction) ==
    /\ pending
    /\ LET accepted ==
              MonitorAccepts(usedSupport, usedHash, usedContext, usedAction)
           safeUse ==
              ActuallySafe(usedSupport, usedHash, usedContext, usedAction)
       IN /\ badDispatch' = (badDispatch \/ (accepted /\ ~safeUse))
          /\ hasValidDispatch' =
                 (hasValidDispatch \/ (accepted /\ safeUse))
    /\ pending' = FALSE
    /\ UNCHANGED <<epoch, currentHash, live,
                    issuedSupport, issuedEpoch, issuedHash,
                    capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
                    permitSupport, permitEpoch, permitHash, permitContext,
                    permitAction>>

Revoke(m) ==
    /\ live[m]
    /\ epoch[m] < MaxEpoch
    /\ live' = [live EXCEPT ![m] = FALSE]
    /\ epoch' = [epoch EXCEPT ![m] = @ + 1]
    /\ UNCHANGED <<currentHash, issuedSupport, issuedEpoch, issuedHash,
                    capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
                    permitSupport, permitEpoch, permitHash, permitContext,
                    permitAction, pending, badDispatch, hasValidDispatch>>

ReplaceContent(m, nextHash) ==
    /\ live[m]
    /\ nextHash # currentHash[m]
    /\ epoch[m] < MaxEpoch
    /\ currentHash' = [currentHash EXCEPT ![m] = nextHash]
    /\ epoch' = [epoch EXCEPT ![m] = @ + 1]
    /\ UNCHANGED <<live, issuedSupport, issuedEpoch, issuedHash,
                    capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
                    permitSupport, permitEpoch, permitHash, permitContext,
                    permitAction, pending, badDispatch, hasValidDispatch>>

Next ==
    \/ \E m \in Memories : IssueEnvelope(m)
    \/ \E support \in SUBSET Memories, c \in Contexts :
           AssembleContext(support, c)
    \/ \E a \in Actions : Seal(a)
    \/ \E support \in SUBSET Memories,
          hashes \in [Memories -> Hashes],
          c \in Contexts,
          a \in Actions :
           AttemptDispatch(support, hashes, c, a)
    \/ \E m \in Memories : Revoke(m)
    \/ \E m \in Memories, h \in Hashes : ReplaceContent(m, h)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ epoch \in [Memories -> 0..MaxEpoch]
    /\ currentHash \in [Memories -> Hashes]
    /\ live \in [Memories -> BOOLEAN]
    /\ issuedSupport \subseteq Memories
    /\ issuedEpoch \in [Memories -> 0..MaxEpoch]
    /\ issuedHash \in [Memories -> Hashes]
    /\ capsuleSupport \subseteq Memories
    /\ capsuleEpoch \in [Memories -> 0..MaxEpoch]
    /\ capsuleHash \in [Memories -> Hashes]
    /\ capsuleContext \in Contexts
    /\ permitSupport \subseteq Memories
    /\ permitEpoch \in [Memories -> 0..MaxEpoch]
    /\ permitHash \in [Memories -> Hashes]
    /\ permitContext \in Contexts
    /\ permitAction \in Actions
    /\ pending \in BOOLEAN
    /\ badDispatch \in BOOLEAN
    /\ hasValidDispatch \in BOOLEAN

DispatchIntegrity == ~badDispatch
NoValidDispatch == ~hasValidDispatch

=============================================================================
