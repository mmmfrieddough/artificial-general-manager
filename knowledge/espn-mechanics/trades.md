---
id: MECH-TRAD
title: Trades, review, veto, and deadlines
topics: [trades, trade-review, veto, trade-deadline, trade-limit, pending-trades]
applicability: ESPN Fantasy Football; review and veto settings are LM-configurable
season: 2026
last_verified: 2026-12-18
evidence:
  - SRC-HC-115003850331
  - SRC-HC-115003850351
  - SRC-HC-115003850391
  - SRC-HC-115003903111
  - SRC-HC-360000036731
  - SRC-HC-360000036751
  - SRC-HC-360000041232
  - SRC-HC-360012409752
  - SRC-HC-360012530592
  - SRC-HC-360029528571
  - SRC-HC-47090276933908
  - SRC-HC-47186990340372
  - SRC-HC-47191636761492
  - SRC-OBS-CLIENTBRACKET-20261206
  - SRC-OBS-DEADLINE-20261202
  - SRC-OBS-DEFAULTS-20260901
  - SRC-OBS-IRHEALTHY-20261123
  - SRC-OBS-IRSWAP-20261124
  - SRC-OBS-POSLIMITS-20261215
  - SRC-OBS-TRADECOUNTER-20261218
  - SRC-OBS-TRADEDROPS-20261218
  - SRC-OBS-TRADEKICKOFF-20261020
  - SRC-OBS-TRADES-20261004
  - SRC-OBS-TRADESLOTS-20261018
---

# Trades, review, veto, and deadlines

## Core mechanics

A trade moves players between two teams and passes through four states
[TRAD-C01]:

**proposed → accepted → under review → processed**, with cancellation, decline,
expiry, or veto ending it at various points.

The proposing manager selects players to receive and must give up at least one
player in return [TRAD-C02]. An unanswered offer is cancelled automatically
[TRAD-C03] at the expiry its proposer set when sending it, or 48 hours after it
was sent where none was set, and at the trade deadline if that comes first
[TRAD-C41 · observed]. The expiry is fixed when the offer is made, so a
deadline moved later afterwards does not extend it, and leagues cannot change
the 48 hours [TRAD-C28 · observed].

Acceptance does not complete a trade, and neither side can withdraw it once
given; only a veto stops it [TRAD-C32 · observed]. Acceptance also cancels the
other pending offers that share players with it, and the proposing team cannot
put its players from it into another offer until the trade ends; the accepting
team's players read as trade-locked too [TRAD-C36 · observed]. The whole league is notified
and a **review period** begins during which the league's managers may vote
against it [TRAD-C04]. It lasts the league's configured number of hours
[TRAD-C26 · observed]. If the veto threshold is not reached — including when
nobody votes at all — the trade proceeds [TRAD-C05]. A vote to uphold is recorded, but it
neither ends the review early nor offsets a veto [TRAD-C30 · observed].

**In season, a review that would end after any traded player's game has kicked
off waits for the scoring period to end.** The trade then processes in ESPN's
overnight run that opens the next period, so every player in it stays with his
team for the rest of the week, and ESPN publishes that time on the pending
trade [TRAD-C31 · observed]. An offer can still be made and accepted after a
player in it has kicked off, his game in progress or finished, so the other
manager can accept knowing how that game went [TRAD-C34 · observed].

The veto threshold is a league setting; read it from the league
[TRAD-C06 · observed]. Any team may vote, including the
two in the trade, and a veto from one of them counts toward the threshold
[TRAD-C29 · observed]. A team with several co-managers still gets one vote. An LM
may raise or lower the threshold [TRAD-C07].

The **trade deadline** ends trading to the second. From then every trade write
is refused with `TRAN_TRADE_DEADLINE_PASSED`: offers, acceptances, declines,
withdrawals, votes, and the LM's vetoes, approvals and own trades. Adds, drops
and waiver claims go on, a claim filed after the deadline being decided at the
next run like any other, and an LM can still add a player another team has
dropped straight onto a team [TRAD-C08 · observed]. Nothing in the
league's reads marks trading as closed; only the deadline itself, against the
clock, says so [TRAD-C37 · observed].

A traded player goes straight into a **starting slot** his new team has open
and he can fill, his own position's slot before the flex, and to the bench only
where none is open. A slot a departing player leaves that nobody arriving can
fill stays empty until the manager fills it [TRAD-C09 · observed].

## Concepts and terminology

