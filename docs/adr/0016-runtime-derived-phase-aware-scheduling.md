# ADR 0016: Derive phase-aware assistant schedules at runtime

**Status:** Accepted
**Date:** July 26, 2026
**Supersedes:** ADR 0009

## Context

Assistant work belongs in OpenClaw scheduling, while source monitoring belongs
in the long-running Fantasy Events service. ADR 0009 established that boundary
but also required a version-controlled manifest of concrete recurring jobs.

Concrete fantasy jobs cannot be portable. Their existence and timing depend on
the installation's current date, league season and phase, scoring periods,
waiver and transaction rules, player-specific fallback deadlines, owner
preferences, and work discovered during weekly planning. Installation may
begin before a draft, midseason, during playoffs, or after the managed season.
The agent may also discover a justified recurring or one-shot need that is not
known when the repository is authored.

Rare missed events are acceptable only if an independent current-state
reconciliation path revisits important decisions. The planner that creates
that path also needs recovery if its own job disappears.

## Decision

Use OpenClaw scheduling for assistant-level recurring work and one-shot
reminders. Prefer the main session; use isolated runs only for intentionally
large analyses that report back to the main conversation.

Version-control:

- scheduling policy;
- a non-exhaustive baseline catalog of recurring job purposes and
  deadline-relative constraints;
- job ownership and identity schemas; and
- portable defaults.

Do not version-control a manifest of concrete league-season jobs. At runtime,
the agent derives and maintains concrete jobs from authoritative current date,
league/season identity, phase, rules, deadlines, owner preferences, and the
current plan. It may add justified recurring or one-shot jobs beyond the
baseline catalog.

Every installation-owned job must carry enough identity for safe idempotent
reconciliation, including installation ownership, league, season, purpose,
instance, and timezone. Reconciliation:

- repairs missing or invalid baseline-purpose work;
- preserves still-useful additional agent-created jobs;
- retires expired or duplicate owned jobs;
- does not mutate unowned jobs; and
- applies a runtime phase guard before performing fantasy work.

The primary active-season weekly plan is the comprehensive current-state
reconciliation backstop. It verifies prior-plan results, derives the next
planning horizon, creates decision-timed follow-ups, reconciles owned jobs, and
ensures its own next run exists. A minimal independent installation-owned
liveness mechanism detects and restores a missing or overdue planner.

Fantasy Events remains the long-running watcher for ESPN and later approved
sources. Events accelerate awareness and route to the smallest affected
workflow; they are not the sole reliability mechanism. Systemd timers remain
limited to infrastructure work such as backups.

## Consequences

- The repository specifies what baseline recurring work is for without
  pretending to know league-specific dates and times.
- Setup can begin in any season phase without creating expired draft or
  regular-season work.
- The agent can schedule newly discovered needs without editing the portable
  baseline.
- Scheduler reconciliation requires explicit ownership and identity, current
  phase derivation, mutation verification, and planner-liveness recovery.
- Additional agent-created jobs must be observable and retired when their
  purpose expires.
- Exact cron expressions, quiet hours, retry timing, and owner-specific
  cadence remain runtime/onboarding choices.

## Alternatives rejected

- A version-controlled manifest of concrete recurring league-season jobs.
- Treating the baseline purpose catalog as an exhaustive allowlist.
- Using infrastructure cron or systemd timers for core fantasy workflows.
- Relying on event delivery as the only recovery path.
- Letting reconciliation delete unfamiliar or unowned jobs.
