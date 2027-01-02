# ADR 0169: The matchup page shows the season model's odds on simulated games

**Status:** Accepted. Amends ADR 0011 and ADR 0156. Amended by ADR 0170, ADR 0172, ADR 0180, ADR 0195, ADR 0198, and ADR 0200
**Date:** December 24, 2026

## Context

The matchup page drew ESPN's win chance. The season model was to give that figure itself, games in progress included, and the pieces it needed are in place: a play-by-play model that goes on from a live game, the week's draws kept between plays, and a queue that puts the live week near the front. ADR 0011 makes ESPN's projection the only numerical forecast of what a player scores, and these odds come from stat lines the model draws for itself.

## Decision

The page shows the chance of winning and the range of margins of every matchup in the league, from the season model's current week played on simulated NFL games. ESPN's projected stat lines remain the input, and nothing replaces them as the figure for a player. What the model draws from them reaches this page as odds only, and no decision rests on it. The season odds keep their installed calculation until its replacement has been compared.

ESPN's win chance is never shown in its place. Where there is no figure, the page says why. The two are different calculations, and a dial that moved from one to the other would show a change nothing in the games had caused.

The service that runs the queue also watches the history, and queues the week again after each poll, play, changed stat, and change of a game's status, all week and whether or not a page is open. A clock that only runs down queues nothing, since it would have every live game drawn again. A state holds the moments to read the history at, not what was read, so any process can answer it again.

A game the model cannot go on from, such as one in overtime, is simulated from its last moment that it can, and named beside the figure. The other games keep moving. Withholding the figure was rejected: it would go missing in the closest finishes. Only a game with no such moment, such as one with no projections, leaves the page without odds, and the page says which.

The points on the page come from the same moment as the odds, scored from the live stat lines for the players each team has in a starting slot. ESPN's own total is read every five minutes, so a dial could otherwise move on a touchdown minutes before the score. The page also gives the score, the clock, and the last play of each game in progress as the odds count it, so a reader can tell which plays are in. It gives two times: when ESPN was last read for rosters, projections, and injuries, and through when plays are counted. One time could not speak for both, since each play moves the odds on without reading the league again. ESPN's total is shown where it is newer, where a game is held at an earlier moment, and once it has settled a matchup.

Lineups are chosen on the lines the games are drawn from. The season model's own projections restore a hurt player's line after ESPN has given his work to his teammates, and would start him for points the draw does not give him. He is left out even in the runs where he plays, which rates his team slightly low.

## Consequences

- The page and the agent's win chance tool can disagree until both read the model.
- A matchup of two weeks has no figure in its first, since only the current week's games have inputs. In its second it needs ESPN's points for the first, and says so if they are missing.
- A starter swapped in ESPN counts on the page from the next read of the league.
- The service holds the fitted game model and the week's draws in memory all week, a few hundred megabytes.
