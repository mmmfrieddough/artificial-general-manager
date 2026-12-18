# ESPN Drops Carried in a Trade, Probed

**Research date:** December 18, 2026
**Status:** Dated observation. Not a specification, and it authorizes no feature.
**Related:** #731, which this answers; `docs/research/espn-position-limits.md` §4, which first saw a proposal carry a drop; `docs/research/espn-read-capability-matrix.md` §7.3, the trade action protocol; `TRAD-C17`, `TRAD-C40`, and `ROST-C13` in `knowledge/espn-mechanics/`.
**Method:** Trade offers, answers, votes, a league manager's approval and veto, and settings POSTed to the ESPN Fantasy write host from the three test accounts by short scripts run by hand, each followed by a read of every roster and of `mPendingTransactions` as the proposer, and as the other accounts where §7 says; their printed output is the record. Everything ran in `AGM Test League 1` (league `2078126874`: four teams, scoring period 15, `INDIVIDUAL_GAME` locks, veto threshold 1, trade deadline December 24 at 6:00 PM). Team 1 is the commissioner's, team 3 the third account's, and team 4 the manager's. All times are Eastern.

**Scope:** when a drop carried in a trade is executed, what becomes of it on each way a trade ends, whether an acceptance can carry the accepting side's own drop, and who can read a drop while the trade is pending. §8 names what this leaves open.

## 1. A `DROP` item rides on the offer and on the acceptance, and moves nothing

**Observed, at 00:02:48.** Team 3 offered WR Christian Watson for team 4's WR Rashee Rice, with its own Broncos D/ST as a drop it did not need:

```json
POST …/leagues/2078126874/transactions/
{"isLeagueManager": false, "teamId": 3, "memberId": "{SWID}", "executionType": "EXECUTE", "type": "TRADE_PROPOSAL", "scoringPeriodId": 15,
 "items": [{"playerId": 4248528, "type": "TRADE", "fromTeamId": 3, "toTeamId": 4, "fromLineupSlotId": 20, "toLineupSlotId": 20},
           {"playerId": 4428331, "type": "TRADE", "fromTeamId": 4, "toTeamId": 3, "fromLineupSlotId": 20, "toLineupSlotId": 20},
           {"playerId": -16007, "type": "DROP", "fromTeamId": 3, "toTeamId": -1, "fromLineupSlotId": 20, "toLineupSlotId": -1}]}
→ 200, id 5bd33adf-525e-4af8-9563-03faf4799fa4, status PENDING, the three items echoed
```

Read two seconds later, the Broncos D/ST was still on team 3 in slot 20, not trade-locked.

Team 4 held a player no longer eligible for its IR slot, locked there for his game, so at 00:03:11 its acceptance of the same offer made again, dropping its own TE Darren Waller, was refused `409 TRAN_ROSTER_ADD_IR_VIOLATION`, "No adds allowed until ineligible player in IL/IR slot is moved.", as `docs/research/espn-rule-probes.md` §7 found; the offer was withdrawn, and from then on team 1 answered the offers.

**Observed, at 00:03:26.** An acceptance takes the accepting side's drop in the same `items` array, beside `relatedTransactionId`. Team 1 accepted team 3's offer of Watson for DJ Moore, which carried team 3's Broncos D/ST as a drop, and dropped its own RB Cam Skattebo, which it did not need either:

```json
{"isLeagueManager": false, "teamId": 1, "memberId": "{SWID}", "executionType": "EXECUTE", "type": "TRADE_ACCEPT", "scoringPeriodId": 15,
 "relatedTransactionId": "9f338ef2-d8cf-4c60-9f10-931e5c5e9d36",
 "items": [{"playerId": 4696981, "type": "DROP", "fromTeamId": 1, "toTeamId": -1, "fromLineupSlotId": 20, "toLineupSlotId": -1}]}
→ 200, id 90dc15af-…, type TRADE_ACCEPT, items: the one DROP, no status field
```

Read at 00:03:29, every player in the trade was where he had been, and all four read `tradeLocked: true`: the two traded and the two to be dropped. The trade under review, as the proposer read it:

