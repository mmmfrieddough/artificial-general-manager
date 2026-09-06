---
id: MECH-SCOR
title: Scoring formats and stat categories
topics: [scoring, ppr, categories, dst, idp, stat-semantics]
applicability: ESPN Fantasy Football; custom categories apply to LM leagues
season: 2026
last_verified: 2026-09-06
evidence:
  - SRC-HC-115003847231
  - SRC-HC-115003873831
  - SRC-HC-360000099732
  - SRC-HC-360003914032
  - SRC-HC-360020013252
  - SRC-HC-360031085331
  - SRC-HC-47160137571988
  - SRC-HC-7669711607828
  - SRC-OBS-CLIENTSTATS-20260901
  - SRC-OBS-DEFAULTS-20260901
---

# Scoring formats and stat categories

## Core mechanics

A player's fantasy points are the sum, over the league's enabled stat
categories, of the player's real statistics multiplied by that league's point
value for each category. There is no other input [SCOR-C01].

ESPN's two public formats differ in exactly one category: **PPR** awards one
point per reception, **Standard (non-PPR)** awards none [SCOR-C02]. PPR credits
the receiving player, and an LM cannot restrict it to some positions — it is
all or nothing [SCOR-C03].

The default point values in ESPN's Standard game [SCOR-C04]:

| | |
| --- | --- |
| Passing | TD 4 · every 25 yards 1 · 2-point conversion 2 · interception thrown −2 |
| Rushing | TD 6 · every 10 yards 1 · 2-point conversion 2 |
| Receiving | TD 6 · every 10 yards 1 · 2-point conversion 2 · reception 1 (PPR only) |
| Misc. offense | Kickoff or punt return TD 6 · fumble recovered for TD 6 · each fumble lost −2 |
| Kicking | FG 60+ 6 · 50–59 5 · 40–49 4 · 0–39 3 · PAT 1 · FG missed −1 |
| D/ST scoring plays | Any defensive or return TD 6 · interception 2 · fumble recovered 2 · block 2 · safety 2 · sack 1 |
| D/ST points allowed | 0 → 5 · 1–6 → 4 · 7–13 → 3 · 14–17 → 1 · 18–27 → 0 · 28–34 → −1 · 35–45 → −3 · 46+ → −5 |

The Standard game also enables a **D/ST yards allowed** group, which the table
above and the article behind it both omit [SCOR-C17 · observed]. Its top band
is worth 5, as the points-allowed group's is, so a Standard D/ST that has
allowed nothing starts a game on 10 rather than 5. Both groups run nine bands;
the ones ESPN values at zero are simply absent from the enabled set, so an
absent band is not evidence its group is missing.

Punters, individual defensive players, and head coaches score nothing in the
Standard game and exist only as custom categories [SCOR-C05].

In an LM league every category and value is editable at any time in the season,
and a change **recomputes every prior week's result** [SCOR-C06]. Decimal
values to hundredths are allowed [SCOR-C07].

## Concepts and terminology

A **stat category** is a countable event ESPN scores. A **bucket** is a
distance or volume band with its own value, such as a 40–49 yard field goal or a
300–399 yard passing game. **Points allowed** and **yards allowed** are D/ST
categories evaluated once per game rather than per play.

## Controlling settings

Custom categories available beyond the standard set include yardage at
alternative intervals, completions, incompletions, attempts, sacks taken, long
touchdown bonuses, single-game yardage thresholds, receiving targets, the full
punting group, per-yard and per-point D/ST scaling, extensive D/ST yards-allowed
bands, the IDP group, and a head-coach group scoring wins, losses, and margin
bands [SCOR-C05]. ESPN lists the yards-allowed bands here, yet enables them in
its own Standard format [SCOR-C17 · observed].

Two scoring-adjacent LM settings sit outside the category table:

- **Bonus Wins and Losses** awards an extra win to a team scoring in the top
  half of the league that week and an extra loss for the bottom half
  [SCOR-C08].
- **Adjust Scoring** lets the LM add or subtract points from a team for a given
  week in an H2H points league. The standings update automatically, and the box
  score is marked with an asterisk [SCOR-C09].

## Lifecycle and timing

Points accrue live as statistics arrive during games and are provisional until
the game is final [SCOR-C10]. Corrections may follow for up to a week; that
lifecycle is `MECH-CORR`.

## Legality and enforcement

