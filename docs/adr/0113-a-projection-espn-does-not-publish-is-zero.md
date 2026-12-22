# ADR 0113: A projection ESPN does not publish is zero

**Status:** Accepted; amends ADR 0011; amended by ADR 0122 and ADR 0153
**Date:** December 4, 2026

## Context

ADR 0011 made ESPN's projection the only forecast and added that a missing
projection is unknown rather than zero. It was written before anyone checked why
ESPN leaves a projection out.

ESPN removes a projection on purpose: for a bye, for a player designated out,
on injured reserve or suspended (62 of 64 in one read), and for a future week it
expects a player to miss. A missing projection is ESPN projecting nothing, not a
gap in what ESPN said.

Reading it as unknown cost answers. The season odds need a number for every
starter in every remaining week, and some player always lacks one. The lineup
tool left such a starter in his seat and withheld its totals and scenario
costs, and the matchup win chance was withheld while he had a game to play.
Trade pricing's weeks after the current one, and the roster ranking, already
counted such a week as nothing.

## Decision

A projection ESPN does not publish counts as zero everywhere: in the season
odds, the lineup optimizer and everything priced on it, the matchup win chance,
and the agent's own reasoning. A bye is still taken from the NFL schedule rather
than the projection, since a defence keeps a positive projection in its bye
week.

A player whose projection ESPN withdrew may still play, as some doubtful players
and some returns from injury do. That is no exception to the zero: his
projection is zero, and the chance that he plays is a chance that ESPN's
projection changes, which ADR 0097 and ADR 0106 already allow estimating.

## Consequences

- The lineup optimizer benches a starter ESPN projects nothing for, and every
  lineup total and scenario cost is a number. The season odds and the lineup
  tool choose the same lineup.
- The matchup win chance counts such a starter as zero with no spread, and is
  calculated rather than withheld.
- A player who may still play although ESPN withdrew his projection is
  undervalued at zero until he is branched into plays or sits.
