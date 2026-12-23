# ADR 0127: The recorder keeps the bound league's state

**Status:** Accepted; amends ADR 0114; amended by ADR 0132, ADR 0139, ADR 0149, ADR 0150, and ADR 0151  
**Date:** December 11, 2026

## Context

The season model is to run as of any past time, from inputs recorded as they changed, and the agent is to answer questions about the past, such as how a team's playoff chance moved between two weeks. The history holds what ESPN publishes for every league, but nothing of the bound league itself: its rosters and lineups, who is on waivers, its waiver order, its transactions and pending offers, its standings, results, and settings. ESPN keeps results, matchups, the lineup each week locked, and transactions, but not the waiver order over time or the offers a team received, and it shows only the current state of everything else.

All of it needs the installation's login. Most of it is small, but two parts are not. ESPN's roster view sends each player's full record with every entry, every result and projection of the season, about 1 MB compressed for a twelve-team league in December, and no filter trims it; its matchup view carries the same entries with lighter player records, about 100 KB for the same league. The waiver list, ESPN's player pool narrowed to the players on waivers, carries each player's record too, about 700 KB once ESPN has put most unrostered players on waivers, and filters drop his rankings and stats from it. Most of these reads revalidate: sent with the `ETag` of their last answer, they come back `304` with nothing on the wire until something in them changes, and in full the moment it does (`docs/research/espn-read-capability-matrix.md` §11.18 and §11.19). ADR 0114 left the league's opponent ratings out for taking the login on every poll, but those could be rebuilt without it, and this cannot.

## Decision

The recorder reads all of the bound league every poll with the installation's login, each read sent with the `ETag` of its last answer, and keeps each part as ESPN gives it where it changed:

- in one read of four views, the league's settings and status, each team (its record, standing, seed, waiver rank, and move counters), the current scoring period's transactions, and what is pending for the owner's team, offers to it included;
- the closed period's transactions, since a move filed just before the turnover is filed in the period that closed, and the coming period's while ESPN files moves there before it opens;
- every roster, each player with his lineup slot and how and when he came, through ESPN's matchup view;
- every player on waivers, with when he clears, read without his rankings or stats;
- and, as a source of its own, every matchup of the season, with its score and result.

A part that fails costs the rest nothing and is read again at the next poll. A transaction stops being pending, or a player leaves waivers, by dropping out of the list read whole, and is kept as removed.

No login id is kept, neither the owners' nor that of the member who filed a move, and no member's name; a team's own name is kept as ESPN gives it. Nor are the owner's own draft plans and watch list, which ESPN shows only to the team they belong to, a team's logo, the player records a roster and the waiver list carry, which the league template already holds for every league, or a roster entry's injury status and pending items, which change without a move.

An installation with no league bound makes no attempt, as for ESPN's season simulation (ADR 0117). This amends ADR 0114 with a source that takes the login every poll.

## Consequences

- The owner's login and address make five more reads a poll, six while ESPN files moves ahead of the period. One ESPN confirms unchanged costs nothing on the wire, and one where something changed costs its whole document: about 15 KB for the four views, 100 KB of rosters, a waiver list of about 50 KB in midweek or 700 KB once most unrostered players are on waivers, and the matchups. Read a minute apart on a Sunday night, the four views and the rosters came back unchanged every time, the waiver list nine times in ten, and the matchups four in ten while a game was played. Where the largest waiver list changes every ten minutes, that is about 100 MB a day for a twelve-team league; midweek, with about 40 players on waivers, well under 10 MB. The events service already reads the small documents every poll too.
- A move, a commissioner's edit, a player ESPN puts on waivers at kickoff, and a lineup that shows once its period opens are all kept within a poll.
- Nothing reads the record yet. Storing each model run's outputs, and running the model as of a past time from these records, follow.

## Alternatives rejected

- Reading the rosters and the waiver list only after a move, a waiver run, or a new period, and in full hourly: it saved traffic only where nothing had changed, which revalidation gives for nothing, at the price of remembering what each poll saw, reading team by team, and a player put on waivers at kickoff reaching the record up to an hour late.
- Reading the rosters through the roster view: ten times the traffic for the same entries.
- Reading the waiver list with each player's current-period stats: they change while his game is played, so a Sunday's list came back in full nearly every minute.
- Recording only what ESPN does not keep, the waiver order and offers: an as-of run would then need the rest read back from ESPN's history, one scoring period per request, for every question about the past.
