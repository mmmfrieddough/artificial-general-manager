# Schedules, standings, tiebreakers, and playoffs (MECH-SCHD)

## Core mechanics

ESPN states that **every ESPN Fantasy Football league uses the head-to-head
points format**. That is the ordinary case: each scoring period a
team faces one opponent, and the higher total wins. Category-based
formats exist on ESPN's platform but not in football.

It is not quite every league. Two of the six football formats ESPN serves score
weekly all-play points, so the scoring type is read from the league rather than
assumed from that sentence [observed]. The all-play formats include
the knockout league, which drops the opponent and cuts the lowest total-points
team each week (`MECH-FOUND`).

Results accumulate into a record, and standings order teams by **winning
percentage**, so 9-5-0 and 8-4-2 are tied.

Playoff seeding uses two primary factors in order: **division winners take the
top seeds**, then **winning percentage** among the rest.

When teams are tied on winning percentage, a tiebreaker sequence runs. Its
first criterion is a league setting, so it is read from the league rather than
taken from a published default [observed]. ESPN publishes the rest
of the sequence two different ways, and they disagree
[contradictory]:

| Source position | Sequence |
| --- | --- |
| Public/Standard leagues | Points For → H2H → division record → Points Against → coin flip |
| The "standard sequence" articles | H2H → Points For → intradivisional → Points Against → coin flip |

The components themselves are not in dispute; only their order is.

Two rules govern how the sequence is applied:

- **H2H is invalid unless every tied team has played every other tied team the
  same number of times.** With an unequal schedule, skip to the next
  tiebreaker.
- **The sequence restarts from the top after each seed is assigned.**

Points Against is used deliberately as a proxy for strength of schedule: more
points allowed implies a harder schedule and **wins** the tie.

Standings, playoff seeding, and waiver order are all updated by the nightly
run, which is due at 3 a.m. ET and lands some minutes later, as late as about
3:50 a.m. ET [observed].

## Concepts and terminology

A **matchup period** is the span of one head-to-head matchup. A **bye** is a
period in which a team has no opponent. The **consolation bracket** holds teams
eliminated from championship contention; its winners cannot re-enter the
championship bracket.

## Controlling settings

| Setting | Lock point |
| --- | --- |
| Weeks per regular-season matchup | Season start |
| Weeks in regular season | Playoff start |
| Matchup tiebreaker | Playoff start |
| Teams and weeks in playoffs | Playoff start |
| Weeks per playoff matchup | Playoff start |
| Home-field advantage points | LM-editable through schedule settings |

An LM may also edit individual head-to-head matchups at any time and assign bye
weeks to teams.

**Regular-season matchup ties** are resolved by an LM-selected rule: leave it a
tie, home team wins, most bench points, or most points from QB, RB, or WR. A
change made after a week completes does not apply retroactively to earlier ties.

## Lifecycle and timing

The Standard-league season is fourteen fixed regular-season weeks.
Playoffs follow, and a round spanning more than one week accumulates scores
across those weeks rather than resetting them. In an LM league the
round length is configurable, and it is carried per round rather
than once for the bracket [observed].

The playoff start is not a published week. Playoffs occupy the matchup periods
after the regular season, so the first playoff week is the one after the last
regular-season week and is read from the schedule [observed]. ESPN
publishes the start as week 15 in one article and as week 14 in another.

In Standard leagues the top four teams reach the championship bracket — two
division winners and two wild cards — with the top division winner facing the
lowest wild card.

## Legality and enforcement

Seeding and standings are computed by the platform. In an LM league the League
Manager has final say over which teams advance and may reorder the tiebreaker
sequence. In a tied playoff matchup the **higher seed advances** by
default in both league types; where an LM league uses a custom rule, the LM
advances the winner manually.

## Interactions

- Scoring settings changes recompute prior results and therefore move standings
  without new games (`MECH-LSET`, `MECH-SCOR`).
- Stat corrections do the same through a different route (`MECH-CORR`).
- Playoff matchup length interacts with projections: a two-week matchup's
  projected total is the sum of both weeks' projections, which is why it looks
  unusually large (`MECH-PROJ`).

## Failure behavior

Changing playoff teams or weeks late can truncate the regular-season schedule
or produce all-bye weeks, and repairing the resulting matchups is the LM's job
(`MECH-LSET`).

## Edge cases

- A bracket larger than the field leaves its highest-numbered *slots* unfilled,
  and the teams drawn against those empty slots receive the byes. An eight-team
  bracket holding six teams leaves slots 7 and 8 empty, so the 1 and 2 seeds
  play nobody in the first round.
- Consolation-bracket teams keep playing and keep needing lineups; final
  placings 5th through 10th come from that bracket.
- "Most Points from Bench" survives as a tiebreaker only in grandfathered
  custom leagues and is unavailable to new ones.
- The scheduling system automatically balances home and away games.
