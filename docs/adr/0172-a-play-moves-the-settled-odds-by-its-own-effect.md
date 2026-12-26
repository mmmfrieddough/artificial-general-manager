# ADR 0172: A play moves the settled odds by its own effect

**Status:** Accepted. Amends ADR 0169
**Date:** December 25, 2026

## Context

After each play the matchup page showed the odds at 4,000 runs and refined them to 10,000. Every state is played on the same random numbers, so the first 4,000 runs lean the same way each time: over 250 updates from three games, the 4,000-run figure was on the same side of the 10,000-run one 95% of the time from one update to the next. The dial jumped to that figure and back after every play. Three quarters of the updates changed nothing in a given matchup, and where the settled percent did not change, the page still showed a different one first more than half the time.

## Decision

Until a new state has all its runs, its odds are the last settled odds moved by the difference between its runs and the same runs of the settled state. What the runs have in common drops out, and an update that has changed nothing in a matchup since it settled leaves its dial still. A matchup that is over is shown as it ended. With all its runs a state's odds are its own alone, and the next state is compared with them.

They are first shown at 2,000 runs, the fewest at which a play's effect was typically within half a point of its settled size, and within one point nine times in ten. Without settled odds to compare with, as after a restart, the first answer still takes 4,000.

## Consequences

- Settled odds are the same as before. Only what is shown on the way to them changes.
- The odds shown on the way depend on what settled before them, so another process can give slightly different ones for the same state until both have settled.
- States that keep arriving before one settles are all compared with the same older one, which measures their effect less closely the more has changed since. In a matchup that did change since, each of them starts again from fewer runs than the last had reached, so its dial can step back a little without a play of its own.

## Alternatives rejected

- Showing only settled odds: they take more than twice as long, and plays often come sooner than that.
- Replacing the old runs with new ones as they finish: a play's effect would show in part at first and creep up.
- Choosing the number of runs by how much a play changed: it saves about a second, for one more thing to go wrong.
