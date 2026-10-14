# Stat corrections, unusual games, and platform availability (MECH-CORR)

## Core mechanics

**A completed week's score is not final when the games end.** Four distinct
things change points after the fact:

| Mechanism | Origin | Window |
| --- | --- | --- |
| Live scoring updates | Data arriving during play | Until the game is final |
| Post-game adjustments | The NFL revising an official statistic | Up to 7 days after the game |
| Post-game corrections | ESPN receiving bad data and fixing it | Usually minutes; up to 7 days |
| LM adjustment | A person, in an LM league | Any time |

Anything derived from a score — a matchup result, standings, playoff seeding —
moves with the correction, automatically and in both box score and standings.

ESPN also states a hard system deadline: **all weekly scoring or stat
corrections made by the system during the season stop at the Saturday following
the week of the game**. The same article gives both that deadline and
a seven-day window, and for a late-week game the seventh day falls after that
Saturday, so the outer bound on a settled score is uncertain by several days
[contradictory].

**Suspended games** have a clean documented rule:

- Resumed **within 7 days** — every statistic from both parts counts in the
  scoring period in which the game *began*, even if the resumption falls in the
  next matchup period.
- Resumed after **8 or more days** — statistics from the resumed portion do not
  count at all.

Critically, the points come from the lineup that was set for the **original**
day, not the lineup at resumption. Nothing a manager does afterwards
affects who scores them.

## Concepts and terminology

A **stat correction** is a change to an official statistic after a game. A
**post-game adjustment** is the NFL revising its own record; a **post-game
correction** is ESPN repairing bad data it received. Only the first kind
appears on ESPN's public stat-corrections page.

## Controlling settings

None govern corrections; they apply to every league. The only human control is
the LM's manual score adjustment, available in LM H2H points leagues
(`MECH-SCOR`).

## Lifecycle and timing

1. Statistics arrive live and are provisional.
2. The game finishes and player points settle for the moment.
3. The NFL or ESPN revises, up to seven days out.
4. The system's in-season correction deadline passes on the Saturday following
   the game's week.
5. Standings, seeding, and waiver order update at the nightly run, due at
   3 a.m. ET and landing as late as about 3:50 a.m. ET (`MECH-SCHD`)
   [observed].

Statistics from a resumed suspended game may not appear immediately and land
overnight after the game concludes.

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
documented remedy is for the LM to reverse the manual adjustment.

**Platform unavailability is scheduled, not exceptional.** Fantasy Football may
be inaccessible daily from 4 a.m. to 7 a.m. ET, and on Wednesdays from 4 a.m.
to 10 a.m. ET. Both windows open at 4 a.m. ET, after the nightly
run, which has landed by about 3:50 a.m. ET each time it has been seen
[observed].

## Edge cases

- A correction can arrive after a matchup has been decided and reverse the
  result, since standings update automatically.
- ESPN's public stat-corrections page shows only official NFL corrections;
  corrections to bad data ESPN received never appear there, so its absence from
  that page is not evidence that a score did not change.
- The suspended-game rule is described as consistent with how other stat
  corrections are handled, which is why the seven-day boundary recurs.
