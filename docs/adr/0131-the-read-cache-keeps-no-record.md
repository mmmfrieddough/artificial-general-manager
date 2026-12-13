# ADR 0131: The read cache keeps no record of what it returned

**Status:** Accepted  
**Date:** December 13, 2026

## Context

Every ESPN read through the shared read cache has also written the document it returned to a record beneath the cache, kept where it changed and capped at 256 MB, so that what ESPN said accumulated without any consumer asking. The events service read the league's teams every poll for no purpose but that record.

No service, tool, or script reads it, only its own tests, and its one use has been a copy taken off a host and read by hand for research. It held what the recorder's history deliberately leaves out, owners' login ids and members' names among it, and every read in the four processes sharing the cache paid to hash, compress, and write it. Since ADR 0114 the recorder's history is the installation's record of what its sources said and when, read by the agent and the season model, and with ADR 0127 it holds the bound league as well.

## Decision

The read cache keeps the latest copy of each document and nothing else. The record beneath it is gone, and its table is dropped from each installation's file. The events service no longer reads the teams to feed it.

What an installation keeps of what its sources said is the history, which the recorder writes at a cadence chosen for each source.

## Consequences

- Each read through the cache is one write fewer, and the owner's login makes one read fewer every five minutes. That read also kept the cache's standings fresh for the reference, which now reads them from ESPN on most turns instead: one short request a turn in place of one every five minutes.
- An installation's file, which keeps the event checkpoints and when each projection value was first seen, stays the size the record left it, up to 256 MB, with that space free for those tables to reuse. Giving it back would take a rewrite of the file that every open checks for, or a change to how every file migrates, for something that happens once.
- Documents the history does not keep, such as league-scored player pools, box scores, and the activity feed, are no longer recorded anywhere. Wanting one recorded is a source for the recorder to take on.