Scoring is applied by the platform. The only human intervention is the LM's
manual adjustment, which is a deliberate override and is marked as one
[SCOR-C09].

## Interactions

- The **projection** attached to a player is expressed in the league's own
  scoring settings; see `MECH-PROJ`.
- A retroactive scoring change is one of two ways standings move without new
  games; a stat correction is the other. See `MECH-LSET` and `MECH-CORR`.

## Failure behavior

If an LM manually adjusts a score to fix an error ESPN has not yet corrected,
and ESPN then applies the same correction automatically, the team receives the
credit **twice**. ESPN's documented remedy is for the LM to reverse the manual
adjustment [SCOR-C11].

## Edge cases

- **Pick sixes do not hurt a D/ST.** Since 2019, offensive points surrendered
  on an interception or fumble return for a touchdown do not count against the
  D/ST's points allowed. Special-teams touchdowns allowed still do [SCOR-C12].
- **Fumbles recovered, not fumbles lost.** A D/ST scores when one of its
  players recovers a fumble. An opponent's fumble that goes out of bounds is
  lost by the offense but recovered by nobody, and the D/ST scores nothing
  [SCOR-C13].
- **A "stuff"** is recorded only on a rush for no gain or negative yardage; it
  is not the same as a tackle for loss, which may also occur on a pass play
  [SCOR-C14].
- **Faked field goals** score as ordinary passing or rushing touchdowns for the
  players involved; the D/ST receives nothing [SCOR-C15].
- **PAT-time D/ST scoring**: a safety on a point-after attempt is worth 1, and
  returning the ball to the opponent's end zone on a point-after attempt is
  worth 2 [SCOR-C16].

## Evidence and unknowns

ESPN's D/ST explainer and its Scoring Formats table disagreed over whether
standard scoring includes yards allowed. The explainer is right
[SCOR-C17 · observed]. Reading a league's enabled categories to check is
subtler than it looks: a band ESPN values at zero is absent from the enabled
set rather than present with a zero, so an absent band is not evidence that its
group is absent. See `evidence/observations.md` O-08 and
`evidence/contradictions.md` C-04.

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| SCOR-C01 | documented | SRC-HC-360003914032 | Points are enabled categories times league values. |
| SCOR-C02 | documented | SRC-HC-360003914032, SRC-HC-360031085331 | PPR versus non-PPR differ only in the reception category. |
| SCOR-C03 | documented | SRC-HC-360031085331 | PPR cannot be restricted to selected positions. |
| SCOR-C04 | documented | SRC-HC-360003914032 | Standard-game default values. |
| SCOR-C05 | documented | SRC-HC-360003914032 | Custom category catalog; punters, IDP, head coach are custom only. |
| SCOR-C06 | documented | SRC-HC-360003914032, SRC-HC-115003873831 | Mid-season scoring changes recompute prior results. |
| SCOR-C07 | documented | SRC-HC-360003914032 | Decimal values to hundredths. |
| SCOR-C08 | documented | SRC-HC-7669711607828 | Bonus wins and losses by weekly league half. |
| SCOR-C09 | documented | SRC-HC-47160137571988 | LM score adjustment, standings update, asterisk. |
| SCOR-C10 | documented | SRC-HC-360000099732 | Live scoring is provisional until final. |
| SCOR-C11 | documented | SRC-HC-360000099732 | Double-credit hazard from a manual adjustment plus an automatic correction. |
| SCOR-C12 | documented | SRC-HC-115003847231 | Pick sixes excluded from D/ST points allowed since 2019. |
| SCOR-C13 | documented | SRC-HC-115003847231 | D/ST scores on fumble recovered, not fumble lost. |
| SCOR-C14 | documented | SRC-HC-115003847231 | Definition of a stuff, effective November 12, 2021. |
| SCOR-C15 | documented | SRC-HC-360020013252 | Faked field goals score as ordinary passing or rushing TDs. |
| SCOR-C16 | documented | SRC-HC-115003847231 | D/ST safety and return scoring on a point-after attempt. |
| SCOR-C17 | observed | SRC-HC-115003847231, SRC-HC-360003914032, SRC-OBS-CLIENTSTATS-20260901, SRC-OBS-DEFAULTS-20260901 | Standard scoring enables both D/ST band groups, so the baseline is 10 and the explainer is right. Resolves C-04. |
