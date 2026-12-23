# ADR 0151: The reference scores the stat lines the recorder kept

**Status:** Accepted; amends ADR 0011, ADR 0114, ADR 0127, and ADR 0139
**Date:** December 22, 2026

## Context

The reference still read the rosters and every player's projections and results from ESPN as each turn started, the largest reads it made. The recorder already kept the rosters and each player's projected stat lines, but not his results, nor which players ESPN has locked. The history holds stats rather than points, since a stat line is the same in every league.

## Decision

The recorder keeps each player's result for each week, and the players ESPN has locked on each roster. Both come in reads it already made every poll. It also reads the projections of the week just finished, which ESPN goes on serving as they stood, so a new installation can compare that week's results with them.

The reference scores the kept lines by the league's own rules, as the season model does (ADR 0135). These are ESPN's figures and not a forecast of ours: scored this way, each of 20,818 projections and results across seven test leagues equals the total ESPN gives for it. Keeping ESPN's own totals was rejected, since it would take another read of every player each poll for the same numbers.

When a projection last changed is told from the history as well, so the reference no longer keeps a record of its own for it.

## Consequences

- A build reads nothing from ESPN Fantasy.
- A player's points and lock can be up to one poll old.
- The history grows faster while games are being played, since a player's stats change through his game.
