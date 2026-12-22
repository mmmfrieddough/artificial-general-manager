# ADR 0149: The recorder keeps the league's activity feed

**Status:** Accepted; amends ADR 0127 and ADR 0139; amended by ADR 0150
**Date:** December 22, 2026

## Context

The reference takes two things from ESPN's league activity feed that the transaction records do not give it: the players and the ending of a trade between two other teams, and each change to the league's settings. The feed was the one part of the league the recorder did not keep (ADR 0132), so the reference still read it as each turn started.

## Decision

The recorder reads the bound league's activity feed every poll, as a source of its own, and keeps each topic once. The reference reads the feed from the history.

The feed is asked for whole, since one request brings a season of it and ESPN answers that nothing changed while it has not. It is read just before the league's own records, so a trade those show between two other teams already has the topic that names its players. It is not part of what a write is read back with (ADR 0142): ESPN asks for ten seconds between two reads of the feed, which a write's answer would wait out, and the league's own records already tell a move the agent makes.

A topic is kept without the login id of the member who acted, as the history keeps no member's.

Rebuilding the same events from the pending items, the rosters, and the settings, as the events service does, was rejected for the reference. It infers what the feed states, cannot tell how every trade ended, and dates a settings change only to the poll that saw it.

## Consequences

- A build makes one read of ESPN fewer.
- The feed goes back to the season's start, so what happened before an installation's first poll is in its history too.
- The history does not say who changed a setting.
