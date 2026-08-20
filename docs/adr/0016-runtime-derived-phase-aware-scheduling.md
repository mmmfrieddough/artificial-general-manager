# ADR 0016: Derive phase-aware assistant schedules at runtime

**Status:** Accepted; onboarding scope clarified by ADR 0028; reconciliation
ownership amended by ADR 0029; direct-native-or-adapter question settled and two
of its authority prohibitions relaxed by ADR 0047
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

Do not expose cron to the deployed agent in the first vertical slice;
scheduled reconciliation is a later capability. When that capability is
built, first inspect and exercise the agent-facing scheduler schema in the
exact pinned OpenClaw release. Use the native tool directly, with explicit
purpose and ownership instructions, if its exposed operations and fields are
acceptably narrow. Instruction enforcement is sufficient for semantic limits
such as which low-stakes fantasy purposes justify a job.

Instructions are not sufficient to compensate for an agent-facing scheduler
surface that exposes unacceptable host commands, arbitrary webhooks,
configuration/model overrides, cross-agent targets, or equivalent
control-plane authority. If those capabilities cannot be removed through
OpenClaw tool/configuration policy, add only a thin adapter that fixes the
permitted operations, identity fields, target, and payload shapes. Do not
build that adapter speculatively.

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
planning horizon, and creates decision-timed follow-ups. ADR 0029 subsequently
moved owned-job reconciliation and next-run assurance to a single declared
reconciliation tick and removed the separate planner-liveness mechanism.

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
  phase derivation, and mutation verification.
- The initial slice carries no cron schema or adapter complexity.
- The later scheduling slice prefers the native agent-facing tool when
  pinned-version evidence proves it narrow enough; an adapter is contingent,
  not foundational.
- Additional agent-created jobs must be observable and retired when their
  purpose expires.
- Exact cron expressions, retry timing, and owner-specific
  cadence remain runtime/onboarding choices.

## Alternatives rejected

- A version-controlled manifest of concrete recurring league-season jobs.
- Treating the baseline purpose catalog as an exhaustive allowlist.
- Building a scheduler adapter before the native agent-facing surface is
  inspected and tested.
- Relying on instructions over an operator-grade scheduler surface with host
  execution or unrelated control-plane authority.
- Using infrastructure cron or systemd timers for core fantasy workflows.
- Relying on event delivery as the only recovery path.
- Letting reconciliation delete unfamiliar or unowned jobs.
