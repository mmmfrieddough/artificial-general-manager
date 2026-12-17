# Player availability states and injured-reserve mechanics (MECH-IRIL)

## Core mechanics

ESPN applies a player's designation from the NFL's official injury and inactive
list; managers and League Managers do not set it. The designations
are `IR`, `O` (out), `Q` (questionable), `D` (doubtful), and `SSPD` (suspended).

A league may carry **IR/IL slots**, which hold an eligible unavailable player
without consuming a bench slot. The slot is a roster-capacity relief
valve, and its rules are unforgiving in one specific way:

**An ineligible player sitting in an IR/IL slot blocks every acquisition the
team attempts until the slot is cleared**. Free-agent adds are
refused with or without a drop and with or without an open roster spot, and
waiver claims are refused when filed. Trades are
blocked too: the team can neither offer nor accept one, except an offer that
sends that player away. Lineup moves and drops still
work, and ESPN never clears the slot on its own. The way out is to activate him into an open roster spot or, with no spot open, to move an eligible player into the slot in
the same move. Clearing the slot has to come first, as a
move of its own: an add or a claim that drops him in the same transaction is
refused like any other.

**Nothing is acquired straight into the slot.** An add or a waiver claim puts
its player on the active roster whatever slot it asks for, so it needs an open
roster spot, or a drop from outside the slot, both when it is filed and when it
processes, even with the slot empty; dropping the slot's occupant frees nothing
for it. The move into the slot is a separate transaction once the player has
arrived. One open spot therefore takes one player per waiver run: to fill the
slot and the spot from the same run, move an eligible player already on the
roster into the slot first. With the roster full, a
player added in the last 24 hours, or claimed at the most recent waiver run,
can make room for an eligible free agent: dropped, he goes to free agency
rather than waivers, so the free agent can be added and moved into the slot and
the first player added straight back, all within seconds. A player received in
a trade after more than a day on another roster cannot, since he goes to
waivers.

Eligibility for the slot is by designation, not by injury severity or by time
elapsed:

| Designation | May move into the slot? | May stay in the slot? |
| --- | --- | --- |
| `IR` | Yes | Yes |
| `O` | Yes | Yes |
| `Q` or `D` | No | Yes. The roster stays valid |
| No designation at all | No | No. The roster becomes invalid |
| `SSPD` | No | No. Suspension is not an IR-eligible state |

The distinction that matters: a player in the slot whose designation is
upgraded to `Q` or `D` may stay there, but a player whose designation
disappears entirely may not.

## Concepts and terminology

**IR** and **IL** are the same slot. **Activate** means moving a
player out of an IR/IL slot onto the active roster, which requires an open
roster spot unless an eligible player takes his place in the slot in
the same move. An **invalid roster** is one whose IR/IL
occupant is no longer eligible.

ESPN manages the slot from the IR/IL button on the team page, which lists the
players eligible to move in and, where every slot is full, has the manager
activate one to make the change.

## Controlling settings

IR/IL slots are available in all Standard leagues and exist in an LM league
only if the LM added them to the roster settings. The count may be
increased during the season but never decreased.

## Lifecycle and timing

1. ESPN receives the league's status report and applies the designation.
2. The manager may move an eligible player into an IR/IL slot, freeing a roster
   spot.
3. The player's designation may change while he sits there.
4. On losing his designation entirely, the roster becomes invalid and the
   manager must repair it; nothing repairs it for him.
5. Activation returns the player to the active roster, which requires an open
   roster spot or an eligible player swapped into the slot in the
   same move.

## Legality and enforcement

The platform enforces maximum roster size across all of this. Three outcomes
govern a claim submitted while an IR/IL slot is in play:

| Situation at claim time | Situation at processing | Outcome |
| --- | --- | --- |
| Healthy player in the IR/IL slot | — | Blocked at submission, with a prompt to clear the slot |
| Eligible player in the slot, open bench spot | Player became healthy in the interval | Claim **processes** |
| Eligible player in the slot, open bench spot | Manager activated the IR/IL player first | Claim **fails** |

The third row is the trap: activating a returning player before a pending claim
processes consumes the roster space the claim needed, and the claim is lost.

A player in the slot counts toward no position limit. Activating him counts him
at his position again, and is refused where that would leave the position over
its limit; moving an eligible player at a position over its limit into the slot
brings it back within it.

## Interactions

- Claim failures caused by IR/IL state appear in `MECH-WAIV`'s failure table and
  produce a blank recent-activity entry rather than an explanation.
- An invalid roster interacts with `MECH-LINE`: repair is the manager's
  obligation, and the platform does not resolve it.
- A designation is an operational status, not a forecast. It does not itself
  change a projection; a week ESPN expects the player to miss
  carries no projection (`MECH-PROJ`).

## Failure behavior

A healthy player left in an IR/IL slot silently disables the team's
acquisitions, and every trade it could make except one sending him away. Nothing prompts the manager until one is attempted, and
the refusal says only that no adds are allowed until the ineligible player in
the slot is moved. A claim already filed when the occupant lost his designation
is not affected: the slot is checked when a claim is filed, not when it is
processed.

## Edge cases

- A locked player cannot be moved into the slot, nor
  activated by the manager. The LM can use a drop-and-re-add path to activate
  one in private leagues on the web, which exposes the player to acquisition in
  between.
- With the slot full and no open roster spot, moving its occupant out, eligible
  or not, and an eligible player in are each refused alone, and accepted as one
  move.
- A trade sending an ineligible occupant away still needs roster room for
  whoever arrives, since his slot was never counted against the roster limit.
- An add the league manager makes to his own team, acting as league manager,
  is not refused for an ineligible occupant.
