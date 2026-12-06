# ESPN League Settings in Season, Probed

**Research date:** December 2 to 4, 2026
**Status:** Dated observation. Not a specification, and it authorizes no
feature.
**Related:** #580, which §1 to §3 answer; `TRAD-C08`, `TRAD-C13`, `TRAD-C16`,
`TRAD-C24`, `TRAD-C27`, `TRAD-C28`, `ROST-C20` and `LINE-C11` in
`knowledge/espn-mechanics/`.
**Method:** Settings and transactions POSTed to the ESPN Fantasy write host
from the three test accounts. §1 to §4 were written by scripts running
unattended on an always-on host, each request and answer timed to the
millisecond and kept, with every account's transaction history read every five
minutes; §5 by short scripts run by hand, whose printed output is the record.
§1 ran in three test
leagues at once: `AGM Test League 6` (league `2074324012`, 10 teams, a 24-hour
review, its veto threshold set to 1 for this), `AGM Test League 3` (league
`1218995542`, four teams, a 1-hour review) and `AGM Test League 1` (league
`2078126874`, four teams, a 24-hour review). §2 and §4 ran in League 3 that
evening; §3 in League 1 after noon and in League 3 that evening; §5 in League 1
and in two throwaway undrafted leagues the commissioner created and deleted. Every league had ESPN's default deadline, 12:00 PM Eastern
on Wednesday December 2. All times are Eastern.

**Scope:** what ESPN does at the trade deadline and to everything in flight
across it; what an offer's expiry is; what moving the deadline does; what a
numeric trade limit counts; and what bounds a lineup's slot counts. §6 names
what this leaves open.

## 1. ESPN's default deadline is a hard cutoff for every trade write

**Observed: the cutoff is the second.** From 11:57:51 a script in League 3 sent
a new offer and withdrew it at once every 20 seconds, and every 5 seconds from
11:59:50 to 12:01. It accepted one of 14 standing offers once a minute, at
11:57:51 and 11:59:00, and then on every tick from 11:59:50:

| Sent | Write | Result |
|---|---|---|
| 11:59:50.000 | New offer | `200`, pending |
| 11:59:50.422 | Accept a standing offer | `200` |
| 11:59:55.000 | New offer | `200`, pending |
| 11:59:55.765 | Accept a standing offer | `200` |
| 12:00:00.000 | New offer | `409 TRAN_TRADE_DEADLINE_PASSED` |
| 12:00:00.354 | Accept a standing offer | the same |
| every 5 s, then 20 s, to 12:05:40 | Both | the same |

```json
{"messages": ["Trade deadline has passed."],
 "details": [{"type": "TRAN_TRADE_DEADLINE_PASSED", "resolution": null, …}]}
```

**Observed: after it, every trade write draws that refusal.** In League 6
from 12:10:

| Write | Result |
|---|---|
| A veto vote by a team not party to that trade, on a trade under review | `409 TRAN_TRADE_DEADLINE_PASSED` |
| The league manager vetoing a trade under review | the same |
| The league manager upholding a trade under review | the same |
| Declining an offer | the same |
| The proposer withdrawing an offer | the same |
| Accepting an offer | the same |
| A new offer between players in no other trade | the same |
| The league manager proposing a trade as league manager | the same |
| The same, acting as the team's owner | the same |

**Observed: acquisitions do not stop.** In League 6 at 12:12 a team's owner
dropped a player and the league manager added him to another team, both
executed, and at 12:15 an owner's waiver claim with a drop was accepted,
pending. It was decided at the run of 3:38 AM on Friday December 4 like any
other claim: it failed `FAILED_INVALIDPLAYERSOURCE` because another team's claim
on the same player executed in that run. That claim was one of the budget bids
#581 placed in this league on December 3, so the run decided a claim from before
the budget was switched on beside bids made after it. In League 3 at 20:11, after
a deadline set as §2 describes, an owner's free agent add with a drop executed.

**Observed: unanswered offers are cancelled by ESPN, minutes late.** Every
offer made at 2:05 that morning, in every league, carried `expirationDate`
12:00:00 PM rather than 48 hours on. ESPN's trade task wrote a `CANCEL` record
against each of the 15 left unanswered, `memberId: "TradeTaskProcessor"`,
stamped 12:06:40 to 12:06:42.

**Observed: trades accepted before the deadline execute after it.** League 3's
1-hour trades, each executed by a `TradeTaskProcessor` record whose
`processDate` is the end of its review and whose `proposedDate` is when the
task wrote it:

