# ADR 0099: Value players week by week against the league's starter line, over the league's own weeks

**Status:** Accepted; amended by ADR 0124
**Date:** October 14, 2026
**Amends:** [ADR 0033](0033-multi-game-availability-conversion.md)

## Context

ADR 0033 read multi-week value from ESPN's season projection record, reasoning
that the remaining-game count cancels because the record carries the horizon.
In season that record is the sum of the weekly projections for every NFL week
still to come, through week 18, and a bye or a week ESPN expects a player to
miss adds nothing to it. Once byes started passing, a player who had had his
outranked an equal one who had not, and a starter-level player out for a few
weeks ranked below players he is better than in every game he plays. Weeks
after a league's last scoring period counted too, though no result in that
league depends on them.

Dividing by games does not fix it. ESPN's own per-game average divides points
that count an uncertain week in full by a game count that counts it as half.
An average of our own still blends a fill-in's starting weeks with the weeks he
sits behind the starter, and still says nothing about the jump in value at
starter level: a player a point short of every lineup scores nothing for
anyone.

## Decision

A player's rest of season is read week by week, from the week the league is
on to its final scoring period and no further, against the league's starter
line: for each position and week, the projection of the last player there who
would start if every team filled its starting slots from the whole pool by
that week's projections. The line depends on the league's size and slots and
on everyone's projections, never on the owner's roster, so the market is
valued on its own terms and the roster enters only when a move is decided.

From the weeks he is projected to play come two readings:

- **points above the line**, the sum of each week's projection above its line,
  a week below it adding nothing: what he is projected to add to a starting
  lineup. It is the multi-game surface ADR 0033 converts, so it carries the
  position's measured games-missed rate, raw beside converted. The quarterback
  depth tier stays out of it, since an in-season projection may already
  discount role;
- **gap per game**, his average distance from the line: how far from starting
  quality he is when he plays, which is what the chance of becoming a starter
  was measured against.

A bye, a game already kicked off, and a week projected below a tenth of the
player's median projected week are not weeks he is projected to play. ESPN has
left a ruled-out player a token figure, 0.04 against 11 in the weeks either
side, where it usually withdraws the week, and across a whole pool the next
lowest week stood at 0.73 of its player's median.

No rate converts one reading into the other. The study figures that would,
what a starter is worth over the rest of a season, rest on one league size and
one stretch of weeks, and are not reliable enough to compute with.

The season record leaves the agent's surface, and no tool offers or reports a
week after the league's final scoring period.

## Consequences

- Every league week costs a read of the whole pool, since a league answers
  one week's projections per read. A cold read of a whole season is under
  twenty reads of under a megabyte each, reused for minutes.
- How much a projected week is worth to the owner's own lineup stays with the
  roster tools, which read the current week.
