# ADR 0180: The matchup page's projected totals are the model's

**Status:** Accepted. Amends ADR 0169. Amended by ADR 0181
**Date:** December 27, 2026

## Context

The matchup page gave ESPN's live projected total under each team's score, beside a margin dial drawn from the season model. The two are different calculations, and ESPN's is read every five minutes, so the gap between the totals did not match the dial, and a touchdown moved one well before the other.

## Decision

Each team's projected total is what it scores on average over the same runs as the odds. It is a figure for a team, not for a player, whose projection stays ESPN's.

Where a matchup has no odds it has no projected totals. ESPN's never stand in for them, for the reason its win chance does not.

## Consequences

- The gap between the totals is the average margin and the dial shows the middle one, so they can differ slightly where the outcomes lean one way.
- The totals differ from those in ESPN's app and from those the agent reads, which stay ESPN's. ESPN counts the lineup as it is set. The model, as for the odds, starts the best players not yet locked, so changing a lineup before a kickoff moves neither.
- They are kept with the odds, so they can be compared with the scores.
