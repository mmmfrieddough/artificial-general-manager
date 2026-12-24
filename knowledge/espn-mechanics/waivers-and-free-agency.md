---
id: MECH-WAIV
title: Waivers and free agency
topics: [acquisitions, waivers, free-agency, faab, waiver-order, claims, drops]
applicability: ESPN Fantasy Football, all league types
season: 2026
last_verified: 2026-12-16
evidence:
  - SRC-HC-115003862932
  - SRC-HC-115003863672
  - SRC-HC-360000036711
  - SRC-HC-360000041152
  - SRC-HC-360000041232
  - SRC-HC-360012409752
  - SRC-HC-360012531592
  - SRC-HC-360029528351
  - SRC-HC-360029528571
  - SRC-HC-360035123032
  - SRC-HC-4407164936980
  - SRC-HC-47186990340372
  - SRC-OBS-BIDS-20261205
  - SRC-OBS-CLIENTBRACKET-20261206
  - SRC-OBS-IRADD-20261216
  - SRC-OBS-IRHEALTHY-20261123
  - SRC-OBS-IRSWAP-20261124
  - SRC-OBS-POSLIMITS-20261215
  - SRC-OBS-QUICKDROP-20261216
  - SRC-OBS-RULES-20261016
  - SRC-OBS-WAIVERS-20261014
  - SRC-OBS-WAIVERWEEK-20261020
---

# Waivers and free agency

## Core mechanics

A league runs exactly one of four player-acquisition systems [WAIV-C01], and
which one can change in season [WAIV-C32 · observed]:

- **Standard Waivers** — unrostered players spend a waiver period on waivers,
  claims resolve by waiver order, and whoever is left becomes a free agent.
- **Free Agent Budget (FAB)** — the same shape, but claims are dollar offers
  against a season budget instead of a priority list.
- **FAB (Continuous)** — FAB, except that every unrostered player is *always*
  on waivers. Nothing is ever immediately addable [WAIV-C08].
- **No Waivers** — every unrostered player is a free agent, always [WAIV-C09].

Two acquisition paths follow from that, and the distinction drives nearly every
decision in this domain:

| | Waiver claim | Free-agent add |
| --- | --- | --- |
| Availability | Not yet; resolves at the next processing run | Immediate |
| Contested? | Yes — by priority or by bid | No — first come, first served |
| Costs waiver priority | Yes, on success | No [WAIV-C13] |
| On-screen control | Yellow "Claim" | Green "Add" [WAIV-C21] |

**A waiver run happens every night**, scheduled for 3:00 a.m. ET
[WAIV-C10 · observed]. A waiting player's clearing time and a pending claim's
processing time both show that scheduled time. The run itself processes by
about 4:15 a.m. ET and decides every claim at the same moment
[WAIV-C30 · observed]. A player on waivers clears at the first run whose
scheduled 3:00 a.m. is at least a full waiver period after he was dropped, and
every claim on him is settled at that run. A player dropped by a run counts
from that run's scheduled 3:00 a.m. [WAIV-C06 · observed].

**A game that has started freezes its players.** A rostered player's team
cannot drop him for the rest of the week, and an unrostered one, free agents
included, is held on waivers until the Wednesday run after the next week opens
[WAIV-C37 · observed].

**How one run settles claims.** The team highest in the order that still has a
claim on an available player gets its highest-priority one. If that claim
succeeds, the team drops to last at once, before any team's next claim, and
the step repeats until no claim is left. Rank 1 claims first. So a team that
wins its first claim competes for its second from last place, behind every
team still waiting. A claim on a player another team already took fails and
costs its team nothing, and a team's place changes only when it wins
[WAIV-C29 · observed]. This holds under both waiver-order settings, and the
demotion stands after the run and into the rest of the week
[WAIV-C12 · observed]. The weekly-reset setting rebuilds the order at 3:00 a.m.
ET as each new fantasy week opens, so a win costs position only for the rest of
that week's runs [WAIV-C33 · observed]; under move-to-last nothing rebuilds it
[WAIV-C35].

