# ADR 0056: A changed action is the notification threshold, and a transition is the rate limit

**Status:** Accepted; extends ADR 0032; resolves `OQ-EVENT-02`; rewrites `FR-EVENT-014` and the notification paragraph in `docs/strategy-spec.md` §8; extends `FR-CONV-013`, `FR-EVENT-011`, and `FR-EVENT-024`; removes the notification item from `docs/architecture.md` §14 and `docs/strategy-spec.md` §11; its inbound queue mode is removed by ADR 0070  
**Date:** September 1, 2026  
**Relates to:** ADR 0006 (event delivery and checkpoints), ADR 0028 (setup scope), ADR 0039 (external liveness monitoring)

## Context

`OQ-EVENT-02` asked what exact thresholds, priorities, and rate limits
proactive notifications should use. Its list of what notifies and what stays
quiet has been stable since the design sessions and is not what was missing.

The question presumes a notifier: something sitting between a conclusion and
the owner's chat, holding a threshold value, a priority level, and a rate
limiter. ADR 0032 removed the place that component would occupy. Delivery is
suppressed outside conversation and the agent speaks by calling the messaging
tool, so nothing stands between reaching a conclusion and sending it, and there
is no configuration surface to put a number on. What can be committed is the
rule the agent applies, plus the cases where the shape of the system enforces a
bound rather than the agent's judgment.

The two failures are not symmetric and not equally visible. Noise trains the
owner to dismiss the notifications that matter, which `NFR-OBS-012` already
names as the reason a dead check is retired rather than tolerated; the cost
arrives later and is attributed to nothing in particular. Silence costs a
missed deadline, which is unrecoverable, immediate, and obvious. A policy that
treats them as one dial gets both wrong.

## Decision

### The threshold is a changed action, not a magnitude

Whether what the owner would do is different from what they last heard. A move
of a few tenths that flips the optimal start is worth sending; a large move
that leaves every decision where it was is not.

Magnitude was the obvious alternative and is the wrong unit. A projection scale
differs by position and by week, so one number means different things across
the roster; materiality is agent judgment under `docs/strategy-spec.md` §10
rather than something a constant can hold; and a magnitude says nothing at all
about the cases that have none, which include an illegal roster, a failed
write, and a decision waiting on the owner.

That judgment is bounded by two closed lists with a quiet default between them,
and `docs/strategy-spec.md` §8 states them. Closed matters in one direction
only: the agent may not promote something into either list on its own judgment,
while an obligation another rule already states is untouched, which is why the
draft tier sheet still goes out. The default is quiet because the expensive
failure is the invisible one, and only an action deadline the owner can still
act on flips it.

Routing an event to the smallest affected workflow is `FR-EVENT-017` and stays
there. It decides what work runs, not what is said afterwards.

### Priority is two selections that never touch

`FR-EVENT-024` already separates the inbound property from the outbound one,
and this record fills each in rather than merging them.

**Inbound queue mode** is the watcher's. An event is urgent when handling it
after the current turn would cost something that cannot be recovered: a lock or
deadline passing, a bounded window closing, or a write leaving on authority
that has just become invalid. `FR-EVENT-024` carries the rule and the three
initial types it selects. A derived test rather than a table is what keeps the
assignment true as the registry grows, and each case resolves from state the
watcher already holds rather than from a configured clock, so nothing has to be
tuned per league.

**Outbound loudness** is the agent's, after the work, under `FR-CONV-013`. An
urgent event concluding in silence is the intended outcome rather than a
contradiction: urgency is about how fast the agent looks, loudness about what
looking found.

### The rate limit is structural, not a counter

No debounce, no ledger, and no clock-based suppression. `FR-EVENT-011` already
refused a custom debounce on the delivery path and now refuses a stored record
of what was said on the speaking path; `docs/strategy-spec.md` §8 states the
three bounds that replace one.

Each bound is load-bearing for a different burst. A message carrying a
conclusion rather than an event is what makes a reconciliation replay after
downtime safe: the events describe a path and the owner is told the
destination, so a backlog collapses to the decisions it moved rather than
arriving one message at a time. A standing condition speaking on transition is
what stops a degraded source billing the owner once per poll, and it is
`FR-EVENT-019`'s existing treatment of authentication generalized. Excluding an
action taken from "already said" is what stops the quiet list swallowing the
one thing the owner cannot reconstruct for themselves.

Quiet hours were rejected rather than omitted. A Thursday kickoff and a Sunday
lock do not respect a schedule, so a time window would delay exactly the
deadline-bearing message the loud list exists to protect, while everything
routine is silent already.

Operational health is not in scope here: ADR 0039 puts it on an external
monitor the owner reads through a different system, and only the subset that
stops the agent working reaches the conversation, through the always-speaks
list like anything else.

## Consequences

- `FR-EVENT-014`'s threshold stops being open, and the residual judgment is
  narrow: whether the action changed.
- The deployed operating contract is where this runs, because the send decision
  is the agent's. It carries the lists as prose, so the policy ships with the
  workspace rather than waiting on the events service, which does not exist
  yet. It is also a second copy that cannot cite the first, since agent-facing
  prose carries no document references, so an amendment to the policy edits
  both.
- The watcher gains a derived urgency rule to implement when it is built,
  rather than a judgment call per event.
- A quiet week stays indistinguishable from a stopped deployment inside the
  conversation, which is unchanged: `FR-CONV-012` forbids compensating there
  and ADR 0039 answers it out of band.
- The dedup guarantee is weak by choice. After a compaction the agent may not
  hold what it said earlier and may repeat a conclusion. `FR-EVENT-010` and
  `NFR-REL-005` already accept that, and the repair if it becomes common is a
  smaller conclusion set rather than a ledger.
- The loud half reaches the owner only if a turn with delivery suppressed can
  still send through the messaging tool, which is the half of `OQ-TELEGRAM-01`
  that remains unverified. Nothing here changes that dependency, and the quiet
  half does not share it: a turn that decides not to speak is silent under
  either delivery behaviour.

## Reconsideration triggers

Revisit when:

- an in-season week produces messages the owner would not have wanted, and they
  fall outside the always-speaks list rather than inside it;
- a deadline is missed because the conclusion sat under the quiet default;
- a burst or a reconciliation replay produces one message per event rather than
  one per decision, which would mean the collapse is not happening in the turn;
- repeated duplicates across turns become frequent enough that the owner starts
  ignoring the channel, which is the condition a stored record would exist to
  fix.

## Alternatives rejected

- A numeric threshold, such as a projection delta or a win-probability swing,
  for the reasons under the threshold above.
- Quiet hours, or any clock-based suppression.
- A per-hour or per-day message cap. A cap discards messages by arrival order
  rather than by importance, so the first thing it drops on a busy Sunday is a
  lineup deadline.
- A stored notification ledger for exact deduplication. New durable state,
  bought against a cost the design has already accepted twice as acceptable.
- Making event priority carry loudness, which is the natural implementation and
  is exactly what `FR-EVENT-024` forbids. It would put the send decision back
  in the triggering component, which cannot know what the turn found.
