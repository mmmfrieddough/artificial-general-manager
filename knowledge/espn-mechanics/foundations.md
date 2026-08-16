---
id: MECH-FOUND
title: Fantasy-football foundations and ESPN league types
topics: [foundations, league-types, standard-leagues, lm-leagues, season-shape, player-universe]
applicability: ESPN Fantasy Football, all league types
season: 2026
last_verified: 2026-08-15
evidence:
  - SRC-HC-115003845711
  - SRC-HC-115003857552
  - SRC-HC-115003883312
  - SRC-HC-115003886632
  - SRC-HC-115003902851
  - SRC-HC-115003903131
  - SRC-HC-115003914992
  - SRC-HC-115003927611
  - SRC-HC-18378552635156
  - SRC-HC-360000038231
  - SRC-HC-360000038411
  - SRC-HC-360000065991
  - SRC-HC-360000071172
  - SRC-HC-360000072252
  - SRC-HC-360003780852
  - SRC-HC-360003914032
  - SRC-HC-360004507992
  - SRC-HC-360012530592
  - SRC-HC-360029212752
  - SRC-HC-46844252151572
---

# Fantasy-football foundations and ESPN league types

## Core mechanics

A fantasy league is a fixed group of teams whose rosters are filled from real
NFL players at a draft. Each scoring period, a manager designates part of the
roster as the starting lineup; the real statistics those players generate are
converted into fantasy points by the league's scoring rules, and the totals
decide the matchup [FOUND-C01].

Everything else in this handbook is a rule about one of four things: **who may
be on a roster**, **who counts this week**, **how a stat becomes points**, and
**how a player moves between teams**.

ESPN runs two league types, and almost every "does the league allow…" question
resolves to which one is in play [FOUND-C02]:

| | Standard (public) league | League Manager (LM) league |
| --- | --- | --- |
| Who controls the rules | ESPN | The League Manager |
| Customization | None | Nearly everything |
| Membership | Open to join | Invitation or shared link |
| Final authority in disputes | ESPN | The League Manager |

The practical consequence: in a Standard league a rule is a fact about the
platform, and in an LM league nearly the same rule is a *setting* that a person
may have changed, possibly mid-season. **This handbook states what a setting
means; current ESPN state supplies what a league has set** (`FR-REASON-014`).
That division holds for every module that follows.

An LM league is private in the sense that it is not listed and cannot be
found, but it is not necessarily closed: besides per-person email invitations,
the LM can post a league invite link that anyone may use to join, first come
first served, until the league is full [FOUND-C12].

Standard leagues are built at 8, 10, or 12 teams [FOUND-C13 · contradictory];
an older article calls them 10-team. LM leagues run 4 to 20 [FOUND-C14].

An ESPN account may join up to 25 leagues per sport [FOUND-C03].

## Concepts and terminology

A **team manager** controls one team. The **League Manager (LM)** is the
creator of an LM league and its commissioner. A **scoring period** is the span
whose statistics a matchup counts — one NFL week by default. The **player
universe** is the set of real players a league may roster [FOUND-C08].

Fuller vocabulary, including on-screen abbreviations, is in `MECH-GLOS`.

## Controlling settings

Chosen at creation: league name, number of teams, scoring preference, draft
type, and draft date and time [FOUND-C04]. In an LM league nearly all of these
remain adjustable within the lock schedule in `MECH-LSET`; in a Standard league
none of them are.

Divisions default to two and must be even in number, each holding at least two
teams and balanced in size. They can be changed until the league drafts, never
after, and they change the playoff schedule [FOUND-C09].

The player universe is LM-editable before the draft only, and changing it
resets every saved draft list. Players outside the universe join it once they
are officially added to an NFL team's 53-man regular-season roster
[FOUND-C08].

## Lifecycle and timing

A league moves through preseason (created, filled, settings editable), the
draft, the regular season, the playoffs, and the offseason. Several settings
lock permanently at the draft, which makes the draft the hard boundary of
league configuration rather than a mere event — see `MECH-LSET`.

