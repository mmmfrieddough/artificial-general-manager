# ADR 0111: The season odds count a missing projection as zero

**Status:** Accepted; amends ADR 0011
**Date:** December 3, 2026

## Context

ADR 0011 makes ESPN's projection the only forecast, and the rule built on it is
that a missing projection is unknown, not zero: nothing may stand in for it.

The season odds play every remaining week out for every team, so every player
in a starting lineup needs a number. A player without one cannot be left
unknown without leaving the odds unanswered for the whole league, every turn,
since some player somewhere always lacks a projection.

ESPN removes a projection on purpose: for a bye, for a player designated out,
on injured reserve or suspended (62 of 64 in one read), and for a future week
it expects a player to miss. In nearly every case the player will score
nothing, so zero is ESPN's own answer rather than a figure invented beside it.

## Decision

The season odds count a player ESPN projects nothing for as scoring nothing in
that week. A bye is taken from the NFL schedule rather than the projection,
since a defence keeps a positive projection in its bye week.

The exception is the season odds alone. The agent's own reasoning and the
lineup tools keep treating a missing projection as unknown.

## Consequences

- A player whose availability is still uncertain and whose projection ESPN has
  withdrawn, such as some doubtful players and future weeks of an uncertain
  return, is undervalued at zero. Branching such a player into plays or sits is
  the planned refinement.
- The odds are available every turn rather than refused whenever a projection
  is missing.
