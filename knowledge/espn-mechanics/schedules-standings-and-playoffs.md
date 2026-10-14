---
id: MECH-SCHD
title: Schedules, standings, tiebreakers, and playoffs
topics: [schedule, matchups, standings, tiebreakers, playoffs, byes, seeding]
applicability: ESPN Fantasy Football; schedule shape is LM-configurable
season: 2026
last_verified: 2026-10-14
evidence:
  - SRC-HC-115003850751
  - SRC-HC-115003870091
  - SRC-HC-115003870271
  - SRC-HC-115003883312
  - SRC-HC-115003883552
  - SRC-HC-115003883612
  - SRC-HC-115003914792
  - SRC-HC-360000065991
  - SRC-HC-360000095931
  - SRC-HC-360003914032
  - SRC-HC-360004507992
  - SRC-HC-360012409752
  - SRC-HC-360031085331
  - SRC-HC-360036952471
  - SRC-HC-47190901074708
  - SRC-OBS-DEFAULTS-20260901
  - SRC-OBS-LEAGUE-20260901
  - SRC-OBS-WAIVERS-20261014
---

# Schedules, standings, tiebreakers, and playoffs

## Core mechanics

ESPN states that **every ESPN Fantasy Football league uses the head-to-head
points format** [SCHD-C26]. That is the ordinary case: each scoring period a
team faces one opponent, and the higher total wins [SCHD-C01]. Category-based
formats exist on ESPN's platform but not in football.

It is not quite every league. Two of the six football formats ESPN serves score
weekly all-play points, so the scoring type is read from the league rather than
assumed from that sentence [SCHD-C29 · observed]. The all-play formats include
the knockout league, which drops the opponent and cuts the lowest total-points
team each week (`MECH-FOUND`).

Results accumulate into a record, and standings order teams by **winning
percentage**, so 9-5-0 and 8-4-2 are tied [SCHD-C02].

Playoff seeding uses two primary factors in order: **division winners take the
top seeds**, then **winning percentage** among the rest [SCHD-C03].

When teams are tied on winning percentage, a tiebreaker sequence runs. Its
first criterion is a league setting, so it is read from the league rather than
taken from a published default [SCHD-C27 · observed]. ESPN publishes the rest
of the sequence two different ways, and they disagree
[SCHD-C04 · contradictory]:

| Source position | Sequence |
| --- | --- |
| Public/Standard leagues | Points For → H2H → division record → Points Against → coin flip |
| The "standard sequence" articles | H2H → Points For → intradivisional → Points Against → coin flip |

The components themselves are not in dispute; only their order is.

Two rules govern how the sequence is applied [SCHD-C05]:

- **H2H is invalid unless every tied team has played every other tied team the
  same number of times.** With an unequal schedule, skip to the next
  tiebreaker.
- **The sequence restarts from the top after each seed is assigned.**

Points Against is used deliberately as a proxy for strength of schedule: more
points allowed implies a harder schedule and **wins** the tie [SCHD-C06].

Standings, playoff seeding, and waiver order are all updated by the nightly
run, which is due at 3 a.m. ET and lands some minutes later, as late as about
3:50 a.m. ET [SCHD-C07 · observed].

## Concepts and terminology

A **matchup period** is the span of one head-to-head matchup. A **bye** is a
period in which a team has no opponent. The **consolation bracket** holds teams
eliminated from championship contention; its winners cannot re-enter the
championship bracket [SCHD-C08].

## Controlling settings

| Setting | Lock point |
| --- | --- |
| Weeks per regular-season matchup | Season start [SCHD-C09] |
| Weeks in regular season | Playoff start [SCHD-C09] |
| Matchup tiebreaker | Playoff start [SCHD-C09] |
| Teams and weeks in playoffs | Playoff start [SCHD-C09] |
| Weeks per playoff matchup | Playoff start [SCHD-C09] |
| Home-field advantage points | LM-editable through schedule settings [SCHD-C10] |