**Under a budget, a bid is private until its run.** Before the run the
transaction history, pending transactions, team and player reads show each team
its own pending bids and their amounts and no other team's, the LM's included.
After it every team reads every bid's result with its amount, losing bids too,
so what rivals bid can be read once each run is over. Only winning bids were
charged, and a bid under the league's minimum is refused when it is filed
[WAIV-C31 · observed].

Once a run completes, everyone unclaimed becomes a free agent on a
first-come, first-served basis **under Standard Waivers and FAB**
[WAIV-C07]. In season the run that opens a new week is the exception: it puts
every unrostered player, free agents included, on waivers until the next
night's run [WAIV-C34 · observed]. Under FAB (Continuous) that step does not exist: unclaimed players
stay on waivers and must be bid for again [WAIV-C08].

A claim can fail for reasons that have nothing to do with priority: a roster
gap that closed, a position limit, an ineligible player parked in an IR slot,
or a pending trade already holding the slot [WAIV-C16]. A claim that would
leave a position over its limit is refused when it is filed, unless it drops a
player of that position, and one that was legal then is checked again at the
run [WAIV-C41 · observed]. A failed claim leaves a
blank entry in recent activity rather than an explanation [WAIV-C17]. While an
ineligible player is already parked in an IR slot, a claim is refused when it
is filed [WAIV-C39 · observed]; one filed before he became ineligible still
processes (`MECH-IRIL`).

**Where an acquired player lands is ESPN's choice.** An add or a claim puts its
player in a starting slot his team has open and he can fill, even when it asks
for the bench, and on the bench where none is open. It never puts him in an
IR/IL slot, whatever slot it asks for, so it needs an open spot on the active
roster, or a drop, both when it is filed and when it processes
[WAIV-C43 · observed].

**A quick drop skips waivers.** A player dropped within 24 hours of being
picked up, as a free agent or by a waiver claim, goes straight to free agency
instead of waivers, where anyone can add him at once [WAIV-C03 · observed].

## Concepts and terminology

**Waivers** are the queue an unrostered player sits in before anyone may take
them. **Waiver period** is how long they sit there [WAIV-C04]. **Waiver order**
(standard) or **Free Agent Budget tiebreaker** (FAB) is the ranked list that
decides contested claims [WAIV-C11]. A **claim** is a request submitted against
a player on waivers; an **add** is an immediate acquisition of a free agent.

"Salary Cap" and "Free Agent Budget" both name the bidding system [WAIV-C22].

## Controlling settings

| Setting | What it decides | Who may change it, and when |
| --- | --- | --- |
| Player Acquisition System | Which of the four systems above | LM, any time in season [WAIV-C32 · observed] |
| Waiver Period | Days a player stays on waivers. LM options are No Waivers, 1 Day (default), and 2 Days | LM, any time in season [WAIV-C05] |
| Waiver Order | Whether the order is also rebuilt each week from the reverse of the playoff seeding, or changes only as successful claimants move to last | LM, any time in season [WAIV-C35] |
| Season Signing Limit | Cap on acquisitions across the season | LM, any time in season [WAIV-C19] |
| Matchup Signing Limit | Cap on acquisitions within one matchup period | LM, any time in season [WAIV-C19] |
| Observe ESPN's Undroppable Player List | Whether ESPN's undroppable list is enforced | LM, any time in season [WAIV-C18] |
| Lock Transactions for Eliminated Teams During Playoffs | Whether teams out of contention may add and drop in the playoff weeks, and, under Lock Teams Not Eligible for, the place a team must still be eligible for to stay free | LM; when it locks is unpublished [WAIV-C40] |

Players acquired by trade do not count against signing limits [WAIV-C20].

"No Waivers" is offered twice, as an acquisition system and as a Waiver
Period; read both from the league [WAIV-C32 · observed].

## Lifecycle and timing

1. A player becomes unrostered — undrafted, dropped, or released by the system.
2. Under a waiver system they go on waivers; under No Waivers they are
   immediately a free agent [WAIV-C09].
3. Teams submit claims during the waiver period. A team may hold several
   pending claims, reorder them, or cancel one; cancelling is immediate and
   cannot be undone [WAIV-C15].
4. At the first nightly run at least a full waiver period after the player
   went to waivers, claims on him resolve. The player's clearing time names
   that run [WAIV-C06 · observed].
