---
id: MECH-PROJ
title: Projection surface semantics
topics: [projections, methodology, weekly, season, rest-of-season, games-missed]
applicability: ESPN Fantasy Football, 2026 NFL season
season: 2026
last_verified: 2026-09-06
evidence:
  - SRC-DOC-CLAY-PROJGUIDE-2026
  - SRC-HC-115003862972
  - SRC-HC-115003883612
  - SRC-HC-360003914032
  - SRC-OBS-LEAGUE-20260901
  - SRC-OBS-SEASONPROJ-20260930
  - SRC-OBS-PROJBATCH-20261013
  - SRC-OBS-PROJMOVE-20261014
---

# Projection surface semantics

## Core mechanics

This module records **what each projection number represents**. It does not say
what to do with one; converting a projection into a decision is strategy and
lives outside this handbook.

ESPN shows a projection in the `PROJ` column, defined as "ESPN Projected Points
for that Week" [PROJ-C01]. It is expressed in the league's own scoring settings,
so the same player carries different projections in a PPR and a non-PPR league
[PROJ-C02 · inferred].

The load-bearing published methodology statement, from ESPN's 2026 projection
guide, verbatim [PROJ-C03]:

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
through 18 [PROJ-C04] — an 18-week season in which each team plays 17 games.

The season projection is the total of ESPN's weekly projections for the weeks
still to come, through NFL week 18 even where the league ends sooner, so before
the season it is the whole season. A week ESPN expects
the player to miss adds nothing to it [PROJ-C09 · observed].

ESPN publishes a weekly projection ahead of time for every week through NFL
week 18, not only for the week being played [PROJ-C11 · observed].

## Concepts and terminology

A **weekly projection** forecasts one scoring period. A **season projection**
is the total of the weekly projections for the weeks still to come, which
before the season is the full season [PROJ-C09 · observed]. A
**rest-of-season projection**, where ESPN exposes one, covers the remaining
periods, so the season projection is one. ESPN serves one more multi-week
record beside it under that name, which has gone weeks without updating and is
not a current figure [PROJ-C10 · observed]. Only the weekly figure has an ESPN-published definition
in the support material [PROJ-C01]; the preseason multi-game semantics come
from the projection guide.

## Controlling settings

None. Projections are supplied by ESPN and are not configurable. League scoring
settings determine the units the projection is expressed in but not the
underlying forecast [PROJ-C02 · inferred].

## Lifecycle and timing

The projection guide is republished through the preseason and carries its own
"Updated" date; the version this module cites is dated September 2, 2026
[PROJ-C05]. In-game projections update on ESPN's own cadence, which no source
found describes. Once a week's games are played, ESPN has taken each result
into the following weeks' projections in a few batches over the next day or
two: a Sunday-night batch taking in every game then over, a pass the next day
taking in the Sunday-night game and moving kickers, and the Monday-night game
the next morning. Until its batch, a game's players' projections for later
weeks predate it [PROJ-C12 · observed]. See `evidence/observations.md` O-14.
When a batch takes a game in, it has moved each projected stat for every later
week by a steady share of how far the player's result beat or missed it: about
a fifth to a quarter for carries and targets, a tenth for yards and a few
hundredths for touchdowns, so in points about a tenth of the surprise per week.
A kicker's and a defence's projections barely move with their own stats
[PROJ-C13 · observed]. See `evidence/observations.md` O-16.

## Interactions

- A two-week playoff matchup's projected total is the sum of the two weeks'
  projections, which is why it appears far larger than a regular-season figure
  (`MECH-SCHD`) [PROJ-C06].
- A player's availability designation (`MECH-IRIL`) is a separate fact and does
  not itself modify the projection, though a week ESPN expects him to miss
  carries no weekly projection and so adds nothing to the season projection
  above [PROJ-C09 · observed].

## Failure behavior

A projection may be absent. Absence is not zero, and this handbook offers no
substitute figure.

## Edge cases

Before the season, fringe players carry little or no projection precisely
because the number is a full-season expectation for a player who may not play;
a near-zero projection is therefore a statement about expected role, not about
per-game quality [PROJ-C03].

A D/ST's season projection is not the sum of its weekly projections: ESPN
projects its points allowed and yards allowed over the whole stretch rather
than adding up its weeks [PROJ-C09 · observed].

## Evidence and unknowns

The methodology statement above is published in Mike Clay's 2026 NFL Projection
Guide, an ESPN draft-kit publication. The guide never says the projection ESPN
applies inside a league is the same series, and it is: the league-applied
season projection carries the guide's per-player stat line, figure for figure
to the guide's rounding [PROJ-C07 · observed]. That is what lets the
methodology attach to the value the game applies rather than only to the
guide's table.

The agreement was read in preseason, before any game was played. The guide is
republished on its own schedule and the in-game figure moves on ESPN's, so the
two are expected to diverge in numbers while remaining one series. See
`evidence/observations.md` O-10. That holds before the season only: once games
are played the game's figure covers just the weeks still to come, so it is no
longer the guide's quantity [PROJ-C09 · observed]. Whether it did so from the
first week is not established. It stopped updating from September 13 to at
least September 20, 2026, while the rest-of-season record carried the weeks
still to come, and that record has not updated since [PROJ-C10 · observed].
See `evidence/observations.md` O-13.

No ESPN source found defines the weekly projection's methodology, states
whether in-season weekly projections already account for a diminished role, or
describes any rest-of-season surface [PROJ-C08 · unresolved].

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| PROJ-C01 | documented | SRC-HC-115003862972 | `PROJ` is ESPN's projected points for that week. |
| PROJ-C02 | inferred | SRC-HC-360003914032 | Projections are in league scoring units; follows from scoring being per-league, not separately stated. |
| PROJ-C03 | documented | SRC-DOC-CLAY-PROJGUIDE-2026 | 17-game projections, no injury discount, ~2 games QB/WR/TE and ~3 RB. |
| PROJ-C04 | documented | SRC-DOC-CLAY-PROJGUIDE-2026 | Numbers cover the NFL regular season, weeks 1–18. |
| PROJ-C05 | documented | SRC-DOC-CLAY-PROJGUIDE-2026 | Guide updated August 31, 2026. |
| PROJ-C06 | documented | SRC-HC-115003883612 | Two-week playoff projection sums both weeks. |
| PROJ-C07 | observed | SRC-DOC-CLAY-PROJGUIDE-2026, SRC-OBS-LEAGUE-20260901 | In preseason the league-applied season projection is the guide's series; the stat lines match. |
| PROJ-C08 | unresolved | — | Weekly methodology, in-season role adjustment, and rest-of-season surface unpublished. |
| PROJ-C09 | observed | SRC-OBS-SEASONPROJ-20260930 | The season projection is the total of the weekly projections for the weeks still to come, week 18 included, so the full season before it starts; a missed week adds nothing, and a D/ST's is not that sum. |
| PROJ-C10 | observed | SRC-OBS-SEASONPROJ-20260930 | ESPN's rest-of-season record is built the same way but has gone weeks without updating. |
| PROJ-C11 | observed | SRC-OBS-SEASONPROJ-20260930 | A weekly projection is published ahead of time for every week through 18. |
| PROJ-C12 | observed | SRC-OBS-PROJBATCH-20261013 | A played game reaches later weeks' projections in batches over the next day or two, each taking in every game then over. |
| PROJ-C13 | observed | SRC-OBS-PROJMOVE-20261014 | A batch moves each later week's projected stats by a steady share of the result's surprise: most for carries and targets, least for touchdowns. |
