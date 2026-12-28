# ADR 0165: The recorder follows live games as ESPN pushes them

**Status:** Accepted; amends ADR 0114 and ADR 0126; amended by ADR 0171 and ADR 0182
**Date:** December 24, 2026

## Context

A play reached the history at the poll after it, about three minutes after it happened, and nothing in the history said where a game stood between plays or what each player had so far. A live matchup needs all three within seconds.

ESPN pushes the data its FantasyCast page uses over a websocket that needs no login, for every game of the week on one connection: each game's status and latest drive, and each player's line so far under the fantasy game's stat ids (`docs/research/espn-live-game-and-news-surface.md` §1). A pushed play carries its play list id and agrees with the list on the fields both have. It lacks the penalty and turnover flags, and the push carries only the latest drive and the scoring plays, so plays missed while disconnected may not come again.

## Decision

The recorder stays connected to that websocket all the time, beside its polls, and keeps what each push changes at once: plays in the same record the play lists fill, and each game's state and each player's line in records of their own. An attempt is kept for each push that changed something, and otherwise every thirty seconds while a game is under way and every five minutes when none is, so a quiet connection can be told from a lost one.

The play lists are still polled, as ADR 0126 has it, and complete what the push started. A push that changes a play replaces what the list gave for it, whose other fields were for the play as it was, and the list's next read supplies them again. A list can run a minute behind the push, so a play pushed in the last three minutes is left to the read after. A finished game's plays are its list's alone to correct.

ESPN names a game by its place in the week's list, and reorders the list without saying so. A change that moves a finished game or one not started, takes a game back, or gives it another game's play is dropped unread, and the recorder connects again for a whole new document. It also does so when a game starts or ends, and every half hour.

The reference and the events service pass over these attempts: neither uses them, and either would otherwise do its work again every few seconds.

## Consequences

- A play has a pushed version and then a listed one. The attempt that kept each names its source, so completing a play is not read as a correction.
- A clock change alone can land on the wrong game after a reorder, until the next play shows it, seconds later.
- A timeout arrives as a play naming the club that took it. Nothing in the push says how many a club has left, so a reader counts them.
- A game adds an estimated 400 KB to the history.

## Alternatives rejected

- Replacing the polls: the push does not carry corrections after a game, the flags, or plays missed while disconnected.
- A service of its own: the recorder's reads wait on the network without holding the connection up, and a second process would hold its own copy of what the history last kept.
- Connecting only around kickoffs: the recorder has to reconnect by itself either way, and a schedule to follow is one more thing to be wrong.
