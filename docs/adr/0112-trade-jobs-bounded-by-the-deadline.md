# ADR 0112: The trade deadline bounds the trade search and gets a search of its own

**Status:** Accepted; amends ADR 0082 on when trades are searched
**Date:** December 3, 2026

## Context

ADR 0082 searches trades every week of the season, at the last point an offer
can stand its full 48 hours and still clear review before the main kickoff. It
names the trade deadline among the instants a job may be timed from, but the
procedure timed nothing from it.

The 2026 deadline showed what that leaves. ESPN refuses every trade write from
the deadline to the second, and an offer made before it expires at the deadline
when that comes first (`docs/research/espn-league-settings-probes.md`). In 2026
ESPN's default deadline fell at noon Eastern on the Wednesday of week 13, so
that week's own search, timed back from Sunday's kickoff, landed after it under
any review window shorter than two days. Nothing
aimed at the last window, and the searches carried on weekly to the end of the
season. One installation's search the day after the deadline read the settings,
saw the deadline had passed, and ended quietly: harmless, but a turn spent on an
occasion that no longer existed.

## Decision

**No trade search is scheduled to fall due after the deadline.**

**One search falls 48 hours before the deadline**, the last point an offer can
stand its full time. It tells the agent this is the season's last chance and to
include trades it would usually pass over as unlikely to be accepted, since
after the deadline even a long shot is worth nothing.

The other weekly jobs keep the trade clause in their instructions. After the
deadline the reference says it has passed and the agent drops that part by
itself, so a second wording for each job would buy nothing.

## Consequences

- A deadline the league manager moves later re-times the deadline search at the
  next wake, like any other job read from a published instant, and lets the
  weekly searches resume.
- An offer made by the deadline search has its full 48 hours only if it is sent
  in that turn. One the owner approves later expires sooner, at the deadline.
