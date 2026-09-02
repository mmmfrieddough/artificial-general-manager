---
id: MECH-TRAD
title: Trades, review, veto, and deadlines
topics: [trades, trade-review, veto, trade-deadline, trade-limit, pending-trades]
applicability: ESPN Fantasy Football; review and veto settings are LM-configurable
season: 2026
last_verified: 2026-08-15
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
  - SRC-OBS-DEFAULTS-20260901
---

# Trades, review, veto, and deadlines

## Core mechanics

A trade moves players between two teams and passes through four states
[TRAD-C01]:

**proposed → accepted → under review → processed**, with cancellation, decline,
expiry, or veto ending it at various points.

The proposing manager selects players to receive and must give up at least one
player in return [TRAD-C02]. An unanswered offer is cancelled automatically
after a configured number of days [TRAD-C03].

Acceptance does not complete a trade. Once accepted, the whole league is
notified and a **review period** begins during which uninvolved managers may
vote against it [TRAD-C04]. Its length is a configured value, carried as a
count of hours, and ESPN separately states it as a fixed 48 hours
[TRAD-C26 · contradictory]. If the veto threshold is not reached — including
when nobody votes at all — the trade proceeds [TRAD-C05].

ESPN gives the default veto threshold as **50% of the teams not involved in the
trade**, four votes in a ten-team league, but its own format defaults do not
follow that percentage at every league size [TRAD-C06 · contradictory]. What
the platform enforces is the configured count. The two teams in the trade
cannot vote, and a team with several co-managers still gets one vote. An LM may
raise or lower the threshold [TRAD-C07].

The **trade deadline** ends trading for the season. After it passes, offers can
neither be sent nor accepted; adds and drops through waivers and free agency
continue unaffected [TRAD-C08].

Traded players arrive on the receiving team's **bench** and must be moved into
the lineup manually [TRAD-C09].

## Concepts and terminology

**Trade review period** is the window for uninvolved managers to vote.
**Veto** cancels an accepted trade; **uphold** is the affirmative vote.
**Push through** is the LM action that completes a trade before its review
period elapses [TRAD-C10].

## Controlling settings

| Setting | Values | Lock point |
| --- | --- | --- |
| Trade Deadline | A date and time; ESPN sets a default for Standard leagues | Never locks [TRAD-C11] |
| Trade Review Period | A count of hours; ESPN's menu offers 1, 2, or 3 days, or No Trade Review [TRAD-C26 · contradictory] | Never locks [TRAD-C12] |
| Votes Required to Veto Trade | Threshold count | Never locks [TRAD-C07] |
| Trade Limit | No Trades, No Limit (default), or a specific number | Never locks [TRAD-C13] |

**No Trades** in an LM league leaves only the LM able to move players between
teams [TRAD-C13]. A team reaching a numeric trade limit may no longer propose
or accept trades, but its waiver and free-agent activity is unaffected
[TRAD-C13].

A settings change while a trade is pending does not apply to that trade: it is
grandfathered to the settings in force when it was accepted [TRAD-C14].

## Lifecycle and timing

1. A manager proposes; the offer appears as a pending move on both teams.
2. The recipient accepts, declines, or lets it expire.
3. On acceptance the league is emailed and review begins.
4. Uninvolved managers vote to uphold or veto.
5. At the end of the review period, the trade processes unless vetoed. The
   processing time is the acceptance time plus the review period, so a trade
   accepted at 8:30 p.m. under a two-day review processes at 8:30 p.m. two days
   later [TRAD-C15].
6. Players land on the receiving benches.

Around the deadline, ESPN states the rule as: trades must be **accepted**
before the deadline, voting must be **finished** before it, and LM vetoes and
upholds must be **executed** before it — while a trade accepted in time still
**processes** normally afterwards [TRAD-C16].

## Legality and enforcement

Position limits apply: a trade pushing a roster past a limit for a player's
primary position requires dropping a player of that position first [TRAD-C17].

A pending trade reserves roster space, and an imbalanced pending trade can
therefore cause a waiver claim to be rejected for exceeding maximum roster size
[TRAD-C18].

Severely unbalanced trades are a conduct matter, not merely a competitive one;
ESPN names one-sided trades as an example of collusion, and Standard-league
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
  documented route is extending the deadline — and ESPN states the deadline
  **cannot be reverted** to its original value afterwards [TRAD-C24].

## Edge cases

- In an LM league the LM holds final authority over any trade, may veto or
  uphold irrespective of the vote, and can see the running vote tally before
  the trade resolves [TRAD-C25].
