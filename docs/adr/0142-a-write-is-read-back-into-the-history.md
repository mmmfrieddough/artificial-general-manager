# ADR 0142: A write the agent makes is read back into the history as it lands

**Status:** Accepted; amends ADR 0114 and ADR 0139
**Date:** December 18, 2026

## Context

The reference reads the league's pending items and transactions from the recorder's history (ADR 0139), and the recorder reads the league every five minutes. A claim, an offer, or a lineup the agent files would reach the reference only at the recorder's next poll, so a turn soon after the write would show the league as it stood before it.

## Decision

The read of the bound league the recorder makes every poll lives in the shared state package, and ESPN Fantasy MCP makes it too. Once a write the agent sends is accepted, or may have landed without ESPN saying so, the tool reads the league again and keeps what changed before it answers. A write refused or never sent reads nothing back, and a read-back that fails costs the write nothing.

The history then has more than one writer, so a read is judged against what the file holds rather than against what one process last kept: a writer folds in what other processes kept since it last looked, and holds the file's write lock from that comparison to the write.

## Consequences

- The turn after a write sees what the write changed.
- A write tool answers after one more read of the league, a few requests ESPN mostly confirms unchanged.
- The recorder's next poll finds what a read-back kept, and keeps none of it again.
- Writing the draft list, which the history does not keep, reads nothing back.
