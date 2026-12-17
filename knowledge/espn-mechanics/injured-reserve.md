---
id: MECH-IRIL
title: Player availability states and injured-reserve mechanics
topics: [availability, injury-status, ir, il, suspended, roster-validity]
applicability: ESPN Fantasy Football; IR/IL slots require league configuration
season: 2026
last_verified: 2026-12-16
evidence:
  - SRC-HC-115003849911
  - SRC-HC-115003860512
  - SRC-HC-115003862972
  - SRC-HC-115003902651
  - SRC-HC-360012409752
  - SRC-HC-360029528571
  - SRC-HC-360035123032
  - SRC-HC-4409019593108
  - SRC-OBS-IRADD-20261216
  - SRC-OBS-IRCLAIM-20261202
  - SRC-OBS-IRHEALTHY-20261123
  - SRC-OBS-IRLOCK-20261101
  - SRC-OBS-IRSWAP-20261124
  - SRC-OBS-POSLIMITS-20261215
  - SRC-OBS-QUICKDROP-20261216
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
team attempts until the slot is cleared** [IRIL-C04]. Free-agent adds are
refused with or without a drop and with or without an open roster spot, and
waiver claims are refused when filed. Trades are
blocked too: the team can neither offer nor accept one, except an offer that
sends that player away [IRIL-C18 · observed]. Lineup moves and drops still
work [IRIL-C18 · observed], and ESPN never clears the slot on its own
[IRIL-C19 · observed]. The way out is to activate him into an open roster spot
[IRIL-C10] or, with no spot open, to move an eligible player into the slot in
the same move [IRIL-C20 · observed]. Clearing the slot has to come first, as a
move of its own: an add or a claim that drops him in the same transaction is
refused like any other [IRIL-C18 · observed].

**Nothing is acquired straight into the slot.** An add or a waiver claim puts
its player on the active roster whatever slot it asks for, so it needs an open
roster spot, or a drop from outside the slot, both when it is filed and when it
processes, even with the slot empty; dropping the slot's occupant frees nothing
for it. The move into the slot is a separate transaction once the player has
arrived. One open spot therefore takes one player per waiver run: to fill the
slot and the spot from the same run, move an eligible player already on the
roster into the slot first [IRIL-C25 · observed]. With the roster full, a
player added in the last 24 hours, or claimed at the most recent waiver run,
can make room for an eligible free agent: dropped, he goes to free agency
rather than waivers, so the free agent can be added and moved into the slot and
the first player added straight back, all within seconds. A player received in
a trade after more than a day on another roster cannot, since he goes to
waivers [IRIL-C26 · observed].

Eligibility for the slot is by designation, not by injury severity or by time
elapsed [IRIL-C05]:

| Designation | May move into the slot? | May stay in the slot? |
| --- | --- | --- |
| `IR` | Yes | Yes |
| `O` | Yes [IRIL-C15 · observed] | Yes |
| `Q` or `D` | No [IRIL-C17 · observed] | Yes. The roster stays valid [IRIL-C06] |
| No designation at all | No [IRIL-C17 · observed] | No. The roster becomes invalid [IRIL-C07] |
| `SSPD` | No | No. Suspension is not an IR-eligible state [IRIL-C08] |

The distinction that matters: a player in the slot whose designation is
upgraded to `Q` or `D` may stay there, but a player whose designation
disappears entirely may not.

## Concepts and terminology

**IR** and **IL** are the same slot [IRIL-C09]. **Activate** means moving a
player out of an IR/IL slot onto the active roster, which requires an open
roster spot [IRIL-C10] unless an eligible player takes his place in the slot in
the same move [IRIL-C20 · observed]. An **invalid roster** is one whose IR/IL
occupant is no longer eligible.

ESPN manages the slot from the IR/IL button on the team page, which lists the
players eligible to move in and, where every slot is full, has the manager
activate one to make the change [IRIL-C21].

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
   manager must repair it [IRIL-C07]; nothing repairs it for him
   [IRIL-C19 · observed].
5. Activation returns the player to the active roster, which requires an open
   roster spot [IRIL-C10] or an eligible player swapped into the slot in the
   same move [IRIL-C20 · observed].

## Legality and enforcement

The platform enforces maximum roster size across all of this. Three outcomes
govern a claim submitted while an IR/IL slot is in play [IRIL-C13]:

| Situation at claim time | Situation at processing | Outcome |
| --- | --- | --- |
| Healthy player in the IR/IL slot | — | Blocked at submission, with a prompt to clear the slot |
| Eligible player in the slot, open bench spot | Player became healthy in the interval | Claim **processes** [IRIL-C23 · observed] |
| Eligible player in the slot, open bench spot | Manager activated the IR/IL player first | Claim **fails** |

The third row is the trap: activating a returning player before a pending claim
processes consumes the roster space the claim needed, and the claim is lost.

A player in the slot counts toward no position limit. Activating him counts him
at his position again, and is refused where that would leave the position over
its limit; moving an eligible player at a position over its limit into the slot
brings it back within it [IRIL-C24 · observed].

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
acquisitions, and every trade it could make except one sending him away
[IRIL-C18 · observed]. Nothing prompts the manager until one is attempted, and
the refusal says only that no adds are allowed until the ineligible player in
the slot is moved. A claim already filed when the occupant lost his designation
is not affected: the slot is checked when a claim is filed, not when it is
processed [IRIL-C23 · observed].

## Edge cases

