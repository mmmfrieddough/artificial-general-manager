# ADR 0081: The projection recorder runs off the host, from ESPN's league template

**Status:** Superseded by ADR 0114; superseded ADR 0079
**Date:** September 27, 2026

## Context

ADR 0079 put the projection change log on the deployed host, reading the
league's projections with the agent's ESPN credentials. That made about four
gigabytes a day of pool reads come from the agent's account and address, so
anything ESPN did about that traffic would reach the agent too.

ESPN's PPR league template answers the same pool read without credentials.
On September 27, 2026 its projections carried the same stat lines as the
league's for every projected player in three weeks, and the same totals, since
the league scores as that template does. A projection is one set of stat lines
that each league scores, so both change at the same moment.

## Decision

The recorder is a standalone tool the owner runs on a machine of their own,
reading the template without credentials. It pings a check in the existing
liveness project so a stopped recorder is noticed. Nothing of it is deployed,
and the agent reads none of it.

## Consequences

- Nothing about the recorder shares the agent's credentials, address, or
  host.
- A change to this league's scoring would make the recorded totals differ from
  the league's, but not when they change.
