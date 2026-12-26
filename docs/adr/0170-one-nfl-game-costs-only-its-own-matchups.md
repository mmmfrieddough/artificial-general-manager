# ADR 0170: An NFL game that cannot be simulated costs only its own matchups their odds

**Status:** Accepted. Amends ADR 0169. Amended by ADR 0175
**Date:** December 24, 2026

## Context

ADR 0169 left the whole page without odds where any NFL game had incomplete projections. That also counted a game whose passing and receiving projections did not match, which ESPN's can do for a while after it moves a ruled-out player's work. An hour before a kickoff in week 16 of 2026 it did, by about one catch, and every matchup in the league lost its odds. A game's projections stop at its kickoff, so they would have been gone for the week.

## Decision

A game whose passing and receiving projections do not match is simulated on them as ESPN gives them, and the page names it. The play-by-play model does not need the two to be equal, and nothing is changed to make them so.

A game a club has nobody projected for at a position it needs, such as a kicker, is still not simulated. Only the matchups with somebody in it who could count for his team go without odds, and each says why.

## Consequences

- A receiver whose work ESPN has counted twice keeps both parts until it corrects them.
- A club with no kicker projected still costs some matchups their odds (#959).
