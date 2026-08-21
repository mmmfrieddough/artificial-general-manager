# ADR 0051: The draft board write is the first autonomous-write allowlist entry

**Status:** Accepted; rewrites `FR-AUTO-003`; partially resolves `OQ-AUTO-01`  
**Date:** August 21, 2026  
**Relates to:** ADR 0008 (conversational approval and the allowlist), ADR 0034
(pre-approved unattended plans), ADR 0036 (pre-draft board), ADR 0037
(draft-day schedule), ADR 0011 (projection authority)

## Context

ADR 0008 established a committed autonomous-write allowlist and left its entries
open. `OQ-AUTO-01` has carried them since, and the issue that fills the list is
milestoned after the opener, on the assumption that operational autonomy is a
later concern than the first writes.

The draft does not wait for that. ADR 0037 anchors three preparation runs to the
draft's own clock: a week out, a day out, and thirty minutes before the room
opens. All three are scheduled one-shots with no owner in them, and the board
write is the only thing they produce.

`FR-AUTO-004` requires the owner's approval for a write off the allowlist, and
`FR-AUTO-019` forbids holding a turn open to wait for one. An unattended run that
must ask therefore ends with the board computed, the question sent, and nothing
written. Where the owner is not watching their phone at the final run, the draft
opens against whatever was stored before, or against nothing.

`FR-AUTO-020` already decides the general case: a hard-deadline action that would
otherwise fail while the owner is unavailable belongs on the allowlist, declared
in advance and auditable, rather than in agent discretion to exceed authority
under time pressure. What was missing was the entry, not the rule.

The board write is also the mildest write the system has. It stores a preference
list on the owner's own team; it creates no transaction and moves no player; it
replaces its own previous value, so running it three times is a refresh rather
than three effects; ESPN validates the list before storing it and refuses the
whole write otherwise; and the server closes it once the room opens, so the
window in which it can act at all is bounded by something other than this
policy.

## Decision

**The first allowlist entry is the draft board write, and nothing else.**
Replacing `draftStrategy.draftList` on the team the installation owns is
autonomous in all three preparation modes and in an owner-requested run.

Every other write keeps conversational approval. Lineup changes, adds, drops,
waiver and budget claims, and trades are unaffected by this record.

The authority is over the write, not over what is written. The board's order is
deterministic, and the agent does not adjust a position by its own judgment about
a player. Autonomy here removes an ask; it grants no discretion that did not
already exist.

The agent says what it did afterwards and names the authority it acted under,
which is what `FR-AUTO-014` requires of any autonomous action.

The deployed `AGENTS.md` carries the entry, because that file is the one
authoritative version-controlled home for the allowlist.

## Alternatives rejected

**A pre-approved unattended plan under ADR 0034.** That instrument substitutes
for approval at one moment and needs an artifact, preconditions, and a
deterministic expiry sweep to do it. Here the owner would be approving the same
idempotent write three times a season, in advance, to authorize something that
cannot lose them anything. The machinery is real and this case does not need it.

**A wider draft-day write category.** The same surface accepts `draftSettings`
writes, including the `date` write that destroys a valid schedule outright when
it lands inside the hour ESPN requires. The live draft protocol also writes:
selecting a pick and driving the in-room queue, both of which ADR 0036 declined
on purpose. A category worded around the draft rather than around the board
would grant standing authority over rescheduling the draft and over taking picks,
neither of which anything here intends.

**Leaving the write on conversational approval.** This is what the milestone was
otherwise going to ship. It makes the final run useless without a human awake
thirty minutes before the draft, and makes the two earlier runs a request for
the same approval twice.

## Consequences

- `OQ-AUTO-01` stops blocking the draft and stays open for every other entry.
  The question narrows from what the allowlist contains to what else it contains.
- `docs/testing-strategy.md` §4 governs when this switches on: autonomous writes
  stay disabled until each entry has been exercised, and every stage of that
  rollout runs in the test league. The exercise is there rather than a first
  approved write in the owner's league.
- The allowlist is non-empty from here, so the deployed contract states an
  exception rather than an absolute, and the agent has to route a write to one
  side or the other. A write it cannot place asks, which is the safe direction.
- The first autonomous action the owner sees will be a board write they did not
  approve. It is reported as such, and it is reversible by writing another board.
