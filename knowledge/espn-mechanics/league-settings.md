---
id: MECH-LSET
title: League settings and their lock schedule
topics: [settings, lock-times, lm-tools, configuration, retroactivity]
applicability: ESPN Fantasy Football; the lock schedule applies to LM leagues
season: 2026
last_verified: 2026-10-16
evidence:
  - SRC-HC-115003862932
  - SRC-HC-115003873831
  - SRC-HC-115003914792
  - SRC-HC-115003914992
  - SRC-HC-360000041232
  - SRC-HC-360000072252
  - SRC-HC-360000140951
  - SRC-HC-360012409752
  - SRC-OBS-RULES-20261016
---

# League settings and their lock schedule

## Core mechanics

An LM league's settings are not uniformly editable. Each one carries a lock
point, and once passed, **nobody** can change it — the League Manager included
[LSET-C01]:

| Lock point | Meaning |
| --- | --- |
| League Setup | Fixed once league settings are confirmed |
| Your Draft | Editable only until the draft begins |
| Season Start | Editable only before the season starts |
| Playoff Start | Editable only before the playoffs begin (H2H only) |
| End of Season | Editable throughout the season |
| Never Locks | Changeable at any time in the season |

The draft is the dominant boundary. Scoring type, team count, roster slots,
player universe, division settings, keeper rules for the current season, and
every draft setting all lock when the draft starts [LSET-C02]. The lock time
for lineup and roster moves and the player acquisition system do not: both can
still change in season [LSET-C14 · observed].

What never locks is equally consequential, because it means these can change
under a running season: scoring categories and point values, positional and
game-start limits, the undroppable-list setting, public visibility, acquisition
limits, waiver period, waiver order, trade limit, trade deadline, trade review
period, veto threshold, team names and managers, and next season's keeper
settings [LSET-C03].

**Two never-locking settings apply retroactively.** Changing scoring categories
or point values recomputes every prior result in the season, and changing
positional or game-start limits affects previous scoring accordingly
[LSET-C04]. A league's history is therefore not immutable, and a standings
change with no new games played is a legitimate outcome rather than a fault.

A cached settings value can therefore be stale by design rather than merely by
lag.

## Concepts and terminology

**LM Tools** is the commissioner console; nearly every setting change routes
through it, and much of it is web-only [LSET-C09]. **League Settings** is the
read view every manager can see.

## Controlling settings

Setting categories and where they are edited [LSET-C05]:

| Category | Contains |
| --- | --- |
| Basic | League name, scoring type, number of teams |
| Roster | Roster slots, starters per slot, maximum per slot, positional limits, game-start limits |
| Scoring | Every stat category and its point value |
| League rules | Player universe, undroppable list, public visibility, lineup changes, roster lock time, acquisition system, acquisition limits, waiver period, trade rules |
| Divisions and teams | Division count and membership, team names and managers |
| Schedule and playoffs | Regular-season length, matchup length, tiebreakers, home-field advantage, playoff bracket and seeding |
| Keepers | Current-season and next-season keeper rules |
| Draft | Type, date, order, seconds per pick, pick trading, reset |

Roster slot counts have an asymmetric rule: the number of bench and IR slots
may be **increased** during the season but never **decreased** [LSET-C06].

## Lifecycle and timing

1. **Creation** — basic settings are chosen; in a Standard league they are
   final once submitted, and a later change takes a league vote through League
   Referenda [LSET-C13].
2. **Preseason** — everything in the LM's control is editable, and edits to
   draft settings email every manager in the league [LSET-C10].
3. **Draft start** — the largest group of settings locks permanently.
4. **Season start**, then **playoff start** — two further, smaller locks.
5. **In season** — the never-locking set stays live, some of it retroactive.

## Legality and enforcement

Lock points are enforced by the platform, not by convention: a locked setting
cannot be edited by anyone, the LM included [LSET-C01]. This is one of the few
places where the LM's authority is bounded mechanically rather than socially.

## Interactions

- Acquisition and waiver settings are detailed in `MECH-WAIV`; trade settings in
  `MECH-TRAD`; roster slot semantics in `MECH-ROST`; schedule and playoff
  settings in `MECH-SCHD`; keeper rules in `MECH-DRFT`.
- The retroactive scoring rule interacts with `MECH-CORR`: a standings movement
  may come from a stat correction or from a settings change, and the two are
  different events with different implications.

## Failure behavior

Adding playoff teams or weeks when the schedule cannot absorb them drops
matchups from the end of the regular season; adding regular-season weeks
appends matchups in which all teams are on bye, and repairing those is the LM's
responsibility [LSET-C07]. A schedule reset cannot be undone
[LSET-C08].

## Edge cases

- Changing the player universe resets every saved draft list [LSET-C11].
- The undroppable-list setting can be toggled off, a drop performed, and the
  setting toggled back on; this is supported [LSET-C12].
- Many LM controls exist only on the web, not in the app [LSET-C09].

## Evidence and unknowns

The lock table is transcribed from ESPN's own settings-lock article. Two rows
in that source read "Your Draft" under a "Number of teams in league" heading
whose lock column elsewhere reads "Draft"; the two are treated as the same lock
point here, since ESPN's legend defines only one draft-related value.

That article also puts lineup changes, roster lock time and the player
acquisition system at the draft. In week 6 of 2026 the test league's
commissioner changed the lock time and the acquisition system and both took,
while a scoring-type and a roster-slot change were refused because the league
had drafted [LSET-C14 · observed]. That the Lineup Changes and Roster Locktime
rows are the two lock-type fields ESPN accepts only together is read from their
names. Whether ESPN's settings page offers either change after the draft was
not checked. See `evidence/contradictions.md` C-10 and C-12.

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| LSET-C01 | documented | SRC-HC-360012409752 | Lock points bind the LM too. |
| LSET-C02 | documented | SRC-HC-360012409752 | Settings locking at the draft, less the lock-time rows and the acquisition system, which LSET-C14 found do not. |
| LSET-C03 | documented | SRC-HC-360012409752 | Settings that never lock. |
| LSET-C04 | documented | SRC-HC-360012409752, SRC-HC-115003873831 | Scoring and limit changes apply retroactively. |
| LSET-C05 | documented | SRC-HC-360012409752, SRC-HC-360000041232, SRC-HC-115003914792 | Setting categories and edit paths. |
| LSET-C06 | documented | SRC-HC-360012409752 | Bench and IR slots may increase, never decrease, in season. |
| LSET-C07 | documented | SRC-HC-360012409752 | Schedule truncation and all-bye weeks when playoff settings change. |
| LSET-C08 | documented | SRC-HC-115003914792 | Reset Schedule cannot be reverted. |
| LSET-C09 | documented | SRC-HC-115003873831, SRC-HC-115003914792 | Several LM controls are web-only. |
| LSET-C10 | documented | SRC-HC-360000140951 | Draft-setting edits notify every manager by email. |
| LSET-C11 | documented | SRC-HC-360000072252 | Player-universe change resets draft lists. |
| LSET-C12 | documented | SRC-HC-115003862932 | Temporary undroppable-list toggle is documented. |
| LSET-C13 | documented | SRC-HC-115003914992 | Settings submitted at creation change only by league vote through League Referenda. |
| LSET-C14 | observed | SRC-HC-360012409752, SRC-OBS-RULES-20261016 | The lock time and the acquisition system change after the draft; scoring type and roster slots do not. |
