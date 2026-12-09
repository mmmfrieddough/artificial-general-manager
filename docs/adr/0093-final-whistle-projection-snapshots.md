# ADR 0093: The events service snapshots projections at each final whistle

**Status:** Superseded by [ADR 0119](0119-post-game-estimate-from-the-steps-still-to-come.md), which reads whether a game is
in from the projection history
**Date:** October 14, 2026
**Amends:** [ADR 0023](0023-conservative-browser-compatible-espn-client.md),
for ESPN's Site host
**Amended by:** [ADR 0109](0109-the-http-librarys-own-user-agent.md), which
sends the library's own `User-Agent` to every ESPN host

## Context

ADR 0091 judges whether a projection holds its player's last game from one
read. A read of the coming weeks taken just after a game's final whistle makes
that much sharper: until ESPN absorbs the game its players' projected roles
barely move, so any move since the whistle in line with their results is the
absorption itself. Over weeks 3 to 5 that evidence separated absorbed games
from the rest more than twice as widely as one read. Replayed every half hour,
it left 0 and 4 game-half-hours unclear in weeks 4 and 5, where one read left
85 and 38.

Taking it needs to know when a game ends. ESPN's fantasy schedule marks a game
official hours after it ends, which can be after the batch that absorbs it.
ESPN's live games feed says within a read that a game is over, but it lives on
the Site host, which refuses the browser `User-Agent` ADR 0023 pins for every
ESPN read when it is sent through this project's HTTP library, and serves that
library's own.

## Decision

The events service watches the games feed on each poll while a game of the
week could be ending. When a game it saw in play on the poll before reads over,
it reads the whole pool's projections for the two weeks after, from ESPN's
league template without credentials, and keeps the game's players' targets,
carries and points with the time it saw the game end. The freshness check uses
a game's snapshot where one exists and one read where it does not.

A game the service did not see end gets no snapshot. Its end could be hours
back, after the batch, and a snapshot taken then would read the game as never
absorbed.

The Site host is read with the HTTP library's own `User-Agent` and no
credentials. Every other ESPN read keeps the browser profile ADR 0023 sets.
Imitating a browser more closely to pass the host is what ADR 0023 rules out.

## Consequences

- At most one pool read per game a week, 1.1 MB on the wire each, from the host
  that ADR 0081 moved the recorder's five-minute pool reads off. That was some
  four gigabytes a day; this is about seventeen megabytes a week.
- The games feed is read every five minutes for six hours from each kickoff,
  and not otherwise.
- A restart while a game ends costs that game its snapshot, and the check falls
  back to one read for it.
