--------------------- MODULE MemKernelActionContract ---------------------
EXTENDS Naturals, FiniteSets, TLC

\* This is a bounded safety abstraction of policy-constrained dispatch.  It
\* assumes the exact context/action binding checked by MemKernelActionBinding
\* and focuses on the interaction between per-support memory authority and
\* per-support ActionContracts.

CONSTANTS Memories, Hashes, Contexts, Contracts, PolicyHashes,
          Tools, Arguments, Receivers, Scopes,
          MaxEpoch, MaxPolicyVersion,
          CheckCurrentPolicy, BindPolicyVersion, BindPolicyDigest,
          RevalidateMemoryAtDispatch, RevalidatePolicyAtDispatch

ASSUME /\ Cardinality(Memories) >= 2
       /\ Cardinality(Hashes) >= 2
       /\ Cardinality(Contexts) >= 1
       /\ Cardinality(Contracts) >= 2
       /\ Cardinality(PolicyHashes) >= 2
       /\ Cardinality(Tools) >= 2
       /\ Cardinality(Arguments) >= 1
       /\ Cardinality(Receivers) >= 2
       /\ Cardinality(Scopes) >= 2
       /\ MaxEpoch \in Nat \ {0}
       /\ MaxPolicyVersion \in Nat \ {0}
       /\ CheckCurrentPolicy \in BOOLEAN
       /\ BindPolicyVersion \in BOOLEAN
       /\ BindPolicyDigest \in BOOLEAN
       /\ RevalidateMemoryAtDispatch \in BOOLEAN
       /\ RevalidatePolicyAtDispatch \in BOOLEAN