**Trade review period** is the window for the league's managers to vote.
**Veto** cancels an accepted trade; **uphold** is the affirmative vote.
**Push through** is the LM action that completes a trade before its review
period elapses [TRAD-C10].

## Controlling settings

| Setting | Values | Lock point |
| --- | --- | --- |
| Trade Deadline | A date and time; ESPN sets a default for Standard leagues | Never locks [TRAD-C11] |
| Trade Review Period | A count of hours; ESPN's menu offers 1, 2, or 3 days, or No Trade Review [TRAD-C26 · observed] | Never locks [TRAD-C12] |
| Votes Required to Veto Trade | Threshold count | Never locks [TRAD-C07] |
| Trade Limit | No Trades, No Limit (default), or a specific number | Never locks [TRAD-C13] |
| Lock Transactions for Eliminated Teams During Playoffs | Yes or No (default), with the place a team must still be eligible for to stay free, under Lock Teams Not Eligible for | Unpublished [TRAD-C39] |

**No Trades** in an LM league leaves only the LM able to move players between
teams [TRAD-C13]; a limit of 0 refused an owner's offer [TRAD-C38 · observed]. A team
reaching a numeric trade limit may no longer propose or accept trades, but its
waiver and free-agent activity is unaffected [TRAD-C13]. A trade counts toward
both teams' limits from the moment it is accepted, and a veto gives the count
back. A team at its limit can neither send an offer nor have one of its own
accepted, and is refused with `TRAN_TRADE_TRADE_LIMIT_EXCEEDED`; another team
can still send it one [TRAD-C38 · observed].

A settings change while a trade is pending does not apply to that trade: it is
grandfathered to the settings in force when it was accepted [TRAD-C14].

## Lifecycle and timing

1. A manager proposes; the offer appears as a pending move on both teams.
   ESPN's trade screen keeps it open for one to seven days, two by default, and
   any later time before the deadline can be set [TRAD-C41 · observed].
2. The recipient accepts, declines, or lets it expire. There is no counter-offer
   of its own: ESPN's Decline & Counter declines the offer and opens a new one
   to the same team, which stands on its own [TRAD-C42 · observed].
3. On acceptance the league is emailed and review begins.
4. Managers vote to uphold or veto, the trade's own two included [TRAD-C29 · observed].
5. At the end of the review period, the trade processes unless vetoed. The
   processing time is the acceptance time plus the review period, so a trade
   accepted at 8:30 p.m. under a two-day review processes at 8:30 p.m. two days
   later [TRAD-C15]. In season, a review that would end after a traded
   player's kickoff runs instead to the end of the scoring period
   [TRAD-C31 · observed].
6. Each arriving player takes an open starting slot he can fill, whether the
   trade opened it or it was already empty, or the bench where none is open.
   Several arriving are seated one at a time in the order the offer lists them
   [TRAD-C09 · observed].

Around the deadline, a trade must be **accepted** before it, and votes and the
LM's vetoes and approvals must be cast before it. A trade accepted in time
still **executes** around the end of its review, and once the deadline has
passed nobody can stop it [TRAD-C16 · observed]. Where the review period would
run past the deadline, the deadline is what ends the voting. For example, a
trade accepted under a two-day review the day before the deadline has its
voting closed at the deadline and processes on schedule the day after
[TRAD-C27 · observed].

## Legality and enforcement

Position limits apply to the roster each side would be left with, counted at
every position: an offer is refused when the proposing side's would go over,
and an acceptance when the accepting side's would. A drop of a player at that
position may ride in the proposal, or in the acceptance for the accepting side,
and clears it. Neither an offer standing nor a trade under review counts toward
a limit, so each is judged against the rosters as they stand
[TRAD-C17 · observed].

A drop either side carries in a trade, needed or not, is executed only when
the trade executes, at the end of its review or when it is pushed through, and
the player goes to waivers like any dropped player. A trade withdrawn,
declined, vetoed, or left to expire leaves him on his team. While the offer
stands he is still the proposer's to move, and dropping him on his own
withdraws the offer. From acceptance he is trade-locked like the traded
players: he can be moved within the lineup but not dropped apart from the trade
[TRAD-C40 · observed].

A pending trade reserves roster space, and an imbalanced pending trade can
therefore cause a waiver claim to be rejected for exceeding maximum roster size
[TRAD-C18].

A team with an ineligible player in an IR/IL slot can neither offer nor accept a
trade, except an offer that sends that player away. That offer still needs
roster room for whoever arrives, because the IR/IL slot was never counted
against the roster limit (`MECH-IRIL`) [TRAD-C35 · observed].

