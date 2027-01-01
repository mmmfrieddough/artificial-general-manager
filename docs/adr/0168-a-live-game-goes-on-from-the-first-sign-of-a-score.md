# ADR 0168: A live game goes on from the first sign of a score

**Status:** Accepted; amended by ADR 0196
**Date:** December 24, 2026

## Context

ESPN pushes a play, the score, and the players' stat lines separately, and each can arrive some seconds before the others. In September about two thirds of plays came before the stat lines they changed, by up to ten seconds. A forecast that reads them as one moment would lower a touchdown's scorer just as he scores, then jump back. Waiting for them to agree would hold back the plays that matter most.

A play names its players and its yards, so what it adds to a stat line is mostly known. Over 30 finished games of 2026, the plays gave every player's pass attempts, carries, and touchdowns exactly, and his yards in all but a few percent of lines.

## Decision

The reader that turns a game's history into the model's starting point counts a score from whichever sign shows it first: the play, the score, or a stat line. Where a player's line is behind the plays, it adds the newest plays' own credits. ESPN's line replaces them once it has as many plays, and two minutes after a play its credits no longer stand in at all.

The recorder keeps only what ESPN sent. Nothing inferred is written to the history.

A moment the model cannot go on from is given as a reason, never as a finished game.

## Consequences

- For some seconds, yards can be off on a fumble or a lateral, and a defense's points and yards allowed wait for ESPN's line.
- A touchdown first shown by the score alone has no scorer until the play or a stat line names him.
- Every reader of the raw records that wants the inferred lines has to go through this one.

## Alternatives rejected

- Forecasting from the last moment when the three agreed: it delays every such play, touchdowns included.
- Inferring in the recorder: the history would mix ESPN's figures with ours, and a mistake could not be undone by reading again.
