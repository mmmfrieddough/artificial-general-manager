# Waivers and free agency (MECH-WAIV)

## Core mechanics

A league runs exactly one of four player-acquisition systems, and it is locked
once the draft starts:

- **Standard Waivers** — unrostered players spend a waiver period on waivers,
  claims resolve by waiver order, and whoever is left becomes a free agent.
- **Free Agent Budget (FAB)** — the same shape, but claims are dollar offers
  against a season budget instead of a priority list. Whether competing offers
  are visible before processing is not documented [unresolved].
- **FAB (Continuous)** — FAB, except that every unrostered player is *always*
  on waivers. Nothing is ever immediately addable.
- **No Waivers** — every unrostered player is a free agent, always.

Two acquisition paths follow from that, and the distinction drives nearly every
decision in this domain:

| | Waiver claim | Free-agent add |
| --- | --- | --- |
| Availability | Not yet; resolves at the next processing run | Immediate |
| Contested? | Yes — by priority or by bid | No — first come, first served |
| Costs waiver priority | Yes, on success | No |
| On-screen control | Yellow "Claim" | Green "Add" |

Processing is nightly and is published as a **window, not an instant**: ESPN's
own articles variously say waivers begin daily between 3:00 and 5:00 a.m. ET,
expire between 3:00 and 5:00 a.m. ET, and process "typically around 3:00 a.m.
ET" [contradictory]. The three describe different events — a start,
an expiry, and an unqualified "around" — so the processing instant is
underdetermined rather than contradicted.

A successful claim sends the claiming team to the bottom of the order. This
holds under every waiver-order setting.

Once a run completes, everyone unclaimed becomes a free agent on a
first-come, first-served basis **under Standard Waivers and FAB**. Under FAB (Continuous) that step does not exist: unclaimed players
stay on waivers and must be bid for again.

A claim can fail for reasons that have nothing to do with priority: a roster
gap that closed, a position limit, an ineligible player parked in an IR slot,
or a pending trade already holding the slot. A failed claim leaves a
blank entry in recent activity rather than an explanation.

## Concepts and terminology

**Waivers** are the queue an unrostered player sits in before anyone may take
them. **Waiver period** is how long they sit there. **Waiver order**
(standard) or **Free Agent Budget tiebreaker** (FAB) is the ranked list that
decides contested claims. A **claim** is a request submitted against
a player on waivers; an **add** is an immediate acquisition of a free agent.

ESPN uses "Salary Cap" and "Free Agent Budget" for the bidding system in
different articles; both name the same acquisition mechanism.

## Controlling settings

| Setting | What it decides | Who may change it, and when |
| --- | --- | --- |
| Player Acquisition System | Which of the four systems above | LM, until the draft starts |
| Waiver Period | Days a player stays on waivers. LM options are No Waivers, 1 Day (default), and 2 Days | LM, any time in season, with a caveat below |
| Waiver Order | Whether the order resets weekly on inverse standings or only moves a successful claimant to last | LM, any time in season |
| Season Signing Limit | Cap on acquisitions across the season | LM, any time in season |
| Matchup Signing Limit | Cap on acquisitions within one matchup period | LM, any time in season |
| Observe ESPN's Undroppable Player List | Whether ESPN's undroppable list is enforced | LM, any time in season |

Players acquired by trade do not count against signing limits.

**Whether waivers can be switched off mid-season is documented both ways.**
"No Waivers" is named as one of the four acquisition systems, which lock at the
start of the draft, and as a value of the Waiver Period setting, which ESPN says
the LM may change at any time during the season
[contradictory]. Read the league's current acquisition system rather
than assuming either answer.

## Lifecycle and timing

1. A player becomes unrostered — undrafted, dropped, or released by the system.
2. Under a waiver system they go on waivers; under No Waivers they are
   immediately a free agent.
3. Teams submit claims during the waiver period. A team may hold several
   pending claims, reorder them, or cancel one; cancelling is immediate and
   cannot be undone.
4. At the next processing run occurring at least a full waiver period after the
   player went to waivers, claims resolve.
5. Winners receive players; each winning team drops to the bottom of the order.
6. Everyone unclaimed becomes a free agent — except under FAB (Continuous),
   where they return to waivers.

**Waiver order at its start.** After a snake draft the order is the inverse of
the draft order — last drafting team holds first priority. After a salary-cap
draft the team with the most unspent budget holds first priority, and a tie
goes to whichever team completed its roster first.

**Weekly reset**, where the league uses it, happens as each new fantasy week
begins, Monday at 12:00 a.m. PT / 3:00 a.m. ET, and reorders on inverse
standings.

**Same-day recycling is blocked.** A player added and released on the same day
stays a free agent rather than returning to waivers. A player dropped by waiver
processing itself returns to waivers normally. ESPN states this rule
twice with two different boundaries — same calendar day in one article, more or
less than 24 hours on a roster in another [contradictory].

## Legality and enforcement

The platform refuses a claim that would break a roster rule; it does not warn
and proceed. Enforced at processing time: maximum roster size, position limits,
IR-slot eligibility, and roster space already committed to a pending trade.

Position limits apply to a player's **primary** position — the first listed —
regardless of which slot the acquiring team intends.

The Undroppable Players List blocks drops of listed players in all Standard
leagues. ESPN sets it before the season on star potential, does not remove a
player merely because they are injured, and an LM league may switch enforcement
off.

Cycling players through free agency to deny them to other teams is a conduct
violation, not a mechanical one; see `MECH-COND`.

## Interactions

- **IR/IL slots.** An ineligible player occupying an IR/IL slot blocks *all*
  acquisitions until the slot is cleared. See `MECH-IRIL` for what counts as
  ineligible and for the timing traps around a claim in flight.
- **Trades.** A pending imbalanced trade reserves roster space, and a claim
  that would then exceed maximum roster size is rejected.
- **FAB (Continuous) removes game-time management.** With every unrostered
  player permanently on waivers, no manager can add a player during games; only
  the LM can move a player onto a roster through LM Tools.
- **Transaction counter.** In-season acquisitions, drops, and IR moves are
  counted per team, and the LM can adjust the weekly acquisition value.

## Failure behavior

Documented reasons a claim does not process:

| Cause | Class |
| --- | --- |
| A higher-priority team claimed the same player | Lost on priority |
| A competing offer was higher | Lost on bid |
| The player named for the drop is no longer on the roster | Rule violation |
| An ineligible (healthy) player occupies an IR/IL slot | Rule violation |
| The add would exceed a position limit | Rule violation |
| A pending imbalanced trade holds the needed roster slot | Rule violation |

Only the first two are competitive outcomes. The rest mean the claim was never
eligible, and they surface as a blank recent-activity entry rather than an error. The Waiver Report and Offers Report carry the per-claim detail;
Recent Activity is explicitly described as an unreliable timeline.

## Edge cases

- The transaction log renders every drop as "dropped *player* to Waivers"
  whatever actually happened, including when the same-day rule sent the player
  straight to free agency. The player's availability on the Players page is the
  fact; the log text is not.
- Changing the Waiver Period mid-season grandfathers pending claims; the new
  value governs players moved to waivers afterwards.
- When a league switches away from waivers, a player already on waivers from a
  drop stays there until the following day.
- The LM can reverse a processed claim, but in salary-cap leagues cannot
  reorder the tiebreaker list afterwards.
- A watch list exists and is purely a private marker; flagging a player has no
  effect on availability or priority.
