# ADR 0100: Rank rosters week by week, and rebuild the draft's board only while it is still the draft's

**Status:** Accepted
**Date:** October 16, 2026
**Amends:** [ADR 0037](0037-draft-day-schedule-and-post-draft-record.md)

## Context

ADR 0037's post-draft record ranks rosters on ESPN's season projection record,
and rebuilds the draft's board from that record whenever the baselines are
calibrated or the deviation log is built. Before the season the record is the
full-season total the draft ran on. In season it is the sum of the weekly
projections for the NFL weeks still to come, through week 18 (ADR 0099), so
both readings change meaning once games are played. ESPN keeps no copy of the
preseason figure until the season is over.

The roster ranking had a second problem in any phase: a bye or a week ESPN
expects a player to miss adds nothing to the record, so a roster with an
injured starter or a bye still to come ranked below an equal one, though its
lineup would field someone in those weeks.

## Decision

**A roster is worth its best lineup in each week left in the league's season,
added up.** The weeks run from the one the league is on to its final scoring
period and no further. Each week's lineup is solved from that week's
league-applied projections, a bye scoring nothing, so a missing starter's weeks
are filled by whoever would start them. The bench is counted at the same
discount, week by week.

Both currencies remain. The adjusted one discounts each week by the
position's measured rate of games missed, as ADR 0099 does for a player's
points above the line, and leaves out the quarterback depth tier, which is a
statement about role that a weekly projection may already carry. The raw one is
the weekly projections as published.

**The draft's board is refused once a game has kicked off since the draft.**
From then on the record no longer holds the figures the draft ran on, and a
board rebuilt from it would calibrate and log deviations against one the draft
never used. Storing the board at the draft was the alternative; it adds
persisted state for a recap that is scheduled to run as the draft ends.

## Consequences

- The ranking costs one read per remaining league week, since a league answers
  one week's projections per read.
- A recap asked for in season ranks the rosters but reports the calibration and
  the deviation log as unavailable rather than unfinished.
