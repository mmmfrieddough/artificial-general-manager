# ADR 0104: ESPN's polling interval paces a repeated request, not the next page

**Status:** Accepted; amends ADR 0023  
**Date:** October 17, 2026

## Context

ADR 0023 has the client honour an endpoint-local `Polling-Interval`. The
first-party web client reads that header in its polling loops, where it says
how soon to ask again for the same thing.

ESPN sends `Polling-Interval: 10` on every answer from the league activity
feed, a `304` included. The client held each request to that operation ten
seconds behind the one before it, so reading the feed back two weeks, a page
of 25 topics at a time, took ten seconds a page. On the test league that was
45.7 seconds for five pages, each answered in under a quarter of a second,
and the current fantasy reference waits on it inside a fifteen-second budget.

## Decision

A `Polling-Interval` holds back a repeat of the exact request it answered:
the same URL, parameters and filter. Another page of the same feed is a
different request and goes out at the client's ordinary budget, as a person
scrolling the activity page asks for the next page without waiting.

`Retry-After` still holds back every operation, and the request budget,
concurrency limit and cooldown are unchanged.

## Consequences

- Paging the feed costs what any other read of that length costs.
- Asking for the newest page again within ten seconds still waits, which is
  the polling the header governs.
