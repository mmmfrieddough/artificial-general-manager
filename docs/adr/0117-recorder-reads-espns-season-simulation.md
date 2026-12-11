# ADR 0117: The recorder reads ESPN's season simulation, and the agent may read what it kept

**Status:** Accepted; amends ADR 0114; amended by ADR 0123  
**Date:** December 6, 2026

## Context

ESPN plays the rest of each league's season out 4,000 times, playoffs included, and reruns it each night and after some changes during the day. A team's title and bye shares come only in the league's widest view, a few megabytes compressed, which only a member of a private league can read. ESPN keeps only its latest run, so a run nobody read is gone. It is the independent check the season model's odds are to be held against, and the only record of how ESPN's view of a team moved.

ADR 0114 has every source read every five minutes, and left the league's opponent ratings out because they took the installation's login on every poll for figures that could be rebuilt without one. Neither fits here: these figures cannot be rebuilt, and a read every five minutes would be about a gigabyte a day in a twelve-team league for figures that change about once a day.

## Decision

The recorder reads ESPN's season simulation for the bound league every three hours, with the installation's login, and keeps each team's results from the latest run and from the draft's, exactly as ESPN sent them, with when ESPN ran each. An installation with no league bound makes no attempt. Each source now reads at its own pace, and the health collector alarms on a source after six of its own reads without one succeeding.

The agent may read what was kept when it asks for it: for teams it names, each team's chance of the title, a bye and the playoffs from each run, dated by when ESPN ran it, and the draft's run. This widens ADR 0114's permission beyond projections and injury status. ESPN's figures are a check rather than a target and enter no prompt unasked; the reference still shows only the playoff chance ESPN's standings view carries.

## Consequences

- The installation's own login and address make eight more reads a day, each a few megabytes.
- A run ESPN made and replaced within three hours is missed, and so is every run while the installation is down, but each run kept is dated exactly, by ESPN.
- The agent can set ESPN's figures beside the season odds and say how ESPN's view of a team moved since the first read.
