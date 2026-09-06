# Glossary and on-screen abbreviations (MECH-GLOS)

## Core mechanics

ESPN's own abbreviations, as they appear in the product:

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

What `PROJ` represents is `MECH-PROJ`.

## Concepts and terminology

Terms used throughout this handbook, defined where ESPN's own usage is settled:

- **Standard league** — a public league whose rules ESPN sets and manages.
- **League Manager (LM) league** — a private league whose rules its creator
  controls; the LM is its commissioner.
- **Team manager** — the person controlling one team.
- **Scoring period** — the span whose statistics a matchup counts.
- **Matchup period** — the span of a single head-to-head matchup; one week in
  the regular season by default, and a playoff length carried per round rather
  than once for the bracket.
- **Waivers** — the queue an unrostered player sits in before anyone may claim
  them; **free agency** is the state in which anyone may add them immediately.
- **Waiver order** / **Free Agent Budget tiebreaker** — the ranked list
  resolving contested claims under the two acquisition systems.
- **Primary position** — the first position listed for a player, and the one
  roster position limits are counted against.
- **Player universe** — the set of real players a league may roster.
- **Undroppable Players List** — ESPN's list of players who may not be dropped.

## Interactions

Every other module assumes these labels. Where a term carries mechanical weight
— IR eligibility, primary position, matchup period — the owning module states
the rule and this one only names it.

## Edge cases

ESPN's own general fantasy-football glossary article carries no definitions; it
redirects to an off-site article and has not been edited since 2021, so it was
not used as a source for meanings [observed]. The abbreviation list
above is current and is the reliable one.
