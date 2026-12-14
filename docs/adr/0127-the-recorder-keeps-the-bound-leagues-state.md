# ADR 0127: The recorder keeps the bound league's state

**Status:** Accepted; amends ADR 0114  
**Date:** December 11, 2026

## Context

The season model is to run as of any past time, from inputs recorded as they changed, and the agent is to answer questions about the past, such as how a team's playoff chance moved between two weeks. The history holds what ESPN publishes for every league, but nothing of the bound league itself: its rosters and lineups, who is on waivers, its waiver order, its transactions and pending offers, its standings, results, and settings. ESPN keeps results, matchups, the lineup each week locked, and transactions, but not the waiver order over time or the offers a team received, and it shows only the current state of everything else.

All of it needs the installation's login. Most of it is small, but the rosters are not. ESPN's roster view sends each player's full record with every entry, every result and projection of the season, about 1 MB compressed for a twelve-team league in December, and no filter trims it. Its matchup view carries the same entries with lighter player records, about 100 KB for the same league (`docs/research/espn-read-capability-matrix.md` §11.18 and §11.19). Even so, reading everything every poll would take about 200 MB a day on the owner's login once most unrostered players are on waivers, nearly all of it a waiver list whose players' records change by the minute. ADR 0114 left the league's opponent ratings out for taking the login on every poll, but those could be rebuilt without it, and this cannot.

## Decision

The recorder reads the bound league with the installation's login, keeping each part as ESPN gives it where it changed:

- **Every poll,** in one read: the league's settings and status, each team (its record, standing, seed, waiver rank, and move counters), the current scoring period's transactions, and what is pending for the owner's team, offers to it included. The closed period's transactions are read again once the period turns over or a waiver run passes, since a move filed just before the turnover is filed in the period that closed, and the coming period's every poll while ESPN files moves there before it opens.
- **On the poll that first sees a move take effect, and again on the poll after:** the rosters of the teams it changed, each player with his lineup slot and how and when he came, read team by team, or the league's at once past three teams. A lineup change is a move too; an offer, a claim still waiting, a cancellation, or a vote is not. The second read is there because ESPN's roster view has been seen still listing a dropped player seconds after the drop.
- **Once a player changes teams, a waiver run passes, or the period turns over:** every player on waivers, with when he clears.
- **Every hour, whatever moved, and in each new scoring period:** every roster, the waiver list, and the closed period's transactions, so that whatever no move showed is kept within the hour, a commissioner's edit or a player ESPN put on waivers at kickoff among it. A lineup set for a period before it opens is filed in that period and shows on the rosters only once it opens, which is why a new period reads them in full.
- **Every hour,** as a source of its own: every matchup of the season, with its score and result.

Every roster read goes through ESPN's matchup view, which gives the same entries as the roster view at a tenth of the traffic, and the waiver list is read without each player's rankings, most of his record. Every read goes with the `ETag` of its last answer, so one ESPN confirms unchanged costs nothing on the wire.

The reads after moves are skipped while any period's moves could not be read, since a missing period would look like moves. A part of the hourly read that fails waits for the next move or the next hour rather than being tried every poll, which for the rosters would mean reading every one every five minutes. A transaction stops being pending, or a player leaves waivers, by dropping out of the list read whole, and is kept as removed.

No login id is kept, neither the owners' nor that of the member who filed a move, and no member's name; a team's own name is kept as ESPN gives it. Nor are the owner's own draft plans and watch list, which ESPN shows only to the team they belong to, a team's logo, the player records a roster and the waiver list carry, which the league template already holds for every league, or a roster entry's injury status and pending items, which change without a move.

An installation with no league bound makes no attempt, as for ESPN's season simulation (ADR 0117). This amends ADR 0114 with a source that takes the login every poll.

## Consequences

- The owner's login and address make one more read a poll, about 15 KB in a twelve-team league or 4 MB a day where every one changed; two reads of about 8 KB for each team a move changes, most of them when lineups change before Sunday's games; and the hourly reads, about 100 KB of rosters and a waiver list of about 50 KB in midweek or 700 KB once ESPN has put most unrostered players on waivers, at the run that opens each week and as games kick off. That is at most roughly 8 to 25 MB a day in season, most of it the waiver list, which changes nearly every minute where the rest mostly come back unchanged. The events service already reads the small documents every poll too.
- A move is kept within a poll of being filed, and the rosters it changed on the same poll.
- A player ESPN puts on waivers at kickoff, and any roster that changed without a move taking effect, reaches the record within the hour rather than at once.
- Nothing reads the record yet. Storing each model run's outputs, and running the model as of a past time from these records, follow.

## Alternatives rejected

- Reading everything every poll: the waiver list alone would be about 14 MB a day in midweek and 200 MB once most unrostered players are on waivers, since some player's record in it changes nearly every minute.
- Reading every team's roster after any move: about 100 KB each time in a twelve-team league, for the one or two teams a move changes at about 8 KB each.
- Reading the rosters through the roster view: ten times the traffic for the same entries.
- Relying on moves alone: a roster read missed or read stale would stand until that team's next move, days at times.
- Recording only what ESPN does not keep, the waiver order and offers: an as-of run would then need the rest read back from ESPN's history, one scoring period per request, for every question about the past.
