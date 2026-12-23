---
id: MECH-SCHD
title: Schedules, standings, tiebreakers, and playoffs
topics: [schedule, matchups, standings, tiebreakers, playoffs, byes, seeding, consolation]
applicability: ESPN Fantasy Football; schedule shape is LM-configurable
season: 2026
last_verified: 2026-12-22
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
  - SRC-OBS-BRACKET-20261206
  - SRC-OBS-CLIENTBRACKET-20261206
  - SRC-OBS-CLIENTTIEBREAK-20261017
  - SRC-OBS-DEFAULTS-20260901
  - SRC-OBS-FINISHEDBRACKETS-20261206
  - SRC-OBS-LEAGUE-20260901
  - SRC-OBS-PLAYOFFTIE-20261222
  - SRC-OBS-SEEDING-20261017
  - SRC-OBS-SEEDING-20261217
  - SRC-OBS-WAIVERS-20261014
  - SRC-OBS-WAIVERWEEK-20261020
---

# Schedules, standings, tiebreakers, and playoffs

## Core mechanics

**Football leagues score head-to-head points** [SCHD-C26]: each scoring period
a team faces one opponent, and the higher total wins [SCHD-C01].
Category-based formats do not exist in football.

Some formats score weekly all-play points instead, so read the league's scoring
type [SCHD-C29 · observed]. The all-play formats include the knockout league,
which drops the opponent and cuts the lowest total-points team each week
(`MECH-FOUND`).

Results accumulate into a record, and standings order teams by **winning
percentage**, so 9-5-0 and 8-4-2 are tied [SCHD-C02].

Playoff seeding uses two primary factors in order: **division winners take the
top seeds**, then **winning percentage** among the rest [SCHD-C03 · observed].
Where a division's leaders are level on winning percentage, the tiebreakers
below pick its winner [SCHD-C03 · observed].

When teams are tied on winning percentage, a tiebreaker sequence runs. The
first criterion is a league setting, the playoff seeding tiebreaker: head-to-head
record, points for, division record, or points against. Read it from the league
[SCHD-C27 · observed]. Where it leaves teams tied, ESPN continues with
head-to-head record, points for, division record, points against, and then a
coin flip [SCHD-C04 · observed].

Two rules govern how the sequence is applied [SCHD-C05 · observed]:

- **H2H is invalid unless every tied team has played every other tied team the
  same number of times.** With an unequal schedule, skip to the next
  tiebreaker.
- **The sequence restarts from the top after each seed is assigned.**

Points Against is used deliberately as a proxy for strength of schedule: more
points allowed implies a harder schedule and **wins** the tie [SCHD-C06 · observed].

Standings, playoff seeding, and waiver order are all updated by the nightly
run, which processes between 3 a.m. and about 4:15 a.m. ET
[SCHD-C07 · observed].

**Every team keeps playing through the playoff weeks.** Teams knocked out of
the championship, and teams that missed it, play in consolation brackets that
decide every remaining place, and a place is decided by the final playoff
week's game alone: an earlier consolation game decides only whom a team meets
next, and in a bracket of two teams it decides nothing
[SCHD-C32 · observed]. Whether the teams that miss the playoffs play at all is
a league setting, the Consolation Ladder [SCHD-C35], and a league can lock
eliminated teams out of adds, drops and trades until the season ends
[SCHD-C37]. Read both from the league.

## Concepts and terminology

A **matchup period** is the span of one head-to-head matchup. A **bye** is a
period in which a team has no opponent.

ESPN splits the playoffs three ways, and every playoff matchup belongs to one:
the **winner's bracket** is the championship; the **winner's consolation
ladder** holds the teams the winner's bracket knocks out, playing for third
place and below; and the **consolation ladder** holds the teams that missed
the playoffs, playing for the places after the playoff field. All three play
in the same weeks, round for round [SCHD-C30 · observed]. ESPN's articles call
the last the consolation bracket, and no win in it moves a team into the
championship [SCHD-C08].

## Controlling settings

| Setting | Lock point |
| --- | --- |
| Weeks per regular-season matchup | Season start [SCHD-C09] |
| Weeks in regular season | Playoff start [SCHD-C09] |
| Matchup tiebreaker | Playoff start [SCHD-C09] |
| Teams and weeks in playoffs | Playoff start [SCHD-C09] |
| Weeks per playoff matchup | Playoff start [SCHD-C09] |
| Home-field advantage points | LM-editable through schedule settings [SCHD-C10] |
| Consolation Ladder | Unpublished [SCHD-C35] |
| Lock Transactions for Eliminated Teams During Playoffs, and the place it spares | Unpublished [SCHD-C37] |