| Accepted | Review ends (`processDate`) | Written (`proposedDate`) |
|---|---|---|
| 11:30:02 | 12:30:02.644 | 12:30:02.060 |
| 11:57:52 | 12:57:52.428 | 12:57:01.754 |
| 11:59:00 | 12:59:00.676 | 12:57:01.754 |
| 11:59:40 | 12:59:40.116 | 12:57:01.754 |
| 11:59:50 | 12:59:50.535 | 12:57:01.754 |
| 11:59:55 | 12:59:55.878 | 12:57:01.754 |

The history poll found the last five at 13:01:31, so when they took effect on
the rosters is not pinned down; the task wrote them up to three minutes before
their reviews ended. The four League 6 trades accepted at 2:05 under a 24-hour
review, against which the vote, the veto and the approval in the table above
were refused, executed the same way on Thursday December 3:

| Accepted (December 2) | Review ends (`processDate`) | Written (`proposedDate`) |
|---|---|---|
| 02:05:22.611 | 02:05:22.611 | 02:05:00.683 |
| 02:05:23.352 | 02:05:23.352 | 02:05:00.683 |
| 02:05:23.818 | 02:05:23.818 | 02:05:00.683 |
| 02:05:24.547 | 02:05:24.547 | 02:05:00.683 |

The poll found them at 02:06:47.

**Observed: nothing in the reads marks trading as closed.** League 6's settings,
status and team fields read the same at 11:50 and 12:07, apart from the
pending-transaction lists. At about 7:35 PM no rostered player in League 2, a
league nothing here touched and whose deadline was ESPN's default, read
`tradeLocked: true`; in League 6 the eight that did were the players of the four
trades still under review, and in League 1 the two of its trade accepted at
12:20.

**Derived.**

- The deadline is the `deadlineDate` setting, compared to the second.
- A trade beaten to the deadline by its acceptance cannot then be stopped by
  anyone, vetoes and the league manager included, and executes around the end
  of its review, as ESPN's trade task gets to it.
- An offer's life is capped at the deadline when it is made, and a reader can
  tell trading has closed only from the clock against `deadlineDate`.

## 2. A deadline the league manager sets behaves the same, and offers keep their stamped expiry

**Observed.** In League 3, whose deadline had passed at noon, at 7:46 PM:

| Time | Write or read | Result |
|---|---|---|
| 19:46:38 | Deadline set to 19:57:30 | `200`, read back |
| 19:46:39 | Offers O1 and O2 | `200`, each `expirationDate` 19:57:30 |
| 19:54:30 | Deadline moved to 20:10:30, three minutes before the first | `200`, read back |
| 19:54:30 | O1 and O2 read back | `expirationDate` still 19:57:30 |
| 19:57:01 | `TradeTaskProcessor` writes `CANCEL` against O1 and O2 | |
| 19:58:30 | Accept O1 | `409 TRAN_NOT_FOUND`, "Transaction with ID … could not be found." |
| 19:58:30 | Offer O3 | `200`, `expirationDate` 20:10:30 |
| 20:10:01 | `TradeTaskProcessor` writes `CANCEL` against O3 | |
| 20:10:25.000 | New offer | `200` |
| 20:10:30.000 | New offer | `409 TRAN_TRADE_DEADLINE_PASSED` |

**Derived.** A deadline a league manager sets cuts off to the second, as ESPN's
default did. An offer's expiry is fixed when it is made, at 48 hours or the
deadline then in force, whichever is sooner, and moving the deadline later does
not move it. ESPN's trade task cancelled an offer up to 29 seconds before its
stamped expiry on two occasions, and nearly seven minutes after it at the
default deadline, when every league's offers expired at once; it also executed
trades up to three minutes before their reviews ended (§1). It works through
what falls due in batches rather than at each item's moment.

## 3. The deadline moves to any future time and never to a past one

**Observed.** In League 1 at 12:20, after the deadline:

| Write | Result |
|---|---|
| New offer | `409 TRAN_TRADE_DEADLINE_PASSED` |
| Deadline set to 3:20 PM | `200`, read back |
| New offer, then its acceptance | `200`, `200`, under review |
| Accept the offer made at 2:05 | `409 TRAN_NOT_FOUND`: cancelled at 12:06 |
| League manager upholds the trade accepted at 2:05 | `200`, executed at once |
| Deadline set back to 12:00 PM | `409 SETTINGS_TRADE_DEADLINE_INVALID`, "The requested trade deadline is invalid", read back 3:20 PM |
| Deadline set ten minutes in the past | the same |
| Deadline set to December 24, 6:00 PM | `200`, read back |
| New offer | `200` |

In League 3 at 20:22 the deadline was set to August 1, 2027 at noon and read
back, and then two days earlier, which was accepted and read back as July 30.

