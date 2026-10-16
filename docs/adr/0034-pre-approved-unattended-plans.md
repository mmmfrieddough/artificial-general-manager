# ADR 0034: Store pre-approved unattended plans as expiring purpose-built artifacts

**Status:** Superseded by ADR 0100; `memory/` lockdown mechanism amended by ADR 0049
**Date:** August 1, 2026
**Amends:** ADR 0019, ADR 0027; narrows `FR-AUTO-009`

## Context

ESPN processes waiver claims nightly, beginning within a window rather than at
a published instant. Players no team claimed enter the free-agent pool when
processing completes, where acquisition is first-come-first-served. That
population does not exist until the run finishes, so it cannot be acted on in
advance, and the run lands in the early morning.

`STR-WF-PRIORITY` depends on this window. Declining to spend waiver position on
an uncontested player is only sound if the owner can acquire that player after
they clear. The strategy therefore assumes a capability the system does not yet
have: acting while the owner is asleep.

Conversational approval cannot reach that moment. `FR-AUTO-004` requires owner
approval for writes outside the allowlist, and `FR-AUTO-019` establishes that
approval never blocks a turn. At 4 a.m. the approval loop is not slow, it is
absent. Either authority is established in advance or the capability collapses
into waking the owner.

Establishing it in advance runs into a gap. The architecture already holds that
"no current fact, exact approval, pending action, scheduler record, event
checkpoint, or write outcome depends on old transcript text or a generated
summary," and resolves this by saying immediate proposals are protected by the
recent verbatim tail while durable operational state uses its owning component.
A plan approved in the evening and executed at 4 a.m. is neither. It is far
outside the verbatim tail, and no owning component exists — because
`FR-AUTO-009` deliberately declined a proposal database, approval token,
deterministic approval state machine, and formal expiry period.

That decision was correct for what it addressed. It assumed approvals are
same-conversation, which they were. An unattended overnight plan is the case it
did not consider.

## Decision

Introduce a purpose-built store for pre-approved unattended plans: expiring,
event-scoped artifacts written deliberately through a tool call, read by the
turn that executes them, and never injected into ordinary context.

### Placement

Plan artifacts live in their own installation-state directory with their own
semantics. They are not agent-editable memory and not part of the `memory/`
tree.

`MEMORY.md` is disqualified by ADR 0027 on its own terms: it is always present
in context, and its policy excludes "current facts, approvals, pending work" by
name. `USER.md` holds imperative directives and is the wrong mood and the wrong
lifecycle for an artifact that expires in hours.

The dated `memory/YYYY-MM-DD*.md` notes disabled by ADR 0019 and `FR-COMPACT-009`
are a closer fit — read on demand, absent from context until retrieved, and
naturally date-scoped. They are still not reused. What ADR 0019 rejected was a
bundle whose common property is **ambient, automatic accretion**: dreaming, the
session-memory hook, and automatic transcript capture all write unprompted and
grow without bound. A deliberately composed, event-scoped, expiring plan has
none of those properties, so the rejection does not reach this use. But
re-opening a writable path under `memory/` would carve a hole in a filesystem
lockdown that is currently whole, invalidate the absence tests that verify it,
and require naming a facility the design otherwise wants restricted. A separate
directory obtains the same ergonomics at none of that cost, and satisfies
ADR 0020 on its stated terms — the prompt names a present destination rather
than enumerating an absent one.

### Structure

A plan is scoped to one named upcoming event, composed fresh for it, and
carries an explicit expiry. It states preconditions, enumerated drops,
parameterized adds, and composing-turn guidance, as specified in
`STR-SKILL-ACQUISITION`.

Every player a plan may **drop** is named individually. Drops are irreversible
under `FR-AUTO-021` and are never expressed as predicates. The player to
**acquire** may be a predicate, because the best available candidate cannot be
known before the pool exists and a bad add is recoverable by dropping them.

A predicate must be deterministically resolvable against canonical state. "The
highest-projected available running back" resolves through the ordinary
projection authority. A predicate requiring the executing turn to form a view
about football is a competing forecast under `STR-EDGE-03`, prohibited on its
own merits and doubly objectionable in a place no one can review it.

### Expiry

Expiry is **time-based**, not completion-based. A plan expires at a stated time
tied to the next owner touchpoint rather than when the agent concludes its
event finished.

Completion-based expiry was rejected because the agent's belief that a run has
finished is exactly the judgment least reliable at 4 a.m. — processing time is
not published, varies between runs, and a partially observed run looks like a
completed one. A plan retired early on a mistaken completion signal disarms
itself silently, and the owner has no way to notice before the window closes. A
clock does not have that failure mode.

Expired plans are removed by a deterministic sweep folded into the declared
reconciliation tick of ADR 0029, rather than by an instruction the agent must
remember to honor. The agent cannot read an expired plan because it is not
there. This applies ADR 0020's structural-absence approach to authority rather
than to capability: an accidentally armed plan disarms whether or not anyone
was paying attention.

### Changed state

A failed **precondition** stops the plan. The agent does not substitute an
improvised action for one that no longer applies.

A changed **expectation** is not a failure. A predicate that resolves to a
different player than anticipated has done its job. `FR-AUTO-008` requires
re-evaluation when state changes materially after approval, which normally
means asking again; where no one can be asked, parameterization is what lets
the plan absorb ordinary churn instead of aborting on it, and the precondition
set is what bounds the churn it may absorb.

### Authority

Guidance is not authority. The permission granted is the enumerated drop and
the parameterized add. Quality floors, orderings, and stated reasoning are the
composing turn's judgment, which the executing turn weighs and may decline to
act on. **Authority is a ceiling, not a mandate**; declining is always inside
it, and a plan never obliges action.

The plan store is not a general approval mechanism. `FR-AUTO-009` stands for
conversational approvals, which remain agent judgment without tokens or a state
machine. This is one narrow carve-out for scheduled unattended execution.

## Consequences

- The post-clear capability `STR-WF-PRIORITY` assumes becomes buildable, and
  the deliberate-wait strategy stops depending on an absent mechanism.
- Installation state gains one new artifact class and one sweep responsibility.
- ADR 0019's `memory/` lockdown and its absence tests remain valid unchanged.
- `FR-AUTO-009` gains a bounded exception rather than a reversal.
- An unattended turn can drop a player. This is the sharpest authority the
  system grants, and it is bounded by individual naming, expiry, precondition
  checks, and the reversibility asymmetry that permits parameterizing only the
  recoverable half.
- Approval durability now has an owning component, closing the gap the
  architecture's context-independence rule opened for overnight work.

## Alternatives rejected

- Storing plans or approvals in `MEMORY.md`, excluded by ADR 0027's own policy
  and permanently occupying injected context.
- Re-enabling dated `memory/` notes, which achieves the same result while
  breaching an intact lockdown and invalidating its tests.
- A general proposal database with approval tokens and a state machine, which
  `FR-AUTO-009` declined for reasons that still hold for conversational
  approvals.
- Completion-based expiry, which fails silently on the least reliable
  judgment available at execution time.
- Fully enumerated plans with no predicates, which would abort on any target
  change and make the capability useless in exactly the contested cases it
  exists for.
- Requiring the unattended turn to re-derive the decision, which places
  unreviewable judgment at the hour least suited to it.