An LM may also edit individual head-to-head matchups at any time and assign bye
weeks to teams [SCHD-C11].

**Regular-season matchup ties** are resolved by an LM-selected rule: leave it a
tie, home team wins, most bench points, or most points from QB, RB, or WR. A
change made after a week completes does not apply retroactively to earlier ties
[SCHD-C12].

## Lifecycle and timing

The Standard-league season is fourteen fixed regular-season weeks [SCHD-C13].
Playoffs follow, and a round spanning more than one week accumulates scores
across those weeks rather than resetting them [SCHD-C14]. In an LM league the
round length is configurable [SCHD-C15], and it is carried per round rather
than once for the bracket [SCHD-C28 · observed].

The playoff start is not a published week. Playoffs occupy the matchup periods
after the regular season, so the first playoff week is the one after the last
regular-season week and is read from the schedule [SCHD-C16 · observed]. ESPN
publishes the start as week 15 in one article and as week 14 in another.

In Standard leagues the top four teams reach the championship bracket — two
division winners and two wild cards — with the top division winner facing the
lowest wild card [SCHD-C17].

## Legality and enforcement

Seeding and standings are computed by the platform. In an LM league the League
Manager has final say over which teams advance and may reorder the tiebreaker
sequence [SCHD-C18]. In a tied playoff matchup the **higher seed advances** by
default in both league types; where an LM league uses a custom rule, the LM
advances the winner manually [SCHD-C19].

## Interactions

- Scoring settings changes recompute prior results and therefore move standings
  without new games (`MECH-LSET`, `MECH-SCOR`).
- Stat corrections do the same through a different route (`MECH-CORR`).
- Playoff matchup length interacts with projections: a two-week matchup's
  projected total is the sum of both weeks' projections, which is why it looks
  unusually large (`MECH-PROJ`) [SCHD-C20].

## Failure behavior

Changing playoff teams or weeks late can truncate the regular-season schedule
or produce all-bye weeks, and repairing the resulting matchups is the LM's job
(`MECH-LSET`) [SCHD-C21].

## Edge cases

- A bracket larger than the field leaves its highest-numbered *slots* unfilled,
  and the teams drawn against those empty slots receive the byes. An eight-team
  bracket holding six teams leaves slots 7 and 8 empty, so the 1 and 2 seeds
  play nobody in the first round [SCHD-C22].
- Consolation-bracket teams keep playing and keep needing lineups; final
  placings 5th through 10th come from that bracket [SCHD-C08].
- "Most Points from Bench" survives as a tiebreaker only in grandfathered
  custom leagues and is unavailable to new ones [SCHD-C23].
- The scheduling system automatically balances home and away games [SCHD-C24].

## Evidence and unknowns

The two tiebreaker orderings above are the most consequential unresolved
conflict in this module and one of the clearest cases in the handbook where an
apparently settled rule is not. Both statements are current; one article
asserts Points For is the default "for all leagues unless changed", another
asserts H2H heads the standard sequence while noting Points For is first in
public leagues.

See `evidence/contradictions.md` C-06.

ESPN's statement that every football league scores head to head on points
[SCHD-C26] is not contradicted by another article; it is simply narrower than
its own product, which serves two all-play football formats
[SCHD-C29 · observed]. Nothing turns on the sentence, because the scoring type
is read per league. See `evidence/observations.md` O-07.

