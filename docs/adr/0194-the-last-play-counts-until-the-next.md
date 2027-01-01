# ADR 0194: The last play counts until the next one

**Status:** Accepted; amends ADR 0168
**Date:** December 31, 2026

## Context

ADR 0168 has a play's own credits stand in for a stat line that does not have them yet, for two minutes. ESPN holds a play out of the lines while it is reviewed, and a review can take longer. In 16 recorded games this happened on 19 plays: what the play gave its players left the odds after two minutes and came back when ESPN ruled, up to 79 seconds later.

## Decision

The last play's credits stand in for as long as it is the last of its quarter. Once another follows, or the quarter ends, the two minutes of ADR 0168 apply.

## Consequences

- A last play that ESPN leaves out of a line for good counts until the next one. None of the recorded games had one.
