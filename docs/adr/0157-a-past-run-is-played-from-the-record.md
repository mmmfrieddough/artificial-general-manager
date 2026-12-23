# ADR 0157: A run on a past league is played from the record alone

**Status:** Accepted
**Date:** December 22, 2026

## Context

ADR 0138 keeps what the season model said at a time. It cannot say what a move made then would have done, or separate what changed in the league from what changed in the model. Both need today's model run on the league as it stood, and with ADR 0140 and the reference's move onto the history every input of the model is recorded.

Each source began to be recorded on its own date. Read as empty, a source not yet recorded passes for the league having nothing there: with no projections kept, every player would be worth nothing and the odds would be confident coin flips.

## Decision

- The season model tool plays a run from the league as it stood at a time asked for, with today's model, and the clock at that time. Every input is read from the history as of the last read before it, and nothing is read live. The result dates the oldest of the reads it was played from, and is never kept or shown as what the model said then.
- Anything that can be set for a run now can be set for one on a past league. The run compared against takes a time of its own, and one that names none is played from the league now, as any value left out of it reads as nothing set. Two seasons at different points are compared on the same draws, each tied to its period, so a season keeps its odds whatever it is set beside.
- An input that can be empty is empty where nothing had been kept. The league, its rosters and matchups, the players, and the NFL's schedule cannot, and a time before one of them was recorded is refused, saying when its record begins.
- Two inputs recorded later than the rest are filled from what is certain instead of refused. A finished week's results do not depend on when they were read, so for a week before the one asked about, a result not kept by then is the first one kept since. The recorder asks each poll for every result of the season so far, so one poll is enough to have them all. Without ESPN's own locks, kickoffs say who is locked.

## Consequences

- A past run reaches back to when the last of the required sources began to be recorded.
- Results filled in this way carry any stat correction made before they were first kept. They decide only how long a player has been out, not a score.
- A league that locks every lineup at the week's first kickoff is played, for times before its locks were recorded, as though each player locked at his own.