The **Consolation Ladder** is on by default. ESPN's help says that with it
off, only the winners' brackets are included in the playoffs [SCHD-C35]; what
the teams that missed the playoffs then play, and how they are placed, is
unpublished [SCHD-C36 · unresolved].

An LM may also edit individual head-to-head matchups at any time and assign bye
weeks to teams [SCHD-C11].

**Regular-season matchup ties** are resolved by an LM-selected rule: leave it a
tie, home team wins, most points from a chosen lineup slot such as the bench or
a position, more of a chosen stat, or the higher playoff seed. A change made
after a week completes does not apply retroactively to earlier ties
[SCHD-C12].

## Lifecycle and timing

The Standard-league season is fourteen fixed regular-season weeks [SCHD-C13].
Playoffs follow, and a round spanning more than one week accumulates scores
across those weeks rather than resetting them [SCHD-C14]. In an LM league the
round length is configurable [SCHD-C15], and it is carried per round rather
than once for the bracket [SCHD-C28 · observed].

Playoffs begin the week after the last regular-season week; read it from the
schedule [SCHD-C16 · observed]. Until ESPN draws the bracket, its playoffs page
shows the first round as the current standings would draw it, under the
heading Projected Playoff Matchups, while the league's matchups hold no
playoff round at all [SCHD-C38 · observed].

In Standard leagues the top four teams reach the championship bracket — two
division winners and two wild cards — with the top division winner facing the
lowest wild card [SCHD-C17].

## Legality and enforcement

Seeding and standings are computed by the platform. In an LM league the League
Manager has final say over which teams advance and chooses the first seeding
tiebreaker [SCHD-C18]. In a tied playoff matchup the **higher seed advances** by
default in both league types; where an LM league uses a custom rule, the LM
advances the winner manually [SCHD-C19 · observed].

A league can lock eliminated teams out of transactions for the playoffs. With
Lock Transactions for Eliminated Teams During Playoffs on, a team that missed
the playoffs or has been knocked out of them, and is no longer eligible for the
place the league sets beside it under Lock Teams Not Eligible for, may not
add, drop, propose or accept a trade during the playoff weeks. ESPN offers the
odd places from first to the number of playoff teams and sets the last of them
when the lock is switched on. Every team is free again once the season is over
[SCHD-C37].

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
  play nobody in the first round [SCHD-C22 · observed].
- Consolation-bracket teams keep playing and keep needing lineups; in a
  Standard league, final placings 5th through 10th come from that bracket
  [SCHD-C08].
- **The consolation ladder** pairs the teams that missed the playoffs by seed
  in the first playoff week, the top two together and so on down, the lowest
  seed sitting out when their number is odd. After each week a game's winner
  plays next in the game one higher and its loser in the game one lower, a team
  that sat out counting as a winner, and nobody moves above the top game or
  below the bottom one. The final week's games decide the places after the
  playoff field, two each from the top game down [SCHD-C31 · observed]. A team
  climbs at most one game a week, so where a ladder has more games than the
  playoffs have weeks, its lowest seeds cannot reach the top game.
- **The winner's consolation ladder** of a six-team field: the two first-round
  losers play each other in the semifinal week and again in the final week, for
  fifth, and the semifinal losers play each other in the final week, for third
  [SCHD-C33 · observed].
- **A bracket of two teams** meets every week, and only the final week counts:
  in an eight-team league with six in the playoffs, seeds 7 and 8 meet three
  times and the first-round losers twice [SCHD-C32 · observed].
- **A bye**, whether a top seed's first round or the odd team out of a
  consolation ladder, is a matchup holding one team and no opponent. ESPN still
  scores that team's lineup and never decides the matchup
  [SCHD-C34 · observed].
- "Most Points from Bench" survives as a tiebreaker only in grandfathered
  custom leagues and is unavailable to new ones [SCHD-C23].
- The scheduling system automatically balances home and away games [SCHD-C24].

## Evidence and unknowns

ESPN's articles publish two tiebreaker orderings, one led by Points For and
one by H2H. Both are the fixed sequence behind a different first criterion: the
League Manager picks only that first criterion, and ESPN's settings page states
the sequence that follows it. See `evidence/contradictions.md` C-06.

ESPN's statement that every football league scores head to head on points
[SCHD-C26] is not contradicted by another article; it is simply narrower than
its own product, which serves two all-play football formats
[SCHD-C29 · observed]. Nothing turns on the sentence, because the scoring type
is read per league. See `evidence/observations.md` O-07.

