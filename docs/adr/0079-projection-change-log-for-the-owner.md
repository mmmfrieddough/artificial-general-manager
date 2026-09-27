# ADR 0079: A projection change log kept for the owner, out of the agent's reach

**Status:** Superseded by ADR 0081; amended ADR 0012
**Date:** September 27, 2026

## Context

The owner wants to study when ESPN updates weekly projections: in particular,
when the first projections that account for a game just played appear, for
which players, and in what batches across the week. ESPN keeps only the latest
projection and not when it changed, so the timing can only be observed live.

ADR 0012 and the context plan keep no projection history, because a history in
front of the agent invites it to second-guess ESPN's forecast. The observation
record under the shared read cache keeps whole responses only when something
happens to read projections, and a pool read every few minutes would take most
of its budget.

## Decision

A separate process polls the whole player pool's weekly projections for the
current week and the next two, every five minutes, and keeps a row only where a
player's projection for a week differs from the last one kept, plus a row per
poll so each change falls between two known times. It has its own file.

Nothing the agent reads carries it: no reference block, no tool, no memory. The
rejection of projection history stands for the agent; this record is the
owner's analysis material.

## Consequences

- Three reads of about four megabytes each every five minutes. ESPN answers
  one week per request whatever stat ids the filter names, and no conditional
  request has returned `304` for this view.
- The record's size follows how often projections change, not how often they
  are read.
- The file lives on the host and goes with it at teardown unless copied off.
