# ADR 0086: Player and league-activity reads are shaped by how the agent uses them

**Status:** Accepted; amends ADR 0076
**Date:** October 3, 2026

## Context

A review of the deployed agent's transcripts, 121 turns that called the three
heaviest ESPN reads, compared what each call was after with what it got back.

- The available-players read returned the pool in ESPN ownership order, while
  the agent nearly always wanted the best projection at a position. It asked
  for 30 to 100 players to use one to six, reached the runtime's cut on a
  single result, and missed players the cut dropped.
- The player read returned one full record per player for one week. About 100
  of its 176 calls repeated the same players for another week, and its single
  unlabelled projection led the agent to tell the owner four times that future
  weekly projections did not exist.
- About 30 calls existed only to put a name to an id another tool returned
  bare. Wrong ids were sent twice, and the owner was once given an id for a
  name.
- Event wakes called the transaction history 67 times to find the one record
  each event named, and the history only ever answered for the current week.
- Of each player record, the agent used the name, position, the two
  projections, injury, status, holder and bye. It almost never used the rest.

ESPN answers a league's player read for one week at a time, whatever players
it names, and the transport allows about 30 reads a minute, so a figure over
many weeks costs a read per week.

## Decision

The reads follow what a manager does on ESPN's own site: filter and sort a
players list, open a player's card, and read the league's recent activity.

- **A players list** filters by position, pool, team or name, sorts by the
  rest-of-season projection by default, by a week's projection, or by
  ownership, and returns ten compact rows by default, with paging. It replaces
  the available-players read and is how a name becomes an id.
- **A player card** is one player in full, his season week by week. It is one
  player per call, so it can never grow past the runtime's cut.
- **A projections read** returns named players' weekly projections over named
  weeks, so a comparison across weeks pays one read per week for every player
  at once.
- **League activity** returns one row per move with its outcome folded in,
  filters by kind, team, player and week, leaves lineup changes out unless
  asked, and reads back past the current week.
- **Every result that mentions a player names him** beside the id. Tools take
  ids, and the agent speaks to the owner in names.
- **An event's wake message carries everything about the event itself**: the
  team, the players with their ids, and how the move ended, and for a waiver
  run each claim it processed and its outcome, which amends ADR 0076's rule
  that a run's claims are not reported one by one. The agent still reads
  current state for anything else it acts on, but has no reason to look up the
  event that woke it. It is not told not to; that waits on seeing whether it
  still does.

Results stay structured as they are; their format was left alone.

## Consequences

- The three reads they replace are removed rather than kept beside them.
- A list cut to the top ten by the asked-for figure answers the common
  question in one call, and a deeper one pages rather than widening.
- Looking ahead several weeks is a deliberate call naming the weeks, and its
  cost in reads is stated where the agent reads it.
- Results from last season, which the old player record reached into to fill
  four games, are no longer carried.
- The wake message is the events service's to build, with the rest of ADR
  0076's format.
