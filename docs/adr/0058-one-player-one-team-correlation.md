# ADR 0058: A move is one player and one team, matched inside a window

**Status:** Superseded by ADR 0076; resolves `OQ-EVENT-03`; adds the correlation subsection to `docs/architecture.md` §3.6  
**Date:** September 2, 2026  
**Relates to:** ADR 0006 (event delivery and checkpoints), ADR 0032 (queue mode and delivery semantics), ADR 0056 (notification threshold and rate)

## Context

`OQ-EVENT-03` asked how the roster snapshot, the recent activity feed, the
richer transaction history and the pending-transaction view should correlate
when they describe the same real-world action. Its standing assumption was
"best effort; strict global ordering is not required", which says what may be
given up rather than what is done.

Four views describe one move and no two of them share an identifier. The
transaction views carry a UUID, the feed carries its own message id and never
mentions the transaction, and a snapshot diff carries no identifier at all
because it is computed here rather than read. So the join has to be made on the
content of the move, and the question is which part of that content every view
actually states.

Not much of it. `docs/research/espn-read-capability-matrix.md` §8 records a
free-agent add arriving in the feed with the destination team and no origin,
and a trade offer arriving with the destination only. §7.1 records the
transaction views carrying both ends, using zero where the player is on no
team. A join on the pair would therefore match on trades and on nothing else,
including the most common move in the league.

The timestamps disagree too, and not by a fixed amount. The feed and the
transaction views carry ESPN's own instants for the same move, while a snapshot
diff can only carry the moment it was noticed, which is one poll interval late
plus however much cache age that poll accepted.

The views also disagree about what has happened. §7.5 records that resolving a
transaction never rewrites the record it resolves: a declined offer reads
`PENDING` for as long as the league exists, the decline repeats the offer's own
items while refusing it, and a granted waiver claim leaves the claim itself
reading pending beside a new executed record. A reader taking every record at
face value announces refused trades as completed ones.

## Decision

### The key is one player, one team, one side, and one stage

A move is a player, the single team a view committed to, whether the player
joined that team or left it, and whether the move is filed or done. Both ends
are not part of the key, for the reason above. A record naming both ends
produces two moves rather than one, which is also the right shape for a trade:
each side is a change to a different roster.

Free agency is not a team, so the side facing it produces nothing. A lineup
change inside one team is not a move at all.

Filed and done are separate keys rather than one, because filing a claim and
the nightly job granting it are two changes the owner may act on separately.
`FR-EVENT-006` already lists both.

Only the record stages that carry a player between teams are read, which is an
allow list rather than a deny list. Missing a move ESPN adds a stage for is
recoverable through the snapshot, which sees every roster change whatever
produced it. Announcing a refused trade as a completed one is not recoverable
at all, and the deny list is what produces it, since a decline and a veto carry
the offer's own items.

### Precedence is how much a view says, and the richest wins

Richer transactions, then pending transactions, then the activity feed, then
the snapshot. A transaction record carries the filing member, the bid and the
timestamps; the feed carries the acting member; a snapshot diff carries only
that a player changed hands, and carries it late.

### The window is three snapshot intervals

Observations of one move landing inside it collapse to a single reported move.
The bound is derived rather than chosen: a snapshot observation can be two
intervals behind the event, one waiting for the poll that notices it and one
more because that poll may be answered from a cached document as old as the
interval itself. The third interval is margin. Tying the window to the interval
means a change to the polling cadence carries it rather than leaving a constant
behind that nobody rechecks.

The window is anchored on the first observation in a cluster rather than
chained from the previous one, so a long sequence of near-misses cannot drift
without bound.

### Ordering across sources is not reconstructed

Two identical moves genuinely made inside the window collapse into one. That is
the same trade the delivery path already accepts under `FR-EVENT-010`, made in
the same direction: the reference reload the agent performs on delivery sees
current state whatever the event said, so a collapsed pair costs a notification
and not a wrong decision.

## Consequences

- Correlation is a pure function of the observations handed to it, so it has no
  view across polls. Suppressing a move already reported in an earlier poll is
  the checkpoint's job under ADR 0006, not this one's, and the pending view
  re-listing an outstanding claim every poll is what makes that necessary
  rather than optional.
- A trade produces one observation per player per side, so an event builder
  aggregates rather than forwards. `FR-EVENT-006` already treats a trade as one
  event.
- A drop the feed states no team for is invisible to the fastest view and
  arrives through the transaction views instead, which is slower by the
  difference between their intervals.
- A move ESPN files under a stage not on the allow list reaches the owner
  through the snapshot alone, with less detail and later.
- The window is a derived guess until a season has run. It is wide enough to
  merge two real moves of the same player to the same team inside half an hour,
  which is rare and cheap, and the failure it prevents is a duplicate on every
  ordinary add.

## Reconsideration triggers

Revisit when:

- an in-season week produces duplicate notifications for one move, which would
  mean the window is too narrow or a view stamps a move further from the others
  than the derivation allows;
- two distinct moves of one player collapse often enough to matter, which is
  the opposite failure and would mean the window is too wide;
- ESPN adds a team identifier to the feed messages that lack one, which would
  make the pair usable as a key and this record's central constraint obsolete;
- the allow list is found to be missing a stage that moves players regularly
  enough that arriving through the snapshot is too late.

## Alternatives rejected

- Keying on both ends of a move. It matches trades and nothing else, because
  the feed states one end.
- Keying on the transaction identifier, with the feed and the snapshot matched
  to it. Neither of those two carries it, so this is the same join by content
  with an extra step.
- A deny list of stages that answer a move rather than making one. It announces
  a refused trade as a completed one the first time ESPN returns a stage nobody
  has seen, which is the expensive direction of the two.
- A fixed correlation window written as a constant. It drifts silently the
  first time a poll interval changes, and the interval is expected to change:
  `OQ-EVENT-01` exists to calibrate it.
- Reconstructing a global order across the four views. Nothing establishes a
  common clock, and the reload on delivery means the order is not what the
  agent acts on.
