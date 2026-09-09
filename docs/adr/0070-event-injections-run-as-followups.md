# ADR 0070: Event injections run as followups, and priority selects nothing

**Status:** Accepted; removes the queue-mode selection from ADR 0032 and the
inbound half of ADR 0056  
**Date:** September 8, 2026  
**Amends:** ADR 0032 (queue mode), ADR 0056 (inbound queue mode)  
**Relates to:** ADR 0006 (event delivery and checkpoints), ADR 0029 (the
reconciliation tick)

## Context

ADR 0032 had each event injection choose its own queue mode from the event's
priority: `interrupt` for urgent events so the newest work starts immediately,
`followup` for routine ones. ADR 0056 filled in when an event counts as urgent.
ADR 0006 carries the same selection.

The pinned release has no such parameter. A per-request queue mode reached
`chat.send` in 2026.8.1, one stable release after the 2026.7.1 this project
pins. At the pin an injection takes whatever the session resolves, and the
shipped configuration resolved every injection to the release default, which is
steering.

Steering is not merely unreliable there. It is destructive. Two events delivered
twelve seconds apart, the second arriving while the first one's turn was still
running, were observed to lose both: the arriving event was accepted into the
active run, that run then ended in a session-file takeover error and produced no
reply, and the injected message was left on an abandoned transcript branch that
nothing ever ran. The same collision was reproduced with an ordinary message as
the active turn. This is the message-loss defect class ADR 0032 cited from
upstream reports, reaching this deployment rather than merely threatening it.

## Decision

Event injections run as followups. The mode is set once in configuration for the
channel the Gateway labels an injection with, so an injection waits for an
active turn to end and then runs a turn of its own. The owner's conversation is
a different channel and keeps the release default.

No injection names a queue mode, no event carries a priority, and nothing
interrupts.

Dropping the selection is a decision on its merits rather than a concession to
the pinned release. `interrupt` buys the remainder of one turn and pays for it
by throwing that turn's work away, which for this product can include an ESPN
write whose outcome is then unknown. None of the three urgent cases ADR 0056
named is decided by one turn of latency: an authentication failure and waiver
processing completing are not urgent to the second, and a lineup lock close
enough for a single turn to settle it is already lost. What remains is a choice
between steering and a followup, and steering is what loses turns here.

The envelope's priority field was specified and never built. Removing it settles
an obligation rather than withdrawing something in use.

### What a followup costs

An event waits for the active turn rather than joining it, so the worst case is
a whole workflow rather than one model call. Short turns are what bound this,
which is the property ADR 0032 already made a design principle for exactly this
kind of reason.

In exchange each event gets a turn of its own, which is the footing its envelope
asks for: it reloads authoritative state rather than inheriting a snapshot taken
before it arrived. It also keeps event work out of a conversational turn, where
delivery belongs to the run rather than to the message and an event's conclusion
would inherit whatever the turn it landed in was going to do.

## Consequences

- The collision that loses a turn no longer arises from this side. The reverse
  direction, an owner message arriving during an event turn, is governed by the
  owner's channel and is not settled here.
- An event is handled after the active turn instead of during it. Nothing
  pre-empts, so responsiveness rests on turns staying short and on the
  reconciliation tick behind them.
- The queue-mode selection in `FR-EVENT-007`, the priority field in
  `FR-EVENT-024`, and the inbound half of ADR 0056 no longer hold. The frozen
  specifications keep their text under ADR 0060.
- Upgrading past the pin would restore a per-request queue mode and would not
  change this decision, because nothing asks for one. The upgrade is separately
  blocked: 2026.8.1 and 2026.9.3 both reject configuration this project relies
  on for compaction, the heartbeat, prompt overlays, and memory search.
- Reopen this if an event class appears whose deadline one turn decides.
- Steering is what makes a followup the safe choice rather than merely the
  tidier one, so an upgrade that moves the pin re-tests the collision before
  accepting this record as still current. Steering is the promptest mode when it
  works, and this key comes out again if it does.

## Alternatives rejected

- Leaving injections on the release default. It is the observed defect.
- Setting the queue mode globally rather than for the injection channel. It
  would reach the owner's conversation, which this decision has no evidence
  about and no reason to change.
- Emulating `interrupt` by aborting the session before injecting, which is
  available at the pin and rejected for the same reasons `interrupt` is.
- Carrying the queue mode as an inline directive inside the injected text. It
  parses, but it writes the session's stored mode and so changes the owner's
  conversation too.
- Upgrading the pinned release to obtain the per-request parameter. It is worth
  doing on its own merits, it is a larger change than this one, and it is not
  what this decision needs.
