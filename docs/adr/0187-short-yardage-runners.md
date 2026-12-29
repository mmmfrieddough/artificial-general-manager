# ADR 0187: Place a specialist's projected carries by distance to go

**Status:** Accepted
**Date:** December 28, 2026

## Context

Some tight ends and reserve quarterbacks get almost all their carries with a yard to go. Even with projected rushing touchdowns in the draw, the model assigned too many of their carries to longer distances. A direct snap alone says little about who will throw the next pass.

## Decision

For a tight end or quarterback projected to run without passing, use earlier carries for the same club this season to split his rushing work between one yard to go and longer distances. Start with equal weight on the two groups and let the player's own carries settle the split. Leave out games in which he passed, since those carries can come from a different role. A team preference alone predicted less well.

Within the one-yard group, give a player projected for more touchdowns per carry a larger share at the goal line. The evidence for the extra signal from touchdowns is weak, so give it equal weight with the ordinary split between the goal line and the rest of the field.

Use the down to distinguish situations with the same distance to go. Away from the goal line, these runners rarely take second-and-one and are most likely to take fourth-and-one. At the 1, their share rises after first down. Use common multipliers because each player gets few chances on any given down. Blending in his share of recent team opportunities on top of this showed no clear improvement, nor did adding the score and clock.

Keep the existing live usage adjustment. Counting a carry in the current game a second time toward his distance preference did not improve the replay.

Only the choice of runner changes. The simulator still determines the play and its outcome first, and a quarterback playing in relief keeps his own rushing role.
