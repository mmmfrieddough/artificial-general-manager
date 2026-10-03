# ADR 0086: Player and league-activity reads are shaped by how the agent uses them

**Status:** Accepted
**Date:** October 3, 2026

## Context

The deployed agent's transcripts showed its three heaviest ESPN reads
returning far more than it used, in shapes that led it wrong. It pulled the
unrostered pool in ownership order to find the best projection at a position,
lost players to the runtime's cut on one result, re-read the same players
once per week and told the owner future weekly projections did not exist,
looked up names for ids other tools returned bare, and searched a history that
only ever answered for the current week. ESPN answers a league's player read
for one week at a time, whatever players it names, against a budget of about
30 reads a minute.

## Decision

The reads follow what a manager does on ESPN's own site.

- **A players list** filters by position, pool, team or name, sorts by the
  rest-of-season projection by default, by one week's projection, or by
  ownership, and returns a short page of compact rows. It replaces the
  available-players read and is how a name becomes an id.
- **A player card** is one player in full, his season week by week, one player
  per call.
- **A projections read** returns named players' weekly projections over named
  weeks, so a comparison across weeks pays one read per week for all of them.
- **League activity** is one row per move with its outcome folded in,
  filterable by kind, team, player and week, without lineup changes unless
  asked, and reading back past the current week.
- **A box score** is one matchup's two lineups for one week, slot by slot,
  each player's projection beside what he scored, so a past lineup is
  reviewed and a live matchup followed in one read.
- **Every result that mentions a player names him** beside the id. Tools take
  ids, and the agent speaks to the owner in names.

The three reads they replace are removed, and result formatting is unchanged.

## Consequences

- Looking ahead several weeks is a deliberate call naming the weeks, and what
  it costs in reads is stated where the agent reads it.
- Results from last season, which the old player record reached into to fill
  four games, are no longer carried.
- The draft board and the market survey still list bare ids: named, either
  would outgrow what one result can carry.
