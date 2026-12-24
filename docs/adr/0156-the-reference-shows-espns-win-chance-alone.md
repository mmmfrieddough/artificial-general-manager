# ADR 0156: The reference shows ESPN's win chance alone, and asks no source for anything

**Status:** Accepted; amends ADR 0155; amended by ADR 0169
**Date:** December 22, 2026

## Context

The reference showed a win chance of its own for the week's matchup beside ESPN's: a bell curve around ESPN's live projections, narrowed by how much of each starter's game had been played. How far each game had gone was the last thing a build read live, and only this figure used it. The season model is to give the matchup's chance itself, games in progress included, and one method for each thing is already the rule there.

## Decision

The reference no longer calculates a win chance. It shows ESPN's own, as the recorder last kept it, until the model's can stand beside it.

A build therefore asks no source for anything, and the time limit it held its reads to goes with them.

Recording each game's progress was rejected. The plays the recorder keeps already carry the quarter and the clock (ADR 0126), and the only reader would have been a figure about to be replaced.

## Consequences

- Between now and the model's figure, a calculated chance for the week comes from the agent's win chance tool, which reads the games as it is called.
- A slow source can no longer cost a build its season odds.
- Everything the reference shows still has a read the agent can check it with (ADR 0096). The check that compared the two sides' source reads goes, since the reference makes none for it to compare, and it had been covering less with each part that moved to the history.
