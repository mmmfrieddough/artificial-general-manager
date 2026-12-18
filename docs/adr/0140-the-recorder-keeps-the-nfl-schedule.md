# ADR 0140: The recorder keeps the NFL schedule

**Status:** Accepted; amends ADR 0114
**Date:** December 18, 2026

## Context

A run of the season model on the league as it stood at a past time takes every input from the history, since nothing about a past moment can be read now. The history holds every input but one: the NFL schedule, whose kickoffs set each player's lock and whose byes zero a week, was read live wherever it was needed. Kickoffs and byes rarely move, but a game flexed or postponed since then would put a lock at the wrong time in a run of that past moment. The template source already reads the schedule every poll for each club's abbreviation, and kept nothing else of it.

## Decision

The template source keeps the schedule from the read it already makes: each club's record with its bye week, its games left out, and each game's record once, however many clubs list it, both exactly as ESPN gives them and where they changed. A club or game a read no longer lists is kept as removed. A failed schedule read costs the projections nothing, as before.

This amends ADR 0114 with what the template source keeps.

## Consequences

- The schedule as it stood at any read rebuilds from the history, so a past state needs nothing read live.
- No request is added. A game is kept again when ESPN moves its kickoff or marks its stats official, a few hundred small rows a season.
