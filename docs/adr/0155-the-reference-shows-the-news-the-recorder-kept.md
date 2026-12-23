# ADR 0155: The reference shows the NFL news the recorder kept

**Status:** Accepted; amends ADR 0114 and ADR 0139; amended by ADR 0156
**Date:** December 22, 2026

## Context

With the league read from the history, the reference still asked ESPN and NFL.com for the top headlines, the NFL's transactions, and the game-day inactive lists as each turn started. A turn waited on them whenever the stored copies had expired, and one slow site could hold it for seconds. The recorder already kept the inactive lists (ADR 0137) but neither of the others.

## Decision

The recorder reads ESPN's NFL news feed every fifteen minutes and the NFL transactions ESPN files every hour, the ages the reference already accepted from a stored copy, all year and with no login. It keeps the top ten headlines and, apart from them, their order, since one new story moves every story below it. It keeps each club's transactions for each day in ESPN's words, as the entry grows and where it is withdrawn.

The reference shows these as they were last kept, and shows the inactive lists kept for the week beside the game the kept NFL schedule gives each club. A list that was read stays shown for its week, whatever comes of later looks, and a game that kicks off with no list read says so. A source is noted as out of date once two of its own intervals pass without a read.

The agent's tools for the same facts still read their sources when asked, so what the reference shows can be checked against the source.

## Consequences

- A build asks one source for anything: ESPN's game feed, for how far each game has gone, and only once a starter in the owner's matchup has a game kicked off that week.
- A headline can be up to fifteen minutes old and a transaction up to an hour, as before. An inactive list can be one poll old.
- The news feed is about 210 KB compressed at each read, some 20 MB a day for each installation, where before it was read only as turns came.
