# ADR 0191: Use the gain and fumble result to assign quarterback carries

**Status:** Accepted
**Date:** December 29, 2026

## Context

Many rushes credited to quarterbacks are aborted plays. In the replay, even a pocket passer often got the carry on a fumble for no gain. The simulator produced enough zero-yard runs but rarely paired them with fumbles. Separately, with a yard to go, quarterbacks were much more likely to gain one or two yards than to lose yards or break a long run.

## Decision

Keep the team's distribution of gains. On a designed run, draw the fumble and recovery using the gain. A fumble for no gain goes to the starting quarterback more often when the offense recovers. Reduce his other early-down carries to account for those exchanges, especially when he is projected to run little.

With a yard to go, use the gain to adjust the starter's odds on runs that do not score. Keep the specialist shares, scramble credit, and designed share in relief separate.

Changing runner selection alone left too few fumbles for no gain and too few quarterback carries. Changing only the fumble rates still assigned most of those carries to other players.
