# ADR 0123: The recorder keeps NFL.com's weekly injury report

**Status:** Accepted; amends ADR 0025, ADR 0062 and ADR 0114  
**Date:** December 10, 2026

## Context

NFL.com's weekly injury report shows each club's latest filing only. A player's Wednesday practice is gone once Thursday's is posted, and the page never says when a filing landed. ADR 0025 took the page on those terms: the system claims no Wednesday-to-Friday history and no publication time from it. ADR 0062 kept the page as one current copy in the shared cache, out of the observation record.

The product now needs what the page drops. How a questionable player's week of practice ends is the evidence for whether he plays, and only weeks that were recorded let that be measured rather than assumed. An owner asks whether a player practiced on Thursday, or when he was downgraded, and by the weekend the page cannot answer. ADR 0114 made the recorder a service of every installation, keeping each source's every attempt and each value where it changed, with the injury report among the sources it was built to take on.

## Decision

The recorder reads NFL.com's weekly injury report every five minutes, with no login, for each week with a game kicking off in the next seven days. It keeps each club's filing word for word, keyed by season, week and club, under the abbreviation the page itself gives the club: each row by the player's profile slug, or by his name where the page links no profile, with his position, injury, practice participation and game status as printed. A club whose heading shows no table yet is kept as having filed nothing, which a later filing differs from. A page carrying another week, which is what the address of a week NFL.com has not reached serves, keeps nothing for the week asked for.

When no week has a game ahead, as from one season's last game to the next season's first week, the attempt is kept as not due. The health collector does not alarm on a source not due, and one due again goes stale only from its first attempt since.

This amends ADR 0025: the history holds the report's practice progression and when each filing was first seen, both as the polls saw them, to within five minutes. It is not an official progression, since a filing replaced within one poll is missed, as is everything while the installation is down. It amends ADR 0062's retention: what the agent's tools read of the page stays one current copy in the shared cache, and the history is the record of its versions. It amends ADR 0114 with the source and the not-due outcome.

## Consequences

- Each installation's own address reads the page, about 75 KB compressed, every five minutes while a week is due, and a second time while the next week's address still serves the current week's page.
- Nothing reads the record yet. The chance a questionable player plays, the refit of the chance a designated player sits, and any read the agent gets build on it, and they can use only the weeks an installation recorded.
