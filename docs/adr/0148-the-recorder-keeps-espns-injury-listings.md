# ADR 0148: The recorder keeps ESPN's injury listings

**Status:** Accepted; amends ADR 0025 and ADR 0114
**Date:** December 18, 2026

## Context

NFL.com's injury report names an injury only beside a game status, so before a club's final report nothing the installation reads says what a player's injury is or why he missed a practice. ESPN's public injury listings name the injury all week, with ESPN's estimate of his return and a note, and the note is where ESPN says why a practice was missed: the injury it types is not always the reason. Ten seasons of those listings, joined to who sat, show what they are worth: a Questionable player with a concussion or a hamstring injury sits far more often than his tag, practice, and last game predict, and one who missed practice through illness far less; ESPN's return date is a floor on an Out player's return, and a date past the season's end marked every season-ending absence.

ADR 0025 left ESPN's general NFL data as enrichment to be released field by field for a defined consumer, with attributed availability notes among its candidates. It also ruled that the league-wide injury payload is not polled, for its size: 8.8 MB when read for this decision, about 360 KB as ESPN sends it compressed. The listings come no other way, since ESPN's per-club and per-player reads carry no injury detail, and the size is a cost on the host's memory for a moment, which the reader holds under 7 MB by keeping only what it reads of each entry.

## Decision

The recorder reads ESPN's injury listings every fifteen minutes, with no login, while a game kicks off within the next seven days, and keeps each listed player's entry where it changed, keyed by season and ESPN's player id: his status in ESPN's words and its finer status, which tells the reserve lists apart and a player designated to return from one who is not, when ESPN wrote the entry and the entry's id, the injury as ESPN types it with its location, detail, and side, ESPN's estimated return date, and its two notes. A player ESPN lists no longer is kept as dropped, unless part of the answer could not be read, when nobody is dropped and the attempt says how much was passed over. An answer that lists nobody, or one for another season, is not kept. With no game that close, the attempt is kept as not due.

The consumer is the chance a player sits, which will read the injury and, from the note, the reason for a missed practice, and the chance he misses later games, which will read the return date and the finer status. Until they do, the record is what those figures are measured against in each installation.

These are ESPN's claims and are kept as such. The official report and the inactive list keep the authority ADR 0026 gives them, and no note is put before the agent by this decision.

This amends ADR 0025 by releasing these fields and by lifting its rule against polling the league-wide injury payload, for the recorder alone, and ADR 0114 with the source.

## Consequences

- While a game is within a week, the installation makes one request every fifteen minutes, about a third of a megabyte in transit and 8.8 MB once unpacked.
- No other component reads the listings from ESPN, and the answer is not held in the read cache.
- The history gains each listed player's injury and ESPN's notes as they change, a few hundred entries a week.
