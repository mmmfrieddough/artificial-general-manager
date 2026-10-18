# ADR 0087: A faster model writes the compaction summary, and more recent history is kept

**Status:** Accepted; summary model amended by ADR 0105
**Date:** October 3, 2026

## Context

A compaction on the deployed history took 73 to 93 seconds with the
conversation's own model writing the summary. It runs after the reply (ADR
0077), but a message sent while it runs waits for it. Two alternatives were
measured on the same history: a faster summary model, and a compaction step
that keeps no summary at all, which took 8 seconds but forgets everything older
than what it keeps.

With the player and activity reads reshaped (ADR 0086), the owner's messages
from September 29 to October 1, replayed locally, grew the transcript by about
a quarter as much and compacted once where the host had compacted five times.

## Decision

`gpt-5.6-luna` writes the compaction summary, which took 55 to 62 seconds on
the same history, and the summary quality checks stay as they are, since
turning them off saved nothing measurable. The recent history kept word for
word goes from the release's 20,000 tokens to 30,000.

## Consequences

- At this frequency a minute of compaction after the reply is acceptable, so
  the summary is kept rather than traded for the 8-second step.
- Kept history counts tool results and is cut at a turn boundary, so it
  reaches further back now that results are small: six recent exchanges on a
  replayed session, where the old history's large results kept none.
- Each compaction resets to a higher floor, so compaction comes slightly
  sooner.
