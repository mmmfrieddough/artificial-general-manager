# ADR 0160: Replay fantasy leagues on independent NFL draws

**Status:** Accepted. Extends ADR 0159
**Date:** December 23, 2026

## Context

A lineup search can propose a player after its first comparison. Keeping just the starters' points requires generating the same football outcomes again for a new candidate. Even keeping every player's points ties the sample to one scoring system.

## Decision

In the season experiment, draw the supplied NFL schedule independently of fantasy rosters. Keep player availability and joint stat lines for each game and run. Score the same sample under each distinct set of league rules, then replay fantasy decisions on those scores. A new snapshot replaces the affected game on the same run numbers. Reuse other games only while their football inputs remain unchanged.

## Consequences

The sample costs more memory because it includes players nobody starts. It can be processed in slices. Each fantasy replay still uses one coherent NFL outcome per run. Replaying more lineups on those outcomes adds no independent evidence about football.
