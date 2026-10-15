# Projection surface semantics (MECH-PROJ)

## Core mechanics

This module records **what each projection number represents**. It does not say
what to do with one; converting a projection into a decision is strategy and
lives outside this handbook.

ESPN shows a projection in the `PROJ` column, defined as "ESPN Projected Points
for that Week". It is expressed in the league's own scoring settings,
so the same player carries different projections in a PPR and a non-PPR league
[inferred].

The load-bearing published methodology statement, from ESPN's 2026 projection
guide, verbatim:

> These are 17-game projections, which is why fringe players have little to no
> projection. Injuries will surely have an impact, so if you're comparing these
> to player props, be sure to factor in that risk. As a baseline, consider
> removing ~2 games worth of stats for QBs, WRs and TE, and ~3 games for RBs.

Two facts follow, and both matter:

- **A multi-game projection allows nothing for injuries yet to happen.** Before
  the season it is a full-season figure, and the guide says so outright.
- **The games-missed baseline is ESPN's own published advice**, not a figure
  this project derived: approximately 2 games for QB, WR, and TE, and 3 for RB.

The same note states that the numbers cover the NFL regular season, weeks 1
through 18 — an 18-week season in which each team plays 17 games.

The season projection is the total of ESPN's weekly projections for the weeks
still to come, through NFL week 18 even where the league ends sooner, so before
the season it is the whole season. A week ESPN expects
the player to miss adds nothing to it [observed].

ESPN publishes a weekly projection ahead of time for every week through NFL
week 18, not only for the week being played [observed].

## Concepts and terminology

A **weekly projection** forecasts one scoring period. A **season projection**
is the total of the weekly projections for the weeks still to come, which
before the season is the full season [observed]. A
**rest-of-season projection**, where ESPN exposes one, covers the remaining
periods, so the season projection is one. ESPN serves one more multi-week
record beside it under that name, which has gone weeks without updating and is
not a current figure [observed]. Only the weekly figure has an ESPN-published definition
in the support material; the preseason multi-game semantics come
from the projection guide.

## Controlling settings

None. Projections are supplied by ESPN and are not configurable. League scoring
settings determine the units the projection is expressed in but not the
underlying forecast [inferred].

## Lifecycle and timing

The projection guide is republished through the preseason and carries its own
"Updated" date; the version this module cites is dated September 2, 2026. In-game projections update on ESPN's own cadence, which no source
found describes. Once a week's games are played, ESPN has taken each result
into the following weeks' projections in a few batches over the next day or
two: a Sunday-night batch taking in every game then over, a pass the next day
taking in the Sunday-night game and moving kickers, and the Monday-night game
the next morning. Until its batch, a game's players' projections for later
weeks predate it [observed]. See `evidence/observations.md` O-14.
When a batch takes a game in, it has moved each projected stat for every later
week by a steady share of how far the player's result beat or missed it: about
a fifth to a quarter for carries and targets, a tenth for yards and a few
hundredths for touchdowns, so in points about a tenth of the surprise per week.
A kicker's and a defence's projections barely move with their own stats
[observed]. See `evidence/observations.md` O-16.

## Interactions

- A two-week playoff matchup's projected total is the sum of the two weeks'
  projections, which is why it appears far larger than a regular-season figure
  (`MECH-SCHD`).
- A player's availability designation (`MECH-IRIL`) is a separate fact and does
  not itself modify the projection, though a week ESPN expects him to miss
  carries no weekly projection and so adds nothing to the season projection
  above [observed].

## Failure behavior

A projection may be absent. Absence is not zero, and this handbook offers no
substitute figure.

## Edge cases

Before the season, fringe players carry little or no projection precisely
because the number is a full-season expectation for a player who may not play;
a near-zero projection is therefore a statement about expected role, not about
per-game quality.

A D/ST's season projection is not the sum of its weekly projections: ESPN
projects its points allowed and yards allowed over the whole stretch rather
than adding up its weeks [observed].
