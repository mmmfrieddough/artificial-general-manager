# ADR 0154: Each week counts for this system's chance the player plays it

**Status:** Accepted; amends ADR 0011, ADR 0033, ADR 0035, ADR 0113, and ADR 0122; amended by ADR 0192 and ADR 0194
**Date:** December 22, 2026

## Context

ADR 0033 let one flat rate per position discount a multi-game figure, and barred any factor on a weekly one. The rate ADR 0035 measured counts every game missed, for injury or for a lost job, as one season average.

`docs/research/nfl-games-missed.md` measured what it stands for in season. A healthy player misses his next game 1% to 3% of the time and the eighth from now 6% to 14%, not 15% to 20% of each. Most of the difference is roles lost, which ESPN's line for the coming game already carries. For a player listed as hurt, his status and the games he has missed say how long he stays out far better than any flat rate. The coming game has its own measured chance, which only the week's lineup search read, so the same player was worth different amounts in different tools.

## Decision

**A week is worth the points a player scores if he plays times the chance he does.** The points are ESPN's. The chance is this system's, from one owner that every tool, the season model, and the reference read.

- The coming game's chance is the one measured from ESPN's tag, the practice reports, and the inactive lists.
- A later game's follows from it. If he sits the coming game, he misses each one after it as often as players in his state did. If he plays, he misses them as often as a listed player who played. A healthy player's chance rises with how far off the game is.
- It is certain only for this week's game of a player on a reserve list or suspended, inside a reserve list's minimum, and once ESPN dates his return past the season.

**It covers injury and illness, not role.** ESPN's line drops when a player loses his job, so counting role again would count it twice. What ESPN's later weeks leave out, a job lost in the future, stays unpriced: it is rare among the quarterbacks a team starts, and the evidence is too thin to size it.

**A hurt player's pulled weeks count.** Where ESPN has pulled a week from a player it lists as hurt, his points if he plays are the ones it projected before. A healthy player's pulled week stays at nothing, since ESPN also pulls the weeks of a player who has lost his job.

**The season model draws who plays.** Each team's week is drawn many times over, its manager starting the best lineup from whoever plays, so a doubtful star is worth the games he plays and his backup the ones he does not. Each week is drawn on its own: that a player out this week is likelier to be out next week is in his chances, but not carried from one draw to the next.

**An estimate of ESPN's coming figure and a chance are different things.** An estimate is keyed to an event, such as a played game or a ruling, is checked against ESPN's later figure, and is dropped once ESPN takes that event in. A chance is checked against whether he played. ADR 0106 still governs the first.

**The preseason conversion stays as ADR 0035 has it.** A season projection made before week 1 allows for neither injuries nor lost jobs.

## Consequences

- ADR 0011 still bars a competing forecast of what a player scores. The chance he plays is not one.
- ESPN's own figure is still shown wherever a figure is shown, beside what this system makes of it.
- The chance varies by status, games missed, and position. Age, workload, and injury history are still left out: none of them improved it on seasons it was not fitted on.
