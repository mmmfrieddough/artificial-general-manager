# ADR 0097: ESPN's pending projection update may be estimated at its measured rate

**Status:** Accepted; amended by ADR 0106, which extends the estimate to a
change of role and a branch ESPN has not priced, and by ADR 0119, which
predicts ESPN's figure from the update steps still to come
**Date:** October 14, 2026
**Amends:** [ADR 0011](0011-espn-projection-authority.md)

## Context

ADR 0011 makes ESPN's projection the only forecast and rules out adjusting it
with this project's reading of recent results, because that reading competes
with ESPN's own and double-counts what ESPN already holds. ADR 0091 then made
it possible to tell when a projection has not yet taken in a played game.

In that window the agent knows a result ESPN has not used yet, and the rule as
written stopped it from even discussing what the result is likely to do to the
number. ESPN's update is not a mystery, though. Over weeks 3 to 5 of 2026 it
moved each projected stat for every later week by a steady share of how far
the player's result beat or missed it: about a fifth to a quarter for carries
and targets, a tenth for yards, and a few hundredths for touchdowns. Applied
per stat and scored by the league's rules, those shares cut the typical miss
on next week's points from 0.57 to 0.45 in weeks held out of the fit. Richer
models, adding every stat's bearing on every other, the team's offense and the
next opponent, did no better on the weeks held out and worse on the largest
results.

## Decision

An estimate of where ESPN's own projection will move once it takes in a played
game is not the adjustment ADR 0011 rules out. It forecasts ESPN rather than
the player, at ESPN's measured rate, and gives way to ESPN's figure when that
lands.

The ESPN projections tool gives it when asked, for a projection whose game is
`likely stale` or `unclear`, and never for one that already holds the game,
so it cannot be applied twice. Kickers and defences get none: their
projections barely move with their own stats. The agent uses it to discuss,
to weigh hypotheticals and for a decision that cannot wait. For a real player
it takes the tool's figure rather than working one out, and it does not add,
drop or trade on an estimate while waiting for ESPN is possible. It is always presented as this system's estimate.

## Consequences

- Three weeks fixed the rates. The fitting script in `tools/projection-history`
  refits them from an installation's history as weeks accumulate, and a richer model may earn its place with
  a season of data.
- What remains of the miss is mostly news ESPN takes in during the same
  batches, an injury to the player or a teammate, which no reading of the game
  can see.
- The engine scores a stat line by a league's own rules, which nothing did
  before.
