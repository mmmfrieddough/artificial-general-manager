# ADR 0131: The read cache keeps no record of what it returned

**Status:** Accepted  
**Date:** December 13, 2026

## Context

Every ESPN read through the shared read cache has also written the document it returned to a record beneath the cache, kept where it changed and capped at 256 MB, so that what ESPN said accumulated without any consumer asking. The events service read the league's teams every poll for no purpose but that record.

No service, tool, or script reads it, only its own tests, and its one use has been a copy taken off a host and read by hand for research. It held what the recorder's history deliberately leaves out, owners' login ids and members' names among it, and every read in the four processes sharing the cache paid to hash, compress, and write it. Since ADR 0114 the recorder's history is the installation's record of what its sources said and when, read by the agent and the season model, and with ADR 0127 it holds the bound league as well.

## Decision

The read cache keeps the latest copy of each document and nothing else. The record beneath it is gone: a new installation's file never has its table, and an existing one keeps the table as it was, neither read nor written, rather than the project carrying a migration whose only job is removing it. The events service no longer reads the teams to feed it.

What an installation keeps of what its sources said is the history, which the recorder writes at a cadence chosen for each source.

## Consequences

- Each read through the cache is one write fewer, and the owner's login makes one read fewer every five minutes. That read also kept the cache's standings fresh for the reference, which now reads them from ESPN on most turns instead: one short request a turn in place of one every five minutes.
- An existing installation's file keeps the record it wrote, up to 256 MB, until the table is dropped by hand.
- Nothing the record held goes unkept from here on: the history keeps the template's projected stat lines, which league scoring is computed from, and since ADR 0127 the bound league; the activity feed's topics are kept beside the read cache; and ESPN keeps the feed and box scores itself. A document wanted that none of these keeps is a source for the recorder to take on.
