# ADR 0144: Estimate a promotion for each requested week

**Status:** Accepted. Extends ADR 0115. Extended by ADR 0147
**Date:** December 21, 2026

## Decision

A promotion can be considered for any week with the necessary inputs, including a game that has kicked off, and for a replacement named by the caller. The players list can find replacements behind healthy starters too.

Use that week's published projections and the latest completed game before it. Treat each requested week independently. Carry an existing promotion forward only when it appears in the reference game. Name that game so the caller can see how far the estimate reaches.

## Why

A bench decision can turn on next week's matchup before this week ends. Kickoff locks a lineup but does not remove the evidence for that decision. An intervening game that has yet to finish supplies no observed workload. A past week can be reconstructed from stored pregame lines, with today's player metadata where historical information is missing. The measured ranges describe next-game promotions and have no established coverage further ahead or for arbitrary nominees.
