# ADR 0123: The recorder keeps NFL.com's weekly injury report

**Status:** Accepted; amends ADR 0025, ADR 0026, ADR 0062, ADR 0114 and ADR 0117  
**Date:** December 10, 2026

## Context

NFL.com's weekly injury report shows each club's latest filing only. A player's Wednesday practice is gone once Thursday's is posted, and the page never says when a filing landed. ADR 0025 took the page on those terms: the system claims no Wednesday-to-Friday history and no publication time from it. ADR 0062 kept the page as one current copy in the shared cache, out of the observation record.

The product now needs what the page drops. How a questionable player's week of practice ends is the evidence for whether he plays, and only weeks that were recorded let that be measured rather than assumed. An owner asks whether a player practiced on Thursday, or when he was downgraded, and by the weekend the page cannot answer. ADR 0114 made the recorder a service of every installation, keeping each source's every attempt and each value where it changed, with the injury report among the sources it was built to take on.

## Decision

The recorder reads NFL.com's weekly injury report every five minutes, with no login, for each week with a game kicking off in the next seven days. It keeps each club's filing word for word, keyed by season, week and club, under the abbreviation the page itself gives the club: each row by the player's profile slug, or by his name where the page links no profile, with his position, injury, practice participation and game status as printed. A club whose heading shows no table yet is kept as having filed nothing, which a later filing differs from. The address of a week NFL.com has not reached redirects to another week's page, so a redirect keeps nothing for the week asked for and is not followed.

When no week has a game ahead, as from one season's last game to the next season's first week, the attempt is kept as not due. The health collector does not alarm on a source not due, and one due again goes stale only from its first attempt since, which amends ADR 0117's alarm on a source after six of its own reads without one succeeding.

This amends ADR 0025: the history holds the report's practice progression and when each filing was first seen, both as the polls saw them, to within five minutes. It is not an official progression, since a filing replaced within one poll is missed, as is everything while the installation is down. It amends ADR 0026's bounded publication window and ADR 0062's bounds on retrieval and retention: the events service's checks and the tools' reads keep their schedules, and what the tools read stays one current copy in the shared cache, while the recorder reads the page every five minutes and the history is the record of its versions. It amends ADR 0114 with the source and the not-due outcome.

## Consequences

- Each installation's own address reads the page, about 75 KB compressed, every five minutes while a week is due, and the next week's address, answered by a redirect until NFL.com reaches it.
- Nothing reads the record yet. The chance a questionable player plays, the refit of the chance a designated player sits, and any read the agent gets build on it, and they can use only the weeks an installation recorded.
