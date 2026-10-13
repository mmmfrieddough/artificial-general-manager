# Trades, review, veto, and deadlines (MECH-TRAD)

## Core mechanics

A trade moves players between two teams and passes through four states:

**proposed → accepted → under review → processed**, with cancellation, decline,
expiry, or veto ending it at various points.

The proposing manager selects players to receive and must give up at least one
player in return. An unanswered offer is cancelled automatically, 48 hours after it was sent, a span no league setting carries
[observed].

Acceptance does not complete a trade. Once accepted, the whole league is
notified and a **review period** begins during which uninvolved managers may
vote against it. Its length is the league's configured count of
hours, and that count governs: ESPN also states a fixed 48 hours, which does not
bind under a shorter setting [observed]. If the veto threshold is not
reached — including when nobody votes at all — the trade proceeds.
A vote to uphold is recorded, but it neither ends the review early nor offsets
a veto [observed].

**In season, a review that would end after any traded player's game has kicked
off waits for the scoring period to end.** The trade then processes in ESPN's
overnight run that opens the next period, so every player in it stays with his
team for the rest of the week, and ESPN publishes that time on the pending
trade [observed].

ESPN gives the default veto threshold as **50% of the teams not involved in the
trade**, four votes in a ten-team league, but its own format defaults do not
follow that percentage at every league size [contradictory]. What
the platform enforces is the configured count. ESPN states that the two teams
in the trade cannot vote, yet a veto from one of them has been accepted and
counted [contradictory]. A team with several co-managers still gets
one vote. An LM may raise or lower the threshold.

The **trade deadline** ends trading for the season. After it passes, offers can
neither be sent nor accepted; adds and drops through waivers and free agency
continue unaffected.

Traded players arrive on the receiving team's **bench** and must be moved into
the lineup manually.

## Concepts and terminology

**Trade review period** is the window for uninvolved managers to vote.
**Veto** cancels an accepted trade; **uphold** is the affirmative vote.
**Push through** is the LM action that completes a trade before its review
period elapses.

## Controlling settings

| Setting | Values | Lock point |
| --- | --- | --- |
| Trade Deadline | A date and time; ESPN sets a default for Standard leagues | Never locks |
| Trade Review Period | A count of hours; ESPN's menu offers 1, 2, or 3 days, or No Trade Review [contradictory] | Never locks |
| Votes Required to Veto Trade | Threshold count | Never locks |
| Trade Limit | No Trades, No Limit (default), or a specific number | Never locks |

**No Trades** in an LM league leaves only the LM able to move players between
teams. A team reaching a numeric trade limit may no longer propose
or accept trades, but its waiver and free-agent activity is unaffected.

A settings change while a trade is pending does not apply to that trade: it is
grandfathered to the settings in force when it was accepted.

## Lifecycle and timing

1. A manager proposes; the offer appears as a pending move on both teams.
2. The recipient accepts, declines, or lets it expire.
3. On acceptance the league is emailed and review begins.
4. Uninvolved managers vote to uphold or veto. An uphold changes no outcome
   [observed].
5. At the end of the review period, the trade processes unless vetoed. The
   processing time is the acceptance time plus the review period, so a trade
   accepted at 8:30 p.m. under a two-day review processes at 8:30 p.m. two days
   later. In season, a review that would end after a traded
   player's kickoff runs instead to the end of the scoring period
   [observed].
6. Players land on the receiving benches.

Around the deadline, ESPN states the rule as: trades must be **accepted**
before the deadline, voting must be **finished** before it, and LM vetoes and
upholds must be **executed** before it — while a trade accepted in time still
**processes** normally afterwards. Where the review period would run
past the deadline, the deadline is what ends the voting. ESPN's worked example
takes a trade accepted under a two-day review, closes voting at the next day's
deadline, and processes the trade on schedule the day after.

## Legality and enforcement

Position limits apply: a trade pushing a roster past a limit for a player's
primary position requires dropping a player of that position first.

A pending trade reserves roster space, and an imbalanced pending trade can
therefore cause a waiver claim to be rejected for exceeding maximum roster size.

Severely unbalanced trades are a conduct matter, not merely a competitive one;
ESPN names one-sided trades as an example of collusion, and Standard-league
members are expected to veto them (`MECH-COND`).

## Interactions

- Players acquired by trade do not count against acquisition or signing limits
  (`MECH-WAIV`).
- Trades of **draft picks** are a separate pre-draft mechanism with its own
  rules; see `MECH-DRFT`.
- The transaction counter increments for both teams on each trade, and the LM
  can adjust the recorded number (`MECH-WAIV`).

## Failure behavior

- An offer left unanswered expires and disappears from both teams,
  48 hours after it was sent [observed].
- A trade reaching the veto threshold is cancelled immediately.
- A declined trade notifies the proposer by email.
- If an LM wants to act on a trade after the deadline has passed, the only
  documented route is extending the deadline — and ESPN states the deadline
  **cannot be reverted** to its original value afterwards.

## Edge cases

- In an LM league the LM holds final authority over any trade, may veto or
  uphold irrespective of the vote, and can see the running vote tally before
  the trade resolves.
- With review set to No Trade Review, accepted trades process without a voting
  window.
