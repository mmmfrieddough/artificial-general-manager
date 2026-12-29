# ADR 0186: Play the remaining downs with the quarterback taking them

**Status:** Accepted
**Date:** December 28, 2026

## Context

Giving a replacement credit for plays drawn with the starter's passing ability leaves the rest of the offense unchanged. After three straight attempts by a replacement, the play-by-play model overestimated the remaining points of startable backs, receivers, and tight ends by about three quarters of a PPR point apiece. The difference persisted in close games.

## Decision

Choose whether the starter is playing before drawing the down. The same decision governs the pass, the quarterback's rushing work, and the box score. A starter who returns resumes his own offense. A blowout substitution can also change the other starters' workloads.

Estimate performance in relief from earlier games in which a passer came off the bench. Use the outgoing starter's projected rates and, when the incoming quarterback is known, his most recent earlier projection of at least 15 attempts. The improvement from knowing the replacement was small. Use the starter alone when the replacement or his history is unknown.

Keep pregame promotions separate. The projection ESPN would give the backup for a start overestimated his passing efficiency in relief. Neither a simulated exit nor a live change revises anyone's pregame projection or credits already earned.
