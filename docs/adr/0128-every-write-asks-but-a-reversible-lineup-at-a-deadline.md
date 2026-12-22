# ADR 0128: Every write asks the owner, except a reversible lineup change at a deadline

**Status:** Accepted; supersedes ADR 0051 and ADR 0108; amends ADR 0101; amended by ADR 0145  
**Date:** December 11, 2026

## Context

ADR 0101's default stance lets the agent make a few writes without asking: replacing the draft board (ADR 0051), reordering waiver claims the owner already approved (ADR 0108), withdrawing an approved trade offer at the point named when it was approved, and a reversible lineup change when a deadline will pass before the owner can answer. The first two were argued one at a time, and together they read as specific exceptions with no general rule behind them.

## Decision

Every write needs the owner's approval, given in conversation or recorded for later. Two cases stay as they were. Withdrawing an approved trade offer at the point named when it was approved is covered by that approval. A lineup change the agent could reverse may go ahead when a deadline will pass before the owner can answer, said beforehand and afterwards.

Replacing the draft board and reordering approved claims ask like any other write. No further exemption is added case by case; what the agent may do without asking is to be decided as a general approach, on its own.

## Consequences

- The draft preparation runs ask before writing the board, and a better order for claims the owner approved is proposed rather than set.
- The draft preparation skill still describes writing the board on its own until it is reworked. The operating contract outranks it, so the agent asks.
