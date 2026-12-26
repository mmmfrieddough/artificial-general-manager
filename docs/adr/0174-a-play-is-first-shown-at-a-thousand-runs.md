# ADR 0174: A play is first shown at 1,000 runs

**Status:** Accepted. Amends ADR 0172
**Date:** December 26, 2026

## Context

ADR 0172 showed a play once the games that changed had 2,000 runs, a count chosen before each run was set beside every run of the other games. With several games live, reaching it takes about as long as ESPN leaves between two updates, so plays wait on one another.

## Decision

A play is shown at 1,000 runs. Refining to 10,000 and the 4,000 a first answer takes after a restart are unchanged.

With six games live, on recorded plays, the first figure was 0.14 points from the refined one on average instead of 0.09, or 0.23 instead of 0.17 where plays come too fast for any game to be refined. In a simulation of a small host, plays showed after about 1.5 seconds instead of 2.8.

## Consequences

- Effects under half a point can first show the wrong way: 8% of those between 0.2 and 0.5 points did, against 2%, and 19% against 10% where no game is refined. Larger ones rarely do.
- The count is a measured choice and is looked at again if the model's speed or noise changes.
