# ADR 0101: The owner grants authority for later in a record every turn sees

**Status:** Accepted; amended by ADR 0108, which adds reordering approved
waiver claims to the writes the product carries, by ADR 0128, which
removes that and the draft board write from them, and by ADR 0129, which
reports a write on an entry only where the entry is standing authority
**Date:** October 16, 2026
**Supersedes:** [ADR 0034](0034-pre-approved-unattended-plans.md)
**Amends:** [ADR 0008](0008-conversational-approval-and-autonomy.md), [ADR 0027](0027-two-layer-agent-editable-memory.md)

## Context

ADR 0008 kept approval conversational and put standing autonomy in a
committed allowlist. ADR 0034 added one narrow store for authority approved in
the evening and used overnight, on the premise that no conversation is
available at that hour.

That premise does not hold. Every scheduled job and every event wake is a turn
in the owner's one conversation, so the evening's approval is in the transcript
the overnight turn reads. What loses it is compaction, which keeps a recent tail
and summarizes the rest, and a summary authorizes nothing. That loss does not
care whether a job, an event, or the owner's next message is what acts on the
approval, so a store scoped to scheduled overnight events covers one case of a
general gap: any approval for later.

ADR 0034's deterministic expiry sweep also had nowhere to run. The
reconciliation wake is an agent turn following a skill, not code.

Standing authority has the same shape. What an owner is happy for the agent to
do unasked differs between owners, so a list committed to the repository can
only hold what every installation should allow.

## Decision

The repository commits a default stance every installation starts from. Reads,
analysis, and notifications are autonomous. The only writes made without
asking are those the product carries itself: replacing the draft board
(ADR 0051), withdrawing an approved trade offer at the point named when it was
approved, and the disclosed default for a reversible lineup change when a
deadline will pass before the owner can answer. Every other write asks, unless
the owner has granted it.

The owner grants authority for later in one record the agent writes, a
workspace file beside the memory files. It holds two kinds of entry:

- a concrete action approved for a set time or on a condition;
- standing authority over a kind of action, which never expires.

Each entry carries the owner's words, the date, what it covers, any condition,
and its expiry. It covers what the owner's words plainly cover, read narrowly,
as conversational approval already is. Players may be described rather than
named, drops included. Where an entry allows a drop or a bid, the agent settles
who is off limits and a spending limit when it records the entry.

The record reaches every turn outside the transcript, so compaction cannot drop
it. Entries whose expiry has passed or cannot be read are left out of what the
turn sees. The agent also removes entries once they are spent, expired, or
withdrawn.

An entry is a ceiling, not an instruction. The agent acts on one only where its
condition holds and its judgment at that moment still favors the move, asks
when what it would do is no longer substantially what was approved, and reports
every write it makes on one. Approval stays agent judgment, with no tokens and
no state machine.

Only the owner's own words become an entry. A directive still narrows and never
widens, so this record is the one place authority beyond the default stance can
come from.

## Consequences

- The plan tools ADR 0034 planned are not built, and approvals are not limited
  to scheduled events.
- The agent writes three files, and one of them carries authority. The memory
  files keep the authority they had: none.
- Expiry is enforced at read time rather than by a sweep.
- A standing grant that allows drops can drop a player the owner did not name.
  That is bounded by the limits settled when the grant is recorded and by
  reporting every write made on it.

## Alternatives rejected

- A section of the directive file, which would let a directive authorize writes
  and lose the guard that a misfiled preference never becomes authority.
- A tool-backed store with a resolution call, which a turn reaches only when it
  already knows to look and which adds tools to the catalog.
- ADR 0034's requirement that a target resolve deterministically, which forbids
  the judgment the agent applies to every attended approval.
- A committed allowlist beyond the product's own writes, which would set one
  owner's appetite for every installation.
