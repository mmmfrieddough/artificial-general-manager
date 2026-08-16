---
id: MECH-COND
title: Conduct guidance and enforcement boundaries
topics: [conduct, fair-play, collusion, tanking, roster-dumping, enforcement]
applicability: ESPN Fantasy Football, all league types
season: 2026
last_verified: 2026-08-15
evidence:
  - SRC-HC-115003845711
  - SRC-HC-115003850351
  - SRC-HC-115003850391
  - SRC-HC-115003862932
  - SRC-HC-115003903111
  - SRC-HC-115003903131
  - SRC-HC-115003915372
  - SRC-HC-115003927711
  - SRC-HC-115003927771
  - SRC-HC-115003939052
  - SRC-HC-47159628847508
---

# Conduct guidance and enforcement boundaries

## Core mechanics

Conduct rules are **guidance backed by sanctions**, not platform constraints.
Almost nothing here is mechanically prevented: the platform will let a manager
make a lopsided trade, tank a matchup, or dump a roster. What follows is
punishment after the fact, applied by people [COND-C01 · inferred].

Distinguishing the two is the whole point of this module. A thing ESPN
*enforces* fails with an error; a thing ESPN *prohibits* succeeds and may cost
the manager their team.

ESPN's prohibited conduct [COND-C02]:

| Category | Rule | Documented sanction |
| --- | --- | --- |
| Multiple teams | One person may not control more than one team in a league | Team cancellation and expulsion |
| Collusion | Moves benefiting another team without improving one's own, including one-sided trades and dropping a player for another team to claim | Team cancellation and a ban from future ESPN Fantasy games |
| Impeding | Tanking to deny an opponent a playoff berth; cycling players through free agency to make them unavailable | Grounds for expulsion |
| Roster dumping | Dumping players into the pool to undermine the league | May be expelled |
| Manager interaction | Threats and obscenities toward other managers | Warning, or permanent ban from ESPN and Disney sites |
| Offensive language | Derogatory posts, league names, or team names, anywhere in the product | Zero tolerance; ban |
| Inactivity | Extended inactivity | Contact, then reassignment of the team |

**The three that constrain ordinary play** are collusion, impeding, and roster
dumping. Each targets an action that would otherwise look like a legal
transaction, and each is judged by intent rather than by shape.

## Concepts and terminology

**Collusion** is defined by motive: acting to benefit another team without
trying to improve one's own position [COND-C03]. **Impeding** is acting to
worsen another team's position rather than to improve one's own [COND-C04].
**Roster dumping** is discarding one's own roster to the pool [COND-C05].

The common thread: a transaction is suspect when its explanation lies in
someone else's outcome rather than one's own.

## Controlling settings

Conduct rules are not settings and cannot be turned off. Two settings touch the
same ground mechanically:

- The **Undroppable Players List** blocks the drop-for-a-friend pattern
  directly; ESPN names that exact scenario as its rationale. An LM league may
  disable it (`MECH-WAIV`) [COND-C06].
- **Trade review and veto** exist "in order to prevent collusion", and
  Standard-league members are *expected* to veto unfair or collusive trades
  (`MECH-TRAD`) [COND-C07].

## Lifecycle and timing

Reporting and adjudication follow the league type [COND-C08]:

- **Standard league** — ESPN is the commissioner and the first point of
  contact.
- **LM league** — the League Manager handles day-to-day conduct, communication,
  and fair play; ESPN is a backstop.

Inactivity has a defined escalation: notification to the email on record, then
reassignment of the team if inactivity continues [COND-C09].

## Legality and enforcement

Sanctions ESPN documents: team cancellation, expulsion from the league, a ban
from future ESPN Fantasy games, and a ban from ESPN or Disney sites entirely.
Threat-bearing violations may be referred to authorities [COND-C10].

Nothing in this module is applied automatically. Every sanction listed requires
a person to act.

## Interactions

- Veto mechanics, thresholds, and LM override are `MECH-TRAD`.
- The undroppable list's mechanical behavior is `MECH-WAIV`.
- Team reassignment for inactivity is an LM/ESPN power in `MECH-LMGR`.

## Failure behavior

The gap between the rules and their enforcement is the operative fact. A
collusive trade that no one vetoes simply completes. A tanked lineup scores
what it scores. Conduct rules describe what may be punished, never what will be
blocked.

## Edge cases

- ESPN advises a manager who has given up on the season to keep fielding the
  most competitive lineup they can, framing that as league integrity rather
  than as a rule [COND-C11].
- The rule against controlling multiple teams admits shared accounts: two
  people sharing one account may each control a team, provided neither controls
  both [COND-C12].
- A team with several co-managers still casts a single trade vote
  (`MECH-TRAD`) [COND-C13].

## Evidence and unknowns

ESPN's Fair Play and Conduct article is a football article whose final section
refers to "ESPN Fantasy Baseball League Manager leagues". The rule it states is
about LM leagues generally and is corroborated by the football-specific
articles, but the wording is cross-sport boilerplate [COND-C14 · observed].
Several other conduct articles carry the same signature; see
`evidence/observations.md` O-01.

ESPN publishes no threshold, procedure, or appeal path for any sanction: no
definition of how unbalanced a trade must be to count as collusive, no
inactivity duration, and no stated review process [COND-C15 · unresolved]. Any
specific line is a league convention rather than a platform rule, and belongs
in installation memory rather than here.

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| COND-C01 | inferred | SRC-HC-115003845711, SRC-HC-47159628847508 | Sanctions are described; no source describes automatic prevention of these acts. |
| COND-C02 | documented | SRC-HC-115003845711 | The prohibited-conduct catalog and its sanctions. |
| COND-C03 | documented | SRC-HC-115003903111, SRC-HC-115003845711 | Collusion defined by motive. |
| COND-C04 | documented | SRC-HC-115003915372, SRC-HC-47159628847508 | Impeding: tanking and free-agency cycling. |
| COND-C05 | documented | SRC-HC-115003939052 | Roster dumping. |
| COND-C06 | documented | SRC-HC-115003862932 | Undroppable list exists to block drop-for-a-friend. |
| COND-C07 | documented | SRC-HC-115003850351, SRC-HC-115003903111, SRC-HC-115003850391 | Veto exists to prevent collusion; Standard members expected to use it. |
| COND-C08 | documented | SRC-HC-115003845711 | Reporting path differs by league type. |
| COND-C09 | documented | SRC-HC-115003927771, SRC-HC-115003845711 | Inactivity escalation. |
| COND-C10 | documented | SRC-HC-115003845711, SRC-HC-115003927711 | Documented sanctions and referral. |
| COND-C11 | documented | SRC-HC-115003939052, SRC-HC-115003845711 | Guidance to keep fielding a competitive lineup. |
| COND-C12 | documented | SRC-HC-115003903131, SRC-HC-115003845711 | Shared-account exception. |
| COND-C13 | documented | SRC-HC-115003850351 | One vote per team regardless of co-managers. |
| COND-C14 | observed | SRC-HC-115003845711 | Cross-sport boilerplate in the football conduct article. |
| COND-C15 | unresolved | — | No published thresholds, durations, or appeal procedure. |
