# Projection surface semantics (MECH-PROJ)

## Core mechanics

ESPN shows a projection in the `PROJ` column, defined as "ESPN Projected Points
for that Week". It is expressed in the league's own scoring settings,
so the same player carries different projections in a PPR and a non-PPR league.

ESPN's 2026 projection guide states:

> These are 17-game projections, which is why fringe players have little to no
> projection. Injuries will surely have an impact, so if you're comparing these
> to player props, be sure to factor in that risk. As a baseline, consider
> removing ~2 games worth of stats for QBs, WRs and TE, and ~3 games for RBs.

**A multi-game projection allows nothing for injuries yet to happen.** Before
the season it is a full-season figure. ESPN's published baseline for games
missed is about 2 for QB, WR, and TE and about 3 for RB.

Projections cover the NFL regular season, weeks 1 through 18, an
18-week season in which each team plays 17 games.

The season projection is the total of ESPN's weekly projections for the weeks
still to come, through NFL week 18 even where the league ends sooner, so before
the season it is the whole season. A week ESPN expects
the player to miss adds nothing to it.

ESPN publishes a weekly projection ahead of time for every week through NFL
week 18, not only for the week being played.

## Concepts and terminology

A **weekly projection** forecasts one scoring period. A **season projection**
is the total of the weekly projections for the weeks still to come, which
before the season is the full season. A
**rest-of-season projection**, where ESPN exposes one, covers the remaining
periods, so the season projection is one. ESPN's separate rest-of-season
figure is not kept current.

## Controlling settings

None. Projections are supplied by ESPN and are not configurable. League scoring
settings determine the units the projection is expressed in but not the
underlying forecast.

## Lifecycle and timing

After a week's games, ESPN updates later weeks' projections in batches over the
next day or two: a Sunday-night batch taking in every game then over, a pass
the next day taking in the Sunday-night game and moving kickers, and the
Monday-night game the next morning. Until its batch, a game's players'
projections for later weeks predate it. Taking a game
in moves the inputs behind the lines rather than the lines one by one, in steps
that can land in different passes: the club's volume and each player's share
of it at the first full pass after the game ends, his rates and the league's
re-rating of every defence at the first rate pass at or after that, and a
review of typed club and defence values, usually in Monday's pass and on
Tuesday for the Monday-night game. In points the steps move each later week by
about a tenth of how far the player's result beat or missed his projection.

## Interactions

- A two-week playoff matchup's projected total is the sum of the two weeks'
  projections, which is why it appears far larger than a regular-season figure
  (`MECH-SCHD`).
- A player's availability designation (`MECH-IRIL`) is a separate fact and does
  not itself modify the projection, though a week ESPN expects him to miss
  carries no weekly projection and so adds nothing to the season projection
  above.

## Failure behavior

A projection ESPN does not publish is zero: ESPN removes it on purpose for a bye, a player out, on injured reserve or suspended, and a week it expects him to miss.

## Edge cases

Before the season, fringe players carry little or no projection precisely
because the number is a full-season expectation for a player who may not play;
a near-zero projection is therefore a statement about expected role, not about
per-game quality.

A D/ST's season projection is not the sum of its weekly projections: ESPN
projects its points allowed and yards allowed over the whole stretch rather
than adding up its weeks.