Beyond that, ESPN does not publish how a bye week is scored in standings — as a
non-result, a win, or otherwise — for LM leagues that assign byes
[SCHD-C25 · unresolved].

No ESPN article describes the consolation ladder, the winner's consolation
ladder, or how a final place is decided. Those claims come from ESPN's own
responses in sixteen finished seasons of leagues outside the project, which
other projects published, checked against the project's test leagues and ESPN's
web client. See `evidence/observations.md` O-29 to O-31. In two of the sixteen,
both ten-team leagues, the final week's ladder pairings followed no rule, and
nothing in them shows whether a League Manager had edited the games (SCHD-C11)
[SCHD-C31 · observed]. What ESPN does with the Consolation Ladder off
[SCHD-C36 · unresolved] and what the transaction lock refuses on the wire
[SCHD-C37] are not yet observed; two leagues set up for them play the 2026
playoffs (O-31). Whom the four first-round losers of an
eight-team field play, and whether the playoff matchup tie rule decides a
consolation game, are unobserved too. ESPN's settings page reads a team as
locked when it is "not eligible for" the chosen place; that this means unable
to finish there or higher is the only reading under which a finalist is not
locked, and it is not yet seen.

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| SCHD-C01 | documented | SRC-HC-360003914032, SRC-HC-360031085331 | Head-to-head points format; the sources scope this to customizable leagues. |
| SCHD-C02 | documented | SRC-HC-360004507992 | Standings order on winning percentage. |
| SCHD-C03 | observed | SRC-HC-360036952471, SRC-HC-47190901074708, SRC-OBS-SEEDING-20261217, SRC-OBS-FINISHEDBRACKETS-20261206 | Division winners then winning percentage. Seen with two divisions written into a test league, and in six finished seasons where it moved a seed. The league's tiebreaker picks the winner of a division whose teams are level. |
| SCHD-C04 | observed | SRC-OBS-CLIENTTIEBREAK-20261017, SRC-OBS-SEEDING-20261017, SRC-OBS-SEEDING-20261217, SRC-HC-360036952471, SRC-HC-360004507992, SRC-HC-115003870271 | The fixed sequence after the configured criterion, from the help text on ESPN's own settings page, and seen putting points for ahead of points against and head to head then points for after the configured criterion. The steps after that and the coin flip are unobserved. The published orderings are that sequence with different first criteria. Resolves C-06. |
| SCHD-C05 | observed | SRC-HC-360036952471, SRC-HC-47190901074708, SRC-OBS-SEEDING-20261217, SRC-OBS-FINISHEDBRACKETS-20261206 | H2H validity rule and per-seed restart. Each seen deciding an order in test leagues with the tiebreaker written, and in one finished season. |
| SCHD-C06 | observed | SRC-HC-360036952471, SRC-OBS-SEEDING-20261017, SRC-OBS-SEEDING-20261217 | Points Against as a strength-of-schedule proxy; most wins the tie. Seen as the configured criterion in two test leagues. |
| SCHD-C07 | observed | SRC-HC-360000095931, SRC-OBS-WAIVERS-20261014, SRC-OBS-WAIVERWEEK-20261020 | Standings, seeding and waiver order update at the nightly run, between 3 a.m. and about 4:15 a.m. ET. |
| SCHD-C08 | documented | SRC-HC-115003883552, SRC-HC-360004507992 | Consolation bracket scope and placings. |
| SCHD-C09 | documented | SRC-HC-360012409752 | Schedule and playoff setting lock points. |
| SCHD-C10 | documented | SRC-HC-115003850751, SRC-HC-115003914792 | Home-field advantage is an LM setting. |
| SCHD-C11 | documented | SRC-HC-115003914792 | LM may edit matchups and assign byes at any time. |
| SCHD-C12 | documented | SRC-HC-115003870271, SRC-OBS-CLIENTTIEBREAK-20261017 | Regular-season tie options; no retroactive application. The article names bench and QB, RB or WR points; the settings page offers any slot, a stat, and the higher seed. |
| SCHD-C13 | documented | SRC-HC-360000065991, SRC-HC-115003883312, SRC-HC-360004507992 | Fourteen fixed Standard regular-season weeks. |
| SCHD-C14 | documented | SRC-HC-115003883612, SRC-HC-115003870091 | A multi-week playoff round scores cumulatively across its weeks. |
| SCHD-C15 | documented | SRC-HC-115003870091 | LM-configurable playoff round length. |
| SCHD-C16 | observed | SRC-HC-360000065991, SRC-HC-115003883552, SRC-OBS-DEFAULTS-20260901 | Playoffs begin the week after the regular season, so neither published week is a constant. Resolves C-07. |
| SCHD-C17 | documented | SRC-HC-360004507992 | Standard-league four-team championship bracket and pairing. |
| SCHD-C18 | documented | SRC-HC-360036952471, SRC-HC-47190901074708, SRC-OBS-CLIENTTIEBREAK-20261017 | LM authority over advancement and the first tiebreaker. The articles say the LM may reorder the sequence; the settings page offers one choice, the first criterion. |
| SCHD-C19 | observed | SRC-HC-115003870091, SRC-HC-360004507992, SRC-OBS-PLAYOFFTIE-20261222 | Higher seed advances on a playoff tie. Seen in two semifinals of an LM league with no playoff tie rule set, the higher seed at home in both. The Standard league and the manual advance under a custom rule are unobserved. |
| SCHD-C20 | documented | SRC-HC-115003883612 | Two-week playoff projection is the sum of both weeks. |
| SCHD-C21 | documented | SRC-HC-360012409752 | Late playoff-setting changes truncate or add all-bye weeks. |
| SCHD-C22 | observed | SRC-HC-115003883552, SRC-OBS-BRACKET-20261206, SRC-OBS-FINISHEDBRACKETS-20261206 | Byes assigned from the highest seed number downward. Seeds 1 and 2 had the byes in every six-team field read, projected or finished. |
| SCHD-C23 | documented | SRC-HC-360036952471, SRC-HC-115003870091 | Bench-points tiebreaker limited to grandfathered leagues. |
| SCHD-C24 | documented | SRC-HC-115003870271 | Automatic home and away balancing. |
| SCHD-C25 | unresolved | — | Standings treatment of an assigned bye week is unpublished. |
| SCHD-C26 | documented | SRC-HC-47190901074708 | ESPN states that all ESPN Fantasy Football leagues use the H2H Points format. |
| SCHD-C27 | observed | SRC-OBS-DEFAULTS-20260901, SRC-OBS-LEAGUE-20260901 | The primary seeding criterion is a league setting, read rather than assumed. |
| SCHD-C28 | observed | SRC-OBS-DEFAULTS-20260901, SRC-OBS-LEAGUE-20260901 | Playoff round length is carried per round, not once for the bracket. |
| SCHD-C29 | observed | SRC-OBS-DEFAULTS-20260901 | Two of ESPN's six football format templates score weekly all-play, so the scoring type is read rather than assumed. |
| SCHD-C30 | observed | SRC-OBS-BRACKET-20261206, SRC-OBS-CLIENTBRACKET-20261206, SRC-OBS-FINISHEDBRACKETS-20261206 | Each playoff matchup names its tier in `playoffTierType`, and the playoffs page draws one section per tier. Every tier's matchups of a round share its matchup period. |
| SCHD-C31 | observed | SRC-OBS-FINISHEDBRACKETS-20261206, SRC-OBS-BRACKET-20261206, SRC-OBS-CLIENTBRACKET-20261206 | The ladder held in 29 of 31 week-to-week changes across sixteen finished seasons, and the client labels its games by the same rule. The two exceptions are ten-team final weeks of unknown cause. |
| SCHD-C32 | observed | SRC-OBS-FINISHEDBRACKETS-20261206 | In all 13 finished seasons carrying final ranks, each final-week game decided two neighbouring places, and five reversed an earlier meeting between the same two teams. |
| SCHD-C33 | observed | SRC-OBS-FINISHEDBRACKETS-20261206 | All 15 finished six-team fields. Larger fields unobserved. |
| SCHD-C34 | observed | SRC-OBS-BRACKET-20261206, SRC-OBS-FINISHEDBRACKETS-20261206 | An entry with `home` alone, `winner` left `UNDECIDED` after the season, `totalPoints` still scored. |
| SCHD-C35 | documented | SRC-OBS-CLIENTBRACKET-20261206, SRC-OBS-BRACKET-20261206 | Help text on ESPN's settings page. Read `false`, the ladder on, in all six format templates and every league read. |
| SCHD-C36 | unresolved | — | What the teams that miss the playoffs play, and how they are placed, with the Consolation Ladder off. |
| SCHD-C37 | documented | SRC-OBS-CLIENTBRACKET-20261206, SRC-OBS-BRACKET-20261206 | Help text and options on ESPN's settings page. Off in all six format templates; never seen locking a team. |
| SCHD-C38 | observed | SRC-OBS-BRACKET-20261206, SRC-OBS-CLIENTBRACKET-20261206 | Projected first-round entries under the view the playoffs page requests, in four test leagues with decided games. |
