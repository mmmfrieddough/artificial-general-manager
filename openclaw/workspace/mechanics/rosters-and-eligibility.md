# Rosters, slots, position eligibility, and limits (MECH-ROST)

## Core mechanics

A roster is a set of **slots**, not a list of players. Each slot admits a
defined set of positions, and a player may occupy a slot only if eligible for
it.

Two distinct constraints are easy to conflate:

- **Slot eligibility** decides whether a player may be placed in a given slot.
  It follows the player's positions.
- **Position limits** cap how many players of a position a roster may hold at
  all, and they count only the player's **primary** position — the first one
  listed — whatever slot the manager has in mind. A player in an IR
  slot is not counted.

ESPN judges every move on the roster it would leave, at every position. A
League Manager may lower a limit below what a team holds, and the team keeps
its players, but until that position is back within the limit ESPN refuses the
team any move that leaves it over, lineup changes and drops at other positions
included.

Offensive slots and their maximum starter counts:

| Slot | Admits | Max starters |
| --- | --- | --- |
| QB | Quarterbacks | 6 |
| TQB | All quarterbacks of one NFL team, scored together | 4 |
| RB | Running backs, fullbacks included | 8 |
| WR | Wide receivers | 10 |
| TE | Tight ends | 5 |
| RB/WR | RB or WR | 5 |
| WR/TE | WR or TE | 5 |
| FLEX | RB, WR, or TE | no maximum |
| OP | Any offensive slot | 15 |

Defensive and team slots: `DT`, `DE`, `LB`, `CB`, `S` at 5 starters
each; `DB` (CB or S) at 6; `DP` (any defensive slot) at 15; `D/ST` at 4.

`K` admits kickers only and takes a starter count like any other slot.

A league using individual quarterbacks cannot also use TQB. A Team QB may only
occupy the TQB slot and never the OP utility slot, while individual
quarterbacks may fill both QB and OP.

Position eligibility comes from the NFL, ESPN may override it, and the
**League Manager cannot change it**. Once the season begins a
player's primary position is fixed, but ESPN may grant additional eligibility
during the season.

## Concepts and terminology

A **starter** occupies an active slot and scores for the team; a player on the
**bench** does not. **Max on roster** is a position's limit: the most players
of that position the roster may hold, distinct from how many start.

## Controlling settings

The LM chooses the slots in use, the number of starters at each, and the
maximum roster count for each position. Roster slot composition locks at the
draft; positional limits and game-start limits never lock, and changing a limit
affects previous scoring accordingly. Bench and IR slot counts may
be increased in season but never decreased.

The default Standard-league roster is sixteen players: nine starting slots and
seven bench slots. The bench's slot count does not cap it: a
starting slot can be left empty and its player benched instead, so the bench
can hold more players than its slot count, up to the roster's total.

## Lifecycle and timing

Slot composition is set before the draft and is fixed for the season. ESPN
can add eligibility during the season; read a player's current eligibility from
league state rather than relying on an earlier value. The
LM cannot change eligibility either way.

## Legality and enforcement

The platform rejects a lineup or transaction that violates slot eligibility or
a position limit; it does not accept and flag it. A move into an ineligible
slot returns an error. An add, a claim, or a trade that would leave
a position over its limit is refused unless the same move drops a player of
that primary position; a drop at another position does not count. A team over a limit comes back within it only all at
once: by dropping enough players there in one move, since a drop that only
narrows the excess is refused, or by moving an eligible one into an IR slot.

## Interactions

- Acquisitions blocked by position limits are in `MECH-WAIV`. The same rule
  governs trades, where each side is judged on the roster it would be left
  with and a drop at the position may ride in the proposal or the
  acceptance; see `MECH-TRAD`.
- IR and IL slots are roster slots with their own eligibility rule; see
  `MECH-IRIL`.
- Lineup movement between slots is `MECH-LINE`.

## Failure behavior

An oversized league can exhaust a position. For example, an
18-team league starting two quarterbacks needs 36 starting NFL quarterbacks and
only 32 NFL teams exist. High per-slot maximums in a large league likewise let
teams hoard a position out of free agency. These are configuration
consequences the platform permits rather than prevents.

## Edge cases

- A two-way player (for example WR/CB) is placed in his primary slot when
  drafted and elsewhere only once those slots are full.
- That same player accrues statistics on both sides of the ball. With IDP
  scoring he scores from both whatever slot he occupies. Without it he scores
  from offensive plays only, **except** where a defensive or special-teams
  statistic falls into the league's Miscellaneous categories, which counts
  toward his total without appearing in the box score's itemized breakdown.
- Fullbacks are running backs for slot purposes.
