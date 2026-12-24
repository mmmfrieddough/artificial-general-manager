# ADR 0126: The recorder keeps ESPN's play-by-play

**Status:** Accepted; amends ADR 0025 and ADR 0114; amended by ADR 0163  
**Date:** December 11, 2026

## Context

The season model is to run on every distinct state of the season, and during games every play is one. Asking which plays moved a team's title odds most, or what a long touchdown in the third quarter did to its bye odds, needs each play, when it happened, and whom it credited. The installation reads only whether each game is scheduled, under way, or final.

ESPN lists every play of a game, naming each player in it by the id the fantasy game uses, with his role, and stamping it with its wall clock. It corrects plays after a game and republishes the games it corrected, mostly on the Wednesday after their week: of the 194 games in 2026's first fourteen weeks, ESPN last republished about half within three hours of the end and most of the rest 64 to 75 hours after it (`docs/research/espn-live-game-and-news-surface.md` §3.1).

## Decision

The recorder reads ESPN's play list for each regular-season game, with no login and one request a game, from its kickoff until seven days after: every poll while the list is open, and every hour once ESPN closes it at the game's end. Each play is kept where it changes, keyed by game and ESPN's play id, with the attempt that first saw it. Its fields are kept as ESPN gives them, each link as the id it names, except the alternative texts, the two sides, which the team in possession implies, the link to ESPN's win probability, the copies written for display, and the modification stamp, which ESPN renews on every play of a game it republishes, changed or not. A correction is a new version and never written over, and a play ESPN takes out of a game's list is kept as removed. A copy of a list whose latest stamp is older than one already read is passed over, since a cache serves copies of different ages and an older one would read as plays taken out.

Roles and net yards credit each player on most plays. On a play where a penalty that stands, a fumble, a lateral, or a muff can make the net yards differ from a player's, about six a game, the play is kept with ESPN's own line for each player in a role a fantasy line can credit. That is about ten reads a game, made once for each version of the play. A play whose lines cannot be read waits for the next read rather than being kept without them.

A play's first version belongs on the timeline at its own wall clock, however late it was read, and a later change or a removal at the attempt that saw it. A correction then shows when it was made and never rewrites the past.

Only ESPN is read. nflverse publishes after games and would be a second source for the same plays, so it stays a research source outside the installation.

This amends ADR 0025, whose ESPN general NFL reads were scoped to the teams and players a consumer needs: the recorder reads every game's plays. It amends ADR 0114 with the source.

## Consequences

- Each installation's own address makes the reads: one a poll for each game under way, one an hour for each other game of the past week, and about ten lines a game.
- A play kept is about 700 bytes, at about 185 plays a game, so a season's first versions come to about 35 MB.
- Nothing reads the record yet. How each play's credit maps to the fantasy stat ids a league scores, and whether roles, net yards, and these lines reproduce every player's box score, are for its first reader to settle.
- A line is read again only when its play changes or the recorder restarts, which reads about ten a game again for the past week's games. A line ESPN corrected on its own would be missed.
- The history compares each read against what it last kept, held in memory for the latest season: with plays, about 50 MB by a season's end.
- A republish more than seven days after kickoff is missed: 4 of the 194 games had one, and the one compared with an earlier copy had not changed.

## Alternatives rejected

- ESPN's game summary, which the standalone game feed recorder keeps: it names players only in each play's text.
- Reading each player's line on every play: about 450 reads a game for what the roles and net yards already give on all but a few plays.
- Reading each credited figure from the text of those few plays instead: no extra reads, but a parser for a free-text format, where ESPN's lines are its own credit.
- Reading closed games every poll: over 2,000 reads a game in its week, to date a correction made days after the game to within five minutes rather than an hour.