```json
{"id": "9f338ef2-d8cf-4c60-9f10-931e5c5e9d36", "type": "TRADE_ACCEPT", "status": "PENDING", "teamId": 3,
 "proposedDate": 1797570204762, "acceptedDate": 1797570206923, "processDate": 1797656606923, "expirationDate": 1797743004783,
 "teamActions": {"3": "ACCEPTED", "1": "ACCEPTED"},
 "items": [{"playerId": 4248528, "type": "TRADE", "fromTeamId": 3, "toTeamId": 1, …},
           {"playerId": 3915416, "type": "TRADE", "fromTeamId": 1, "toTeamId": 3, …},
           {"playerId": -16007, "type": "DROP", "fromTeamId": 3, "toTeamId": -1, "fromLineupSlotId": 20, "toLineupSlotId": -1, …}]}
```

**Derived.** Neither side's drop is executed when it is filed. Had the offer executed its drop, the Broncos D/ST would have read off team 3 at 00:02:51; had the acceptance executed either, one or both of the dropped players would have read off their teams at 00:03:29. The drop players are held for the trade from acceptance, as its traded players are, and not before: the Broncos D/ST read unlocked while the offer stood.

## 2. Ended before it executes, a trade executes neither drop

**Observed.** Each read was taken within seconds of the trade ending, from the proposer's account.

| Time | How the trade ended | Players with a drop on it | Where they were afterwards |
|---|---|---|---|
| 00:02:54 | Team 3 withdrew its offer, §1's first | Broncos D/ST, team 3's | team 3, slot 20 |
| 00:03:02 | Team 4 declined the same offer made again | Broncos D/ST, team 3's | team 3, slot 20 |
| 00:03:34 | Team 4, party to neither side, vetoed §1's accepted trade; one vote met the threshold | Broncos D/ST, team 3's; Skattebo, team 1's | team 3 and team 1, slot 20, neither trade-locked |
| 01:07:01 | ESPN's trade task cancelled an offer at its expiry, §5 | Derrick Henry, team 3's | team 3, slot 20 |
| 01:14:18 | The commissioner vetoed as league manager a trade team 3 offered with Henry dropped and team 1 accepted with QB Jalen Hurts dropped | Henry, team 3's; Hurts, team 1's | team 3 and team 1, slot 20, neither trade-locked |

**Derived.** A drop carried in a trade has no life of its own: a withdrawal, a decline, an expiry, a vote's veto, and a league manager's veto each left the player on his team. Each veto also released the hold acceptance put on both drop players.

## 3. A trade executes its drops when it executes

**Observed, at 00:03:41.** Team 3 offered Watson for Moore again with its Broncos D/ST dropped, and team 1 accepted it with Skattebo dropped. Read at 00:03:46, all four players were on their teams and trade-locked. The commissioner then pushed the trade through as league manager:

```json
{"isLeagueManager": true, "teamId": 1, "memberId": "{SWID}", "executionType": "EXECUTE", "type": "TRADE_UPHOLD", "scoringPeriodId": 15,
 "relatedTransactionId": "d8af3f10-ad99-4fd4-888c-7e8da6b52ef2", "items": []}
→ 200, status EXECUTED
```

Read at 00:03:48: Watson on team 1, Moore on team 3, and neither the Broncos D/ST nor Skattebo on any roster. `kona_player_info` then read both dropped players `status: WAIVERS`, `onTeamId: 0`, with `waiverProcessDate` 1797667200000, 3:00 AM on Saturday December 19. One record in the history carried the whole of it, readable by both teams:

```json
{"id": "1eda554e-…", "type": "TRADE_ACCEPT", "status": "EXECUTED", "relatedTransactionId": "d8af3f10-ad99-4fd4-888c-7e8da6b52ef2", "processDate": 1797570226219,
 "items": [{"playerId": 4248528, "type": "TRADE", "fromTeamId": 3, "toTeamId": 1, "toLineupSlotId": 4, …},
           {"playerId": 3915416, "type": "TRADE", "fromTeamId": 1, "toTeamId": 3, "toLineupSlotId": 20, …},
           {"playerId": -16007, "type": "DROP", "fromTeamId": 3, "toTeamId": -1, …},
           {"playerId": 4696981, "type": "DROP", "fromTeamId": 1, "toTeamId": -1, …}]}
```

