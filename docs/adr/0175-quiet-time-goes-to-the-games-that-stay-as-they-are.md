# ADR 0175: Quiet time goes to the games that stay as they are

**Status:** Accepted. Amends ADR 0163 and ADR 0172
**Date:** December 26, 2026

## Context

Every game was refined to 10,000 runs, and the runner stopped there. Measured on recorded plays, a win chance was then within about 0.9 points 95 times in 100, and nearly all of that error came from the games nobody was playing yet. Their runs are kept from play to play, while a live game's are drawn again at every play. With 100,000 runs of the others, the same range is about 0.3 points. More runs of the live games alone changed next to nothing.

All of the live week's work also went ahead of the background season odds and of requests that are not urgent.

## Decision

Every game is brought to 10,000 runs, the fewest first. After that the game that has gone longest without changing is drawn, up to 100,000 runs each. Which games are live is never asked: a play sets its game back to no runs and to the end of that order.

Only a state's first answer keeps the live week's place in the runner's order. The rest comes after everything else.

The runs shown are the fewest any game has, and the average over the games once all have 10,000.

The week keeps each player's points and who sat out, and drops the stat lines once they are scored. A change of scoring rules draws the week again.

## Consequences

- On a small host the week takes some 15 to 20 minutes of quiet time to fill, and a game about a minute to fill again after its inputs change. One core is busy meanwhile.
- The model's process holds about 800 MB with every game full, where keeping the stat lines would take over 1.5 GB.
- A play still waits for the slice in progress, as before.
- Simulating later weeks from a run's stat lines will need them kept, or used as they are drawn.

## Alternatives rejected

- A million runs: with several games live, their own error is most of what is left by then.
- Drawing the game with the fewest runs first throughout: a live game would be filled again after every play, and its extra runs thrown away at the next.
- Treating live games apart: the order comes out the same without asking.