5. Claims are taken one at a time from the front of the order, and each winning
   team drops to the bottom of the order before the next claim is taken
   [WAIV-C29 · observed] [WAIV-C12 · observed].
6. Everyone unclaimed becomes a free agent — except under FAB (Continuous),
   where they return to waivers [WAIV-C07].

**Waiver order at its start.** After a snake draft the order is the inverse of
the draft order — last drafting team holds first priority. After a salary-cap
draft the team with the most unspent budget holds first priority, and a tie
goes to whichever team completed its roster first [WAIV-C11].

**Weekly reset**, where the league uses it, rebuilds the order at 3:00 a.m. ET
as each new fantasy week opens, which in a normal NFL week is Tuesday, from
standings that include the week's last game. The order is the playoff seeding
reversed, tiebreaks included, so the team seeded last claims first
[WAIV-C33 · observed]. Wins earlier in the week stop counting against a team at
that point [WAIV-C35].

**The week's first night.** In season, the run that opens a new week puts
every unrostered player on waivers until the next night's run, free agents
included, so nobody can be added outright between them [WAIV-C34 · observed].

**Quick recycling is blocked.** A player dropped less than 24 hours after he
was picked up, as a free agent or by a waiver claim, goes straight to free
agency rather than back to waivers, whether or not a day boundary has passed in
between [WAIV-C03 · observed]. A player dropped by waiver processing itself
returns to waivers normally [WAIV-C02]. After any drop, the player's status in
the player pool is the fact.

## Legality and enforcement

The platform refuses a claim that would break a roster rule; it does not warn
and proceed. Enforced at processing time: maximum roster size, position limits,
IR-slot eligibility, and roster space already committed to a pending trade
[WAIV-C16]. Maximum roster size is checked when a claim is filed as well: one
with no drop from a full roster is refused at once, whichever slot it names.
Two claims against one open spot are both accepted, and at the run the second
fails once the first has taken the spot [WAIV-C42 · observed].

Position limits apply to a player's **primary** position — the first listed —
regardless of which slot the acquiring team intends [WAIV-C23 · observed]. A
player in an IR slot is not counted, and only a drop at the position in the
same move clears a limit, for a free-agent add as for a claim
[WAIV-C41 · observed].

The Undroppable Players List blocks drops of listed players in all Standard
leagues. ESPN puts players on it before the season on star potential, does not
remove a player merely because they are injured, and an LM league may switch
enforcement off [WAIV-C18]. It is short, between 8 and 19 players in each
season since 2022, and ESPN adds players to it and removes them during the
season [WAIV-C44 · observed].

With Lock Transactions for Eliminated Teams During Playoffs on, a team that
missed the playoffs or has been knocked out of them, and is no longer eligible
for the place the league chose, can neither add nor drop during the playoff
weeks. ESPN switches the lock on at the deepest place it offers, fifth with six
playoff teams, and every team is free again once the season is over
[WAIV-C40].

Cycling players through free agency to deny them to other teams is a conduct
violation, not a mechanical one; see `MECH-COND`.

## Interactions

- **IR/IL slots.** An ineligible player occupying an IR/IL slot blocks *all*
  acquisitions until the slot is cleared, a new claim included, which is
  refused when filed, and an add or a claim that drops him in the same
  transaction [WAIV-C39 · observed]. See `MECH-IRIL` for what counts as
  ineligible and for the timing traps around a claim in flight.
- **Trades.** A pending imbalanced trade reserves roster space, and a claim
  that would then exceed maximum roster size is rejected [WAIV-C16].
- **FAB (Continuous) removes game-time management.** With every unrostered
  player permanently on waivers, no manager can add a player during games; only
  the LM can move a player onto a roster through LM Tools [WAIV-C08].
- **Transaction counter.** In-season acquisitions, drops, and IR moves are
  counted per team, and the LM can adjust the weekly acquisition value
  [WAIV-C24].

## Failure behavior

Reasons a claim does not process [WAIV-C16]:

