# Waivers and free agency (MECH-WAIV)

## Core mechanics

A league runs exactly one of four player-acquisition systems, and
which one can change in season:

- **Standard Waivers** — unrostered players spend a waiver period on waivers,
  claims resolve by waiver order, and whoever is left becomes a free agent.
- **Free Agent Budget (FAB)** — the same shape, but claims are dollar offers
  against a season budget instead of a priority list.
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

**A waiver run happens every night**, scheduled for 3:00 a.m. ET. A waiting player's clearing time and a pending claim's
processing time both show that scheduled time. The run itself processes by
about 4:15 a.m. ET and decides every claim at the same moment. A player on waivers clears at the first run whose
scheduled 3:00 a.m. is at least a full waiver period after he was dropped, and
every claim on him is settled at that run. A player dropped by a run counts
from that run's scheduled 3:00 a.m..

**A game that has started freezes its players.** A rostered player's team
cannot drop him for the rest of the week, and an unrostered one, free agents
included, is held on waivers until the Wednesday run after the next week opens.

**How one run settles claims.** The team highest in the order that still has a
claim on an available player gets its highest-priority one. If that claim
succeeds, the team drops to last at once, before any team's next claim, and
the step repeats until no claim is left. Rank 1 claims first. So a team that
wins its first claim competes for its second from last place, behind every
team still waiting. A claim on a player another team already took fails and
costs its team nothing, and a team's place changes only when it wins. This holds under both waiver-order settings, and the
demotion stands after the run and into the rest of the week. The weekly-reset setting rebuilds the order at 3:00 a.m.
ET as each new fantasy week opens, so a win costs position only for the rest of
that week's runs; under move-to-last nothing rebuilds it.

**Under a budget, a bid is private until its run.** Before the run the
transaction history, pending transactions, team and player reads show each team
its own pending bids and their amounts and no other team's, the LM's included.
After it every team reads every bid's result with its amount, losing bids too,
so what rivals bid can be read once each run is over. Only winning bids were
charged, and a bid under the league's minimum is refused when it is filed.

Once a run completes, everyone unclaimed becomes a free agent on a
first-come, first-served basis **under Standard Waivers and FAB**. In season the run that opens a new week is the exception: it puts
every unrostered player, free agents included, on waivers until the next
night's run. Under FAB (Continuous) that step does not exist: unclaimed players
stay on waivers and must be bid for again.

A claim can fail for reasons that have nothing to do with priority: a roster
gap that closed, a position limit, an ineligible player parked in an IR slot,
or a pending trade already holding the slot. A claim that would
leave a position over its limit is refused when it is filed, unless it drops a
player of that position, and one that was legal then is checked again at the
run. A failed claim leaves a
blank entry in recent activity rather than an explanation. While an
ineligible player is already parked in an IR slot, a claim is refused when it
is filed; one filed before he became ineligible still
processes (`MECH-IRIL`).

**Where an acquired player lands is ESPN's choice.** An add or a claim puts its
player in a starting slot his team has open and he can fill, even when it asks
for the bench, and on the bench where none is open. It never puts him in an
IR/IL slot, whatever slot it asks for, so it needs an open spot on the active
roster, or a drop, both when it is filed and when it processes.

**A quick drop skips waivers.** A player dropped within 24 hours of being
picked up, as a free agent or by a waiver claim, goes straight to free agency
instead of waivers, where anyone can add him at once.

## Concepts and terminology

**Waivers** are the queue an unrostered player sits in before anyone may take
them. **Waiver period** is how long they sit there. **Waiver order**
(standard) or **Free Agent Budget tiebreaker** (FAB) is the ranked list that
decides contested claims. A **claim** is a request submitted against
a player on waivers; an **add** is an immediate acquisition of a free agent.

"Salary Cap" and "Free Agent Budget" both name the bidding system.

## Controlling settings

| Setting | What it decides | Who may change it, and when |
| --- | --- | --- |
| Player Acquisition System | Which of the four systems above | LM, any time in season |
| Waiver Period | Days a player stays on waivers. LM options are No Waivers, 1 Day (default), and 2 Days | LM, any time in season |
| Waiver Order | Whether the order is also rebuilt each week from the reverse of the playoff seeding, or changes only as successful claimants move to last | LM, any time in season |
| Season Signing Limit | Cap on acquisitions across the season | LM, any time in season |
| Matchup Signing Limit | Cap on acquisitions within one matchup period | LM, any time in season |
| Observe ESPN's Undroppable Player List | Whether ESPN's undroppable list is enforced | LM, any time in season |
| Lock Transactions for Eliminated Teams During Playoffs | Whether teams out of contention may add and drop in the playoff weeks, and, under Lock Teams Not Eligible for, the place a team must still be eligible for to stay free | LM; when it locks is unpublished |

Players acquired by trade do not count against signing limits.

"No Waivers" is offered twice, as an acquisition system and as a Waiver
Period; read both from the league.

## Lifecycle and timing

1. A player becomes unrostered — undrafted, dropped, or released by the system.
2. Under a waiver system they go on waivers; under No Waivers they are
   immediately a free agent.
3. Teams submit claims during the waiver period. A team may hold several
   pending claims, reorder them, or cancel one; cancelling is immediate and
   cannot be undone.
