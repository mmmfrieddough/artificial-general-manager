# ADR 0173: The model runs in a process of its own

**Status:** Accepted. Amends ADR 0161 and ADR 0163
**Date:** December 26, 2026

## Context

ADR 0161 put the runner in the reference service, as a second thread beside the one that writes the reference, since the season odds had been part of writing it. The live week then joined the queue there. Python runs one thread of a process at a time, however many cores there are, so writing the reference held the simulations up: with other Python work running all the time beside it, a block of simulated games took over a hundred times as long.

The live odds also stood still at each poll. The league was read again after every read the poll kept, which takes over a second on a small host, and usually nothing it uses had changed.

## Decision

The runner has a service of its own. The queue, its order, and its answers are in a database both already share, so nothing else changes between them.

The live week goes on with the league as last read until something it uses is kept, a game starts or ends, or half an hour has passed, since who might sit also follows from how long ago he was last reported on. The season odds are prepared once a poll has settled, not after each of its reads.

## Consequences

- One more process to install, restart, and watch, and the model's libraries are loaded in two.
- A caller still finds the live week's draws in one process only, now the model's.
- A poll that does change something the league uses still costs one read of it, ahead of the queue. Preparing the inputs as part of the runner's jobs is separate work.
