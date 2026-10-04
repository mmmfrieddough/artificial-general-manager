# ADR 0088: Recent-result surprises are ranked by the miss usual for the position and projection

**Status:** Accepted
**Date:** October 4, 2026

## Context

The reference carries the largest departures from projection in the last
completed scoring period, in each direction, as a counterparty signal. The
product specification requires actual, projection, and difference as separate
components rather than a normalized surprise score. It does not say what
"largest" is measured in, and the obvious measures each choose the wrong
players.

Raw points fill both tails with quarterbacks and receivers, whose results
spread widest, and leave out a backup tight end projected for one point who
scored nine. A percentage of the projection inverts the other way: a depth
receiver projected for one who scored four outranks a starter projected for
fifteen who scored forty.

## Decision

A departure is ranked by the difference divided by the miss usual for that
player's position and projection: the square root of a per-position variance
constant times the projection, with projections below five points scaled as
five. The constants are the ones fitted on five seasons of ESPN's projections
and results under standard PPR scoring. Five players are kept in each
direction.

The scaled figure chooses and orders the players and is never rendered. Each
row shows the result, the projection, the difference, the position, and who
holds the player now, which is what the specification requires and what lets
the agent read magnitude by position itself.

The pool is every player, rostered or available, holding both a projection and
a result for the period. No relevance filter is applied, because the scaling
already keeps a small projection's small move near zero.

## Consequences

- The variance constants live in the domain library, where the calibrated win
  probability uses the same ones.
- An available player who scored well past a tiny projection can take a place
  in the upper tail. That is intended: it is the player most likely to draw
  claims.
- The constants were fitted under standard PPR. Other common scoring rules
  move only the position they touch, which is close enough for ordering.
- The block changes when ESPN advances the scoring period, and names the period
  it describes.
