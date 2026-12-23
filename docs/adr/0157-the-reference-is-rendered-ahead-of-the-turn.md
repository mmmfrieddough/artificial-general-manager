# ADR 0157: The reference is rendered ahead of the turn

**Status:** Accepted; amends ADR 0012 and ADR 0138
**Date:** December 22, 2026

## Context

Every turn waited while its reference was rendered. With nothing read live any more (ADR 0156), that is one to two seconds on the deployed host class, spent starting Python and playing the season out, and it grows with the league and the weeks left. The same history renders the same reference, so the work can be done before a message arrives.

## Decision

A service of its own renders the reference whenever the recorder's history changes or a league or login is installed, and keeps the latest in a file, replaced whole. A turn reads the file.

It also renders every five minutes with nothing changed, because some of what the reference says depends on the time: a deadline passed, a game begun, a source not read lately.

A turn that finds no file, or one over ten minutes old, renders its own and waits for it, as every turn did.

Rendering in the recorder was rejected: a slow or failing render would hold up or stop the recording it depends on.

## Consequences

- A change the agent makes is read back into the history as it lands (ADR 0142), and reaches the file once the render it starts is done. A turn that begins within those seconds shows the league as it was just before. The conversation it continues holds the change.
- A stopped service costs each turn the wait it had before, once its last file is ten minutes old, and never the reference.
- The season odds are kept as each render computes them rather than as each turn does (ADR 0138), so the record follows the league between turns. It no longer says which of them a turn was shown, beyond the one in force when the turn began.
