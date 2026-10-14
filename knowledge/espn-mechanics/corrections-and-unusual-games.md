---
id: MECH-CORR
title: Stat corrections, unusual games, and platform availability
topics: [stat-corrections, suspended-games, maintenance, live-scoring, retroactivity]
applicability: ESPN Fantasy Football, all league types
season: 2026
last_verified: 2026-10-14
evidence:
  - SRC-HC-360000095931
  - SRC-HC-360000099732
  - SRC-HC-360012531592
  - SRC-HC-360012762891
  - SRC-HC-360047750711
  - SRC-HC-47160137571988
  - SRC-OBS-WAIVERS-20261014
---

# Stat corrections, unusual games, and platform availability

## Core mechanics

**A completed week's score is not final when the games end.** Four distinct
things change points after the fact [CORR-C01]:

| Mechanism | Origin | Window |
| --- | --- | --- |
| Live scoring updates | Data arriving during play | Until the game is final |
| Post-game adjustments | The NFL revising an official statistic | Up to 7 days after the game |
| Post-game corrections | ESPN receiving bad data and fixing it | Usually minutes; up to 7 days |
| LM adjustment | A person, in an LM league | Any time |

Anything derived from a score — a matchup result, standings, playoff seeding —
moves with the correction, automatically and in both box score and standings
[CORR-C02].

ESPN also states a hard system deadline: **all weekly scoring or stat
corrections made by the system during the season stop at the Saturday following
the week of the game** [CORR-C03]. The same article gives both that deadline and
a seven-day window, and for a late-week game the seventh day falls after that
Saturday, so the outer bound on a settled score is uncertain by several days
[CORR-C13 · contradictory].

**Suspended games** have a clean documented rule [CORR-C04]:

- Resumed **within 7 days** — every statistic from both parts counts in the
  scoring period in which the game *began*, even if the resumption falls in the
  next matchup period.
- Resumed after **8 or more days** — statistics from the resumed portion do not
  count at all.

Critically, the points come from the lineup that was set for the **original**
day, not the lineup at resumption [CORR-C05]. Nothing a manager does afterwards
affects who scores them.

## Concepts and terminology

A **stat correction** is a change to an official statistic after a game. A
**post-game adjustment** is the NFL revising its own record; a **post-game
correction** is ESPN repairing bad data it received. Only the first kind
appears on ESPN's public stat-corrections page [CORR-C06].

## Controlling settings

None govern corrections; they apply to every league. The only human control is
the LM's manual score adjustment, available in LM H2H points leagues
(`MECH-SCOR`) [CORR-C07].

## Lifecycle and timing

1. Statistics arrive live and are provisional [CORR-C08].
2. The game finishes and player points settle for the moment.
3. The NFL or ESPN revises, up to seven days out.
4. The system's in-season correction deadline passes on the Saturday following
   the game's week [CORR-C03].
5. Standings, seeding, and waiver order update at the nightly run, due at
   3 a.m. ET and landing as late as about 3:50 a.m. ET (`MECH-SCHD`)
   [CORR-C09 · observed].

Statistics from a resumed suspended game may not appear immediately and land
overnight after the game concludes [CORR-C10].

## Legality and enforcement

Corrections are applied by the platform without notice or approval. There is no
protest mechanism against an official NFL revision.

## Interactions

- A standings movement with no new games played has three possible causes: a
  stat correction, a retroactive scoring-settings change (`MECH-LSET`), or an
  LM adjustment. They are different events and should not be conflated.
- Suspended-game handling interacts with lineup locks (`MECH-LINE`): the
  original lineup binds, so a lock that has already passed cannot be worked
  around by the resumption.

## Failure behavior

**Double credit.** If an LM manually corrects a score before ESPN applies the
same correction automatically, the team receives the adjustment twice. The
documented remedy is for the LM to reverse the manual adjustment [CORR-C11].

**Platform unavailability is scheduled, not exceptional.** Fantasy Football may
be inaccessible daily from 4 a.m. to 7 a.m. ET, and on Wednesdays from 4 a.m.
to 10 a.m. ET [CORR-C12]. Both windows open at 4 a.m. ET, after the nightly
run, which has landed by about 3:50 a.m. ET each time it has been seen
[CORR-C15 · observed].

## Edge cases

- A correction can arrive after a matchup has been decided and reverse the
  result, since standings update automatically [CORR-C02].
- ESPN's public stat-corrections page shows only official NFL corrections;
  corrections to bad data ESPN received never appear there, so its absence from
  that page is not evidence that a score did not change [CORR-C06].
- The suspended-game rule is described as consistent with how other stat
  corrections are handled, which is why the seven-day boundary recurs
  [CORR-C04].

## Evidence and unknowns

The seven-day correction window and the "Saturday following the week of the
game" deadline are both stated in the same article and cannot both bind every
game. A Monday-night game's seventh day falls after the following Saturday, so
one of the two must yield; ESPN does not say which [CORR-C13 · contradictory].
See `evidence/contradictions.md` C-09.

The article carrying both statements was last edited in February 2025 and is
among the older sources in this handbook.

No ESPN Fantasy source found addresses cancelled or relocated games, or a game
never resumed at all — only suspension with resumption [CORR-C14 · unresolved].
Nothing here should be extended to those cases by analogy.

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| CORR-C01 | documented | SRC-HC-360000099732 | The four post-hoc scoring change mechanisms. |
| CORR-C02 | documented | SRC-HC-360000099732 | Corrections propagate to box score and standings automatically. |
| CORR-C03 | documented | SRC-HC-360000099732 | System correction deadline is the Saturday following the game's week. |
| CORR-C04 | documented | SRC-HC-360047750711 | Suspended-game 7-day and 8-or-more-day rules. |
| CORR-C05 | documented | SRC-HC-360047750711 | Points accrue to the original day's lineup. |
| CORR-C06 | documented | SRC-HC-360000099732 | Only official NFL corrections appear on the corrections page. |
| CORR-C07 | documented | SRC-HC-47160137571988 | LM adjustment is limited to LM H2H points leagues. |
| CORR-C08 | documented | SRC-HC-360000099732 | Live statistics are provisional until final. |
| CORR-C09 | observed | SRC-HC-360000095931, SRC-OBS-WAIVERS-20261014 | Update at the nightly run, due 3 a.m. ET and landing by about 3:50. |
| CORR-C10 | documented | SRC-HC-360047750711 | Resumed-game statistics appear overnight. |
| CORR-C11 | documented | SRC-HC-360000099732 | Double-credit hazard and its remedy. |
| CORR-C12 | documented | SRC-HC-360012762891 | Daily and Wednesday maintenance windows. |
| CORR-C13 | contradictory | SRC-HC-360000099732 | Seven-day window versus the Saturday deadline. |
| CORR-C14 | unresolved | — | Cancelled, relocated, and never-resumed games are unaddressed. |
| CORR-C15 | observed | SRC-HC-360012762891, SRC-HC-360012531592, SRC-OBS-WAIVERS-20261014 | The maintenance windows open at 4 a.m. ET; the nightly run has landed before then each time it was seen. |