**Derived.** "Cannot be reverted" (`TRAD-C24`) means a deadline cannot be set to
a moment already past. Any future moment is accepted, earlier or later than the
current one, at least as far as the following August, and reopens trading
fully. So a test league can stage a deadline whenever it needs one.

## 4. A trade limit counts trades from their acceptance

**Observed.** In League 3 at 20:22, with the deadline in 2027 and team 1, "X",
holding four trades on its counter:

| Write or read | Result |
|---|---|
| Trade limit set to 5 | `200` |
| X offers team 4 a trade, team 4 accepts | X's `transactionCounter.trades` reads 5 at once |
| The league manager vetoes it | X's counter reads 4 again |
| X offers team 4 another, and team 2 a second; team 4 accepts the first | X reads 5 |
| X offers again, while that trade is under review | `409 TRAN_TRADE_TRADE_LIMIT_EXCEEDED`, "Trade limit exceeded for Team PPT." |
| The league manager upholds it, executing it | X still reads 5 |
| Team 2 accepts X's standing offer | `409 TRAN_TRADE_TRADE_LIMIT_EXCEEDED` |
| X offers team 2 | the same |
| Team 2 offers X | `200`, pending |
| Team 2 offers team 4, both under the limit | `200` |
| Limit set to 0, then team 2 offers team 4 | `409 TRAN_TRADE_TRADE_LIMIT_EXCEEDED`, naming team 2 |
| Limit set back to no limit (`max: -1`), then the same offer | `200` |

**Derived.** A trade counts toward both teams' limits from the moment it is
accepted, and a veto gives the count back. A team at its limit can neither send
an offer nor have one of its own accepted. Another team can still send it one;
whether it could then accept was not tried. A limit of 0 refused the one offer
tried under it; that it is the form's No Trades option is inferred, not seen.

## 5. Slot counts tried were capped by position limits, and refused after the draft

**Observed.** In League 1, drafted, raising the kicker slots from 1 to 2, or
the tight end slots from 1 to 3, was refused `409 SETTINGS_INVALID_DRAFTED`,
"Settings change cannot be made after draft." In a four-team league the
commissioner created and had not drafted:

| Slots | Result |
|---|---|
| Kicker 2, 3 | `200`, read back |
| Kicker 4 | `409 SETTINGS_INSUFFICIENT_LIMIT_FOR_SLOTS`, "The positional maximum is less than the number of slots required for K" |
| D/ST 2, 3; 4 | `200`; refused the same way |
| Tight end 3; 4 | `200`; refused the same way |
| Quarterback 4; 5 | `200`; refused the same way |

The league's default kicker limit read 3; the D/ST, tight end and quarterback
limits were not read, and the refusals put them at 3, 3 and 4. In a second such
league the kicker limit was raised to 5, 8, 10, 16, 20 and 30, each accepted,
and then 4, 6, 8, 10, 12 and 16 kicker slots, each accepted, the bench cut to 4,
2 and then 0 to keep the lineup's size. Both leagues were deleted.

**Observed: Game Start Limits are stored per slot, against any stat.** In
League 1, `rosterSettings.lineupSlotStatLimits` took
`{"0": {"statId": 33, "limitValue": 20}}` and read it back; without a `statId`
it read back `statId: 0`. With a limit of 1 on the quarterback slot, against
stat 33 and then stat 0, the team's quarterback was moved to the bench and back
into the slot, `200` each time, with no game played in between. `{}` cleared
it.

**Derived.** The kicker, D/ST, tight end and quarterback slots each stopped at
the league's position limit for that position, below the starter maximums
ESPN publishes for the last three, and the kicker went to 16 once its limit was
raised; so for those slots the position limit is the binding cap, and the
kicker's has no fixed one at least that far. Running back, receiver, flex and
bench counts were not tried. In a drafted league, raising kicker and tight end
slots was refused; bench and IR counts, which ESPN says can grow in season,
were not tried. The game start limit test cannot tell whether a limit refuses
lineup moves, since nothing had counted against it; what it does needs a played
week (§6).

## 6. What this did not settle

- **What a game start limit does to scoring (`LINE-C11`).** Three slots in
  League 1 carry limits of 1 against stats 0, 33 and 210 through week 13, and
  the week's scores are read before and after. #581 records it.
- **Whether a team at its trade limit can accept an offer sent to it, and what
  the league manager can do under a limit of 0.**
- **Whether ESPN's trade task executes a trade before its review ends**, or only
  writes the record early.
- **Who can see a free agent budget bid before the run (`WAIV-C31`).** It runs
  in League 6 on December 3 and 4; #581 records it.
