# ADR 0009: Use OpenClaw cron for assistant work and a long-running watcher for monitoring

**Status:** Superseded by ADR 0016
**Date:** July 21, 2026

## Context

Recurring assistant workflows need conversational context and user-facing result routing. Fixed-source monitoring needs flexible polling, cursors, diffs, retries, and future webhook/WebSocket support. System-level timers are appropriate for infrastructure maintenance, not agent workflow orchestration.

## Decision

Use OpenClaw cron for recurring lineup/waiver/pre-kickoff/recap/plan workflows and conversationally created one-off reminders. Prefer the main session; use isolated runs only for intentionally large analyses and return results to the main conversation.

Include periodic comprehensive reconciliation jobs that reload and analyze the complete relevant current league state. These jobs are independent of incremental event delivery and provide eventual current-state recovery when a rare update or notification is missed.

Declare static recurring jobs in a version-controlled schedule manifest and reconcile them idempotently. Preserve runtime one-off reminders through a distinct ownership convention to be defined.

Use the long-running Fantasy Events service for ESPN and future source monitoring. Use systemd timers only for infrastructure tasks such as backups.

## Consequences

- Scheduled work shares the one-assistant experience.
- Monitoring can later add adaptive polling, webhooks, or WebSockets without changing scheduler semantics.
- Exact schedule times, manifest schema, reconciliation ownership, and isolated-result routing require verification/definition.
- OpenClaw cron behavior is a pinned-version contract.

## Alternatives rejected

- Infrastructure cron/systemd timers for core fantasy workflows.
- Short-lived infrastructure pollers for event monitoring.
- Separate visible sessions for routine scheduled work.