The standard season shape is fourteen regular-season weeks, fixed and
unalterable in Standard leagues, with playoffs following [FOUND-C05]. ESPN
states the playoff span inconsistently; see `MECH-SCHD` for the discrepancy and
for LM-league flexibility.

## Legality and enforcement

One person may not control more than one team in the same league; violations
draw team cancellation and expulsion [FOUND-C06]. This is enforced as conduct
policy rather than by the platform — see `MECH-COND`.

Leaving a league is only possible before the draft. Afterwards, a manager in a
Standard league cannot leave at all, and a manager in an LM league must be
removed by the LM [FOUND-C07].

## Interactions

League type is the precondition for most of this handbook. Where a module says
"LM may…", that capability simply does not exist in a Standard league, and
where it says ESPN sets a value, an LM league may have overridden it.

## Failure behavior

A Standard-league draft that has not filled by its start time is pushed back in
five-minute increments until the league fills, and ESPN may merge undrafted
leagues that do not fill; see `MECH-DRFT` [FOUND-C10].

## Edge cases

- **Knockout (elimination) leagues** replace head-to-head play with a
  total-points cut: the lowest-scoring manager each week is removed from the
  league and their players are released to the waiver wire. If two teams remain
  at the end, the one with the most points in the final week is champion
  [FOUND-C11].
- Settings submitted at Standard-league creation can afterwards only be changed
  by a league vote through League Referenda [FOUND-C04]. Rescheduling an
  unfilled Standard draft is one such vote and needs at least six league
  members [FOUND-C15].

## Evidence and unknowns

The public-facing description of fantasy play is marketing copy rather than a
rules statement; the mechanical claims below are drawn from the settings and
league-type articles instead.

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| FOUND-C01 | documented | SRC-HC-115003857552 | Draft, lineup, real statistics converted to points, points decide the winner. |
| FOUND-C02 | documented | SRC-HC-46844252151572, SRC-HC-115003927611, SRC-HC-360012530592 | Two league types; control and authority split. |
| FOUND-C03 | documented | SRC-HC-46844252151572 | 25 leagues per sport per account. |
| FOUND-C04 | documented | SRC-HC-115003914992 | Creation inputs; later changes need a league referendum. |
| FOUND-C05 | documented | SRC-HC-360000065991, SRC-HC-115003883312, SRC-HC-360004507992 | Fourteen fixed regular-season weeks in Standard leagues. |
| FOUND-C06 | documented | SRC-HC-115003903131, SRC-HC-115003845711 | One team per person per league. |
| FOUND-C07 | documented | SRC-HC-360000071172 | Leaving is pre-draft only; LM removal afterwards. |
| FOUND-C08 | documented | SRC-HC-360000072252 | Player universe editable pre-draft; 53-man roster admits new players. |
| FOUND-C09 | documented | SRC-HC-115003902851 | Division count, balance, pre-draft-only editing, playoff impact. |
| FOUND-C10 | documented | SRC-HC-360003780852, SRC-HC-360000038231 | Unfilled Standard drafts are delayed or merged. |
| FOUND-C11 | documented | SRC-HC-18378552635156 | Knockout league format and final-week tiebreak. |
| FOUND-C12 | documented | SRC-HC-360029212752, SRC-HC-115003886632 | A shared league invite link admits anyone, first come first served, until full. Stated independently in two articles. |
| FOUND-C13 | contradictory | SRC-HC-360000038411, SRC-HC-115003927611 | Standard leagues stated as 8, 10, or 12 teams, and elsewhere as 10-team. See C-11. |
| FOUND-C14 | documented | SRC-HC-360003914032 | LM leagues carry 4 to 20 teams. |
| FOUND-C15 | documented | SRC-HC-360000038411 | Rescheduling an unfilled Standard draft needs at least six member votes. |
