# ADR 0089: A waiver run is reviewed by its scheduled check, not woken for

**Status:** Accepted; amends ADR 0076  
**Date:** October 13, 2026

## Context

ADR 0076 made a waiver run that processed a claim an event, detected from a
change in `status.waiverProcessStatus`, with polling raised across the window
the run finishes in. ADR 0082 then scheduled a check after every waiver run,
timed from the instant a player on waivers clears, which is also when any claim
on him processes.

The check fires whether or not a claim processed, and the event could not,
since unclaimed players clear to free agency either way. In season every claim
in the test league processed at the one weekly run, which has finished between
03:08 and 03:47 Eastern, so the event and the check would land the same
morning, the event at most about fifty minutes earlier and carrying the claims'
outcomes.

## Decision

A waiver run reaches the agent only through the check scheduled after it. The
claims a run grants are not events, nothing watches `waiverProcessStatus`, and
Events polls at one cadence through the night.

## Consequences

- The agent learns what a run did up to an hour after it is due rather than
  as it finishes.
- A run finishing more than an hour late is reviewed before it has finished,
  and the review finds the claim still pending with its due time. None has been
  seen finishing that late.
- A claim granted at a run no check was scheduled for goes unannounced. Every
  run that can process a claim has one, since a claim is only filed against a
  player on waivers and his clearing instant is what the check is timed from.