- A locked player cannot be moved into the slot [IRIL-C22 · observed], nor
  activated by the manager. The LM can use a drop-and-re-add path to activate
  one in private leagues on the web, which exposes the player to acquisition in
  between [IRIL-C14].
- With the slot full and no open roster spot, moving its occupant out, eligible
  or not, and an eligible player in are each refused alone, and accepted as one
  move [IRIL-C20 · observed].
- A trade sending an ineligible occupant away still needs roster room for
  whoever arrives, since his slot was never counted against the roster limit
  [IRIL-C18 · observed].
- An add the league manager makes to his own team, acting as league manager,
  is not refused for an ineligible occupant [IRIL-C18 · observed].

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
was not tried. Writing that setting on in the test league was accepted but not
stored: it read back unchanged, and a healthy player was still refused the slot.
See `evidence/contradictions.md` C-03.

What an ineligible occupant blocks was staged in the test league in week 11 of
2026, with a player left in the slot after his designation cleared
[IRIL-C18 · observed] [IRIL-C19 · observed]. The refusals were the same in week
12 with him unlocked, and a swap putting an eligible player in his place
repaired the roster [IRIL-C20 · observed]; the team's claim, offer and
acceptance went through seconds after it. The league manager's add was to his
own team; one to another team was not tried. See `evidence/observations.md`
O-22 to O-24.

ESPN's waiver articles disagree on a claim filed while the occupant was
eligible, when he turns healthy before the run: one says it goes through as
normal, the other that a claim will not process while a healthy player is in
the slot. In a test league kept waiting for it over weeks 12 and 13 of 2026, two
claims were decided with players two to five days healthy in their teams' IR
slots, and both executed [IRIL-C23 · observed]. Both were plain claims into an
open roster spot; one with a drop or a budget bid was not tried. See
`evidence/contradictions.md` C-13 and `evidence/observations.md` O-25.

Adds and claims staged in a test league in week 15 of 2026, each naming the IR
slot or the bench, found the named slot ignored and none of them reaching the
slot, a full roster refused or failed with the slot empty, and two claims
against one open spot settled one player whichever named the slot
[IRIL-C25 · observed]. The same run showed the third row of the claim table
above: a claim filed with a spot open failed once activating the slot's
occupant took it. An add and a claim dropping a healthy occupant were refused
on his account [IRIL-C18 · observed]. See `evidence/observations.md` O-37.
The next evening, on two full rosters with the slot empty, a player claimed or
added within the day was dropped, an eligible free agent added and moved into
the slot, and the first player added back, all within seconds
[IRIL-C26 · observed]. See O-38.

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
| IRIL-C13 | documented | SRC-HC-360035123032, SRC-OBS-IRADD-20261216 | The three documented claim-plus-IR scenarios. The third, a claim failing once activation took its spot, was also observed. |
| IRIL-C14 | documented | SRC-HC-4409019593108 | LM path for a locked IR player. |
| IRIL-C15 | observed | SRC-HC-115003849911, SRC-HC-115003860512, SRC-HC-360035123032, SRC-OBS-RULES-20261016 | An `O` player may enter the slot. Resolves C-03. |
| IRIL-C16 | unresolved | SRC-HC-115003849911 | Propagation delay for a designation change is unpublished. |
| IRIL-C17 | observed | SRC-OBS-RULES-20261016 | A `Q`, `D` or designation-free player is refused entry to the slot. |
| IRIL-C18 | observed | SRC-OBS-IRADD-20261216, SRC-OBS-IRHEALTHY-20261123, SRC-OBS-IRSWAP-20261124 | An ineligible occupant blocks adds and claims at any roster count, and the team's trade offers and acceptances except offers sending him away; not lineup moves, drops or the LM's add to his own team. Unlocked, he drew the same refusal for an add, a claim, an offer and an acceptance, and an add and a claim that dropped him drew it too. |
| IRIL-C19 | observed | SRC-OBS-IRHEALTHY-20261123 | A healthy occupant stayed in the slot, and nothing in the team read flags it. |
| IRIL-C20 | observed | SRC-OBS-IRLOCK-20261101, SRC-OBS-IRSWAP-20261124 | With the slot and roster full, a swap is accepted as one move and each half refused alone, whether the player leaving is eligible or healthy. |
| IRIL-C21 | documented | SRC-HC-115003860512 | The slot is managed from the team page's IR/IL button. |
| IRIL-C22 | observed | SRC-OBS-IRLOCK-20261101 | A locked player is refused entry to the slot. |
| IRIL-C23 | observed | SRC-HC-360029528571, SRC-HC-360035123032, SRC-OBS-IRCLAIM-20261202 | A claim filed while the occupant was eligible processed with him healthy in the slot. Resolves C-13. |
| IRIL-C24 | observed | SRC-OBS-POSLIMITS-20261215 | The slot's occupant counts toward no position limit; activation past a limit is refused, and moving a player into the slot brought his position back within it. |
| IRIL-C25 | observed | SRC-OBS-IRADD-20261216 | Adds, a league manager's add and claims naming the slot all landed outside it or were refused or failed for roster size with it empty; lineup and add items cannot share a transaction; two claims against one open spot settled one player. |
| IRIL-C26 | observed | SRC-OBS-QUICKDROP-20261216 | On two full rosters with the slot empty, dropping a player claimed or added within 24 hours, adding an eligible player, moving him into the slot and adding the first back all executed within seconds; a drafted player dropped the same evening, and two players dropped seconds after a trade brought them, went to waivers instead. |
