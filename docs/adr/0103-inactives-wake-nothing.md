# ADR 0103: Game-day inactives wake nothing; the weekly report does

**Status:** Accepted; amends ADR 0076  
**Date:** October 17, 2026

## Context

ADR 0076 wakes the agent on injury status from three sources that fail
independently: ESPN's own player status every poll, NFL.com's weekly injury
report at afternoon checks, and NFL.com's game-day inactives before each
kickoff. Which of them is fastest on game day was not known.

On September 27, ESPN's status moved two questionable players to `ACTIVE`
within minutes of the ninety-minute inactives deadline, read every two
minutes. The inactives would have been read at about the same moment. The
reference already renders every published inactive list at each turn, and the
agent can read one on demand.

Waking on the lists needs what no other event does: complete snapshots
compared within one game, a player's absence from a list read as activation,
and the last good snapshot kept through an invalid page. The weekly report
needs none of that, and it carries practice participation, which ESPN's status
does not.

## Decision

Game-day inactives wake nothing. The weekly report wakes the agent for a
watched player's row, as ADR 0076 lists. Because the page carries one week's
latest filing, a player's first row of a week is announced as well as a change
within it.

## Consequences

- A declaration ESPN's status has not reflected reaches the agent only at its
  next turn. Only the active direction has been seen on ESPN, from two
  players in one window.
- A player the weekly report leaves out is not news, since a club filing
  nothing about him says nothing about his health.
