# ADR 0158: The reference is rendered ahead of the turn

**Status:** Accepted; amends ADR 0012 and ADR 0138; amended by ADR 0161
**Date:** December 22, 2026

## Context

Every turn waited while its reference was rendered. With nothing read live any more (ADR 0156), that is one to two seconds on the deployed host class, spent starting Python and playing the season out, and it grows with the league and the weeks left. The same history renders the same reference, so the work can be done before a message arrives.

## Decision

A service of its own renders the reference whenever the recorder's history changes or a league or login is installed, and keeps the latest in a file, replaced whole. A turn started by the owner's message reads the file. A change is rendered once the history has been still for a second, so that a poll's dozen reads are not a dozen renders.

Some of what the reference says depends on the time: a deadline passed, a game begun. The history keeps an attempt of every poll, whatever it read, so each poll renders these again, and none is more than about five minutes behind.

A message that finds no file, one over ten minutes old, or one from before the league or login now installed, has its turn render its own and wait for it, as every turn did. A render that fails takes the file with it, so a turn is never given one from before a change as though it were current.

A turn an event or a scheduled job starts renders its own. Nobody is waiting on it, and an event's turn has to show the league with the event in it. Holding the event until the file shows it was rejected: it slows the agent's reaction, or has two services keep track of each other's progress, to save a second or two that nobody is waiting through.

The events service now looks at the history every second rather than every fifteen, and announces what it finds at once. Waiting for a poll to finish was rejected: everything one event is told from arrives in one read, and separate events have no window that would hold them all.

Rendering in the recorder was rejected: a slow or failing render would hold up or stop the recording it depends on.

## Consequences

- A change the agent makes is read back into the history as it lands (ADR 0142), and reaches the file once the render it starts is done. A turn that begins within those seconds shows the league as it was just before. The conversation it continues holds the change, and the reference says that a change made moments ago may not show yet.
- A stopped service, or a stopped recorder, costs each turn the wait it had before, once the last file is ten minutes old, and never the reference.
- The season odds are kept as each render computes them rather than as each turn does (ADR 0138), except between a league read and the matchups read that follows it, whose odds could mix two weeks. So the record follows the league between turns. It no longer says which of them a turn was shown, beyond the one in force when the turn began.
