---
id: MECH-GLOS
title: Glossary and on-screen abbreviations
topics: [glossary, terminology, abbreviations, player-status]
applicability: ESPN Fantasy Football, all league types
season: 2026
last_verified: 2026-08-15
evidence:
  - SRC-HC-115003862972
  - SRC-HC-360012409372
  - SRC-HC-115003849911
  - SRC-HC-4407164936980
---

# Glossary and on-screen abbreviations

## Core mechanics

ESPN's own abbreviations, as they appear in the product [GLOS-C01]:

**Player status** — `IR` injured reserve · `O` out · `Q` questionable ·
`D` doubtful · `SSPD` suspended. Availability semantics for these are in
`MECH-IRIL`; only the labels are here.

**Positions and slots** — `QB` quarterback · `RB` running back · `WR` wide
receiver · `TE` tight end · `K` kicker · `D/ST` team defense and special teams ·
`FLEX` a slot accepting RB, WR, or TE. The full slot catalog, including
defensive and utility slots, is in `MECH-ROST`.

**Player columns** — `PRK` position rank · `PTS` total season points ·
`AVG` average points per game · `LAST` last game's points · `PROJ` ESPN's
projected points for that week · `OPRK` opponent rank · `%ST` percent started ·
`%ROST` percent rostered · `+/-` change in percent rostered.

`PROJ` is ESPN's forecast and is the only projection this system uses; what it
represents is `MECH-PROJ`.

## Concepts and terminology

Terms used throughout this handbook, defined where ESPN's own usage is settled:

- **Standard league** — a public league whose rules ESPN sets and manages.
- **League Manager (LM) league** — a private league whose rules its creator
  controls; the LM is its commissioner.
- **Team manager** — the person controlling one team.
- **Scoring period** — the span whose statistics a matchup counts.
- **Matchup period** — the span of a single head-to-head matchup; one week in
  the regular season by default and two in Standard-league playoffs.
- **Waivers** — the queue an unrostered player sits in before anyone may claim
  them; **free agency** is the state in which anyone may add them immediately.
- **Waiver order** / **Free Agent Budget tiebreaker** — the ranked list
  resolving contested claims under the two acquisition systems.
- **Primary position** — the first position listed for a player, and the one
  roster position limits are counted against [GLOS-C02].
- **Player universe** — the set of real players a league may roster.
- **Undroppable Players List** — ESPN's list of players who may not be dropped.

## Controlling settings

None. This module describes vocabulary; every setting it names is owned by
another module.

## Lifecycle and timing

Not applicable.

## Legality and enforcement

Not applicable.

## Interactions

Every other module assumes these labels. Where a term carries mechanical weight
— IR eligibility, primary position, matchup period — the owning module states
the rule and this one only names it.

## Failure behavior

Not applicable.

## Edge cases

ESPN's own general fantasy-football glossary article carries no definitions; it
redirects to an off-site article and has not been edited since 2021, so it was
not used as a source for meanings [GLOS-C03 · observed]. The abbreviation list
above is current and is the reliable one.

## Evidence and unknowns

This module deliberately defines only terms whose meaning ESPN states or whose
meaning this handbook establishes elsewhere. Common fantasy jargon ESPN does
not define — "handcuff", "streaming", "bell cow" — is absent rather than
invented, since a definition this session wrote would be an inferred claim
dressed as vocabulary.

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| GLOS-C01 | documented | SRC-HC-115003862972 | Status, position, and column abbreviations. |
| GLOS-C02 | documented | SRC-HC-4407164936980 | First listed position is the primary position for limits. |
| GLOS-C03 | observed | SRC-HC-360012409372 | Glossary article body is an off-site link, last edited 2021. |
