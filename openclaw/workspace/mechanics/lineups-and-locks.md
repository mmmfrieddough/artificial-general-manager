# Lineups, lock times, and roster moves (MECH-LINE)

## Core mechanics

A manager may move a player between the active lineup and the bench up until
that player's NFL game is scheduled to begin, in the scoring period concerned. Once the game starts, the player is **locked** and neither he nor
the points he has already produced can be moved.

Which lock rule applies is a league setting with two values:

| Setting | Effect |
| --- | --- |
| Lock Individually at Scheduled Gametime | Default. Each player locks at his own game's kickoff, so the roster stays partly editable all week |
| Lock at First Game of the Week | Every roster move locks when the week's first game starts, including a Thursday game |

The distinction is decisive for planning: under the default, information
arriving Sunday morning is still actionable for Sunday players; under the
alternative, the entire week's lineup is committed before Thursday kickoff.

Slots must remain legal. Moving a benched player into the lineup requires
moving an active player out, and a move into a slot the player is not eligible
for is refused with an error.

**The lock is scheduled-kickoff based, not actual-kickoff based.** ESPN's rule
is stated against the time the player's team is *scheduled* to begin its game.

## Concepts and terminology

**Active lineup** is the set of filled starting slots; **bench** is everything
else that is not in an IR or IL slot. A **roster move** here means changing
which slot a rostered player occupies, distinct from an acquisition or a drop.

**Game start limits** is a roster setting listed beside positional limits, and
it never locks. What it caps is never defined: no article states the
rule behind the name [unresolved].

## Controlling settings

| Setting | Values | Lock point |
| --- | --- | --- |
| Roster Locktime | Individually at gametime, or at the week's first game | Locks at the draft |
| Lineup Changes | Governs when lineup changes are permitted | Locks at the draft |
| Game Start Limits | Named but never defined [unresolved] | Never locks |

When the lock time stops being editable is documented two ways: the
settings-lock table puts Roster Locktime at the draft, and the lock-times
article says the LM may change it "up until one hour prior to the draft"
[contradictory]. Either way it is fixed once the draft begins.

## Lifecycle and timing

1. A scoring period opens and every slot is editable.
2. Each player locks at his scheduled kickoff, or all players lock at the
   week's first kickoff, per the setting.
3. Statistics accrue for whoever occupied an active slot at lock.
4. The period closes and the next one opens with the roster editable again.

## Legality and enforcement

The platform refuses illegal moves rather than accepting and flagging them. A roster can nonetheless be left **invalid** by an event outside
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
transaction does not occur.

A player already locked cannot be moved by the manager at all. The LM has a
documented workaround for one case — activating a locked player out of an IR
slot — which is performed as a drop followed by an immediate re-add through LM
Tools, web only. That workaround exposes the player to acquisition
in the interval between the two steps.

## Edge cases

- The app offers a "Quick Lineup" action that fills eligible slots with
  available players using player rankings. It is app-only and it uses rankings,
  not the league's projections.
- Placing a player into an empty slot vacates his previous slot rather than
  swapping.
- Lineup changes are saved immediately on selection; there is no separate
  confirmation step for a slot move.
