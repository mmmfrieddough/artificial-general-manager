# ADR 0006: Deliver events directly to OpenClaw Gateway with best-effort checkpoints

**Status:** Accepted; queue mode and delivery semantics amended by ADR 0032 and ADR 0078  
**Amended by:** ADR 0076 and ADR 0132  
**Date:** July 22, 2026

## Context

The product needs league changes to enter the same conversation as the owner's normal chat, including while an agent turn is active. MCP resource notifications do not inherently select a session, start a turn, route to Telegram, or choose steering behavior.

This is a toy project. Strong distributed-delivery infrastructure would cost more than rare duplicate, collapsed, delayed, or missed notifications are worth.

## Decision

Use one long-running Fantasy Events process to poll ESPN, compute normalized diffs/process activity cursors, and send thin versioned events directly to the OpenClaw Gateway main session with `chat.send` and a stable idempotency key where supported.

ADR 0032 amends the original `queueMode: "steer"` mandate. Steering does not
reliably inject mid-turn in current releases, so each injection selects its
queue mode from the event's priority: `interrupt` for urgent events,
`followup` for routine ones. Injections omit `deliver`, and the agent speaks
through the `message` tool when it has something worth reporting.

Use a simple send-before-save model: after an ordinary send failure, retain the affected source checkpoint and retry later; after ordinary acknowledgement, advance it. Treat acknowledgement as sufficient for source advancement even though it may not prove model processing or Telegram delivery.

Promise best effort, not exactly-once or lossless delivery. Do not implement a custom debounce or transactional outbox initially.

Use independent periodic comprehensive agent reviews to reload the full relevant current league state. These reviews backstop rare missed, collapsed, or undelivered incremental events by reconciling current actionable conditions, without promising to reconstruct every missed historical transition.

## Consequences

- Routine events join the one-assistant session. Urgent events abort an active
  run rather than steering it, and the replacing turn assembles a fresh current
  fantasy reference.
- The main session must be established from an inbound Telegram message before
  Fantasy Events starts, or a session first created by `chat.send` may retain a
  webchat delivery context and drop replies.
- Stable state diffs keep unchanged polls quiet.
- Recent activity and pending/richer transaction sources reduce losses inherent in pure snapshots.
- Rare duplicates, missed notifications, and collapsed intermediate transitions are accepted.
- Periodic comprehensive reviews provide eventual current-state reconciliation for most practically relevant misses.
- Gateway request, acknowledgement, idempotency, restart, and retry behavior must be verified against the pinned release, including whether `chat.send` without `deliver` runs a turn without delivering to Telegram.
- An outbox may be reconsidered only for demonstrated backlog, replay, independent cursor advancement, or strict ordering needs.

## Alternatives rejected

- MCP resources/subscriptions for user-facing event delivery.
- Infrastructure cron pollers.
- Custom debounce before observed need.
- Transactional outbox before observed need.
- An urgent parallel agent lane initially.
