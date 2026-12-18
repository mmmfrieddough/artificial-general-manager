# Trades, review, veto, and deadlines (MECH-TRAD)

## Core mechanics

A trade moves players between two teams and passes through four states:

**proposed → accepted → under review → processed**, with cancellation, decline,
expiry, or veto ending it at various points.

The proposing manager selects players to receive and must give up at least one
player in return. An unanswered offer is cancelled automatically at the expiry its proposer set when sending it, or 48 hours after it
was sent where none was set, and at the trade deadline if that comes first. The expiry is fixed when the offer is made, so a
deadline moved later afterwards does not extend it, and leagues cannot change
the 48 hours.

Acceptance does not complete a trade, and neither side can withdraw it once
given; only a veto stops it. Acceptance also cancels the
other pending offers that share players with it, and the proposing team cannot
put its players from it into another offer until the trade ends; the accepting
team's players read as trade-locked too. The whole league is notified
and a **review period** begins during which the league's managers may vote
against it. It lasts the league's configured number of hours. If the veto threshold is not reached — including when
nobody votes at all — the trade proceeds. A vote to uphold is recorded, but it
neither ends the review early nor offsets a veto.

**In season, a review that would end after any traded player's game has kicked
off waits for the scoring period to end.** The trade then processes in ESPN's
overnight run that opens the next period, so every player in it stays with his
team for the rest of the week, and ESPN publishes that time on the pending
trade. An offer can still be made and accepted after a
player in it has kicked off, his game in progress or finished, so the other
manager can accept knowing how that game went.

The veto threshold is a league setting; read it from the league. Any team may vote, including the
two in the trade, and a veto from one of them counts toward the threshold. A team with several co-managers still gets one vote. An LM
may raise or lower the threshold.

The **trade deadline** ends trading to the second. From then every trade write
is refused with `TRAN_TRADE_DEADLINE_PASSED`: offers, acceptances, declines,
withdrawals, votes, and the LM's vetoes, approvals and own trades. Adds, drops
and waiver claims go on, a claim filed after the deadline being decided at the
next run like any other, and an LM can still add a player another team has
dropped straight onto a team. Nothing in the
league's reads marks trading as closed; only the deadline itself, against the
clock, says so.

A traded player goes straight into a **starting slot** his new team has open
and he can fill, his own position's slot before the flex, and to the bench only
where none is open. A slot a departing player leaves that nobody arriving can
fill stays empty until the manager fills it.

## Concepts and terminology

**Trade review period** is the window for the league's managers to vote.
**Veto** cancels an accepted trade; **uphold** is the affirmative vote.
**Push through** is the LM action that completes a trade before its review
period elapses.

## Controlling settings

| Setting | Values | Lock point |
| --- | --- | --- |
| Trade Deadline | A date and time; ESPN sets a default for Standard leagues | Never locks |
| Trade Review Period | A count of hours; ESPN's menu offers 1, 2, or 3 days, or No Trade Review | Never locks |
| Votes Required to Veto Trade | Threshold count | Never locks |
| Trade Limit | No Trades, No Limit (default), or a specific number | Never locks |
| Lock Transactions for Eliminated Teams During Playoffs | Yes or No (default), with the place a team must still be eligible for to stay free, under Lock Teams Not Eligible for | Unpublished |

**No Trades** in an LM league leaves only the LM able to move players between
teams; a limit of 0 refused an owner's offer. A team
reaching a numeric trade limit may no longer propose or accept trades, but its
waiver and free-agent activity is unaffected. A trade counts toward
both teams' limits from the moment it is accepted, and a veto gives the count
back. A team at its limit can neither send an offer nor have one of its own
accepted, and is refused with `TRAN_TRADE_TRADE_LIMIT_EXCEEDED`; another team
can still send it one.

A settings change while a trade is pending does not apply to that trade: it is
grandfathered to the settings in force when it was accepted.

## Lifecycle and timing

1. A manager proposes; the offer appears as a pending move on both teams.
   ESPN's trade screen keeps it open for one to seven days, two by default, and
   any later time before the deadline can be set.
