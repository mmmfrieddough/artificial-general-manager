# ESPN Trade Counters and Chosen Expiries, Probed

**Research date:** December 18, 2026
**Status:** Dated observation. Not a specification, and it authorizes no feature.
**Related:** #141, which this answers; `docs/research/espn-read-capability-matrix.md` §7, where the client's `TRADE_AND_COUNTER` was first read, and §7.9.1, the count of a team's offers; `docs/research/espn-league-settings-probes.md` §2, the expiry capped at the deadline; `TRAD-C03`, `TRAD-C28`, and `TRAD-C41` in `knowledge/espn-mechanics/`.
**Method:** Two instruments. ESPN's web client, read as public assets on December 18: the main bundle `cdn1.espn.net/kona/460de69a3556-1.537/_next/static/commons/main-38a51aef6c753e279706.js` and the trade page chunks `…/page/football/team/trade.js` and `…/page/football/tradereview.js` of the same build. **Client bundle** marks what that shows, which is what the client sends rather than what the server accepts. Then offers, answers, and vetoes POSTed to the ESPN Fantasy write host from the three test accounts by short scripts run by hand, each followed by reads of `mPendingTransactions` and `mTransactions2`; their printed output is the record. Everything ran in `AGM Test League 5` (league `1861307530`: four teams, scoring period 15, a 24-hour review, a veto threshold of 2, trade deadline December 31 at 12:00 PM). Team 1 is the commissioner's, team 2 the manager's, and team 3 the third account's. All times are Eastern.

**Scope:** what a counter sends and what it does to the offer it answers; whether an offer's expiry can be chosen when it is made, what values it takes, and what the deadline does to it; whether the recipient sees the expiry. §6 names what this leaves open.

## 1. ESPN's client counters with a decline and a fresh offer, and sends a chosen expiry on every offer

**Client bundle.** The trade review page offers **Decline** and **Decline & Counter** side by side. Both run the same handler, which sends a `TRADE_DECLINE` naming the offer through `relatedTransactionId`, with the decliner's comment and any "dealbreakers", the players and picks the decliner names as the reason, as items: a player as a `playerId` alone, a pick as its `overallPickNumber` with `type: "DRAFT_TRADE"`. Only what happens after differs: on success, Decline & Counter opens the trade builder at `/football/team/trade/?…&teamId={proposer}&fromTeamId={decliner}&step=1`, which sends an ordinary `TRADE_PROPOSAL`. The client knows `TRADE_AND_COUNTER` only as the button's mode, the value of its `data-trade-type`; no request carries it.

**Client bundle.** The trade builder's store holds `days: 2` and `daysOptions: [1, 2, 3, 4, 5, 6, 7]`, shown as "keep open for" a number of days, and sends a proposal with `expirationDate: isLeagueManager ? null : moment().add(days, "days")`. The transaction serializer copies `expirationDate` onto a `TRADE_PROPOSAL` and onto no other type, and `comment` onto a `TRADE_PROPOSAL`, a `TRADE_DECLINE`, and a `TRADE_VETO`. A moment serializes as an ISO 8601 UTC string.

## 2. A proposal takes any future expiry, capped at the trade deadline

Team 3 offered WR Chris Olave for team 2's WR Rashee Rice seven times, a second apart, varying only `expirationDate`. The league's position limits had been lifted at 13:49, after a first round of the same seven offers each drew `TRAN_ROSTER_POSITION_LIMIT_EXCEEDED` for team 3's receivers.

**Observed.** The offer, with the one field varied:

```json
POST …/leagues/1861307530/transactions/
{"isLeagueManager": false, "teamId": 3, "memberId": "{SWID}", "executionType": "EXECUTE", "type": "TRADE_PROPOSAL", "scoringPeriodId": 15,
 "expirationDate": "2026-12-25T18:50:00.255Z",
 "items": [{"playerId": 4361370, "type": "TRADE", "fromTeamId": 3, "toTeamId": 2, "fromLineupSlotId": 20, "toLineupSlotId": 20},
           {"playerId": 4428331, "type": "TRADE", "fromTeamId": 2, "toTeamId": 3, "fromLineupSlotId": 20, "toLineupSlotId": 20}]}
→ 200, id 18497c75-…, expirationDate 1798224600255
```

| Sent at | `expirationDate` sent | Answer | `expirationDate` stamped | Read by team 2 |
|---|---|---|---|---|
| 13:50:00 | absent | `200` | Dec 20 13:50:00.352 | the same |
| 13:50:01 | `"2026-12-19T18:50:00.255Z"`, a day ahead | `200` | Dec 19 13:50:00.255 | the same |
| 13:50:02 | `"2026-12-25T18:50:00.255Z"`, seven days | `200` | Dec 25 13:50:00.255 | the same |
| 13:50:03 | `"2026-12-28T18:50:00.255Z"`, ten days | `200` | Dec 28 13:50:00.255 | the same |
| 13:50:04 | `"2027-01-07T18:50:00.255Z"`, twenty days | `200` | Dec 31 12:00:00.000 | the same |
| 13:50:05 | `1797879000255`, three days, as epoch milliseconds | `200` | Dec 21 13:50:00.255 | the same |
| 13:50:07 | `"2026-12-18T17:50:00.255Z"`, an hour past | `200` | Dec 20 13:50:07.214 | the same |

Each was withdrawn by 13:50:19.

**Derived.**

