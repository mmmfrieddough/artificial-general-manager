# ADR 0163: The live week shares the season's queue, under one order

**Status:** Accepted. Amends ADR 0161. Amended by ADR 0173 and ADR 0175
**Date:** December 24, 2026

## Context

During games the league's current week is worth playing out again at every change. Its worth lasts seconds, and the season odds and the runs a decision asks for need the same processor. ADR 0161's queue knew only seasons.

## Decision

The queue holds more than one kind of job, and the current week is the second. A kind says how its slices are computed, and the queue decides the order. Both kinds keep the same guarantees: work is resumable, and an answer belongs to the state it used.

One strict order covers all of it: a requested run that someone is waiting on or that is due within 15 minutes, then the live week, then other requested runs, then the background season odds. A requested run that is late keeps its place for another 15 minutes and then ranks with the other requests, so one nobody can use any more never holds up the live week. No kind has a share reserved for it. The background odds wait while live updates keep the runner busy, and their last completed answer stays readable with its age.

For the week only the newest state matters. The slice in progress finishes, and the next goes to the newest state, however close the earlier one was to its run count. Finishing a started state first was rejected: it spends time on a state nobody will look at. If answers fall behind the games, the remedy is fewer runs or more cores. The last finished answer stays until a newer one replaces it, and states never finished are not kept.

A caller waiting on a season run helps with season work only. The week's draws are kept in the service that plays it out, and another process would have to draw every game again.

## Consequences

- If states keep arriving faster than one can be finished, the last finished answer ages until they pause.
- The background odds can fall behind through a busy slate.