- With review set to No Trade Review, accepted trades process without a voting
  window [TRAD-C12].

## Evidence and unknowns

ESPN's trade-review article states both that the review period is an LM setting
of 1, 2, or 3 days and, three paragraphs later, that "there is a 48-hour trade
review period after a trade is accepted" [TRAD-C26 · contradictory]. The two
cannot both hold. The setting is an hours count with no mode field beside it,
so the menu of days is the interface rather than the field. What stays open is
whether 48 hours binds underneath a shorter configured value. See
`evidence/contradictions.md` C-05 and `evidence/observations.md` O-07.

A second gap follows from the deadline rules. Where a trade is accepted shortly
before the deadline under a review period longer than the time remaining, ESPN
requires voting to finish before the deadline while its own worked examples
show processing occurring after it. What happens to the votes that cannot be
cast in time is not stated [TRAD-C27 · unresolved].

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| TRAD-C01 | documented | SRC-HC-360000036731, SRC-HC-115003850391 | Trade states from proposal to processing. |
| TRAD-C02 | documented | SRC-HC-115003850391 | At least one player must be given up. |
| TRAD-C03 | documented | SRC-HC-115003850391, SRC-HC-360000036731 | Unanswered offers auto-cancel after a set number of days. |
| TRAD-C04 | documented | SRC-HC-360000036731, SRC-HC-115003850351 | League-wide notification and review window on acceptance. |
| TRAD-C05 | documented | SRC-HC-47191636761492 | Below-threshold or zero votes means the trade proceeds. |
| TRAD-C06 | contradictory | SRC-HC-115003850351, SRC-HC-47191636761492, SRC-OBS-DEFAULTS-20260901 | ESPN publishes 50% of uninvolved teams, and defaults an 18-team format to 4. Involved teams excluded, one vote per team. See `evidence/observations.md` O-07. |
| TRAD-C07 | documented | SRC-HC-47191636761492, SRC-HC-360012409752 | LM-adjustable veto threshold; never locks. |
| TRAD-C08 | documented | SRC-HC-115003850331, SRC-HC-47090276933908 | Deadline ends trading; waivers and free agency continue. |
| TRAD-C09 | documented | SRC-HC-115003850351 | Traded players arrive on the bench. |
| TRAD-C10 | documented | SRC-HC-360000036731 | LM can push a trade through before review elapses. |
| TRAD-C11 | documented | SRC-HC-47090276933908, SRC-HC-360012409752 | ESPN sets the Standard default; LM-adjustable; never locks. |
| TRAD-C12 | documented | SRC-HC-360000036731 | Review-period options including No Trade Review. |
| TRAD-C13 | documented | SRC-HC-360000036751 | Trade-limit options and their effects. |
| TRAD-C14 | documented | SRC-HC-115003850351 | Pending trades are grandfathered to the settings at acceptance. |
| TRAD-C15 | documented | SRC-HC-115003850331 | Processing time is acceptance plus the review period. |
| TRAD-C16 | documented | SRC-HC-115003850331, SRC-HC-47090276933908 | Deadline applies to acceptance, voting, and LM action; processing may follow. |
| TRAD-C17 | documented | SRC-HC-115003850391 | Position limits apply to trades. |
| TRAD-C18 | documented | SRC-HC-360029528571 | Pending imbalanced trades can block a waiver claim. |
| TRAD-C19 | documented | SRC-HC-115003850391, SRC-HC-115003903111, SRC-HC-115003850351 | Severely unbalanced trades treated as collusion; Standard members expected to veto. |
| TRAD-C20 | documented | SRC-HC-360000041232 | Trade-acquired players do not count against signing limits. |
| TRAD-C21 | documented | SRC-HC-47186990340372 | Trade counter increments for both teams; LM-adjustable. |
| TRAD-C22 | documented | SRC-HC-115003850351 | Reaching the threshold cancels immediately. |
| TRAD-C23 | documented | SRC-HC-360000036731 | Rejection emails the proposer. |
| TRAD-C24 | documented | SRC-HC-115003850331 | Extending the deadline is irreversible. |
| TRAD-C25 | documented | SRC-HC-115003850351, SRC-HC-360012530592 | LM final authority and visibility of the tally. |
| TRAD-C26 | contradictory | SRC-HC-360000036731, SRC-OBS-DEFAULTS-20260901 | The setting is an hours count; whether the stated fixed 48 hours binds under it is unresolved. |
| TRAD-C27 | unresolved | SRC-HC-115003850331 | Outcome when the review window outruns the deadline. |
