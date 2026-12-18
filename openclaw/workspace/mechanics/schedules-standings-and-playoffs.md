# Schedules, standings, tiebreakers, and playoffs (MECH-SCHD)

## Core mechanics

**Football leagues score head-to-head points**: each scoring period
a team faces one opponent, and the higher total wins.
Category-based formats do not exist in football.

Some formats score weekly all-play points instead, so read the league's scoring
type. The all-play formats include the knockout league,
which drops the opponent and cuts the lowest total-points team each week
(`MECH-FOUND`).

Results accumulate into a record, and standings order teams by **winning
percentage**, so 9-5-0 and 8-4-2 are tied.

Playoff seeding uses two primary factors in order: **division winners take the
top seeds**, then **winning percentage** among the rest.
Where a division's leaders are level on winning percentage, the tiebreakers
below pick its winner.

When teams are tied on winning percentage, a tiebreaker sequence runs. The
first criterion is a league setting, the playoff seeding tiebreaker: head-to-head
record, points for, division record, or points against. Read it from the league. Where it leaves teams tied, ESPN continues with
head-to-head record, points for, division record, points against, and then a
coin flip.

Two rules govern how the sequence is applied:

- **H2H is invalid unless every tied team has played every other tied team the
  same number of times.** With an unequal schedule, skip to the next
  tiebreaker.
- **The sequence restarts from the top after each seed is assigned.**

Points Against is used deliberately as a proxy for strength of schedule: more
points allowed implies a harder schedule and **wins** the tie.

Standings, playoff seeding, and waiver order are all updated by the nightly
run, which processes between 3 a.m. and about 4:15 a.m. ET.

**Every team keeps playing through the playoff weeks.** Teams knocked out of
the championship, and teams that missed it, play in consolation brackets that
decide every remaining place, and a place is decided by the final playoff
week's game alone: an earlier consolation game decides only whom a team meets
next, and in a bracket of two teams it decides nothing. Whether the teams that miss the playoffs play at all is
a league setting, the Consolation Ladder, and a league can lock
eliminated teams out of adds, drops and trades until the season ends. Read both from the league.

## Concepts and terminology

A **matchup period** is the span of one head-to-head matchup. A **bye** is a
period in which a team has no opponent.

ESPN splits the playoffs three ways, and every playoff matchup belongs to one:
the **winner's bracket** is the championship; the **winner's consolation
ladder** holds the teams the winner's bracket knocks out, playing for third
place and below; and the **consolation ladder** holds the teams that missed
the playoffs, playing for the places after the playoff field. All three play
in the same weeks, round for round. ESPN's articles call
the last the consolation bracket, and no win in it moves a team into the
championship.

## Controlling settings

| Setting | Lock point |
| --- | --- |
| Weeks per regular-season matchup | Season start |
| Weeks in regular season | Playoff start |
| Matchup tiebreaker | Playoff start |
| Teams and weeks in playoffs | Playoff start |
| Weeks per playoff matchup | Playoff start |
| Home-field advantage points | LM-editable through schedule settings |
| Consolation Ladder | Unpublished |
| Lock Transactions for Eliminated Teams During Playoffs, and the place it spares | Unpublished |

The **Consolation Ladder** is on by default. ESPN's help says that with it
off, only the winners' brackets are included in the playoffs; what
the teams that missed the playoffs then play, and how they are placed, is
unpublished.

An LM may also edit individual head-to-head matchups at any time and assign bye
weeks to teams.

**Regular-season matchup ties** are resolved by an LM-selected rule: leave it a
tie, home team wins, most points from a chosen lineup slot such as the bench or
a position, more of a chosen stat, or the higher playoff seed. A change made
after a week completes does not apply retroactively to earlier ties.

## Lifecycle and timing

The Standard-league season is fourteen fixed regular-season weeks.
Playoffs follow, and a round spanning more than one week accumulates scores
across those weeks rather than resetting them. In an LM league the
round length is configurable, and it is carried per round rather
than once for the bracket.

Playoffs begin the week after the last regular-season week; read it from the
schedule. Until ESPN draws the bracket, its playoffs page
shows the first round as the current standings would draw it, under the
heading Projected Playoff Matchups, while the league's matchups hold no
playoff round at all.

In Standard leagues the top four teams reach the championship bracket — two
division winners and two wild cards — with the top division winner facing the
lowest wild card.

## Legality and enforcement

Seeding and standings are computed by the platform. In an LM league the League
Manager has final say over which teams advance and chooses the first seeding
tiebreaker. In a tied playoff matchup the **higher seed advances** by
default in both league types; where an LM league uses a custom rule, the LM
advances the winner manually.

A league can lock eliminated teams out of transactions for the playoffs. With
Lock Transactions for Eliminated Teams During Playoffs on, a team that missed
the playoffs or has been knocked out of them, and is no longer eligible for the
place the league sets beside it under Lock Teams Not Eligible for, may not
add, drop, propose or accept a trade during the playoff weeks. ESPN offers the
odd places from first to the number of playoff teams and sets the last of them
when the lock is switched on. Every team is free again once the season is over.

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
- Consolation-bracket teams keep playing and keep needing lineups; in a
  Standard league, final placings 5th through 10th come from that bracket.
- **The consolation ladder** pairs the teams that missed the playoffs by seed
  in the first playoff week, the top two together and so on down, the lowest
  seed sitting out when their number is odd. After each week a game's winner
  plays next in the game one higher and its loser in the game one lower, a team
  that sat out counting as a winner, and nobody moves above the top game or
  below the bottom one. The final week's games decide the places after the
  playoff field, two each from the top game down. A team
  climbs at most one game a week, so where a ladder has more games than the
  playoffs have weeks, its lowest seeds cannot reach the top game.
- **The winner's consolation ladder** of a six-team field: the two first-round
  losers play each other in the semifinal week and again in the final week, for
  fifth, and the semifinal losers play each other in the final week, for third.
- **A bracket of two teams** meets every week, and only the final week counts:
  in an eight-team league with six in the playoffs, seeds 7 and 8 meet three
  times and the first-round losers twice.
- **A bye**, whether a top seed's first round or the odd team out of a
  consolation ladder, is a matchup holding one team and no opponent. ESPN still
  scores that team's lineup and never decides the matchup.
- "Most Points from Bench" survives as a tiebreaker only in grandfathered
  custom leagues and is unavailable to new ones.
- The scheduling system automatically balances home and away games.
