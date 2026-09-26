# ADR 0076: What wakes the agent, from which source, and in what words

**Status:** Accepted; amends ADR 0006, ADR 0032 and ADR 0056; supersedes ADR 0058
**Date:** September 26, 2026

## Context

Fantasy Events emits one kind of event, an executed transaction read from
ESPN's transaction history, as a JSON object naming the transaction's UUID. The
owner reviewed what the agent should be woken for against the ESPN app's own
alerts, which the league data lists as fifteen notification types.

Three things turned up in the sandbox league. The transaction history answers
for one scoring period per request, the current one unless another is named,
and a second value is ignored. It is scoped to the reading account, so it never
shows a trade offer between two other teams and cannot be relied on for another
team's moves. The league activity feed is the same for every member and carries
every team's adds, drops, granted claims, trade acceptances, veto votes, trade
executions and settings changes, while an offer appears there only for its two
parties and a decline or withdrawal never appears.

The waiver setting that reads `11` does not schedule anything under Standard
waivers. A claim filed on September 26 was scheduled for the 3 a.m. Eastern
nightly run, as both processed claims before it were, and the only task ESPN
ever set for 11:00 in that league was created while it was switched to
continuous waivers for a test.

## Decision

The agent is woken for these, and nothing else:

| Event | Source |
|---|---|
| A player added or dropped by any team, the owner's included | activity feed |
| A waiver run that processed a claim | a new entry in `status.waiverProcessStatus` |
| A trade offered to or by the owner | activity feed, pending transactions |
| The owner's offer declined, withdrawn or lapsed, or an offer to the owner withdrawn or lapsed | the owner's transaction history and pending transactions |
| Any trade accepted, with when its review ends; a veto vote; a trade vetoed or executed | activity feed, pending transactions |
| A league setting changed | activity feed |
| An ESPN status change for a player the owner holds or has in a pending trade or claim | ESPN player status, every poll |
| A designation or practice-participation change for those players | NFL.com weekly injury report, at its scheduled checks |
| Those players declared inactive, or active while questionable | NFL.com game-day inactives, before each kickoff |
| ESPN refusing the stored credentials, and accepting them again | any poll read |

Lineup changes, trade offers between other teams, player news, editorial
content and in-game plays wake nothing. Claims granted by a waiver run are not
reported one by one; the run is the event, and the agent reads what it did.

An event is labelled text in the reference's format, naming what changed with
the names and ids the tools take, and carrying no analysis and no league state.
Each poll sends at most one message, listing everything it found.

Every event is handled the same way. The envelope carries no priority, and no
queue mode is selected per event.

## Consequences

- A roster snapshot is never compared for moves, since every move reaches the
  feed. Each event has one source, so ADR 0058's matching of four views is not
  needed.
- The three injury sources fail independently. When a second one confirms what
  the first reported, the agent spends one short turn that sends nothing.
- A waiver run's claims reach the agent only through the run event, and what
  ESPN leaves for a claim that fails has not been observed.
- The `waiverProcessStatus` rule rests on two observations: an empty history
  through a run with nothing to do, and an entry after each run that processed a
  claim.
- `waiverProcessHour` and `waiverProcessDays` are read as the schedule of
  continuous waivers. The sandbox account is not its league's manager, so the
  switch that would confirm this directly could not be made.