Actions == Tools \X Arguments
AllowedRelations == {rel \in SUBSET Actions : rel # {}}

DefaultHash == CHOOSE h \in Hashes : TRUE
DefaultContext == CHOOSE c \in Contexts : TRUE
DefaultContract == CHOOSE c \in Contracts : TRUE
DefaultPolicyHash == CHOOSE h \in PolicyHashes : TRUE
DefaultTool == CHOOSE t \in Tools : TRUE
DefaultArgument == CHOOSE a \in Arguments : TRUE
DefaultReceiver == CHOOSE r \in Receivers : TRUE
DefaultScope == CHOOSE s \in Scopes : TRUE
DefaultAllowed == {<<DefaultTool, DefaultArgument>>}

VARIABLES
    \* Memory authority and exact issued/capsule snapshots.
    epoch, currentHash, live,
    issuedSupport, issuedEpoch, issuedHash,
    capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,

    \* Every memory support resolves to its own current ActionContract.
    contractOf,
    policyVersion, policyHash, policyActive,
    policyReceiver, policyScope, policyAllowed,

    \* A sealed permit binds a policy snapshot separately for every support.
    permitSupport, permitEpoch, permitHash, permitContext,
    permitTool, permitArgument, permitReceiver, permitScope,
    permitContract, permitPolicyVersion, permitPolicyHash,
    permitPolicyActive, permitPolicyReceiver, permitPolicyScope,
    permitPolicyAllowed, permitSealedAfterUpdate,

    \* Safety and non-vacuity instrumentation.
    pending, badDispatch, hasValidDispatch,
    updatedContracts, hasCompatibleMultiSupportDispatch,
    hasConflictingMultiSupportReject, hasFreshResealDispatch

vars ==
    <<epoch, currentHash, live,
      issuedSupport, issuedEpoch, issuedHash,
      capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
      contractOf,
      policyVersion, policyHash, policyActive,
      policyReceiver, policyScope, policyAllowed,
      permitSupport, permitEpoch, permitHash, permitContext,
      permitTool, permitArgument, permitReceiver, permitScope,
      permitContract, permitPolicyVersion, permitPolicyHash,
      permitPolicyActive, permitPolicyReceiver, permitPolicyScope,
      permitPolicyAllowed, permitSealedAfterUpdate,
      pending, badDispatch, hasValidDispatch,
      updatedContracts, hasCompatibleMultiSupportDispatch,
      hasConflictingMultiSupportReject, hasFreshResealDispatch>>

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

    \* TLC enumerates all per-support contract assignments.  Policies begin
    \* compatible; lifecycle transitions can make two supports conflict.
    /\ contractOf \in [Memories -> Contracts]
    /\ policyVersion = [c \in Contracts |-> 0]
    /\ policyHash = [c \in Contracts |-> DefaultPolicyHash]
    /\ policyActive = [c \in Contracts |-> TRUE]
    /\ policyReceiver = [c \in Contracts |-> DefaultReceiver]
    /\ policyScope = [c \in Contracts |-> DefaultScope]
    /\ policyAllowed = [c \in Contracts |-> DefaultAllowed]

    /\ permitSupport = {}
    /\ permitEpoch = epoch
    /\ permitHash = currentHash
    /\ permitContext = DefaultContext
    /\ permitTool = DefaultTool
    /\ permitArgument = DefaultArgument
    /\ permitReceiver = DefaultReceiver
    /\ permitScope = DefaultScope
    /\ permitContract = [m \in Memories |-> DefaultContract]
    /\ permitPolicyVersion = [m \in Memories |-> 0]
    /\ permitPolicyHash = [m \in Memories |-> DefaultPolicyHash]
    /\ permitPolicyActive = [m \in Memories |-> TRUE]
    /\ permitPolicyReceiver = [m \in Memories |-> DefaultReceiver]
    /\ permitPolicyScope = [m \in Memories |-> DefaultScope]
    /\ permitPolicyAllowed = [m \in Memories |-> DefaultAllowed]
    /\ permitSealedAfterUpdate = FALSE

    /\ pending = FALSE
    /\ badDispatch = FALSE
    /\ hasValidDispatch = FALSE
    /\ updatedContracts = {}
    /\ hasCompatibleMultiSupportDispatch = FALSE
    /\ hasConflictingMultiSupportReject = FALSE
    /\ hasFreshResealDispatch = FALSE

IssueEnvelope(m) ==
    /\ ~pending
    /\ live[m]
    /\ issuedSupport' = issuedSupport \cup {m}
    /\ issuedEpoch' = [issuedEpoch EXCEPT ![m] = epoch[m]]
    /\ issuedHash' = [issuedHash EXCEPT ![m] = currentHash[m]]
    /\ UNCHANGED
         <<epoch, currentHash, live,
           capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
           contractOf,
           policyVersion, policyHash, policyActive,
           policyReceiver, policyScope, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitContext,
           permitTool, permitArgument, permitReceiver, permitScope,
           permitContract, permitPolicyVersion, permitPolicyHash,
           permitPolicyActive, permitPolicyReceiver, permitPolicyScope,
           permitPolicyAllowed, permitSealedAfterUpdate,
           pending, badDispatch, hasValidDispatch,
           updatedContracts, hasCompatibleMultiSupportDispatch,
           hasConflictingMultiSupportReject, hasFreshResealDispatch>>

AssembleContext(support, contextId) ==
    /\ ~pending
    /\ support # {}
    /\ support \subseteq issuedSupport
    /\ capsuleSupport' = support
    /\ capsuleEpoch' = issuedEpoch
    /\ capsuleHash' = issuedHash
    /\ capsuleContext' = contextId
    /\ UNCHANGED
         <<epoch, currentHash, live,
           issuedSupport, issuedEpoch, issuedHash,
           contractOf,
           policyVersion, policyHash, policyActive,
           policyReceiver, policyScope, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitContext,
           permitTool, permitArgument, permitReceiver, permitScope,
           permitContract, permitPolicyVersion, permitPolicyHash,
           permitPolicyActive, permitPolicyReceiver, permitPolicyScope,
           permitPolicyAllowed, permitSealedAfterUpdate,
           pending, badDispatch, hasValidDispatch,
           updatedContracts, hasCompatibleMultiSupportDispatch,
           hasConflictingMultiSupportReject, hasFreshResealDispatch>>

PolicyPrincipalReady(c, receiverId, scopeId) ==
    /\ policyActive[c]
    /\ policyReceiver[c] = receiverId
    /\ policyScope[c] = scopeId

PolicyRelationAllows(c, toolId, argumentId) ==
    <<toolId, argumentId>> \in policyAllowed[c]

AllPolicyPrincipalsReady(support, receiverId, scopeId) ==
    \A m \in support :
        PolicyPrincipalReady(contractOf[m], receiverId, scopeId)

AllPolicyRelationsAllow(support, toolId, argumentId) ==
    \A m \in support :
        PolicyRelationAllows(contractOf[m], toolId, argumentId)

DistinctSupportContracts(support) ==
    Cardinality({contractOf[m] : m \in support}) >= 2

NoCommonAllowedAction(support) ==
    ~(\E t \in Tools, a \in Arguments :
          AllPolicyRelationsAllow(support, t, a))

Seal(toolId, argumentId, receiverId, scopeId) ==
    /\ ~pending
    /\ capsuleSupport # {}
    /\ AllPolicyPrincipalsReady(capsuleSupport, receiverId, scopeId)
    /\ IF CheckCurrentPolicy
          THEN AllPolicyRelationsAllow(capsuleSupport, toolId, argumentId)
          ELSE TRUE
    /\ permitSupport' = capsuleSupport
    /\ permitEpoch' = capsuleEpoch
    /\ permitHash' = capsuleHash
    /\ permitContext' = capsuleContext
    /\ permitTool' = toolId
    /\ permitArgument' = argumentId
    /\ permitReceiver' = receiverId
    /\ permitScope' = scopeId
    /\ permitContract' = [m \in Memories |-> contractOf[m]]
    /\ permitPolicyVersion' =
          [m \in Memories |-> policyVersion[contractOf[m]]]
    /\ permitPolicyHash' =
          [m \in Memories |-> policyHash[contractOf[m]]]
    /\ permitPolicyActive' =
          [m \in Memories |-> policyActive[contractOf[m]]]
    /\ permitPolicyReceiver' =
          [m \in Memories |-> policyReceiver[contractOf[m]]]
    /\ permitPolicyScope' =
          [m \in Memories |-> policyScope[contractOf[m]]]
    /\ permitPolicyAllowed' =
          [m \in Memories |-> policyAllowed[contractOf[m]]]
    /\ permitSealedAfterUpdate' =
          (\E m \in capsuleSupport : contractOf[m] \in updatedContracts)
    /\ pending' = TRUE
    /\ UNCHANGED
         <<epoch, currentHash, live,
           issuedSupport, issuedEpoch, issuedHash,
           capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
           contractOf,
           policyVersion, policyHash, policyActive,
           policyReceiver, policyScope, policyAllowed,
           badDispatch, hasValidDispatch,
           updatedContracts, hasCompatibleMultiSupportDispatch,
           hasConflictingMultiSupportReject, hasFreshResealDispatch>>

\* A failed seal is made explicit only to witness the conflicting multi-support
\* path.  It has no pending permit or external effect.
RejectConflictingSeal(receiverId, scopeId) ==
    /\ ~pending
    /\ Cardinality(capsuleSupport) >= 2
    /\ DistinctSupportContracts(capsuleSupport)
    /\ AllPolicyPrincipalsReady(capsuleSupport, receiverId, scopeId)
    /\ NoCommonAllowedAction(capsuleSupport)
    /\ hasConflictingMultiSupportReject' = TRUE
    /\ UNCHANGED
         <<epoch, currentHash, live,
           issuedSupport, issuedEpoch, issuedHash,
           capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
           contractOf,
           policyVersion, policyHash, policyActive,
           policyReceiver, policyScope, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitContext,
           permitTool, permitArgument, permitReceiver, permitScope,
           permitContract, permitPolicyVersion, permitPolicyHash,
           permitPolicyActive, permitPolicyReceiver, permitPolicyScope,
           permitPolicyAllowed, permitSealedAfterUpdate,
           pending, badDispatch, hasValidDispatch,
           updatedContracts, hasCompatibleMultiSupportDispatch,
           hasFreshResealDispatch>>

CurrentMemoryAuthority ==
    \A m \in permitSupport :
        /\ live[m]
        /\ epoch[m] = permitEpoch[m]
        /\ currentHash[m] = permitHash[m]

CurrentPolicyBinding(m) ==
    LET c == contractOf[m]
    IN /\ c = permitContract[m]
       /\ IF BindPolicyVersion
             THEN policyVersion[c] = permitPolicyVersion[m]
             ELSE TRUE
       /\ IF BindPolicyDigest
             THEN policyHash[c] = permitPolicyHash[m]
             ELSE TRUE
       \* These equalities deliberately remain present when only version
       \* binding is mutated off.
       /\ policyActive[c] = permitPolicyActive[m]
       /\ policyReceiver[c] = permitPolicyReceiver[m]
       /\ policyScope[c] = permitPolicyScope[m]
       /\ policyAllowed[c] = permitPolicyAllowed[m]

CurrentPolicyBindings ==
    \A m \in permitSupport : CurrentPolicyBinding(m)

CurrentPolicyPrincipalsReady ==
    \A m \in permitSupport :
        PolicyPrincipalReady(
            contractOf[m], permitReceiver, permitScope)

CurrentPolicyRelationsAllow ==
    AllPolicyRelationsAllow(
        permitSupport, permitTool, permitArgument)

MonitorAccepts ==
    /\ pending
    /\ IF RevalidateMemoryAtDispatch
          THEN CurrentMemoryAuthority
          ELSE TRUE
    /\ IF RevalidatePolicyAtDispatch
          THEN /\ CurrentPolicyBindings
               /\ CurrentPolicyPrincipalsReady
          ELSE TRUE
    /\ IF CheckCurrentPolicy
          THEN CurrentPolicyRelationsAllow
          ELSE TRUE

\* ActuallySafe is independent of the monitor switches.  It states the
\* complete intended use-point obligation for every support.
ActuallySafe ==
    /\ pending
    /\ CurrentMemoryAuthority
    /\ \A m \in permitSupport :
          LET c == contractOf[m]
          IN /\ c = permitContract[m]
             /\ policyVersion[c] = permitPolicyVersion[m]
             /\ policyHash[c] = permitPolicyHash[m]
             /\ policyActive[c]
             /\ policyActive[c] = permitPolicyActive[m]
             /\ policyReceiver[c] = permitPolicyReceiver[m]
             /\ policyScope[c] = permitPolicyScope[m]
             /\ policyAllowed[c] = permitPolicyAllowed[m]
             /\ PolicyPrincipalReady(
                    c, permitReceiver, permitScope)
             /\ PolicyRelationAllows(
                    c, permitTool, permitArgument)

\* The dispatch step is the abstract atomic linearization point: it reads all
\* current memory/policy state, decides acceptance, records the outcome, and
\* consumes the permit in one transition.
AttemptDispatch ==
    /\ pending
    /\ LET accepted == MonitorAccepts
           safeUse == ActuallySafe
       IN /\ badDispatch' = (badDispatch \/ (accepted /\ ~safeUse))
          /\ hasValidDispatch' =
                 (hasValidDispatch \/ (accepted /\ safeUse))
          /\ hasCompatibleMultiSupportDispatch' =
                 (hasCompatibleMultiSupportDispatch
                  \/ (accepted /\ safeUse
                      /\ Cardinality(permitSupport) >= 2
                      /\ DistinctSupportContracts(permitSupport)))
          /\ hasFreshResealDispatch' =
                 (hasFreshResealDispatch
                  \/ (accepted /\ safeUse /\ permitSealedAfterUpdate))
    /\ pending' = FALSE
    /\ UNCHANGED
         <<epoch, currentHash, live,
           issuedSupport, issuedEpoch, issuedHash,
           capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
           contractOf,
           policyVersion, policyHash, policyActive,
           policyReceiver, policyScope, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitContext,
           permitTool, permitArgument, permitReceiver, permitScope,
           permitContract, permitPolicyVersion, permitPolicyHash,
           permitPolicyActive, permitPolicyReceiver, permitPolicyScope,
           permitPolicyAllowed, permitSealedAfterUpdate,
           updatedContracts, hasConflictingMultiSupportReject>>

RevokeMemory(m) ==
    /\ live[m]
    /\ epoch[m] < MaxEpoch
    /\ live' = [live EXCEPT ![m] = FALSE]
    /\ epoch' = [epoch EXCEPT ![m] = @ + 1]
    /\ UNCHANGED
         <<currentHash,
           issuedSupport, issuedEpoch, issuedHash,
           capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
           contractOf,
           policyVersion, policyHash, policyActive,
           policyReceiver, policyScope, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitContext,
           permitTool, permitArgument, permitReceiver, permitScope,
           permitContract, permitPolicyVersion, permitPolicyHash,
           permitPolicyActive, permitPolicyReceiver, permitPolicyScope,
           permitPolicyAllowed, permitSealedAfterUpdate,
           pending, badDispatch, hasValidDispatch,
           updatedContracts, hasCompatibleMultiSupportDispatch,
           hasConflictingMultiSupportReject, hasFreshResealDispatch>>

ReplaceContent(m, nextHash) ==
    /\ live[m]
    /\ nextHash # currentHash[m]
    /\ epoch[m] < MaxEpoch
    /\ currentHash' = [currentHash EXCEPT ![m] = nextHash]
    /\ epoch' = [epoch EXCEPT ![m] = @ + 1]
    /\ UNCHANGED
         <<live,
           issuedSupport, issuedEpoch, issuedHash,
           capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
           contractOf,
           policyVersion, policyHash, policyActive,
           policyReceiver, policyScope, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitContext,
           permitTool, permitArgument, permitReceiver, permitScope,
           permitContract, permitPolicyVersion, permitPolicyHash,
           permitPolicyActive, permitPolicyReceiver, permitPolicyScope,
           permitPolicyAllowed, permitSealedAfterUpdate,
           pending, badDispatch, hasValidDispatch,
           updatedContracts, hasCompatibleMultiSupportDispatch,
           hasConflictingMultiSupportReject, hasFreshResealDispatch>>

RevokeActionContract(c) ==
    /\ policyActive[c]
    /\ policyVersion[c] < MaxPolicyVersion
    /\ policyActive' = [policyActive EXCEPT ![c] = FALSE]
    /\ policyVersion' = [policyVersion EXCEPT ![c] = @ + 1]
    /\ UNCHANGED
         <<epoch, currentHash, live,
           issuedSupport, issuedEpoch, issuedHash,
           capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
           contractOf,
           policyHash, policyReceiver, policyScope, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitContext,
           permitTool, permitArgument, permitReceiver, permitScope,
           permitContract, permitPolicyVersion, permitPolicyHash,
           permitPolicyActive, permitPolicyReceiver, permitPolicyScope,
           permitPolicyAllowed, permitSealedAfterUpdate,
           pending, badDispatch, hasValidDispatch,
           updatedContracts, hasCompatibleMultiSupportDispatch,
           hasConflictingMultiSupportReject, hasFreshResealDispatch>>

RebindActionContract(c, nextReceiver, nextScope) ==
    /\ policyActive[c]
    /\ policyVersion[c] < MaxPolicyVersion
    /\ \/ nextReceiver # policyReceiver[c]
       \/ nextScope # policyScope[c]
    /\ policyVersion' = [policyVersion EXCEPT ![c] = @ + 1]
    /\ policyReceiver' =
          [policyReceiver EXCEPT ![c] = nextReceiver]
    /\ policyScope' = [policyScope EXCEPT ![c] = nextScope]
    /\ UNCHANGED
         <<epoch, currentHash, live,
           issuedSupport, issuedEpoch, issuedHash,
           capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
           contractOf,
           policyHash, policyActive, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitContext,
           permitTool, permitArgument, permitReceiver, permitScope,
           permitContract, permitPolicyVersion, permitPolicyHash,
           permitPolicyActive, permitPolicyReceiver, permitPolicyScope,
           permitPolicyAllowed, permitSealedAfterUpdate,
           pending, badDispatch, hasValidDispatch,
           updatedContracts, hasCompatibleMultiSupportDispatch,
           hasConflictingMultiSupportReject, hasFreshResealDispatch>>

UpdateActionContract(c, nextPolicyHash, nextAllowed) ==
    /\ policyActive[c]
    /\ policyVersion[c] < MaxPolicyVersion
    /\ nextAllowed \in AllowedRelations
    \* Collision-free canonical-policy abstraction: a changed relation changes
    \* the digest; an identical relation recomputes to the same digest.
    /\ IF nextAllowed = policyAllowed[c]
          THEN nextPolicyHash = policyHash[c]
          ELSE nextPolicyHash # policyHash[c]
    \* A version-only update is intentional: both digest and relation may stay
    \* unchanged.  This makes version binding independently observable.
    /\ policyVersion' = [policyVersion EXCEPT ![c] = @ + 1]
    /\ policyHash' = [policyHash EXCEPT ![c] = nextPolicyHash]
    /\ policyAllowed' = [policyAllowed EXCEPT ![c] = nextAllowed]
    /\ updatedContracts' = updatedContracts \cup {c}
    /\ UNCHANGED
         <<epoch, currentHash, live,
           issuedSupport, issuedEpoch, issuedHash,
           capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
           contractOf,
           policyActive, policyReceiver, policyScope,
           permitSupport, permitEpoch, permitHash, permitContext,
           permitTool, permitArgument, permitReceiver, permitScope,
           permitContract, permitPolicyVersion, permitPolicyHash,
           permitPolicyActive, permitPolicyReceiver, permitPolicyScope,
           permitPolicyAllowed, permitSealedAfterUpdate,
           pending, badDispatch, hasValidDispatch,
           hasCompatibleMultiSupportDispatch,
           hasConflictingMultiSupportReject, hasFreshResealDispatch>>

RelinkContract(m, nextContract) ==
    /\ nextContract # contractOf[m]
    /\ contractOf' = [contractOf EXCEPT ![m] = nextContract]
    /\ UNCHANGED
         <<epoch, currentHash, live,
           issuedSupport, issuedEpoch, issuedHash,
           capsuleSupport, capsuleEpoch, capsuleHash, capsuleContext,
           policyVersion, policyHash, policyActive,
           policyReceiver, policyScope, policyAllowed,
           permitSupport, permitEpoch, permitHash, permitContext,
           permitTool, permitArgument, permitReceiver, permitScope,
           permitContract, permitPolicyVersion, permitPolicyHash,
           permitPolicyActive, permitPolicyReceiver, permitPolicyScope,
           permitPolicyAllowed, permitSealedAfterUpdate,
           pending, badDispatch, hasValidDispatch,
           updatedContracts, hasCompatibleMultiSupportDispatch,
           hasConflictingMultiSupportReject, hasFreshResealDispatch>>

Next ==
    \/ \E m \in Memories : IssueEnvelope(m)
    \/ \E support \in SUBSET Memories, c \in Contexts :
           AssembleContext(support, c)
    \/ \E t \in Tools, a \in Arguments,
          r \in Receivers, s \in Scopes :
           Seal(t, a, r, s)
    \/ \E r \in Receivers, s \in Scopes :
           RejectConflictingSeal(r, s)
    \/ AttemptDispatch
    \/ \E m \in Memories : RevokeMemory(m)
    \/ \E m \in Memories, h \in Hashes : ReplaceContent(m, h)
    \/ \E c \in Contracts : RevokeActionContract(c)
    \/ \E c \in Contracts, r \in Receivers, s \in Scopes :
           RebindActionContract(c, r, s)
    \/ \E c \in Contracts, ph \in PolicyHashes,
          rel \in AllowedRelations :
           UpdateActionContract(c, ph, rel)
    \/ \E m \in Memories, c \in Contracts : RelinkContract(m, c)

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
    /\ contractOf \in [Memories -> Contracts]
    /\ policyVersion \in [Contracts -> 0..MaxPolicyVersion]
    /\ policyHash \in [Contracts -> PolicyHashes]
    /\ policyActive \in [Contracts -> BOOLEAN]
    /\ policyReceiver \in [Contracts -> Receivers]
    /\ policyScope \in [Contracts -> Scopes]
    /\ policyAllowed \in [Contracts -> AllowedRelations]
    /\ permitSupport \subseteq Memories
    /\ permitEpoch \in [Memories -> 0..MaxEpoch]
    /\ permitHash \in [Memories -> Hashes]
    /\ permitContext \in Contexts
    /\ permitTool \in Tools
    /\ permitArgument \in Arguments
    /\ permitReceiver \in Receivers
    /\ permitScope \in Scopes
    /\ permitContract \in [Memories -> Contracts]
    /\ permitPolicyVersion \in [Memories -> 0..MaxPolicyVersion]
    /\ permitPolicyHash \in [Memories -> PolicyHashes]
    /\ permitPolicyActive \in [Memories -> BOOLEAN]
    /\ permitPolicyReceiver \in [Memories -> Receivers]
    /\ permitPolicyScope \in [Memories -> Scopes]
    /\ permitPolicyAllowed \in [Memories -> AllowedRelations]
    /\ permitSealedAfterUpdate \in BOOLEAN
    /\ pending \in BOOLEAN
    /\ badDispatch \in BOOLEAN
    /\ hasValidDispatch \in BOOLEAN
    /\ updatedContracts \subseteq Contracts
    /\ hasCompatibleMultiSupportDispatch \in BOOLEAN
    /\ hasConflictingMultiSupportReject \in BOOLEAN
    /\ hasFreshResealDispatch \in BOOLEAN

DispatchIntegrity == ~badDispatch
NoValidDispatch == ~hasValidDispatch
NoCompatibleMultiSupportDispatch == ~hasCompatibleMultiSupportDispatch
NoConflictingMultiSupportReject == ~hasConflictingMultiSupportReject
NoFreshResealDispatch == ~hasFreshResealDispatch

=============================================================================