| Cause | Class |
| --- | --- |
| A higher-priority team claimed the same player | Lost on priority |
| A competing offer was higher | Lost on bid |
| The player named for the drop is no longer on the roster | Rule violation |
| An ineligible (healthy) player occupies an IR/IL slot when the claim is filed | Rule violation, refused at filing |
| The add would exceed a position limit | Rule violation, refused at filing; a claim that only became one after it was filed fails at the run as `FAILED_POSITIONLIMIT` |
| A pending imbalanced trade holds the needed roster slot | Rule violation |

Only the first two are competitive outcomes. The rest mean the claim was never
eligible, and they surface as a blank recent-activity entry rather than an error
[WAIV-C17]. The Waiver Report and Offers Report carry the per-claim detail;
Recent Activity is not a reliable timeline [WAIV-C25].

## Edge cases

- The transaction log renders every drop as "dropped *player* to Waivers"
  whatever actually happened, including when the 24-hour rule sent the player
  straight to free agency. The player's availability on the Players page is the
  fact; the log text is not [WAIV-C26].
- Changing the Waiver Period mid-season grandfathers pending claims; the new
  value governs players moved to waivers afterwards [WAIV-C05].
- When the Waiver Period is set to No Waivers, a player already on waivers from
  a drop stays there until the following day [WAIV-C27 · inferred]. When the
  acquisition system is switched to No Waivers instead, every player on waivers
  becomes a free agent at once, and switching back returns each to waivers with
  the clearing time he had [WAIV-C36 · observed].
- The LM can reverse a processed claim, but in salary-cap leagues cannot
  reorder the tiebreaker list afterwards [WAIV-C14].
- Under the weekly-reset setting, an LM settings change that makes ESPN
  recompute the standings also rebuilds the waiver order at once, mid-week
  [WAIV-C38 · observed].
- A watch list exists and is purely a private marker; flagging a player has no
  effect on availability or priority [WAIV-C28].

## Evidence and unknowns

ESPN offers "No Waivers" twice: as one of the four acquisition systems, which
its settings table locks at the start of the draft, and as a value of the
Waiver Period setting the LM may change at any time. Changes staged in the test
league in week 6 of 2026 found both are separate settings and both change in
season [WAIV-C32 · observed] [WAIV-C36 · observed]. See
`evidence/contradictions.md` C-10.

ESPN states the quick-recycling rule two ways, same calendar day or under 24
hours rostered. Drops staged in the test league on October 15 and 16, 2026,
each under 24 hours and each across a single boundary (Eastern midnight, UTC
midnight, the nightly run, or none), all went straight to free agency, which
only the 24-hour reading predicts [WAIV-C03 · observed]. See
`evidence/contradictions.md` C-02.

ESPN publishes the run time three ways and nothing on how one run sequences
several teams' claims. A run staged in the test league on October 14, 2026
settled both, along with what a win does to the order under the reset setting
[WAIV-C10 · observed] [WAIV-C29 · observed] [WAIV-C12 · observed]; see
`evidence/contradictions.md` C-01 and `evidence/observations.md` O-17. The rest
of that week timed the reset, ran a night under the move-to-last setting, and
found the game lock [WAIV-C33 · observed] [WAIV-C12 · observed]
[WAIV-C37 · observed]; see O-21. Whether anything is also rebuilt at 3:00 a.m.
on Monday, the time ESPN's help gives, is not observed.

No source says who can see a budget bid. Bids staged in a test league on
December 3, 2026 settled it [WAIV-C31 · observed]; see
`evidence/observations.md` O-34.

