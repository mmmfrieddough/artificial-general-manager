# ADR 0135: Fantasy Tools reads the recorded injury report through Fantasy Data

**Status:** Accepted; amends ADR 0063 on what Fantasy Tools imports
**Date:** December 17, 2026

## Context

The chance a player sits now reads his last practice on the week's final
injury report, which splits a Questionable player's chance more than anything
else known by then. The installation's recorder keeps each club's filing as
NFL.com published it, and Fantasy Data is what turns a filing into report rows
and joins a row to a player. ADR 0063 gave Fantasy Tools the ESPN library and
the installation state, so it can open the recorded history but cannot read a
filing in it.

## Decision

Fantasy Tools imports Fantasy Data to read the injury report the recorder
kept. It parses the filings already stored and joins them to its players, and
makes no request to NFL.com of its own. The architecture's rule that Fantasy
Tools imports neither the ESPN library nor Fantasy Data gives way in full:
ADR 0063 took the first half, and this takes the second.

Rejected: reading NFL.com from Fantasy Tools, which would add a second reader
of a page the recorder already polls and a network read to every lineup
question; and copying the filing parser into Fantasy Tools, which would give
one shape two definitions that have to agree.

## Consequences

- Until the recorder has kept a club's final filing, its report reads as not
  yet in, and where a player matches no single row the chance goes without
  his practice line.
- Fantasy Tools holds no credential for the report, which the recorder reads
  without a login.