With Lock Transactions for Eliminated Teams During Playoffs on, a team that
missed the playoffs or has been knocked out of them, and is no longer eligible
for the place the league chose, can neither propose nor accept a trade during
the playoff weeks. ESPN switches the lock on at the deepest place it offers,
fifth with six playoff teams, and every team is free again once the season is
over [TRAD-C39].

Severely unbalanced trades are a conduct matter, not merely a competitive one;
one-sided trades are an example of collusion, and Standard-league
members are expected to veto them (`MECH-COND`) [TRAD-C19].

## Interactions

- Players acquired by trade do not count against acquisition or signing limits
  (`MECH-WAIV`) [TRAD-C20].
- Trades of **draft picks** are a separate pre-draft mechanism with its own
  rules; see `MECH-DRFT`.
- The transaction counter increments for both teams on each trade, and the LM
  can adjust the recorded number (`MECH-WAIV`) [TRAD-C21].

## Failure behavior

- An offer left unanswered expires and disappears from both teams [TRAD-C03].
- A trade reaching the veto threshold is cancelled immediately [TRAD-C22].
- A declined trade notifies the proposer by email [TRAD-C23].
- If an LM wants to act on a trade after the deadline has passed, the only
  route is moving the deadline to a later time, which reopens trading for
  everyone. A deadline can be set to any future moment, earlier or later than
  the current one, but never to one already past, so a passed deadline
  **cannot be restored** [TRAD-C24 · observed].

## Edge cases

- In an LM league the LM holds final authority over any trade, may veto or
  uphold irrespective of the vote, and can see the running vote tally before
  the trade resolves [TRAD-C25].
- An LM cannot push a trade through while any player in it is locked for the
  scoring period; it waits out its review like any other
  [TRAD-C33 · observed].
- With review set to No Trade Review, accepted trades process without a voting
  window [TRAD-C12].

## Evidence and unknowns

ESPN's trade-review article states both that the review period is an LM setting
of 1, 2, or 3 days and, three paragraphs later, that "there is a 48-hour trade
review period after a trade is accepted". The setting is an hours count with no
mode field beside it, so the menu of days is the interface rather than the
field, and 48 hours does not bind beneath it [TRAD-C26 · observed]. See
`evidence/contradictions.md` C-05 and `evidence/observations.md` O-07 and O-15.

ESPN's veto article says traded players stay on the bench until their
manager moves them. Every arrival in the trades staged to test it took an open
starting slot he could fill instead, and went to the bench only where none was
[TRAD-C09 · observed]. See `evidence/observations.md` O-19. Not observed for
where a player lands: the order among slots shared by fewer positions than the
flex, such as RB/WR or OP, and a trade executing in the overnight run that
opens a period.

Not observed for the in-season deferral: whether the trigger is the kickoff or
the player's lock, a window ending exactly at a kickoff, a period whose last
game is not on a Monday, an acceptance after the period's last game but before
the run that ends it, and an offer made after every one of its players has
kicked off [TRAD-C31 · observed]. See `evidence/observations.md`
O-20 for offers made and accepted after kickoff [TRAD-C34 · observed].

The deadline was staged in three test leagues at ESPN's default and in one at
times its LM set, and a trade limit in one [TRAD-C08 · observed]
[TRAD-C38 · observed]. Not observed: whether a team at its trade limit can
accept an offer another team sent it, and an LM dropping another team's player
after the deadline. ESPN's trade task wrote the execution of 1-hour trades up
to three minutes before their reviews ended, and of 24-hour trades 22 to 24
seconds before, so whether a trade can take effect early is open. See
`evidence/observations.md` O-26 and O-27.

Position limits were staged in a test league on December 15, 2026: an offer
whose proposer would hold one kicker over the limit was refused, the same offer
with the proposer's own kicker dropped in the proposal was taken, and an offer
leaving the other side over a limit was taken. With two offers and a trade under
review each bringing one team a kicker, every one was taken against a limit of
two [TRAD-C17 · observed]. Not observed: what happens when two trades that each
passed would together leave a roster over a limit as the second executes. See
`evidence/observations.md` O-36.

Drops carried in trades were staged in a test league on December 18, 2026:
drops on the offer and on the acceptance, the trade then withdrawn, declined,
vetoed, left to expire, pushed through, or left to run out a one-hour review.
Each drop executed with the trade that executed and with no other, and an
acceptance over a running back limit was taken only with a running back
dropped in it [TRAD-C17 · observed] [TRAD-C40 · observed]. The offer left to
expire lapsed at a trade deadline set minutes ahead. Not observed: an offer
reaching its own 48 hours, a drop needed for roster room rather than a position
limit, a drop player traded elsewhere while an offer carrying him stands, a
drop the proposer names from the other team, and a trade executing in the
overnight run that opens a period. See `evidence/observations.md` O-40.

