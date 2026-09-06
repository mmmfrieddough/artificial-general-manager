# Player availability states and injured-reserve mechanics (MECH-IRIL)

## Core mechanics

ESPN applies a player's designation from the NFL's official injury and inactive
list; managers and League Managers do not set it. The designations
are `IR`, `O` (out), `Q` (questionable), `D` (doubtful), and `SSPD` (suspended).

A league may carry **IR/IL slots**, which hold an eligible unavailable player
without consuming a bench slot. The slot is a roster-capacity relief
valve, and its rules are unforgiving in one specific way:

**An ineligible player sitting in an IR/IL slot blocks every acquisition the
team attempts** — waiver claims and free-agent adds alike — until the slot is
cleared.

Eligibility for the slot is by designation, not by injury severity or by time
elapsed:

| Designation | May occupy an IR/IL slot? |
| --- | --- |
| `IR` | Yes |
| `O` | **Disputed** — two articles admit it, one does not [contradictory] |
| `Q` or `D` **after entering the slot** | Yes — the roster stays valid |
| No designation at all | No — the roster becomes invalid |
| `SSPD` | No — suspension is not an IR-eligible state |

The distinction that matters: a player upgraded from `O` to `Q` or `D` may stay
in the slot, but a player whose designation disappears entirely may not.

## Concepts and terminology

**IR** and **IL** name the same slot type in ESPN's articles and are used
interchangeably. **Activate** means moving a player out of an IR/IL
slot onto the active roster, which requires an open roster spot.
An **invalid roster** is one whose IR/IL occupant is no longer eligible.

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
   manager must repair it.
5. Activation returns the player to the active roster, which requires an open
   slot.

## Legality and enforcement

The platform enforces maximum roster size across all of this. Three documented
outcomes govern a claim submitted while an IR/IL slot is in play:

| Situation at claim time | Situation at processing | Outcome |
| --- | --- | --- |
| Healthy player in the IR/IL slot | — | Blocked at submission, with a prompt to clear the slot |
| Eligible player in the slot, open bench spot | Player became healthy in the interval | Claim processes normally |
| Eligible player in the slot, open bench spot | Manager activated the IR/IL player first | Claim **fails** |

The third row is the trap: activating a returning player before a pending claim
processes consumes the roster space the claim needed, and the claim is lost.

## Interactions

- Claim failures caused by IR/IL state appear in `MECH-WAIV`'s failure table and
  produce a blank recent-activity entry rather than an explanation.
- An invalid roster interacts with `MECH-LINE`: repair is the manager's
  obligation, and the platform does not resolve it.
- A designation is an operational status, not a forecast, and ESPN does not
  describe it as modifying a projection (`MECH-PROJ`).

## Failure behavior

A healthy player left in an IR/IL slot silently disables the team's entire
acquisition capability. Nothing prompts the manager until an acquisition is
attempted, and a claim already pending fails at processing.

## Edge cases

- A locked player cannot be activated by the manager. The LM has a documented
  drop-and-re-add path in private leagues on the web, which exposes the player
  to acquisition in between.
- Under the stricter reading of the `O`-eligibility dispute above, an
  `O`-tagged occupant is ineligible, and an ineligible occupant blocks every
  acquisition, [contradictory].
