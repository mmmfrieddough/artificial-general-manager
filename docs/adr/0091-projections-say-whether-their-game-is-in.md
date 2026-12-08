# ADR 0091: Projections say whether their player's last game is in them

**Status:** Accepted; amended by ADR 0119, which reads from the projection
history whether each step of ESPN's update has landed
**Date:** October 13, 2026
**Amends:** The ESPN Fantasy MCP clause of
[ADR 0063](0063-composed-tools-read-their-own-sources.md)

## Context

After a week's games, ESPN takes each result into the projections for the
weeks after it in a few batches over the next day or two, and a result can move
them a long way. A projection read in between predates the game, and nothing
ESPN publishes says so. The agent plans the next week's lineup, claims and
trades on those numbers, so it would plan on a stale one without knowing.

ESPN publishes no schedule for these batches and the times seen have moved by
hours from week to week, so a rule keyed to the clock would be wrong some weeks
in either direction.

## Decision

The engine judges, game by game, whether the projections for the weeks after
a played game hold its result. It reads the answer from the projections
themselves: once ESPN has taken a game in, its players' projected shares of
their team's targets and carries lean toward the shares they actually saw.
ESPN takes in every game already over when a batch runs, so the engine places
one cut in the week's kickoff order that best explains every game's evidence
together. The verdicts are hedged, `likely fresh` and `likely stale`, except
`settled`, which follows once the week's last game is in. A kicker's projection
moves in a later pass than the rest of his game's, so it carries its own.

Every projection an ESPN read shows carries its player's verdict beside it. A
week's own projection is the one in force before its games, so it waits only on
the week before, which has settled by then. A check that could not run says so
rather than reading as settled.

This amends ADR 0063, which took calculation out of the ESPN adapter. Whether a
figure is current is a property of the figure, in the way its age is, and the
only place the agent cannot miss it is beside the figure. The judgement stays
in the engine and the adapter attaches it. No projection is changed or
replaced, so ESPN's remains the only forecast.

## Consequences

- The check reads the whole pool's projections for the played week and the two
  after it, several megabytes, reused for five minutes and made only while a
  shown week follows an unsettled played week. A settled week is not read
  again. It reads ESPN's league template rather than the league, because a
  league answers with one week's projection per read, and the targets and
  carries it compares do not depend on a league's scoring.
- The judgement rests on three weeks of observation. A snapshot of the coming
  weeks taken at each final whistle sharpens it, and the engine already accepts
  one where it exists.

## Alternatives rejected

- **A Fantasy Tools call for freshness.** Keeps ADR 0063 whole, and leaves the
  agent to remember to ask before every plan, which is the failure this
  answers.
- **The current reference alone.** It is not delivered yet, and it carries the
  current week's projection only.
