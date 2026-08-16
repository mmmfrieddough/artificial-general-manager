---
id: MECH-PROJ
title: Projection surface semantics
topics: [projections, methodology, weekly, season, rest-of-season, games-missed]
applicability: ESPN Fantasy Football, 2026 NFL season
season: 2026
last_verified: 2026-08-15
evidence:
  - SRC-DOC-CLAY-PROJGUIDE-2026
  - SRC-HC-115003862972
  - SRC-HC-115003883612
  - SRC-HC-360003914032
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

- **A multi-game projection carries no injury discount.** It is a full-season
  figure, and the guide says so outright.
- **The games-missed baseline is ESPN's own published advice**, not a figure
  this project derived: approximately 2 games for QB, WR, and TE, and 3 for RB.

The same note states that the numbers cover the NFL regular season, weeks 1
through 18 [PROJ-C04] — an 18-week season in which each team plays 17 games.

## Concepts and terminology

A **weekly projection** forecasts one scoring period. A **season projection**
is a full-season total. A **rest-of-season projection**, where ESPN exposes one,
covers the remaining periods. Only the weekly figure has an ESPN-published
definition in the support material [PROJ-C01]; the multi-game semantics come
from the projection guide.

## Controlling settings

None. Projections are supplied by ESPN and are not configurable. League scoring
settings determine the units the projection is expressed in but not the
underlying forecast [PROJ-C02].

## Lifecycle and timing

The projection guide is republished through the preseason and carries its own
"Updated" date; the version this module cites is dated August 13, 2026
[PROJ-C05]. In-game projections update on ESPN's own cadence, which no source
found describes.

## Legality and enforcement

Not applicable. Projections are data, not rules.

## Interactions

- A two-week playoff matchup's projected total is the sum of the two weeks'
  projections, which is why it appears far larger than a regular-season figure
  (`MECH-SCHD`) [PROJ-C06].
- A player's availability designation (`MECH-IRIL`) is a separate fact and does
  not itself modify the projection.

## Failure behavior

A projection may be absent. Absence is not zero, and this handbook offers no
substitute figure.

## Edge cases

Fringe players carry little or no projection precisely because the number is a
full-season expectation for a player who may not play; a near-zero projection is
therefore a statement about expected role, not about per-game quality
[PROJ-C03].

## Evidence and unknowns

**The attribution boundary matters here.** The methodology statement above is
published in Mike Clay's 2026 NFL Projection Guide, an ESPN draft-kit
publication. That guide directs readers to "the projections tab inside the ESPN
Fantasy game" for sortable numbers, but it does not state that the projection
ESPN applies inside a league is the same series. Whether the league-applied
value shares this methodology is therefore **not established**
[PROJ-C07 · unresolved].

This distinction is load-bearing: ADR 0033 depends on the 17-game, no-injury-
discount claim being source-published rather than derived. It is published — for
the projection guide. Confirming that the in-game league-applied projection is
the same series requires an observation, not another document, and that
observation has not been made.

RM-02 requires re-checking each season whether the 17-game framing and the flat
positional games-missed factors still hold. Both were current on August 13,
2026.

No ESPN source found defines the weekly projection's methodology, states
whether in-season weekly projections already account for a diminished role, or
describes any rest-of-season surface [PROJ-C08 · unresolved].

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| PROJ-C01 | documented | SRC-HC-115003862972 | `PROJ` is ESPN's projected points for that week. |
| PROJ-C02 | inferred | SRC-HC-360003914032 | Projections are in league scoring units; follows from scoring being per-league, not separately stated. |
| PROJ-C03 | documented | SRC-DOC-CLAY-PROJGUIDE-2026 | 17-game projections, no injury discount, ~2 games QB/WR/TE and ~3 RB. |
| PROJ-C04 | documented | SRC-DOC-CLAY-PROJGUIDE-2026 | Numbers cover the NFL regular season, weeks 1–18. |
| PROJ-C05 | documented | SRC-DOC-CLAY-PROJGUIDE-2026 | Guide updated August 13, 2026. |
| PROJ-C06 | documented | SRC-HC-115003883612 | Two-week playoff projection sums both weeks. |
| PROJ-C07 | unresolved | SRC-DOC-CLAY-PROJGUIDE-2026 | Whether the league-applied projection is the same series as the guide's. |
| PROJ-C08 | unresolved | — | Weekly methodology, in-season role adjustment, and rest-of-season surface unpublished. |
