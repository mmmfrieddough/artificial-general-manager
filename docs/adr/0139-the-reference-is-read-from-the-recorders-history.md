# ADR 0139: The reference is read from the recorder's history

**Status:** Accepted; amends ADR 0012 and ADR 0127; amended by ADR 0142, ADR 0149, ADR 0150, ADR 0151, and ADR 0155
**Date:** December 18, 2026

## Context

The current fantasy reference is assembled as a turn starts, from reads of ESPN and NFL.com made then, and the turn waits for it. On the deployed host class the build takes several seconds, often more than half the time before the model's first call on an owner's message. Most of what it reads the recorder already reads every poll and keeps in the history (ADR 0127), which is what an installation keeps of what its sources said (ADR 0131).

## Decision

The reference reads what it shows from the recorder's history, and the recorder keeps whatever the reference shows. A part of the reference moves to the history once the recorder keeps what that part shows; until then it is read as before. The league's settings, status, and standings move first.

A part read from the history is shown as the recorder last kept it, up to a poll old. The reference used to ask ESPN again once its own copy passed an age set for each part: fifteen minutes for the settings and standings, and a minute for what moves during a day, such as a lineup. One the recorder has not read within two polls is shown with when it was read, and one it has not read in over a day is left out.

The history keeps each team's managers' names, which ADR 0127 left out, and still no member's login id. The standings name each team's managers, and an owner refers to the other managers by name. The recorder's league read adds ESPN's standings view, which carries each team's playoff outlook, so the history keeps the outlook with the team.

## Consequences

- A build no longer waits on ESPN for the parts that read the history.
- A change made outside the agent reaches the reference within a poll: sooner than before for the settings and standings, and later for a part the reference read again after a minute, such as a lineup. A write the agent makes has to reach the history as it lands, which moves with the parts it changes.
- A team rebuilt from the history carries no owner's login id, so the feed's settings changes, which the reference still reads, are no longer attributed to a team.
- An installation running without the recorder has no league in its reference.