Where an acquired player lands, and when a claim's roster room is checked, were
staged in a test league in week 15 of 2026 with adds and claims naming the IR
slot or the bench [WAIV-C42 · observed] [WAIV-C43 · observed]; see
`evidence/observations.md` O-37. The same week, players picked up by waiver
claims that morning went to free agency when dropped that evening
[WAIV-C03 · observed]; see O-38.

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| WAIV-C01 | documented | SRC-HC-360000041152, SRC-HC-360012409752 | Four systems. ESPN also states the setting locks at draft start, which WAIV-C32 found it does not. |
| WAIV-C02 | documented | SRC-HC-360012531592 | A quick add and drop stays a free agent; waiver-processing drops excepted. |
| WAIV-C03 | observed | SRC-HC-360012531592, SRC-HC-360000036711, SRC-OBS-QUICKDROP-20261216, SRC-OBS-RULES-20261016, SRC-OBS-WAIVERWEEK-20261020 | Under 24 hours rostered, whatever day boundary passes. Resolves C-02. Seen for free agent adds, a league manager's add, and claims dropped about 17 hours after their run; players on rosters for weeks went to waivers, two of them dropped seconds after a trade moved them. |
| WAIV-C04 | documented | SRC-HC-360012531592 | Waiver period is time on waivers before claims process. |
| WAIV-C05 | documented | SRC-HC-360012531592, SRC-HC-360012409752 | Options and mid-season change; pending claims grandfathered. |
| WAIV-C06 | observed | SRC-HC-360012531592, SRC-OBS-WAIVERS-20261014, SRC-OBS-WAIVERWEEK-20261020 | Clears at the first run a full period after the drop, measured to its scheduled 3:00 a.m.; a run's own drops clear the next night. |
| WAIV-C07 | documented | SRC-HC-360000041152, SRC-HC-360000036711 | Unclaimed players clear to first-come-first-served free agency under Standard Waivers and FAB, but not under FAB (Continuous). |
| WAIV-C08 | documented | SRC-HC-360000041152 | FAB Continuous keeps every unrostered player on waivers; LM-only additions. |
| WAIV-C09 | documented | SRC-HC-360000041152 | No Waivers makes every unrostered player a free agent immediately. |
| WAIV-C10 | observed | SRC-HC-360012531592, SRC-HC-360000041152, SRC-HC-360000036711, SRC-OBS-WAIVERS-20261014 | A run every night, scheduled for 3:00 a.m. ET. Resolves C-01. |
| WAIV-C11 | documented | SRC-HC-4407164936980 | Initial order from draft type; salary-cap tie by roster completion. |
| WAIV-C12 | observed | SRC-HC-4407164936980, SRC-OBS-WAIVERS-20261014, SRC-OBS-WAIVERWEEK-20261020 | Demotion applies under both settings and stands for the rest of the week. |
| WAIV-C13 | documented | SRC-HC-4407164936980, SRC-HC-360000036711 | Free-agent adds do not affect waiver order. |
| WAIV-C14 | documented | SRC-HC-4407164936980 | LM may reverse a claim; no tiebreaker reordering in salary-cap leagues. |
| WAIV-C15 | documented | SRC-HC-360000036711 | Pending claims reorderable; cancellation immediate and irreversible. |
| WAIV-C16 | documented | SRC-HC-360029528571, SRC-HC-360035123032 | Documented failure causes. |
| WAIV-C17 | documented | SRC-HC-360029528571 | Rule-violation failures show a blank recent-activity entry. |
| WAIV-C18 | documented | SRC-HC-115003862932 | Undroppable list scope, injury caveat, and LM override. |
| WAIV-C19 | documented | SRC-HC-360000041232, SRC-HC-360012409752 | Season and matchup signing limits; never lock. |
| WAIV-C20 | documented | SRC-HC-360000041232 | Trade-acquired players do not count against signing limits. |
| WAIV-C21 | documented | SRC-HC-360000036711, SRC-HC-360029528351 | Yellow claim versus green add. |
| WAIV-C22 | documented | SRC-HC-4407164936980, SRC-HC-360000041152 | "Salary Cap" and "Free Agent Budget" name the same mechanism. |
| WAIV-C23 | observed | SRC-HC-4407164936980, SRC-HC-360000036711, SRC-OBS-POSLIMITS-20261215 | Position limits key on the primary position; a receiver eligible at cornerback was added with every other position capped at zero. |
| WAIV-C24 | documented | SRC-HC-47186990340372 | Transaction counter categories; the LM-adjustable rule stated for head-to-head, which is every football league (`SCHD-C26`). |
| WAIV-C25 | documented | SRC-HC-360029528571 | Waiver/Offers Report carries detail; Recent Activity timeline unreliable. |
| WAIV-C26 | documented | SRC-HC-360012531592 | Drop log wording is uniform and can misdescribe the destination. |
| WAIV-C27 | inferred | SRC-HC-360012409752, SRC-OBS-RULES-20261016 | ESPN says eliminating waivers leaves already-waived players until the following day without naming the setting. Placed on the Waiver Period because a zero-hour period left them on waivers, while the acquisition system frees them (WAIV-C36). |
| WAIV-C28 | documented | SRC-HC-115003863672 | Watch list is a private marker only. |
| WAIV-C29 | observed | SRC-OBS-WAIVERS-20261014 | Front of the order takes its best available claim; a win demotes before the next claim; a claim on a taken player costs nothing. |
| WAIV-C30 | observed | SRC-OBS-WAIVERS-20261014, SRC-OBS-WAIVERWEEK-20261020 | A run processes by about 4:15 a.m. ET and decides every claim at once. |
| WAIV-C31 | observed | SRC-OBS-BIDS-20261205 | Before the run a team read only its own bids in the history, pending, team and player reads, the LM's included; after it every team read every bid's result and amount. Only winners were charged, and a bid under the minimum was refused when filed. |
| WAIV-C32 | observed | SRC-HC-360000041152, SRC-HC-360012531592, SRC-HC-360012409752, SRC-OBS-RULES-20261016 | The acquisition system and the Waiver Period are separate settings and both change in season. Resolves C-10. |
| WAIV-C33 | observed | SRC-HC-4407164936980, SRC-OBS-WAIVERS-20261014, SRC-OBS-WAIVERWEEK-20261020 | The weekly reset is the playoff seeding reversed. |
| WAIV-C34 | observed | SRC-OBS-WAIVERS-20261014, SRC-OBS-WAIVERWEEK-20261020 | The run opening a week puts the whole pool on waivers until the next night. |
| WAIV-C35 | documented | SRC-HC-4407164936980 | The two Waiver Order settings: a weekly rebuild, or move-to-last with nothing rebuilding the order. |
| WAIV-C36 | observed | SRC-OBS-RULES-20261016 | Switching the acquisition system to No Waivers frees every waiting player at once; switching back restores their clearing times. |
| WAIV-C37 | observed | SRC-OBS-WAIVERWEEK-20261020 | A player whose game has started cannot be dropped, and an unrostered one stays on waivers until the Wednesday run after the next week opens. |
| WAIV-C38 | observed | SRC-OBS-WAIVERWEEK-20261020 | An LM settings change that recomputes the standings rebuilds the waiver order at once under the reset setting. |
| WAIV-C39 | observed | SRC-HC-360029528571, SRC-OBS-IRADD-20261216, SRC-OBS-IRHEALTHY-20261123, SRC-OBS-IRSWAP-20261124 | With an ineligible player in the IR slot, a claim is refused when filed, with or without a drop or an open spot; one with no drop was refused the same way with him unlocked, and an add and a claim that dropped him were refused too. |
| WAIV-C40 | documented | SRC-OBS-CLIENTBRACKET-20261206 | Help text and options on ESPN's settings page, off by default. Never yet seen locking a team, and whether a claim counts as an add under it is not said. |
| WAIV-C41 | observed | SRC-HC-360029528571, SRC-OBS-POSLIMITS-20261215 | Claims and adds over a limit refused at filing unless they drop at the position; a claim legal at filing failed `FAILED_POSITIONLIMIT` at the run once its limit was lowered; IR occupants not counted. |
| WAIV-C42 | observed | SRC-OBS-IRADD-20261216 | A claim with no drop from a full roster was refused when filed, whether it named the bench or the empty IR slot. A team's second claim against its one open spot was accepted and failed `FAILED_ROSTERLIMIT` at the run, in either order, each time after the first had executed. |
| WAIV-C43 | observed | SRC-OBS-IRADD-20261216 | Adds and claims naming the bench took an open starting slot; those naming the IR slot landed on the bench, never in the slot, and one naming the empty IR slot from a full roster was refused or failed. One naming the IR slot with a starting slot open was not tried. |
| WAIV-C44 | observed | SRC-HC-115003862932, SRC-OBS-UNDROPPABLE-20261218 | 18 players in preseason and 12 in week 15 of 2026, one added and seven removed between; past seasons' template reads carried 8 to 19. When and how often it changes is not established. |
