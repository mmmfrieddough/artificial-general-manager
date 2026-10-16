---
id: MECH-IRIL
title: Player availability states and injured-reserve mechanics
topics: [availability, injury-status, ir, il, suspended, roster-validity]
applicability: ESPN Fantasy Football; IR/IL slots require league configuration
season: 2026
last_verified: 2026-10-16
evidence:
  - SRC-HC-115003849911
  - SRC-HC-115003860512
  - SRC-HC-115003862972
  - SRC-HC-115003902651
  - SRC-HC-360012409752
  - SRC-HC-360035123032
  - SRC-HC-4409019593108
  - SRC-OBS-RULES-20261016
---

# Player availability states and injured-reserve mechanics

## Core mechanics

ESPN applies a player's designation from the NFL's official injury and inactive
list; managers and League Managers do not set it [IRIL-C01]. The designations
are `IR`, `O` (out), `Q` (questionable), `D` (doubtful), and `SSPD` (suspended)
[IRIL-C02].

A league may carry **IR/IL slots**, which hold an eligible unavailable player
without consuming a bench slot [IRIL-C03]. The slot is a roster-capacity relief
valve, and its rules are unforgiving in one specific way:

**An ineligible player sitting in an IR/IL slot blocks every acquisition the
team attempts** — waiver claims and free-agent adds alike — until the slot is
cleared [IRIL-C04].

Eligibility for the slot is by designation, not by injury severity or by time
elapsed [IRIL-C05]:

| Designation | May occupy an IR/IL slot? |
| --- | --- |
| `IR` | Yes |
| `O` | Yes [IRIL-C15 · observed] |
| `Q` or `D` **after entering the slot** | Yes — the roster stays valid [IRIL-C06] |
| No designation at all | No — the roster becomes invalid [IRIL-C07] |
| `Q`, `D`, or none, moving into the slot | No. The move is refused [IRIL-C17 · observed] |
| `SSPD` | No — suspension is not an IR-eligible state [IRIL-C08] |

The distinction that matters: a player in the slot whose designation is
upgraded to `Q` or `D` may stay there, but a player whose designation
disappears entirely may not.

## Concepts and terminology

**IR** and **IL** are the same slot [IRIL-C09]. **Activate** means moving a
player out of an IR/IL slot onto the active roster, which requires an open
roster spot [IRIL-C10]. An **invalid roster** is one whose IR/IL occupant is no
longer eligible.

## Controlling settings

IR/IL slots are available in all Standard leagues and exist in an LM league
only if the LM added them to the roster settings [IRIL-C11]. The count may be
increased during the season but never decreased [IRIL-C12].

## Lifecycle and timing

1. ESPN receives the league's status report and applies the designation
   [IRIL-C01].
2. The manager may move an eligible player into an IR/IL slot, freeing a roster
   spot.
3. The player's designation may change while he sits there.
4. On losing his designation entirely, the roster becomes invalid and the
   manager must repair it [IRIL-C07].
5. Activation returns the player to the active roster, which requires an open
   slot [IRIL-C10].

## Legality and enforcement

The platform enforces maximum roster size across all of this. Three outcomes
govern a claim submitted while an IR/IL slot is in play [IRIL-C13]:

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
- A designation is an operational status, not a forecast. It does not itself
  change a projection; a week ESPN expects the player to miss
  carries no projection (`MECH-PROJ`).

## Failure behavior

A healthy player left in an IR/IL slot silently disables the team's entire
acquisition capability. Nothing prompts the manager until an acquisition is
attempted, and a claim already pending fails at processing.

## Edge cases

- A locked player cannot be activated by the manager. The LM can use a
  drop-and-re-add path in private leagues on the web, which exposes the player
  to acquisition in between [IRIL-C14].

## Evidence and unknowns

ESPN does not publish how quickly a designation change propagates beyond
"shortly" after it receives the report, so the interval between a real
transaction and its appearance in league state is unestablished
[IRIL-C16 · unresolved]. This matters for any decision timed against a
designation change rather than against observed state.

ESPN's articles disagree on whether `O` qualifies: two admit it and a third
lists only `IR` and `IL`. Moves staged in the test league in week 6 of 2026
settled it, putting an `O` player into the slot and having a `Q`, a `D` and a
designation-free player refused, each "not injured" [IRIL-C15 · observed]
[IRIL-C17 · observed]. That league does not allow healthy players in the slot,
a setting ESPN carries but no article describes, and a league allowing them
was not tried. See `evidence/contradictions.md` C-03.

Reserve-return eligibility windows and guaranteed return timelines are not
described by any ESPN Fantasy source found, and are not reconstructed here.

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| IRIL-C01 | documented | SRC-HC-115003849911, SRC-HC-115003860512 | ESPN applies designations from the NFL's official list. |
| IRIL-C02 | documented | SRC-HC-115003862972 | The five status abbreviations. |
| IRIL-C03 | documented | SRC-HC-115003860512 | IR/IL slot holds an eligible player off the bench. |
| IRIL-C04 | documented | SRC-HC-360035123032 | Ineligible occupant blocks all acquisitions. |
| IRIL-C05 | documented | SRC-HC-360035123032 | Eligibility is by tag; no day limit applies. |
| IRIL-C06 | documented | SRC-HC-115003849911 | Upgrade to Q or D keeps the roster valid. |
| IRIL-C07 | documented | SRC-HC-115003849911 | Loss of designation invalidates the roster. |
| IRIL-C08 | documented | SRC-HC-115003849911 | Suspended players are not IR eligible. |
| IRIL-C09 | documented | SRC-HC-115003860512 | IR and IL are used interchangeably. |
| IRIL-C10 | documented | SRC-HC-115003860512 | Activation requires an open roster spot. |
| IRIL-C11 | documented | SRC-HC-115003860512, SRC-HC-115003902651 | Standard leagues have the slot; LM leagues must add it. |
| IRIL-C12 | documented | SRC-HC-360012409752 | IR slot count may increase, never decrease, in season. |
| IRIL-C13 | documented | SRC-HC-360035123032 | The three documented claim-plus-IR scenarios. |
| IRIL-C14 | documented | SRC-HC-4409019593108 | LM path for a locked IR player. |
| IRIL-C15 | observed | SRC-HC-115003849911, SRC-HC-115003860512, SRC-HC-360035123032, SRC-OBS-RULES-20261016 | An `O` player may enter the slot. Resolves C-03. |
| IRIL-C16 | unresolved | SRC-HC-115003849911 | Propagation delay for a designation change is unpublished. |
| IRIL-C17 | observed | SRC-OBS-RULES-20261016 | A `Q`, `D` or designation-free player is refused entry to the slot. |