**Derived.** Both drops were executed at the moment the trade was, in the record that executed it, and a dropped player goes to waivers as any other dropped player does.

## 4. An acceptance's drop clears a position limit, as a proposal's does

The running back limit was lowered from 8 to 5, and the review from 24 hours to 1, at 00:04:17; both read back, the rest of `tradeSettings` unchanged. Team 3 held five running backs, none in IR. At 00:04:25 team 1 offered RB Jonathan Taylor for team 3's WR George Pickens, dropping its own WR Parker Washington, which it did not need. Team 3 then answered:

| Time | Acceptance | Result |
|---|---|---|
| 00:04:27 | No drop, `items: []` | `409 TRAN_ROSTER_POSITION_LIMIT_EXCEEDED`, below |
| 00:04:28 | Dropping WR Zay Flowers | `409`, the same |
| 00:04:29 | Dropping RB Travis Etienne Jr. | `200`, under review |

```json
{"messages": ["Too many players with default position RB (maximum 5)."],
 "details": [{"message": "Too many players with default position RB (maximum 5).",
              "resolution": "You must drop a player with default position RB to clear your roster for the incoming players.",
              "type": "TRAN_ROSTER_POSITION_LIMIT_EXCEEDED", "metaData": {"teamid": "3"}}]}
```

The trade under review read `acceptedDate` 00:04:30.053 and `processDate` 01:04:30.053.

Nothing touched it after that, and the read of 01:04:44 found Taylor on team 3, Pickens on team 1, and neither Washington nor Etienne on any roster, both `status: WAIVERS` with `waiverProcessDate` 3:00 AM on December 19. ESPN's trade task wrote the record that did it:

```json
{"id": "4eaa3fa4-4ed1-40d9-b66e-25d7fac940e2", "type": "TRADE_ACCEPT", "status": "EXECUTED", "memberId": "TradeTaskProcessor",
 "relatedTransactionId": "c112568e-c645-4345-8d62-1fea6cf606b6", "proposedDate": 1797573841030, "processDate": 1797573870053,
 "items": [{"playerId": 4242335, "type": "TRADE", "fromTeamId": 1, "toTeamId": 3, "fromLineupSlotId": 2, "toLineupSlotId": 2, …},
           {"playerId": 4426354, "type": "TRADE", "fromTeamId": 3, "toTeamId": 1, "fromLineupSlotId": 20, "toLineupSlotId": 20, …},
           {"playerId": 4432620, "type": "DROP", "fromTeamId": 1, "toTeamId": -1, "fromLineupSlotId": 20, "toLineupSlotId": -1, …},
           {"playerId": 4239996, "type": "DROP", "fromTeamId": 3, "toTeamId": -1, "fromLineupSlotId": 20, "toLineupSlotId": -1, …}]}
```

Its `proposedDate` is 01:04:01.030, 29 seconds before the review's end, as the trade task's batches were seen to run early in `docs/research/espn-league-settings-probes.md` §1.

**Derived.** An acceptance is held to a limit as a proposal is, and a drop it carries at the position counts toward the roster it would leave; one at another position does not. A trade that runs out its review executes both sides' drops in the record that executes it, as one pushed through does in §3.

## 5. An offer that expires leaves its drop

An offer's expiry is capped at the trade deadline in force when it is made (`docs/research/espn-league-settings-probes.md` §2), so the deadline was set to 01:08:00 at 01:04:53 and read back. At 01:04:58 team 3 offered Moore for Watson, dropping RB Derrick Henry; the offer read `expirationDate` 01:08:00.000, and Henry stayed on team 3, unlocked.

**Observed.** Nobody answered it. At 01:07:03 the pending view was empty, and the history held a `TRADE_PROPOSAL` record `CANCELED`, `executionType: CANCEL`, `memberId: "TradeTaskProcessor"`, `proposedDate` 01:07:01.168, naming the offer in `relatedTransactionId` and carrying its three items. Read at 01:07:08, Henry was on team 3 in slot 20, and team 1's acceptance answered `409 TRAN_NOT_FOUND`.

