# ADR 0032: Suppressed-by-default delivery, explicit notification, and short turns

**Status:** Accepted; notification threshold, priority assignment, and rate limits filled in by ADR 0056; delivery and speech superseded by ADR 0078
**Date:** July 31, 2026
**Amends:** ADR 0006 (queue mode and delivery semantics)
**Amended by:** ADR 0076
**Evidence:** `docs/archive/openclaw-telegram-delivery-and-interaction.md`

## Context

ADR 0001 makes OpenClaw the Telegram adapter and ADR 0006 delivers events into
the one main session. Neither settles what reaches the owner's chat.

Once scheduled work and events exist, most turns are not conversation. The
recurring reconciliation tick performs no fantasy strategy, event triage frequently
concludes that nothing is actionable, and scheduled rechecks often find
nothing. If every such turn speaks, the assistant becomes noise and
`FR-EVENT-014`'s notify-only-when-actionable policy is unimplementable. The
policy existed with no mechanism behind it.

Investigation of the pinned-release surface also invalidated three assumptions
the design carried:

- `chat.send` appears to default to session-only execution, so ADR 0006's event
  path as written may deliver nothing at all.
- `steer` does not reliably inject mid-turn. One report is closed as not
  planned, another is open and unmerged, and upstream documentation has drifted
  toward the degraded behavior.
- `ask_user`, the obvious structured-question facility, pauses the agent turn
  while the session queue holds incoming work behind it.

## Decision

### Delivery is suppressed by default outside conversation

Owner messages deliver normally. Event injections omit `deliver`, and cron jobs
use `delivery.mode: "none"`. The turn still runs and produces a full
transcript; nothing reaches Telegram automatically.

Speech becomes an explicit act through OpenClaw's `message` tool, which remains
available under every delivery mode. The injection sets the default and the
agent overrides upward once it knows what it found. A trigger cannot decide in
advance whether its outcome is worth reporting, so the decision belongs after
reasoning, not before.

The primary weekly plan is the exception and may use `delivery.mode:
"announce"`, which fallback-delivers only when the agent did not already send.

Errors and degraded-source conditions are never suppressed. Silent turns are
observable through structured logs, not through chat; no heartbeat or
still-alive message may be added to compensate.

`NO_REPLY` is rejected as the mechanism. Its suppression fails when a model
emits reasoning text alongside the token, the defect is closed as not planned,
and direct chats are not its intended surface.

### Notification loudness is chosen at message time

The `message` tool's `silent` parameter distinguishes a message that buzzes the
owner's phone from one that appears quietly. This is a post-reasoning decision
about what was concluded, not a property of the triggering event. Anything
carrying an action deadline is never sent silently.

### Event injections select their own queue mode

`chat.send` accepts a per-request `queueMode`. Fantasy Events selects it from
the event's priority rather than mandating `steer` globally:

- urgent events use `interrupt`, aborting the active run so the newest work
  starts immediately;
- routine events use `followup`;
- `collect` remains available if event volume warrants native debouncing.

The event envelope's `priority` field governs this selection. It is an inbound
property determining inbound handling, and it does not control outbound
loudness.

`interrupt` ends the current turn, so the replacing turn assembles a fresh
current fantasy reference rather than continuing against the snapshot from turn
start. For an event whose entire message is "state changed," that is correct
rather than incidental. The agent states what work was dropped when it handles
an interrupt.

An aborted run may leave an in-flight ESPN write with an unknown outcome. This
is handled by the existing unknown-outcome reconciliation in `FR-WRITE-010` and
`NFR-REL-010` rather than by new machinery.

### Turns must stay short

A turn spans one input through its final output, including every internal tool
call and model continuation. Short turns are what make queue serialization,
unreliable steering, and single-lane operation acceptable. Three separate
decisions depend on this property, so it is a stated design principle rather
than an accident.

No facility may park a turn awaiting human input. `ask_user` is therefore not
adopted anywhere, including owner setup, where the synchronous interaction
would be tolerable but does not justify a permanently allowlisted tool.

### Approvals stay conversational

Conversational approval is non-blocking and has no horizon limit, which is
exactly what a deliberative decision needs. It remains the mechanism for every
approval.

`ask_user` would be wrong even if it did not block: its own guidance warns
against confirming the agent's own plan, and its timeout returns `no_answer`
with instructions to continue on best judgment — a failure mode that reads
silence as license.

No runtime approval gate exists for MCP tool calls. OpenClaw's model-backed
`auto` exec reviewer applies exclusively to host exec commands, and this
deployment exposes none. The judgment-based layer is the design rather than an
interim state, and it is backed by narrow typed schemas, deterministic
validation, pre-write revalidation, and logging. A classifier reviewing
`espn_set_lineup(player_id, slot)` would inspect something already provably
bounded; the exec reviewer exists because shell commands are not.

Hard-deadline cases that would otherwise fail while awaiting an unavailable
owner belong on the `FR-AUTO-003` autonomous-write allowlist, where they are
declared in advance, immutable to the agent, and auditable — not in ad hoc
discretion to exceed authority under time pressure.

## Consequences

- Scheduled and event work is quiet by default, and `FR-EVENT-014` gains a
  mechanism.
- The `message` tool joins the positive allowlist. Its targeting scope must be
  confirmed, since arbitrary channel addressing would exceed intent.
- The agent must remember to call `message` to be heard on suppressed turns.
  That failure is silent, and it is accepted because the alternative mechanisms
  are worse.
- Event delivery no longer depends on a feature upstream appears to have
  abandoned.
- `interrupt` carries known defects around partial-output leakage and
  next-turn state, accepted because it is priority-gated and rarely fires.
- Workflow bounding matters more than before, because turn length now governs
  event responsiveness.
- Long-horizon interactive affordances are unavailable; tappable approval would
  require button plumbing recorded on the roadmap.

## Alternatives rejected

- `NO_REPLY` sentinel suppression, defeated by an unfixed reasoning-leak defect.
- `messages.visibleReplies: "message_tool"`, which would force an explicit send
  for ordinary conversation as well.
- A permanent background session lane separate from conversation, which
  fragments continuity, duplicates context assembly, and creates concurrent
  write paths to solve a problem short turns already avoid.
- `ask_user` for approvals or setup.
- A custom approval classifier, redundant against typed bounded schemas.
- Mid-turn progress narration, which leaves permanent chat residue for work the
  typing indicator already signals.
- Pinning a pre-regression OpenClaw release, or carrying an unreviewed
  community patch to session serialization.
