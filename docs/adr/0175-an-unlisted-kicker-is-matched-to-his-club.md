# ADR 0175: An unlisted kicker is matched to his club, and a missing one is stood in for

**Status:** Accepted. Amends ADR 0170
**Date:** December 26, 2026

## Context

Four of the 208 games in weeks 4 to 17 of 2026 had a club with nobody projected to kick at kickoff, so their matchups would have had no odds. ESPN had projected a kicker each time. He had just signed, and ESPN listed him under no club for up to five days.

Whenever ESPN projected a kicker it listed under no club, a club was short of one. The line belongs to the club more than to him: when one club changed kickers twice in a week, all three were projected for the same attempts.

Three times ESPN projected nobody for a club at all, for up to about a day and a half early in the week. It never did at a kickoff.

## Decision

A kicker projected under no club is that week's kicker for a club with none, on ESPN's own projection. Where several are unlisted, or the numbers differ, the closest fits go first, judged by each kicker's extra points against each club's touchdowns. On two clubs' kickers taken away together, this put both back 94% of the time.

Where a club still has nobody projected, the kicker it lists who is likeliest to play is simulated with the average kicking line of the week's other clubs, and the page names the game. This is not a projection of him: lineups are chosen with him at zero, and nothing outside the simulation reads it. Simulating the club with no line was rejected, since it makes about a third fewer field goals.

A club that lists no kicker either is still not simulated, as ADR 0170 has it.

## Consequences

- Two unlisted kickers whose clubs expect similar touchdowns can be swapped, which gives each the other's attempts.
- A fantasy team's unlisted kicker still counts for nothing in its odds until ESPN lists his club, since he has no game until then.
- A fantasy team whose only kicker is one being stood in for is given the points he is simulated to score, though ESPN projects him for nothing. He may be on his way out: at one of the three clubs with nobody projected, the kicker listed had lost his job.
