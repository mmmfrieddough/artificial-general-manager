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
  listed — whatever slot the manager has in mind.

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

**The kicker slot is missing from ESPN's catalog, and only from it.** `K`
appears in ESPN's abbreviation list and carries a full scoring group, and a
kicker is among the nine Standard starting slots, but neither slot article
states its admissibility rule or its maximum. It is an ordinary starting slot:
it admits the kicker position and nothing else, and it takes a starter count
like any other [observed].

A league using individual quarterbacks cannot also use TQB. A Team QB may only
occupy the TQB slot and never the OP utility slot, while individual
quarterbacks may fill both QB and OP.

Position eligibility comes from the NFL, ESPN may override it, and the
**League Manager cannot change it**. Once the season begins a
player's primary position is fixed, but ESPN may grant additional eligibility
during the season.

## Concepts and terminology

A **starter** occupies an active slot and scores for the team; a player on the
**bench** does not. **Max on roster** caps how many players a slot may hold in
total, distinct from how many start.

## Controlling settings

The LM chooses the slots in use, the number of starters at each, and the
maximum roster count for each. Roster slot composition locks at the
draft; positional limits and game-start limits never lock, and changing a limit
affects previous scoring accordingly. Bench and IR slot counts may
be increased in season but never decreased.

The default Standard-league roster is sixteen players: nine starting slots and
seven bench slots.

## Lifecycle and timing

Slot composition is set before the draft and is fixed for the season. ESPN
documents adding eligibility during a season and never removing it, but does
not say removal cannot happen [unresolved]. The LM cannot change
eligibility either way.

## Legality and enforcement

The platform rejects a lineup or transaction that violates slot eligibility or
a position limit; it does not accept and flag it. A move into an ineligible
slot returns an error, and an acquisition that would exceed a
position limit requires dropping a player of that primary position first.

## Interactions

- Acquisitions blocked by position limits are in `MECH-WAIV`; the same primary
  position rule governs trades, and a trade that would breach a limit requires
  a drop first.
- IR and IL slots are roster slots with their own eligibility rule; see
  `MECH-IRIL`.
- Lineup movement between slots is `MECH-LINE`.

## Failure behavior

An oversized league can exhaust a position: ESPN's own warning is that an
18-team league starting two quarterbacks needs 36 starting NFL quarterbacks and
only 32 NFL teams exist. High per-slot maximums in a large league likewise let
teams hoard a position out of free agency. These are configuration
consequences the platform permits rather than prevents.

## Edge cases

- ESPN's only worked case of a two-way player, a wide receiver who is also a
  cornerback, is placed in his primary slot when drafted and elsewhere only once
  those slots are full.
- That same player accrues statistics on both sides of the ball. With IDP
  scoring he scores from both whatever slot he occupies. Without it he scores
  from offensive plays only, **except** where a defensive or special-teams
  statistic falls into the league's Miscellaneous categories, which counts
  toward his total without appearing in the box score's itemized breakdown.
- Fullbacks are running backs for slot purposes.