- An offer's expiry is whatever the proposer names, kept to the millisecond, as an ISO string or as epoch milliseconds. Ten days, beyond the client's seven, was taken as sent.
- An expiry past the trade deadline is cut to the deadline, as the 48 hours are (`docs/research/espn-league-settings-probes.md` §2).
- One already past is ignored, not refused: the offer took the 48 hours it gets with no expiry named, counted from its own `proposedDate`.
- The recipient reads the expiry the proposer chose, in the same field.
- An expiry can fall after a traded player's kickoff: the seven-day offer ran past the week's Sunday games and was stamped as sent. A kickoff does not end an offer either, since `docs/research/espn-read-capability-matrix.md` §7.9.4 has one accepted while both its players' games were in progress.

## 3. An offer lapses at the expiry it was given

**Observed.** At 13:50:20 team 3 made the same offer with `expirationDate` four minutes ahead, and it was stamped 13:54:20.513. Nobody answered it. At 13:54:25 the pending view was empty, and the history held a `TRADE_PROPOSAL` record `CANCELED`, `executionType: CANCEL`, `memberId: "TradeTaskProcessor"`, `proposedDate` 13:54:02.394, naming the offer in `relatedTransactionId`.

**Derived.** ESPN's trade task lapses an offer at a chosen expiry as it does at the 48 hours, here 18 seconds early, inside the early running `docs/research/espn-league-settings-probes.md` §2 found.

## 4. No request counters an offer; a proposal can name one, and nothing acts on the name

**Observed.** At 13:54:38 team 3 offered Olave for Rice, offer `653f9c17`. Team 2 then answered it:

| Time | Write | Result |
|---|---|---|
| 13:54:40 | `type: "TRADE_AND_COUNTER"`, `relatedTransactionId` `653f9c17`, items: Rice to team 3, Olave and WR Tetairoa McMillan to team 2 | `400`, `{"messages": ["Invalid Input."]}` |
| 13:54:41 | `type: "TRADE_PROPOSAL"`, `executionType: "EXECUTE"`, the same `relatedTransactionId` and items | `200`, offer `710ba791`, `relatedTransactionId` `653f9c17`, its own `expirationDate` 48 hours on |

Read by both teams after the second, the pending view held both offers, `653f9c17` still `PENDING` beside `710ba791`. The history held `710ba791` as a `TRADE_PROPOSAL` under team 2 carrying `relatedTransactionId` `653f9c17`.

At 13:54:58 team 3 accepted `710ba791`. The same second, a `TRADE_PROPOSAL` record `CANCELED`, `executionType: CANCEL`, in the third account's name and team 3's, named `653f9c17`. The two offers shared Olave and Rice. The commissioner vetoed `710ba791` as league manager at 13:55:13.

So the link was tried again with no player in common. At 13:55:16 team 3 offered Olave for Rice, `ce019461`. Team 2 proposed WR Jameson Williams for McMillan naming `ce019461`, and team 3 accepted that at 13:55:18. The pending view then held the accepted trade and `ce019461`, still `PENDING`. The commissioner vetoed the trade and team 3 withdrew `ce019461`.

**Derived.**

- ESPN has no counter request. `TRADE_AND_COUNTER` is refused as invalid input.
- A proposal naming another offer in `relatedTransactionId` is taken, and the name changes nothing that was seen: the offer it names stands, the counter has an expiry of its own, and accepting the counter withdrew the offer it named only when they shared players. That is the rule an acceptance follows for every other offer sharing its players (`TRAD-C36`). Had the link withdrawn the named offer, `ce019461` would have left the pending view at 13:55:18.
- A linked proposal reads in the history as a record answering the offer it names, the shape every decline, withdrawal, and acceptance takes. The count of a team's offers in `docs/research/espn-read-capability-matrix.md` §7.9.1 drops records carrying `relatedTransactionId`, so it misses a linked proposal and finds the client's counter, which carries none.

## 5. The client's counter is two ordinary writes

**Observed.** At 13:55:31 team 3 offered Olave for Rice, `5bc1b041`. Team 2 declined it in the shape the client sends:

```json
{"isLeagueManager": false, "teamId": 2, "memberId": "{SWID}", "executionType": "EXECUTE", "type": "TRADE_DECLINE", "scoringPeriodId": 15,
 "relatedTransactionId": "5bc1b041-…", "comment": "Need more for Rice.", "items": [{"playerId": 4428331}]}
→ 200, type TRADE_DECLINE, status EXECUTED, comment echoed, items: [{"playerId": 4428331, "fromTeamId": 0, "toTeamId": 0, …}]
```

At 13:55:33 team 2 offered Rice for Olave and McMillan in the suite's own shape, with a `comment` and no `relatedTransactionId`: `200`, offer `8b80ee3c`, the comment echoed. Read as team 3, the pending view held `8b80ee3c`; neither the pending view nor the history carried the comment, on the offer or on the decline, read as either team. Team 2 withdrew `8b80ee3c` at 13:55:39.

**Derived.** The counter ESPN's own client makes is two ordinary writes, a decline and a fresh offer, each of which the suite already sends. The comment on either is taken and echoed, and neither of the two reads tried returns it.

## 6. What this did not settle

- **Where a comment goes.** It was taken and echoed, and neither the pending view nor the history returned it; the league's communication feed (`kona_league_communication`) and ESPN's notifications to the other manager were not read.
- **What ESPN's own pages show of a linked proposal.** No page was rendered, so whether the site presents `relatedTransactionId` on an offer as a counter is unknown.
- **A league manager's offer with an expiry.** The client sends none; one sent was not tried.
