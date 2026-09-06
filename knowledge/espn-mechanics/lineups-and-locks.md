---
id: MECH-LINE
title: Lineups, lock times, and roster moves
topics: [lineups, locks, kickoff, roster-moves, game-start-limits]
applicability: ESPN Fantasy Football; the lock setting is LM-configurable
season: 2026
last_verified: 2026-09-06
evidence:
  - SRC-HC-115003847311
  - SRC-HC-115003938712
  - SRC-HC-360012409752
  - SRC-HC-4409019593108
---

# Lineups, lock times, and roster moves

## Core mechanics

A manager may move a player between the active lineup and the bench up until
that player's NFL game is scheduled to begin, in the scoring period concerned
[LINE-C01]. Once the game starts, the player is **locked** and neither he nor
the points he has already produced can be moved.

Which lock rule applies is a league setting with two values [LINE-C02]:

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

**The lock is scheduled-kickoff based, not actual-kickoff based.** ESPN's rule
is stated against the time the player's team is *scheduled* to begin its game
[LINE-C01].

## Concepts and terminology

**Active lineup** is the set of filled starting slots; **bench** is everything
else that is not in an IR or IL slot. A **roster move** here means changing
which slot a rostered player occupies, distinct from an acquisition or a drop.

**Game start limits** is a roster setting listed beside positional limits, and
it never locks [LINE-C04]. What it caps is never defined: no article states the
rule behind the name [LINE-C11 · unresolved].

## Controlling settings

| Setting | Values | Lock point |
| --- | --- | --- |
| Roster Locktime | Individually at gametime, or at the week's first game | Locks at the draft [LINE-C05] |
| Lineup Changes | Governs when lineup changes are permitted | Locks at the draft [LINE-C05] |
| Game Start Limits | Named but never defined [LINE-C11 · unresolved] | Never locks [LINE-C04] |

When the lock time stops being editable is documented two ways: the
settings-lock table puts Roster Locktime at the draft, and the lock-times
article says the LM may change it "up until one hour prior to the draft"
[LINE-C06 · contradictory]. Either way it is fixed once the draft begins.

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

A player already locked cannot be moved by the manager at all. The LM has a
documented workaround for one case — activating a locked player out of an IR
slot — which is performed as a drop followed by an immediate re-add through LM
Tools, web only [LINE-C07]. That workaround exposes the player to acquisition
in the interval between the two steps.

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
the editing deadline for the lock time itself — see `evidence/contradictions.md`
C-12 — and the lock-time article is the older statement of the pair.

Two questions are not addressed by any source found: whether a game whose
scheduled kickoff passes while the game itself is delayed locks its players at
the scheduled time or the actual one, and how the lock behaves for a game moved
to a different day after lineups were set [LINE-C10 · unresolved]. `MECH-CORR`
records what ESPN does say about suspended and resumed games, which is about
scoring rather than about locking.

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| LINE-C01 | documented | SRC-HC-115003847311 | Moves allowed until the player's team is scheduled to begin its game. |
| LINE-C02 | documented | SRC-HC-115003938712 | Two lock-time options and their effects. |
| LINE-C03 | documented | SRC-HC-115003847311 | Swap requirement and slot-eligibility error. |
| LINE-C04 | documented | SRC-HC-360012409752 | Game start limits exist and never lock. |
| LINE-C05 | documented | SRC-HC-360012409752 | Roster locktime and lineup changes lock at the draft. |
| LINE-C06 | contradictory | SRC-HC-115003938712, SRC-HC-360012409752 | One hour before the draft, versus a settings-lock table row placing Roster Locktime at the draft. See C-12. |
| LINE-C07 | documented | SRC-HC-4409019593108 | LM drop-and-re-add path for a locked IR player; private leagues, web only. |
| LINE-C08 | documented | SRC-HC-115003847311 | Quick Lineup is app-only and ranking-driven. |
| LINE-C09 | documented | SRC-HC-115003847311 | Empty-slot moves vacate rather than swap; changes save automatically. |
| LINE-C10 | unresolved | — | Lock behavior for delayed or rescheduled kickoffs is not published. |
| LINE-C11 | unresolved | SRC-HC-360012409752 | The settings table names Game Start Limits; no article says what it caps. |
