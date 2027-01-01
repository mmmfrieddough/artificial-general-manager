# ADR 0198: A game is drawn both ways while a withdrawn player may play

**Status:** Accepted. Amends ADR 0169 and ADR 0195. Amended by ADR 0199
**Date:** December 31, 2026

## Context

ESPN sometimes withdraws the projection of a hurt player who may still play, and gives his work to his teammates. The week's games were drawn from ESPN's current lines alone, so where he played he got almost nothing and his teammates kept his work. ADR 0169 left him out of the lineup even there, which rated his fantasy team slightly low.

## Decision

Until the game kicks off, and only while his chance of sitting is between 0 and 1, each run takes the lines that fit who plays in it. Where he sits, they are ESPN's current ones. Where he plays, they are his club's as last recorded before the withdrawal. The lineup of each run is chosen on the same lines, on the matchup page and for a lineup question alike.

Who plays is settled before the game model is called. It is told who plays and given one set of lines, and no result is adjusted afterwards.

ESPN can give a player's work away one read before it withdraws his line, which counts the work twice. Lines that do not add up there give way to the ones before them.

Lines from before a withdrawal also undo whatever ESPN has changed since: a teammate ruled out, or a club re-rated over three weeks. They are used only where that leaves less work in the wrong place than today's lines do, and otherwise he is left out as before. The same comparison settles a club with two such players, for each set of them who may play: lines from before the larger player's withdrawal usually win, and the game model shares out the work of anyone in them who sits.

## Consequences

- A game with such a player costs about twice the simulation before it kicks off, and the same as any other afterwards.
- The lineup search can start him, which means starting him if he plays and the best of the bench if not. It does not where he is all but sure to sit.
- A starting quarterback ESPN still projects is unchanged: where he sits, his offense plays as well as with him.

## Alternatives rejected

- **His old line put beside his teammates' current ones.** It gives the club too much work, and the error falls in the runs where he sits, which are most of them.