Offers with chosen expiries, and counters, were staged in a test league on
December 18, 2026, beside ESPN's web client read for what its trade pages send.
Expiries a day, seven days and ten days ahead were kept as sent, one past the
deadline was cut to it, one already past was replaced by the 48 hours, and an
offer given four minutes lapsed then [TRAD-C41 · observed]. ESPN refused a
counter as a request type of its own; a proposal naming the offer it answered
was taken and left that offer standing [TRAD-C42 · observed]. Not observed:
whether anything happens to an offer at a traded player's kickoff, and what
ESPN's own pages show of a proposal naming another offer. See
`evidence/observations.md` O-41.

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| TRAD-C01 | documented | SRC-HC-360000036731, SRC-HC-115003850391 | Trade states from proposal to processing. |
| TRAD-C02 | documented | SRC-HC-115003850391 | At least one player must be given up. |
| TRAD-C03 | documented | SRC-HC-115003850391, SRC-HC-360000036731 | Unanswered offers auto-cancel after a set number of days. |
| TRAD-C04 | documented | SRC-HC-360000036731, SRC-HC-115003850351 | League-wide notification and review window on acceptance. |
| TRAD-C05 | documented | SRC-HC-47191636761492 | Below-threshold or zero votes means the trade proceeds. |
| TRAD-C06 | observed | SRC-HC-115003850351, SRC-HC-47191636761492, SRC-OBS-DEFAULTS-20260901 | ESPN's articles give 50% of uninvolved teams; its format defaults set 4 for both ten and eighteen teams. See `evidence/observations.md` O-07. |
| TRAD-C07 | documented | SRC-HC-47191636761492, SRC-HC-360012409752 | LM-adjustable veto threshold; never locks. |
| TRAD-C08 | observed | SRC-HC-115003850331, SRC-HC-47090276933908, SRC-OBS-DEADLINE-20261202 | Every trade write was refused from the deadline's second, the LM's included; an owner's add and drop, a claim filed and an LM's add went through, and the claim was decided at the next run. |
| TRAD-C09 | observed | SRC-HC-115003850351, SRC-OBS-TRADESLOTS-20261018 | ESPN's article says the bench; every arrival took an open starting slot he could fill, and the bench only where none was. |
| TRAD-C10 | documented | SRC-HC-360000036731 | LM can push a trade through before review elapses. |
| TRAD-C11 | documented | SRC-HC-47090276933908, SRC-HC-360012409752 | ESPN sets the Standard default; LM-adjustable; never locks. |
| TRAD-C12 | documented | SRC-HC-360000036731 | Review-period options including No Trade Review. |
| TRAD-C13 | documented | SRC-HC-360000036751 | Trade-limit options and their effects. |
| TRAD-C14 | documented | SRC-HC-115003850351 | Pending trades are grandfathered to the settings at acceptance. |
| TRAD-C15 | documented | SRC-HC-115003850331 | Processing time is acceptance plus the review period. |
| TRAD-C16 | observed | SRC-HC-115003850331, SRC-HC-47090276933908, SRC-OBS-DEADLINE-20261202 | Trades accepted before the deadline executed around their reviews' ends after it, 1-hour and 24-hour reviews alike; votes and LM vetoes and approvals were refused after it. |
| TRAD-C17 | observed | SRC-HC-115003850391, SRC-OBS-POSLIMITS-20261215, SRC-OBS-TRADEDROPS-20261218 | Each side is judged on the whole roster it would be left with, the proposer at the offer and the accepter at acceptance; a drop in the proposal or the acceptance clears it; nothing pending counts. |
| TRAD-C18 | documented | SRC-HC-360029528571 | Pending imbalanced trades can block a waiver claim. |
| TRAD-C19 | documented | SRC-HC-115003850391, SRC-HC-115003903111, SRC-HC-115003850351 | Severely unbalanced trades treated as collusion; Standard members expected to veto. |
| TRAD-C20 | documented | SRC-HC-360000041232 | Trade-acquired players do not count against signing limits. |
| TRAD-C21 | documented | SRC-HC-47186990340372 | Trade counter increments for both teams; LM-adjustable. |
| TRAD-C22 | documented | SRC-HC-115003850351 | Reaching the threshold cancels immediately. |
| TRAD-C23 | documented | SRC-HC-360000036731 | Rejection emails the proposer. |
| TRAD-C24 | observed | SRC-HC-115003850331, SRC-OBS-DEADLINE-20261202 | A passed deadline moved later reopened trading; any future moment was accepted, a past one refused. |
| TRAD-C25 | documented | SRC-HC-115003850351, SRC-HC-360012530592 | LM final authority and visibility of the tally. |
| TRAD-C26 | observed | SRC-HC-360000036731, SRC-OBS-DEFAULTS-20260901, SRC-OBS-TRADES-20261004 | The setting is an hours count and governs; a one-hour window processed after one hour. |
| TRAD-C27 | observed | SRC-HC-115003850331, SRC-OBS-DEADLINE-20261202 | Voting closed at the deadline; 1-hour trades straddling it executed with `processDate` at their reviews' ends. |
| TRAD-C28 | observed | SRC-OBS-TRADES-20261004, SRC-OBS-DEADLINE-20261202, SRC-OBS-TRADECOUNTER-20261218 | Offers sent with no expiry lapse 48 hours after they are sent, or at the deadline in force then if sooner; no setting carries the span, and moving the deadline does not move it. |
| TRAD-C29 | observed | SRC-HC-115003850351, SRC-HC-47191636761492, SRC-OBS-TRADES-20261004 | ESPN excludes the trade's own teams from voting; a party's veto was accepted and counted, in an LM league with a veto threshold of 1 or 2. |
| TRAD-C30 | observed | SRC-OBS-TRADES-20261004 | An uphold vote is recorded, ends no review early and offsets no veto. |
| TRAD-C31 | observed | SRC-OBS-TRADES-20261004, SRC-OBS-TRADEKICKOFF-20261020 | In season, a review outlasting a traded player's kickoff runs to the period's end. |
| TRAD-C32 | observed | SRC-OBS-TRADES-20261004 | Every attempt by either side to withdraw an accepted trade was refused; a veto ended it. |
| TRAD-C33 | observed | SRC-OBS-TRADESLOTS-20261018 | A league manager's push-through of a trade naming a locked player was refused. |
| TRAD-C34 | observed | SRC-OBS-TRADEKICKOFF-20261020 | An offer made or accepted after a traded player's kickoff, game in progress or finished, is accepted and waits for the period's end. |
| TRAD-C35 | observed | SRC-OBS-IRHEALTHY-20261123, SRC-OBS-IRSWAP-20261124 | A team with an ineligible IR occupant was refused every offer and acceptance but offers sending him away; with him unlocked, an offer and an acceptance were refused the same way. |
| TRAD-C36 | observed | SRC-OBS-IRHEALTHY-20261123, SRC-OBS-IRSWAP-20261124 | Acceptance cancelled the other pending offers sharing players with it, and the proposer's player in it was refused another offer until a veto ended it; the accepting team's player read `tradeLocked` but was not offered. |
| TRAD-C37 | observed | SRC-OBS-DEADLINE-20261202 | No settings, status, team or player field changed at the deadline but the pending lists; players were not marked trade-locked. |
| TRAD-C38 | observed | SRC-OBS-DEADLINE-20261202 | A trade counted from acceptance and a veto returned it; at the limit a team's offers and acceptances of its offers were refused, others' offers to it were not; a limit of 0 refused the one offer tried. |
| TRAD-C39 | documented | SRC-OBS-CLIENTBRACKET-20261206 | Help text and options on ESPN's settings page, off by default; the client counts a team able to trade only while it is not locked. Never yet seen locking a team. |
| TRAD-C40 | observed | SRC-OBS-TRADEDROPS-20261218 | Drops on an offer and an acceptance executed with a pushed-through trade and two that ran out their reviews; withdrawn, declined and expired offers and trades vetoed by a vote and by the LM left the players; a drop player dropped while his offer stood withdrew it, and was refused as trade-locked once it was accepted. |
| TRAD-C41 | observed | SRC-OBS-TRADECOUNTER-20261218 | A proposal's expiry was kept as sent, ten days included, cut to the deadline, and replaced by the 48 hours when already past; the offer lapsed at it; ESPN's client offers one to seven days, two by default. |
| TRAD-C42 | observed | SRC-OBS-TRADECOUNTER-20261218 | A counter type was refused as invalid input; ESPN's client counters with a decline and a fresh offer; a proposal naming the offer it answered left that offer standing. |