**Derived.** Expiry ends an offer as a withdrawal does, with its drop unexecuted. The expiry here was the deadline's cap rather than the 48 hours an offer otherwise stands.

## 6. A drop player can leave while the offer stands, and not once it is accepted

**Observed, at 00:06:42.** Team 3 offered Zay Flowers for team 1's WR Terry McLaurin, dropping its Rams D/ST from the D/ST slot, and two seconds later dropped the Rams D/ST on its own:

```json
{"isLeagueManager": false, "teamId": 3, "memberId": "{SWID}", "executionType": "EXECUTE", "type": "ROSTER", "scoringPeriodId": 15,
 "items": [{"playerId": -16014, "type": "DROP", "fromTeamId": 3, "toTeamId": 0, "fromLineupSlotId": 16, "toLineupSlotId": -1}]}
→ 200 EXECUTED
```

The offer left the pending view at once. The history held a `TRADE_PROPOSAL` record `CANCELED`, `executionType: CANCEL`, naming the offer in `relatedTransactionId`, carrying the third account's `memberId` and team 3, and stamped with the drop's own `proposedDate` to the millisecond. Team 1's acceptance at 00:06:50 answered `409 TRAN_NOT_FOUND`, "Transaction with ID 37119092-0386-474f-bae5-7c67c8b1ce62 could not be found."

**Observed, at 00:07:04.** Team 1 offered McLaurin for Flowers, dropping its Texans D/ST, and team 3 accepted it dropping RB Quinshon Judkins from an RB slot. With the trade under review:

| Time | Write | Result |
|---|---|---|
| 00:07:08 | Team 3 drops Judkins on his own | `409 TRAN_ROSTER_PLAYER_TRADE_LOCKED`, "Quinshon Judkins is trade locked." |
| 00:07:10 | Team 1 drops the Texans D/ST on its own | `409`, the same, naming the Texans D/ST |
| 00:07:11 | Team 3 moves Judkins from the RB slot to the bench | `200 EXECUTED` |

The trade's review was due to end at 01:07:06.599, and the trade task executed it three minutes early, in the same batch as §4's, at 01:04:01.030. The executed record dropped the Texans D/ST and Judkins, and read Judkins's `fromLineupSlotId` as `20`, the bench he had been moved to, where the acceptance had carried `2`. At 01:04:44 neither was rostered.

**Derived.** While an offer stands its drop player is the proposer's to move, and dropping him withdraws the offer, as a record in the proposer's name. From acceptance he is held as the traded players are: he cannot be dropped apart from the trade, though he can still be moved within the lineup.

## 7. The pending view shows each side only its own drop; the history shows both

**Observed.** Every read below was taken while the trade it names was pending.

| Read as | Offer of §1, 00:02:51 | §1's trade under review, 00:03:29 | §4's trade under review, 00:04:32 |
|---|---|---|---|
| The proposer | its own drop | its own drop | its own drop |
| The other side | no `DROP` item | its own drop, and not the proposer's | its own drop, and not the proposer's |
| A team party to neither | not read | no `DROP` item | not read |

The same transactions in `mTransactions2` for period 15, read at 00:05:19 while §4's trade was under review: both parties and team 4 read the acceptance record `9080bf86-…` with team 3's drop of Etienne in it, and both parties read the offer `c112568e-…` with team 1's drop of Washington in it.

**Derived.** `mPendingTransactions` filters a pending trade's `DROP` items to those of the reading team, while the history shows each drop on the record that carried it to both teams in the trade, and an acceptance's drop to a team outside it.

## 8. What this did not settle

- **A drop player leaving by another route while an offer stands**, such as a trade of him elsewhere, and whether a player leaving cancels an offer that names him as traded rather than dropped.
- **An offer reaching its own 48-hour expiry**, rather than the deadline's cap §5 used.
- **A drop needed for roster room** rather than for a position limit: every trade here was one for one, on rosters with open places.
- **A trade executing in the overnight run that opens a period**, as one in season does when its review outlasts a traded player's kickoff. Every trade here executed mid-period, with no player in it locked.
- **The other side's drop in a proposal**: a proposer naming a drop from the other team was not tried.
