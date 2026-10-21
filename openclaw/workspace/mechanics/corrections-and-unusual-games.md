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

**Treat a week's scores as subject to change until seven days after its last
game**.

**Suspended games**:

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
4. Treat the week's scores as subject to change until seven days after its last
   game.
5. Standings, seeding, and waiver order update at the nightly run, between
   3 a.m. and about 4:15 a.m. ET (`MECH-SCHD`).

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
remedy is for the LM to reverse the manual adjustment.

**Platform unavailability is scheduled, not exceptional.** Fantasy Football may
be inaccessible daily from 4 a.m. to 7 a.m. ET, and on Wednesdays from 4 a.m.
to 10 a.m. ET. Both windows open at 4 a.m. ET, and the nightly run
that opens a week can still be processing then.

## Edge cases

- A correction can arrive after a matchup has been decided and reverse the
  result, since standings update automatically.
- ESPN's public stat-corrections page shows only official NFL corrections;
  corrections to bad data ESPN received never appear there, so a score can
  change without appearing there.
