# ADR 0192: Forecasts use whatever improves them

**Status:** Accepted. Supersedes ADR 0011. Amends ADR 0106 and ADR 0154
**Date:** December 29, 2026

## Context

ADR 0011 made ESPN's pregame projection the only numerical forecast of what a player scores. It gave two reasons. No better source was available for free, and an agent that adjusts numbers as it reasons usually makes them worse.

The system now has forecasts of its own that are tested against results: where ESPN's next projection will land, the chance a player plays, and a model that plays an NFL game out. Nine records amended the rule to let them in. What is left of it stands in the way. The season odds could not use the game model, and another source could not be tried even where it would help.

## Decision

A forecast may use any input and any method that improves it, judged on seasons it was not fitted on. A real improvement can be too small to show above the noise. A change with a plain reason to help and no sign of harm can then go in, and changes that depend on each other are judged together. ESPN's projections stay the main input because they cover every player and week and nothing has been shown to do better, not because a rule says so.

The agent still never adjusts a number by hand, whether for weather, a matchup, a hot streak, or a hunch. That half of ADR 0011 rested on its own evidence. A tool or a model can be tested on past seasons, and an adjustment made while reasoning cannot.

## Consequences

- The season odds can be played on simulated games, and the game model can depart from ESPN's averages where results support it.
- Other projections, betting lines, and weather can be tested as inputs. Nothing uses one yet.
- A change to a forecast shows how it compares with the one it replaces.
- What the records that amended ADR 0011 added still stands, such as counting a projection ESPN does not publish as zero (ADR 0113). ADR 0106 and ADR 0154 also repeat its ban on any other forecast of what a player scores, and that part ends here.