Beyond that, ESPN does not publish how a bye week is scored in standings — as a
non-result, a win, or otherwise — for LM leagues that assign byes
[SCHD-C25 · unresolved].

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| SCHD-C01 | documented | SRC-HC-360003914032, SRC-HC-360031085331 | Head-to-head points format; the sources scope this to customizable leagues. |
| SCHD-C02 | documented | SRC-HC-360004507992 | Standings order on winning percentage. |
| SCHD-C03 | documented | SRC-HC-360036952471, SRC-HC-47190901074708 | Division winners then winning percentage. |
| SCHD-C04 | contradictory | SRC-HC-360036952471, SRC-HC-360004507992, SRC-HC-115003870271 | Two published tiebreaker orders. The primary criterion is settled by SCHD-C27; the order after it is not. See C-06. |
| SCHD-C05 | documented | SRC-HC-360036952471, SRC-HC-47190901074708 | H2H validity rule and per-seed restart. |
| SCHD-C06 | documented | SRC-HC-360036952471 | Points Against as a strength-of-schedule proxy; most wins the tie. |
| SCHD-C07 | observed | SRC-HC-360000095931, SRC-OBS-WAIVERS-20261014 | Standings, seeding and waiver order update at the nightly run, stamped when it executes. |
| SCHD-C08 | documented | SRC-HC-115003883552, SRC-HC-360004507992 | Consolation bracket scope and placings. |
| SCHD-C09 | documented | SRC-HC-360012409752 | Schedule and playoff setting lock points. |
| SCHD-C10 | documented | SRC-HC-115003850751, SRC-HC-115003914792 | Home-field advantage is an LM setting. |
| SCHD-C11 | documented | SRC-HC-115003914792 | LM may edit matchups and assign byes at any time. |
| SCHD-C12 | documented | SRC-HC-115003870271 | Regular-season tie options; no retroactive application. |
| SCHD-C13 | documented | SRC-HC-360000065991, SRC-HC-115003883312, SRC-HC-360004507992 | Fourteen fixed Standard regular-season weeks. |
| SCHD-C14 | documented | SRC-HC-115003883612, SRC-HC-115003870091 | A multi-week playoff round scores cumulatively across its weeks. |
| SCHD-C15 | documented | SRC-HC-115003870091 | LM-configurable playoff round length. |
| SCHD-C16 | observed | SRC-HC-360000065991, SRC-HC-115003883552, SRC-OBS-DEFAULTS-20260901 | Playoffs begin the week after the regular season, so neither published week is a constant. Resolves C-07. |
| SCHD-C17 | documented | SRC-HC-360004507992 | Standard-league four-team championship bracket and pairing. |
| SCHD-C18 | documented | SRC-HC-360036952471, SRC-HC-47190901074708 | LM authority over advancement and tiebreaker order. |
| SCHD-C19 | documented | SRC-HC-115003870091, SRC-HC-360004507992 | Higher seed advances on a playoff tie. |
| SCHD-C20 | documented | SRC-HC-115003883612 | Two-week playoff projection is the sum of both weeks. |
| SCHD-C21 | documented | SRC-HC-360012409752 | Late playoff-setting changes truncate or add all-bye weeks. |
| SCHD-C22 | documented | SRC-HC-115003883552 | Byes assigned from the highest seed number downward. |
| SCHD-C23 | documented | SRC-HC-360036952471, SRC-HC-115003870091 | Bench-points tiebreaker limited to grandfathered leagues. |
| SCHD-C24 | documented | SRC-HC-115003870271 | Automatic home and away balancing. |
| SCHD-C25 | unresolved | — | Standings treatment of an assigned bye week is unpublished. |
| SCHD-C26 | documented | SRC-HC-47190901074708 | ESPN states that all ESPN Fantasy Football leagues use the H2H Points format. |
| SCHD-C27 | observed | SRC-OBS-DEFAULTS-20260901, SRC-OBS-LEAGUE-20260901 | The primary seeding criterion is a league setting, read rather than assumed. |
| SCHD-C28 | observed | SRC-OBS-DEFAULTS-20260901, SRC-OBS-LEAGUE-20260901 | Playoff round length is carried per round, not once for the bracket. |
| SCHD-C29 | observed | SRC-OBS-DEFAULTS-20260901 | Two of ESPN's six football format templates score weekly all-play, so the scoring type is read rather than assumed. |
