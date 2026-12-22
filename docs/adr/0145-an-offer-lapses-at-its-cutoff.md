# ADR 0145: An offer that should stop being acceptable is sent with that point as its expiry

**Status:** Accepted. Amends ADR 0094 and ADR 0128
**Date:** December 22, 2026

## Context

ADR 0094 has the agent decide, when it sends an offer, whether there is a point after which the offer should no longer be accepted, and schedule a withdrawal there. ADR 0128 keeps that withdrawal as the one trade write made without asking at the time, covered by the approval of the offer.

An offer's expiry can now be chosen when it is sent: ESPN takes any future time, cuts one past the trade deadline to the deadline, and lapses the offer at it.

## Decision

Where there is such a point, the offer is sent with an expiry a few minutes before it, and no withdrawal is scheduled. The request to send the offer names the point, so approving the offer approves it. A withdrawal the owner approved with an offer is still covered by that approval; any other is an ordinary write and asks first.

## Consequences

- The cutoff lands with the offer in one write rather than depending on a job firing on time, and the other manager sees it.
- ESPN's trade task lapses offers in batches, observed from about half a minute early to minutes late, which is the margin the expiry is set with.
- An expiry already past is not sent, since ESPN would quietly give the offer its default 48 hours.
