# ADR 0090: A veto vote short of the threshold is read from the pending tally

**Status:** Superseded by ADR 0132; amended ADR 0076  
**Date:** October 13, 2026

## Context

ADR 0076 reads a veto vote from the activity feed. In the test league, with two
votes required, the first vote put the voting team's entry in the trade's tally
in the pending view and wrote nothing to the feed. The second vote ended the
trade and wrote the feed's veto message. That message marks the veto, not each
vote.

## Decision

A vote that does not decide the trade is detected from the tally the pending
view carries for a trade under review, which every member reads. The feed's veto
message is the trade vetoed.

## Consequences

- The tally records no time, so a vote is announced as of the poll that read it.
- A vote cast and decided within one poll is announced only as the veto.
