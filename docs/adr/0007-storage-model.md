# ADR 0007: Split storage among Git, OpenClaw state, and SQLite

**Status:** Superseded by ADR 0014
**Date:** July 21, 2026

## Context

The system contains human-authored durable behavior, OpenClaw-owned conversation/runtime state, and small queryable operational watcher state. These have different ownership and recovery needs. A database server would add unnecessary operations.

## Decision

Use:

- Markdown/YAML in Git for policy, preferences, protected players, strategy, skills, league notes intended to be declarative, and recurring schedules;
- OpenClaw's mutable state for conversations, sessions, memory/compaction, cron runtime history, auth profiles, and background records;
- SQLite owned by Fantasy Events for snapshots, cursors, and source health.

Back up mutable OpenClaw/auth state where permitted and Fantasy Events SQLite. Do not attempt to reproduce conversation history declaratively. Do not use Postgres initially. Do not add an event-outbox table initially.

## Consequences

- Human behavior is reviewable and versioned.
- Operational updates are atomic/queryable without a server database.
- A rebuild can produce a fresh assistant even if mutable memory is unavailable.
- Filesystem ownership, mutable workspace boundaries, schema migrations, retention, backup provider, and restore cadence still require implementation/operations decisions.

## Alternatives rejected

- Ad hoc JSON for operational state.
- Postgres.
- Declaratively reproducing conversation history.
- Initial transactional event outbox.
