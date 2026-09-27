# ADR 0055: Compact at the post-turn threshold, in the mode that has one

**Status:** Superseded by ADR 0077; amended ADR 0018; the reserve it kept is no
longer configurable, and ADR 0072 settles the threshold that replaced it
**Date:** August 30, 2026
**Evidence:** measured against the pinned release while answering issue #300

## Context

ADR 0018 decided to compact at a completed-turn boundary, so that a new task
starts with room rather than being summarized partway through. It configured
`mode: "safeguard"` and `reserveTokens: 50000` together, and required a
contract test to prove the reserve produced the intended threshold. That test
was never run.

Reading the pinned release shows the two settings work against each other. The
post-turn threshold check lives in the agent core, is called after `agent_end`,
and fires on `contextTokens > contextWindow - reserveTokens`, which is exactly
the mechanism ADR 0018 described. Safeguard mode disables it: the guard that
stops the core compacting underneath an owning layer calls
`setCompactionEnabled(false)`, and the core short-circuits on that flag. Having
taken ownership, the release never reimplemented a post-turn trigger. Both of
its own triggers run while an inbound message is being handled.

So the effect is the opposite of the intent. Compaction is never a boundary
event; it always happens in front of whoever sent the message. One measured
instance took 42.4 seconds before the model was reached at all.

Latency is not the whole reason to move. `FR-CONV-014` and ADR 0032 require
short turns because event responsiveness depends on them, and an event turn is
as likely to draw the compaction as an owner message.

## Decision

Set `mode: "default"`. Keep `reserveTokens` at 50,000, so the post-turn check
fires at 222,000 of the 272,000 route budget, the same utilization ADR 0018
targeted. The release's two pre-turn triggers stay where they are and become
what ADR 0018 assumed they were: backstops for the cases the post-turn check
structurally cannot reach, which are a turn that crosses the line and overflows
inside the same turn, and an aborted turn, whose post-turn check is skipped by
design and deferred to the next message.

**Do not raise `reserveTokensFloor`.** It is a floor under `reserveTokens`
rather than an independent threshold, and the preflight check it feeds measures
the post-turn quantity plus the incoming message. Raising it puts preflight
below the post-turn check, which would preempt the boundary compaction this
record exists to restore. Left alone it sits at 248,000, comfortably above.

Compaction summaries stay low-authority under `FR-COMPACT-003`, and the
verbatim recent tail stays at the release default.

ADR 0018 required a pinned-release contract test proving the reserve produced
the intended threshold, and never had one. Its absence is why the mode and the
reserve could disagree unnoticed. `tools/check-compaction-threshold/` is that
test, and `just check` runs it.

## What this gives up

Safeguard carries four things the lighter path does not, and each is a model
call or a prompt instruction rather than a structural guarantee:

- chunked summarization, which splits a long history, summarizes each chunk in
  its own call, and merges the partial summaries in one more;
- summary quality audits with regeneration retries;
- `recentTurnsPreserve`, three recent turns held verbatim outside
  summarization, which is separate from the token-based tail;
- a stronger identifier-preservation instruction. The lighter prompt preserves
  exact file paths, function names, and error messages.

The token-based verbatim tail, tool-call and result pairing at the cut point,
carrying the previous summary forward, and the separate turn-prefix summary
when the cut lands inside a turn all survive in both modes.

This is acceptable because `FR-COMPACT-003` already forbids any correctness
critical, authorization relevant, current-state, pending-action, scheduler,
event-checkpoint, or write-result fact from living only in a summary, and the
retained tail is what protects an exact pending proposal. A summary that loses
an ESPN identifier costs conversational continuity, not a wrong write.

## Consequences

- The cost lands on the turn that caused the growth rather than on whatever
  arrives next, which matters because the next thing may be a time-critical
  event. It is not absorbed during downtime: the check runs after the model
  loop but before the reply is delivered, so a conversational turn that
  compacts still holds its own reply. Measured at 3.3 seconds of compaction
  inside a 7.3-second round trip, against 4.6 seconds for a comparable turn
  that did not compact.
- On a turn with delivery suppressed, which is every event injection and
  scheduled run under ADR 0032, there is no held reply to delay. The agent has
  already spoken through the messaging tool, which is a tool call inside the
  loop and therefore completes before compaction. Those turns absorb a
  compaction without anyone waiting on it, and they are the ones that run while
  the conversation is quiet.
- Summaries are produced by one model call, or two when the cut point lands
  inside a turn, instead of one per chunk plus a merge plus audit retries. Both
  quota and compaction duration fall.
- Summary quality is lower and unmeasured against the safeguard baseline. The
  first compaction under this mode is what establishes it.
- The two blocking paths remain reachable, so a bounded tool result is still
  what keeps a single turn from crossing the line on its own
  (`FR-COMPACT-004`).

## Reconsideration triggers

Revisit when:

- a summary loses something the retained tail did not cover and a workflow
  visibly degrades;
- compaction fires often enough that the post-turn cost is itself material;
- the post-compaction baseline lands close enough to the threshold that
  compaction repeats;
- a pinned-release move restores a post-turn trigger on the owning side, which
  would make safeguard available without this tradeoff.

## Alternatives rejected

- Keeping safeguard and raising `reserveTokensFloor` so preflight fires first.
  It removes one wasted context assembly and enables the compaction notice, but
  every compaction still lands in front of a message.
- A custom context engine, which could do post-turn compaction with safeguard
  grade summarization through its `afterTurn` hook. `FR-COMPACT-005` prohibits
  one, and it is a maintained fork of a moving interface.
- Turning on `compaction.notifyUser` instead, which announces the wait rather
  than removing it, and adds chat messages to a deliberately quiet surface.
