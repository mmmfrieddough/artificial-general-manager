# ADR 0167: Live matchups draw from the play-by-play game model

**Status:** Accepted. Amends ADR 0159 and ADR 0164
**Date:** December 24, 2026

## Context

ADR 0164 ships a model that replays the rest of a historical game. A second one now simulates each snap. It covers tries, overtime, and the points and yards a defense allows, which the first leaves out, and it redraws a game faster. It needs NumPy and a compiled simulator, and an installation had neither.

## Decision

Live matchups draw from the play-by-play model, and every installation installs what it needs. ADR 0159 made NumPy optional because nothing installed used it. Now the engine requires it.

The simulator ships as source, and each host compiles it while building its environment, which takes seconds. Shipping it compiled was rejected: a release would need a build for every system it might run on. The model's version covers the compiled simulator along with the code and the fitted data.

The week's draws stay in the memory of the service that plays the week, in the blocks of runs the model itself generates. A changed game is redrawn block by block, and a block counts once every game in it is current, so games drawn for different runs or from different states are never combined. Nothing is saved: the same inputs, seed, and runs give the same draws again after a restart. One block of a full slate takes longer than a slice of the queue, so a slice may finish no run as long as it brings the next one closer.

## Consequences

- A host needs a C++ compiler.
- After a restart the first answer waits for the whole slate.
- The season odds keep their installed calculation.