4. At the first nightly run at least a full waiver period after the player
   went to waivers, claims on him resolve. The player's clearing time names
   that run.
5. Claims are taken one at a time from the front of the order, and each winning
   team drops to the bottom of the order before the next claim is taken.
6. Everyone unclaimed becomes a free agent — except under FAB (Continuous),
   where they return to waivers.

**Waiver order at its start.** After a snake draft the order is the inverse of
the draft order — last drafting team holds first priority. After a salary-cap
draft the team with the most unspent budget holds first priority, and a tie
goes to whichever team completed its roster first.

**Weekly reset**, where the league uses it, rebuilds the order at 3:00 a.m. ET
as each new fantasy week opens, which in a normal NFL week is Tuesday, from
standings that include the week's last game. The order is the playoff seeding
reversed, tiebreaks included, so the team seeded last claims first. Wins earlier in the week stop counting against a team at
that point.

**The week's first night.** In season, the run that opens a new week puts
every unrostered player on waivers until the next night's run, free agents
included, so nobody can be added outright between them.

**Quick recycling is blocked.** A player dropped less than 24 hours after he
was picked up, as a free agent or by a waiver claim, goes straight to free
agency rather than back to waivers, whether or not a day boundary has passed in
between. A player dropped by waiver processing itself
returns to waivers normally. After any drop, the player's status in
the player pool is the fact.

## Legality and enforcement

The platform refuses a claim that would break a roster rule; it does not warn
and proceed. Enforced at processing time: maximum roster size, position limits,
IR-slot eligibility, and roster space already committed to a pending trade. Maximum roster size is checked when a claim is filed as well: one
with no drop from a full roster is refused at once, whichever slot it names.
Two claims against one open spot are both accepted, and at the run the second
fails once the first has taken the spot.

Position limits apply to a player's **primary** position — the first listed —
regardless of which slot the acquiring team intends. A
player in an IR slot is not counted, and only a drop at the position in the
same move clears a limit, for a free-agent add as for a claim.

The Undroppable Players List blocks drops of listed players in all Standard
leagues. ESPN puts players on it before the season on star potential, does not
remove a player merely because they are injured, and an LM league may switch
enforcement off. It is short, between 8 and 19 players in each
season since 2022, and ESPN adds players to it and removes them during the
season.

With Lock Transactions for Eliminated Teams During Playoffs on, a team that
missed the playoffs or has been knocked out of them, and is no longer eligible
for the place the league chose, can neither add nor drop during the playoff
weeks. ESPN switches the lock on at the deepest place it offers, fifth with six
playoff teams, and every team is free again once the season is over.

Cycling players through free agency to deny them to other teams is a conduct
violation, not a mechanical one; see `MECH-COND`.

## Interactions

- **IR/IL slots.** An ineligible player occupying an IR/IL slot blocks *all*
  acquisitions until the slot is cleared, a new claim included, which is
  refused when filed, and an add or a claim that drops him in the same
  transaction. See `MECH-IRIL` for what counts as
  ineligible and for the timing traps around a claim in flight.
- **Trades.** A pending imbalanced trade reserves roster space, and a claim
  that would then exceed maximum roster size is rejected.
- **FAB (Continuous) removes game-time management.** With every unrostered
  player permanently on waivers, no manager can add a player during games; only
  the LM can move a player onto a roster through LM Tools.
- **Transaction counter.** In-season acquisitions, drops, and IR moves are
  counted per team, and the LM can adjust the weekly acquisition value.

## Failure behavior

Reasons a claim does not process:

| Cause | Class |
| --- | --- |
| A higher-priority team claimed the same player | Lost on priority |
| A competing offer was higher | Lost on bid |
| The player named for the drop is no longer on the roster | Rule violation |
| An ineligible (healthy) player occupies an IR/IL slot when the claim is filed | Rule violation, refused at filing |
| The add would exceed a position limit | Rule violation, refused at filing; a claim that only became one after it was filed fails at the run as `FAILED_POSITIONLIMIT` |
| A pending imbalanced trade holds the needed roster slot | Rule violation |

Only the first two are competitive outcomes. The rest mean the claim was never
eligible, and they surface as a blank recent-activity entry rather than an error. The Waiver Report and Offers Report carry the per-claim detail;
Recent Activity is not a reliable timeline.

## Edge cases

- The transaction log renders every drop as "dropped *player* to Waivers"
  whatever actually happened, including when the 24-hour rule sent the player
  straight to free agency. The player's availability on the Players page is the
  fact; the log text is not.
- Changing the Waiver Period mid-season grandfathers pending claims; the new
  value governs players moved to waivers afterwards.
- When the Waiver Period is set to No Waivers, a player already on waivers from
  a drop stays there until the following day. When the
  acquisition system is switched to No Waivers instead, every player on waivers
  becomes a free agent at once, and switching back returns each to waivers with
  the clearing time he had.
- The LM can reverse a processed claim, but in salary-cap leagues cannot
  reorder the tiebreaker list afterwards.
- Under the weekly-reset setting, an LM settings change that makes ESPN
  recompute the standings also rebuilds the waiver order at once, mid-week.
- A watch list exists and is purely a private marker; flagging a player has no
  effect on availability or priority.
