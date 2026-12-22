# ADR 0148: The reference's recent activity is built from the history

**Status:** Accepted; amends ADR 0139
**Date:** December 22, 2026

## Context

The reference's recent league activity came from the transaction records, with two things taken from ESPN's activity feed, read as each turn started: the players and the ending of a trade between two other teams, which the bound team's own records do not name, and each change to the league's settings. The events service already tells both from the recorder's history (ADR 0132), and the reference reads the rest of the league from it (ADR 0139).

## Decision

The reference builds its recent activity from the history alone, and reads the feed no longer.

A trade between two other teams is named from the trade as the history kept it while it waited out its review. How it ended is told the way the events service tells it, at the read that found it gone from review: executed where every player it moved arrived by trade between that read's rosters and those before it, and vetoed where the league manager vetoed it or its veto votes reached the number the league requires. One that left review with neither is shown as no longer in review, and no ending is claimed for it. A trade the history never kept under review, as in a league with no review, is named from the players who arrived by trade in the read that first kept its acceptance, where those of one trade alone did.

The rules for a trade's ending are one set, shared by the events service and the reference. Zero for the number of votes is ESPN's value where a league set none, and no count of votes meets it.

A settings change is each value that differs between two readings of the league's settings the history kept, named by where it sits in them and dated by the read that first saw it.

## Consequences

- A build makes one read of ESPN fewer, and the reference no longer depends on the feed's own store of topics.
- A settings change is dated to within a poll rather than by ESPN's own time, is named by ESPN's key for the setting rather than by the feed's event, and names no author.
- What the feed filed beside the settings and is no league setting, a team's rename, a division move, and a member joining or leaving, is no longer on the tape. The standings carry each team's name and managers as they stand.
- A trade whose leaving review the recorder was not running to see is told from the rosters either side of its next read, and one whose rosters that read failed to keep reads as no longer in review.
- The league activity tool still reads the feed.