2. The recipient accepts, declines, or lets it expire. There is no counter-offer
   of its own: ESPN's Decline & Counter declines the offer and opens a new one
   to the same team, which stands on its own.
3. On acceptance the league is emailed and review begins.
4. Managers vote to uphold or veto, the trade's own two included.
5. At the end of the review period, the trade processes unless vetoed. The
   processing time is the acceptance time plus the review period, so a trade
   accepted at 8:30 p.m. under a two-day review processes at 8:30 p.m. two days
   later. In season, a review that would end after a traded
   player's kickoff runs instead to the end of the scoring period.
6. Each arriving player takes an open starting slot he can fill, whether the
   trade opened it or it was already empty, or the bench where none is open.
   Several arriving are seated one at a time in the order the offer lists them.

Around the deadline, a trade must be **accepted** before it, and votes and the
LM's vetoes and approvals must be cast before it. A trade accepted in time
still **executes** around the end of its review, and once the deadline has
passed nobody can stop it. Where the review period would
run past the deadline, the deadline is what ends the voting. For example, a
trade accepted under a two-day review the day before the deadline has its
voting closed at the deadline and processes on schedule the day after.

## Legality and enforcement

Position limits apply to the roster each side would be left with, counted at
every position: an offer is refused when the proposing side's would go over,
and an acceptance when the accepting side's would. A drop of a player at that
position may ride in the proposal, or in the acceptance for the accepting side,
and clears it. Neither an offer standing nor a trade under review counts toward
a limit, so each is judged against the rosters as they stand.

A drop either side carries in a trade, needed or not, is executed only when
the trade executes, at the end of its review or when it is pushed through, and
the player goes to waivers like any dropped player. A trade withdrawn,
declined, vetoed, or left to expire leaves him on his team. While the offer
stands he is still the proposer's to move, and dropping him on his own
withdraws the offer. From acceptance he is trade-locked like the traded
players: he can be moved within the lineup but not dropped apart from the trade.

A pending trade reserves roster space, and an imbalanced pending trade can
therefore cause a waiver claim to be rejected for exceeding maximum roster size.

A team with an ineligible player in an IR/IL slot can neither offer nor accept a
trade, except an offer that sends that player away. That offer still needs
roster room for whoever arrives, because the IR/IL slot was never counted
against the roster limit (`MECH-IRIL`).

With Lock Transactions for Eliminated Teams During Playoffs on, a team that
missed the playoffs or has been knocked out of them, and is no longer eligible
for the place the league chose, can neither propose nor accept a trade during
the playoff weeks. ESPN switches the lock on at the deepest place it offers,
fifth with six playoff teams, and every team is free again once the season is
over.

Severely unbalanced trades are a conduct matter, not merely a competitive one;
one-sided trades are an example of collusion, and Standard-league
members are expected to veto them (`MECH-COND`).

## Interactions

- Players acquired by trade do not count against acquisition or signing limits
  (`MECH-WAIV`).
- Trades of **draft picks** are a separate pre-draft mechanism with its own
  rules; see `MECH-DRFT`.
- The transaction counter increments for both teams on each trade, and the LM
  can adjust the recorded number (`MECH-WAIV`).

## Failure behavior

- An offer left unanswered expires and disappears from both teams.
- A trade reaching the veto threshold is cancelled immediately.
- A declined trade notifies the proposer by email.
- If an LM wants to act on a trade after the deadline has passed, the only
  route is moving the deadline to a later time, which reopens trading for
  everyone. A deadline can be set to any future moment, earlier or later than
  the current one, but never to one already past, so a passed deadline
  **cannot be restored**.

## Edge cases

- In an LM league the LM holds final authority over any trade, may veto or
  uphold irrespective of the vote, and can see the running vote tally before
  the trade resolves.
- An LM cannot push a trade through while any player in it is locked for the
  scoring period; it waits out its review like any other.
- With review set to No Trade Review, accepted trades process without a voting
  window.
