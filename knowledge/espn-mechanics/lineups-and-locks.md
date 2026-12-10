---
id: MECH-LINE
title: Lineups, lock times, and roster moves
topics: [lineups, locks, kickoff, roster-moves, game-start-limits]
applicability: ESPN Fantasy Football; the lock setting is LM-configurable
season: 2026
last_verified: 2026-12-08
evidence:
  - SRC-HC-115003847311
  - SRC-HC-115003938712
  - SRC-HC-360012409752
  - SRC-HC-4409019593108
  - SRC-OBS-IRLOCK-20261101
  - SRC-OBS-RULES-20261016
  - SRC-OBS-SLOTS-20261202
  - SRC-OBS-GAMESTART-20261208
  - SRC-OBS-WAIVERWEEK-20261020
---

# Lineups, lock times, and roster moves

## Core mechanics

A manager may move a player between the active lineup and the bench up until
that player's NFL game is scheduled to begin, in the scoring period concerned
[LINE-C01]. Once the game starts, the player is **locked** and neither he nor
the points he has already produced can be moved.

Which lock rule applies is a league setting with two values [LINE-C02], and
it can change in season [LINE-C06 · observed]:

| Setting | Effect |
| --- | --- |
| Lock Individually at Scheduled Gametime | Default. Each player locks at his own game's kickoff, so the roster stays partly editable all week |
| Lock at First Game of the Week | Every roster move locks when the week's first game starts, including a Thursday game |

The distinction is decisive for planning: under the default, information
arriving Sunday morning is still actionable for Sunday players; under the
alternative, the entire week's lineup is committed before Thursday kickoff.

Slots must remain legal. Moving a benched player into the lineup requires
moving an active player out, and a move into a slot the player is not eligible
for is refused with an error [LINE-C03].

**Each player locks at his team's scheduled kickoff, not the actual kickoff**
[LINE-C01].

## Concepts and terminology

**Active lineup** is the set of filled starting slots; **bench** is everything
else that is not in an IR or IL slot. A **roster move** here means changing
which slot a rostered player occupies, distinct from an acquisition or a drop.

## Controlling settings

| Setting | Values | Lock point |
| --- | --- | --- |
| Roster Locktime | Individually at gametime, or at the week's first game | Not at the draft; it can change in season [LINE-C06 · observed] |
| Lineup Changes | Governs when lineup changes are permitted | Not at the draft; it can change in season [LINE-C06 · observed] |

## Lifecycle and timing

1. A scoring period opens and every slot is editable.
2. Each player locks at his scheduled kickoff, or all players lock at the
   week's first kickoff, per the setting.
3. Statistics accrue for whoever occupied an active slot at lock.
4. The period closes and the next one opens with the roster editable again.

## Legality and enforcement

The platform refuses illegal moves rather than accepting and flagging them
[LINE-C03]. A roster can nonetheless be left **invalid** by an event outside
the manager's control — most commonly a player in an IR slot whose designation
is removed — and the manager must repair it; see `MECH-IRIL`.

## Interactions

- IR and IL slots are not lineup slots and follow their own rules
  (`MECH-IRIL`).
- Acquisitions can be blocked by roster state at processing time, which
  interacts with lineup legality (`MECH-WAIV`).
- Postponed, suspended, and rescheduled games change which statistics land in
  which period; that is `MECH-CORR`.

## Failure behavior

A move violating a slot rule raises an error naming the problem, and the
transaction does not occur [LINE-C03].

A player already locked cannot be moved by the manager at all, into an IR
slot included [LINE-C13 · observed], and his team cannot drop him for the rest
of the week [LINE-C12 · observed]. The LM has one
workaround: to activate a locked player out of an IR slot, the LM drops him and
immediately re-adds him through LM Tools, web only [LINE-C07]. That workaround
exposes the player to acquisition in the interval between the two steps.

## Edge cases

- The app offers a "Quick Lineup" action that fills eligible slots with
  available players using player rankings. It is app-only and it uses rankings,
  not the league's projections [LINE-C08].
- Placing a player into an empty slot vacates his previous slot rather than
  swapping [LINE-C09].
- Lineup changes are saved immediately on selection; there is no separate
  confirmation step for a slot move [LINE-C09].

## Evidence and unknowns

ESPN's lineup-lock article has not been edited since 2020, while the settings
article carrying the same lock rows was updated in 2026. They disagree about
the editing deadline for the lock time itself, one hour before the draft or the
draft, and both place it before the season. In week 6 of 2026 the test league's
commissioner changed it in a league that had drafted, and the change governed
that week's lineup moves [LINE-C06 · observed]. See
`evidence/contradictions.md` C-12.

Two questions are not addressed by any source found: whether a game whose
scheduled kickoff passes while the game itself is delayed locks its players at
the scheduled time or the actual one, and how the lock behaves for a game moved
to a different day after lineups were set [LINE-C10 · unresolved]. `MECH-CORR`
records what ESPN does say about suspended and resumed games, which is about
scoring rather than about locking.

Game start limits are stored as a stat and a value for each lineup slot, and
ESPN accepts any stat. Once one is set, ESPN counts that stat over the slot's
starters within each matchup, matchups already played included, and flags the
slot with the scoring period its count reached the limit in; with limits of 1,
every slot that recorded the stat was flagged. In a test league's one-week
regular-season matchups, flagged slots lost none of their points, and a limit
of 1 refused no lineup move made before that week's games
[LINE-C11 · observed]. What a reached limit does to the rest of a longer
matchup, such as a two-week playoff round, and whether it refuses a move into
the slot, have not been seen.

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| LINE-C01 | documented | SRC-HC-115003847311 | Moves allowed until the player's team is scheduled to begin its game. |
| LINE-C02 | documented | SRC-HC-115003938712 | Two lock-time options and their effects. |
| LINE-C03 | documented | SRC-HC-115003847311 | Swap requirement and slot-eligibility error. |
| LINE-C04 | documented | SRC-HC-360012409752 | Game start limits exist and never lock. |
| LINE-C05 | documented | SRC-HC-360012409752 | ESPN states roster locktime and lineup changes lock at the draft, which LINE-C06 found they do not. |
| LINE-C06 | observed | SRC-HC-115003938712, SRC-HC-360012409752, SRC-OBS-RULES-20261016 | The lock time changes in season and governs the week's moves. Resolves C-12. |
| LINE-C07 | documented | SRC-HC-4409019593108 | LM drop-and-re-add path for a locked IR player; private leagues, web only. |
| LINE-C08 | documented | SRC-HC-115003847311 | Quick Lineup is app-only and ranking-driven. |
| LINE-C09 | documented | SRC-HC-115003847311 | Empty-slot moves vacate rather than swap; changes save automatically. |
| LINE-C10 | unresolved | — | Lock behavior for delayed or rescheduled kickoffs is not published. |
| LINE-C11 | observed | SRC-HC-360012409752, SRC-OBS-SLOTS-20261202, SRC-OBS-GAMESTART-20261208 | A limit counts its stat over a slot's starters within each matchup and flags the slot; in one-week matchups flagged slots lost no points. |
| LINE-C12 | observed | SRC-OBS-WAIVERWEEK-20261020 | A drop of a player whose game has started, in progress or over, is refused as locked. |
| LINE-C13 | observed | SRC-OBS-IRLOCK-20261101 | A move into an IR slot of a player whose game is over is refused as locked. |
