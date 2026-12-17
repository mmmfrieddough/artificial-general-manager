---
name: acquisition
description: Turns a target roster into the transactions that reach it under this league's rules, waiver claims built from the week's lineup needs and the bench, bids where the league spends a budget, or outright adds, then files what the owner approves. Use it as the last part of the weekly roster pass, and when the owner asks to claim, add or drop a player.
user-invocable: true
---

# Acquisition

A claim is a complete add and drop pair, never an add on its own. Settle who you want before pairing anyone with a drop.

## Procedure

1. Read how this league acquires players: no waivers, waivers settled by waiver order, or waivers settled by bids from a budget. For waiver order, read whether the order is rebuilt each week or a win only sends a team to the back, and when the next run processes. In season the run that opens a week puts every unrostered player on waivers until the next night's run, and after a run everyone left unclaimed is a free agent, first come, first served, except where bids run continuously and an unclaimed player stays on waivers.

2. Take the bench review's two lists: the bench pickups, best first, and the players you would give up, least valuable first. The lineup's needs come from the week's solve, which the claim tool reads itself. Asked on your own, work the lists out from the owner's request and the bench's order.

3. A target or bench pickup who is already a free agent is added rather than claimed; the week targets and the pool mark him `free agent`. Each gives up the kicker or defense you carry where he is one, at a position you hold the league's limit of the first player of his position in your drop list, and otherwise the first player in your drop list, who comes off the list you compile with; check the pair with `fantasy_validate_transaction` before asking. Ask for these adds with the claims, and make them first once approved. Where the league has no waivers, they are every move. Where the league bids, follow the budget section below. The rest of this procedure is waiver order.

   A stash for an empty injured reserve slot when no bench place is free is the exception to that pairing. Where you hold a player picked up in the last 24 hours, check the stash's add paired with that player's drop with `fantasy_validate_transaction`, then drop him on his own with `espn_drop_player`, add the stash with `espn_add_free_agent`, move the stash into the slot with `espn_move_players`, and add the first player back with `espn_add_free_agent`. A player dropped that soon goes to free agency, so nobody is lost, and the few seconds he is out are the only risk.

4. Compile the claims for the next run with `fantasy_compile_claims`, passing `drop_order` and `bench_pickups`. It builds every claim itself: each lineup need's target and his fallbacks, all giving up the same player so one lands at most; each bench pickup giving up whoever is least valuable when his turn comes; a claim at a position you hold the league's limit of giving up one of yours at that position instead; a drop whose game has started before the run skipped; and a list past 20 cut, lower bench drops first, with `cut` counting what went. A player who clears at a later run is left for that night's pass, so pass only bench pickups on waivers for the next run. Read `claims` and `problems`.

5. The default order tries the needs, most valuable first, then the pickups. Change it with `order` only for a reason you can state, and say it: a contested player tried first, since a team ahead of you can only make a claim moot while your order protects you against the teams below you and against teams that win earlier in the same run; or a need split, as in "if Kittle misses, try Warren before the backup tight ends", by asking it for one target, then the next need, then the rest. A step names a need or pickup by the `chain` its claims carry. Leave out a need or pickup that is not worth a claim, or shorten a need with `take`. Judge contention from this league: who needs the position for a bye or an injury, who has open places, and who has claimed in past runs. Managers who claim at all rarely file a second round, so the first claims are the most consequential. No rule rests on predicting who takes whom.

6. Decide whether to claim at all. A claim is worth making when what it adds beats what the position it spends is still worth: the rest of this week's runs where the order is rebuilt each week, the rest of the season where it is not. Once anything is worth claiming, claim everything you want, since one win already spends the position for the rest of the run. Where nothing is worth the position, take free agents after the run instead.

   Size what a move adds by how often a higher projection has actually come out ahead. Of two players at one position, the higher-projected scored more 52% of the time within a point, 55% at about 1.4 points, 60% at 2.8 and 70% at 5.7; for a defense the weekly pick won 51% under half a point, 54% at half to one, 56% at one to one and a half, and 64% at two to three. That sizing matters only where a move carries a real cost, a position that is not rebuilt this week or a bid: a move that costs nothing is made on any projected gain, however small.

7. A problem the tool reports, such as an ineligible player in injured reserve, is settled before any claim can work. A free agent target is reported until he is added, which step 9 does first. A claim with no drop needs a free roster place when it runs.

8. Ask for the claims together with the plan for after the run: what you will do in each outcome.

9. Once they are approved, make the free agent adds with `espn_add_drop`, then compile the list again, which reads the roster and the targets afresh, and read your pending claims with `espn_get_pending_transactions`. Compare them with the list claim by claim, on who each adds and drops. A pending claim this plan did not produce, such as one the owner filed, is asked about before it goes. Then bring the pending claims to the list: where a few differ, cancel what is not on it with `espn_cancel_waiver_claim`, file what is missing with `espn_submit_waiver_claim`, and set the order with `espn_reorder_waiver_claims`; where most differ, cancel them all and file the list in order. Read the pending claims back until they match what was approved. Record the plan for after the run as approvals for later. From then on, a change beyond what was approved asks first, a better order included.

## A league with a budget

Set your private ceiling for each player before estimating the market, from what he adds to this roster and how replaceable he is. Estimate the market from this league's own past bids first, which `fantasy_calculate_fab_context` gives, then from the other teams' budgets and needs. Bid within the credible market range and never above your ceiling, with `espn_submit_faab_claim`, and pass where the credible price is above it.

## What is yours

How the league acquires players, the waiver order and where a win leaves you, the claims built from the needs, pickups and drops, what was cut, the league's past bids, and the writes and what they did are deterministic. Take them as they come.

Yours is any change to the order and why, which needs and pickups are worth claiming, contention, whether to claim at all, your ceiling and bid, how the pending claims compare with the list and how to bring them to it, and the plan for after the run.

## Reporting

Run inside another skill, return the claim list, any problem the tool reported, and the plan for after the run, and send the owner nothing.

On its own, ask for the claims as a numbered list with each need and pickup together and the reason for any change to the order, and give the run's time as the deadline. The `waiver_results` skill carries out the plan for after the run.
