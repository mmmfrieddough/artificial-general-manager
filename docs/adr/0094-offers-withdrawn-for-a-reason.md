# ADR 0094: An offer is withdrawn for a reason, not by rule

**Status:** Accepted; amends ADR 0082 on withdrawing trade offers; amended by ADR 0145
**Date:** October 13, 2026

## Context

ADR 0082 withdrew every offer at the last point it could still clear review
before one of its players played. What ESPN does with a trade still in review
when one of its players kicks off had not been observed, and the withdrawal kept
an offer out of that state.

It has now been observed. In season, ESPN holds such a trade until the scoring
period's games are over and processes it in the next overnight run. Nothing
moves mid-week: the players sent stay and play for the sending team that week,
and the ones received arrive the next. Once accepted, a trade cannot be
withdrawn by either side, and only a veto stops it.

So a late acceptance makes a trade next week's rather than leaving it in an
unknown state. For a trade whose value lasts beyond the week, withdrawing at a
fixed point gives away the rest of its 48 hours without a reason to.

## Decision

**When an offer is sent, the agent decides whether there is a point within its
48 hours after which it should no longer be accepted**, and schedules the
withdrawal there only where there is one. An offer whose purpose is this week's
lineup is the common case; another is a player in it about to play, where the
other side might accept knowing how his game went. Whether ESPN accepts an offer
after one of its players kicks off has not been observed, so that one is a
judgement rather than a rule. The request
to send the offer names the withdrawal, so approving the offer approves it, as
before.

**Any other withdrawal is an ordinary write** and asks the owner first.

## Consequences

- An offer left standing can be accepted late and land the following week.
  Because an accepted trade cannot be withdrawn, both sides then carry the
  intervening games' risk, which the agent weighs when it decides whether to
  schedule a withdrawal.
