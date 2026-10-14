# ADR 0092: The wake's liveness is read from the scheduler's own record

**Status:** Accepted; amends ADR 0039
**Date:** October 4, 2026

## Context

ADR 0039 left open whether the reconciliation tick needs a check of its own.
It preferred one check, with an overdue tick as an ordinary failure reason,
provided the pinned release exposes a readable last-run record for a scheduled
job; otherwise the tick would ping a second check, with journald parsing as
the last resort.

The wake is now a recurring job in the release's own scheduler, and the
scheduler keeps each job's latest run, its start and its status, in state the
host collector already reads for the model credential. Until now the collector
stood in for that record with the newest completed turn, which the wake joining
the owner's conversation has made unable to tell a completed turn from a
failed one.

## Decision

One check carries everything. The collector reads the wake's latest run from
the scheduler's record and alarms when no run the scheduler recorded as
successful falls within the configured cadence and its grace, measured from no
earlier than the Gateway's start. A wake that is declared but missing from the
scheduler reads as never run.

A run is the scheduler handing the wake to the Gateway and the Gateway
accepting it. That is what the alarm proves, and it is narrower than ADR
0039's claim that each tick proves a turn completes end to end. Turn
completion is not alarmed: turns carry no promised cadence, and the time of the
last one is dashboard information only.

## Consequences

- A scheduler that drops or disables the wake, and a Gateway that stops
  accepting it, page within one cadence and its grace, with nothing added to the
  agent's path and no second secret.
- A Gateway that accepts the wake but cannot finish the turn is caught only
  where the credential alarms catch its cause.

## Alternatives rejected

- **A second check pinged by the tick.** The tick would carry a ping URL and a
  monitoring step into the agent's path, to report what the scheduler already
  records.
- **Keeping the newest completed turn as the measure.** In a session with a
  history it is written by failing turns too, so it reports a healthy wake for
  as long as every turn fails.
