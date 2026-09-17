# ADR 0047: Use the native scheduler, with the heartbeat as the declared tick

**Status:** Accepted; where the reconciliation procedure is carried amended by
ADR 0059, which moves it out of the workspace file and into a skill; the
wildcard owner entry replaced by the named owner, and the scheduled turn found
to have no scheduler, by ADR 0072, with issue #411 carrying the replacement
**Date:** August 19, 2026
**Amends:** ADR 0016 (settles its direct-native-or-adapter question, and accepts
two authority classes it ruled instructions insufficient for)
**Amends:** ADR 0029 (the declared entry is the heartbeat cadence, not a cron job)
**Amends:** ADR 0019 (the heartbeat is the tick rather than a facility to
disable, and `HEARTBEAT.md` is used rather than unused)
**Relates to:** ADR 0015 (no deployed web access), ADR 0020 (minimal capability
surface), ADR 0037 (draft-day schedule)
**Evidence:** `docs/archive/openclaw-agent-facing-scheduler.md`
**Resolves:** `OQ-SCHED-02`

## Context

ADR 0016 left one question open and named the evidence that would settle it:
inspect the pinned agent-facing scheduler, use it directly if its exposed
operations and fields are acceptably narrow, and add a thin fixed-shape adapter
only if unacceptable control-plane authority cannot be removed through OpenClaw
tool or configuration policy.

The evidence is now recorded. It splits into a mechanism question, which has a
clean answer, and a risk question, which does not.

**The scheduler is owner-gated, and the gate is a setting.** The release classes
`cron` with `gateway` and `nodes` as a control-plane tool requiring sender owner
identity. A turn whose owner flag is false loses it. The flag is set true by an
identity match, by an internal caller holding the `operator.admin` Gateway
scope, or by a wildcard in `commands.ownerAllowFrom`.

**Only the wildcard reaches a scheduled turn.** One main-session job was forced
twice with nothing changed but that setting. Without it the woken turn had no
`cron`; with it the turn had the unrestricted tool and created a job. A specific
owner entry did not suffice even with the job bound to a session whose stored
delivery context named that owner as its recipient.

**Isolated cron runs stay restricted whatever the setting.** A turn started by
an isolated job may read its own job and remove it, and nothing else; `add`,
`update`, `run`, and `wake` all refuse. The main-session path escapes this
because it wakes the heartbeat rather than running a dedicated cron agent turn.
Work that needs to schedule therefore has to be a main-session job, which is
what `FR-SCHED-003` already prefers for routine work.

**A main-session job runs on the heartbeat.** Such a job does not run the agent
itself. It enqueues a system event and asks the heartbeat to run, immediately or
at its next poll. With the heartbeat disabled the run is recorded `skipped` with
error `disabled` and no turn happens at all; with it enabled the same job records
`ok` and produces a turn. That was one job forced twice with only
`heartbeat.every` changed. Skipped runs raise no failure alert by default, so a
schedule built on main-session jobs over a disabled heartbeat stops silently
from the owner's side.

**A heartbeat turn is a main-session turn.** It carries the same unrestricted
scheduler under the owner wildcard, and a job was created from inside one.

**Two authority classes cannot be removed.** Webhook delivery takes any HTTP or
HTTPS URL with no allowlist behind it, and per-job `model`, `fallbacks`,
`thinking`, `lightContext`, and `allowUnsafeExternalContent` are writable. No
documented configuration key removes either, and the scheduler takes no
per-action policy: it is admitted or denied whole. ADR 0016 named exactly these
as things instructions are not sufficient to compensate for.

The release does exclude the other three classes on its own. Host commands,
watched-process schedules, cross-agent targeting, and tool escalation are each
refused at the tool boundary, and a job's tool allowlist is intersected with its
creator's.

## Decision

**Use the native scheduler directly, and set `commands.ownerAllowFrom` to a
wildcard** so that a scheduled main-session turn carries the owner flag and can
maintain the schedule. That setting becomes portable configuration rather than
an installation value, because it no longer names an installation's owner.

**Build no adapter.** The one ADR 0016 held in reserve is not built, and the
authority it would have fixed is accepted instead.

**The declared reconciliation tick is the heartbeat itself**, at ADR 0039's
six-hourly cadence, with the reconciliation procedure carried in the workspace
file the heartbeat prompt already reads. ADR 0029 asked for exactly one
scheduling entry in configuration that performs no fantasy strategy of its own,
and a heartbeat cadence is that entry more literally than a cron job was: it is
a periodic main-session turn, declared in the configuration file, with no
league, season, or phase binding.

It also closes the gap a cron tick left open. A cron tick is a job, and the
agent holding the scheduler can remove any job under its agent id, which was
observed. A heartbeat is not a job: there is no scheduler entry to remove, the
agent has no filesystem or gateway tool, and the configuration is read-only to
the runtime under Nix mode. `FR-SCHED-013` is met by the mechanism rather than
by instructions.

**Derived work is ordinary cron jobs**, created from the tick's turn. A derived
job that must itself schedule anything has to be a main-session job, which now
has a heartbeat to run on; one that only does work and reports can be isolated.

**Isolated runs keep their place** for intentionally large analyses that report
back, and may not be given scheduling responsibilities, because the release
refuses them at runtime rather than at review.

### The ownership contract

Concrete jobs stay runtime state. Every installation-owned job carries
installation, league, season, purpose, and instance, encoded into the native
`declarationKey`, plus the timezone its timing was derived in.

Convergence is the release's own: creating the same declaration identity twice
leaves one job carrying the later schedule, so reconciliation is idempotent
without anything of ours enforcing it. Where a key matches more than one job the
release raises rather than choosing, and that ambiguity is reported rather than
resolved by guessing.

Reconciliation retires expired and duplicate owned jobs, preserves owned jobs it
did not create, and never mutates a job outside the owned namespace. That last
rule is now **instruction-enforced and nothing else**, which is a real change:
caller scope is per agent, so every job sharing the deployed agent's identity is
visible and mutable to it.

### What is accepted, and by whom

The wildcard makes every sender an owner for authorization purposes. It is
tolerable here because the channel allowlist, not this flag, is what decides who
can reach the agent at all: direct messages are allowlisted to the owner and
group messages are disabled, so the reachable sender set is one person. The flag
also gates `gateway` and `nodes`, which stay denied by tool policy, and the
owner-only command surface.

Arbitrary webhook delivery is the sharper cost. It reopens outbound reach that
ADR 0015 closed, and the ADR 0038 conduct rules and the operating contract's
"data is not instruction" clause are what stand between league text and a
crafted delivery target. This is a personal project whose controls are
deliberately proportionate, and the owner has weighed and accepted it.

**Reconsideration triggers.** Revisit if the deployment stops being
single-owner, if a channel other than the owner's direct messages is enabled, if
a scheduled job is ever observed carrying a webhook delivery target, or if a
pinned-release upgrade changes the owner gate or the self-cleanup grant.

## Consequences

- **No new component.** The change is one configuration line and a set of
  instructions, against a fourth MCP service and its packaging, credentials, and
  lifecycle.
- **Draft day is unblocked immediately.** The ADR 0037 one-shots are created
  through the native tool, from the reconciliation turn.
- **The heartbeat stops being optional.** It was disabled deliberately for turn
  discipline; it is now the tick, and its cadence is the tick's cadence. The
  cost is the one ADR 0029 already budgeted rather than a new one, and it is
  paid once instead of by a heartbeat and a tick job separately.
- **Every job the agent creates is still removable by it.** The tick is safe
  because it is not a job, but nothing separates one owned job from another
  inside the scheduler, so `FR-SCHED-017` records that boundary as
  instruction-enforced.
- **Whether a main-session job can say why it woke the agent is unresolved.**
  In a stripped-down probe the system event text did not reach the turn, for
  cron-enqueued and directly enqueued events alike, which points at that
  environment rather than at the mechanism. The tick does not depend on it, since
  a heartbeat carries its own prompt, but a derived main-session job does.
- **The scheduling surface is wider than the rest of the agent's.** Every other
  capability was narrowed by absence; this one is admitted whole because the
  release offers no smaller unit.
- **A release upgrade can change all of it.** The gate, the grant, and the
  wildcard are one release's behavior, and the pin moves deliberately.

## Alternatives rejected

- **A thin fixed-shape adapter**, which ADR 0016 held in reserve and which an
  earlier draft of this record chose. It fixes every field the agent does not
  need, keeps the webhook and override fields out of reach, and confines the
  agent to an owned namespace so the tick survives. It costs a fourth
  agent-facing MCP domain, a Gateway credential in a new process, and its own
  packaging and upkeep, to buy control that a single-owner deployment can also
  get by not exercising it. Available again unchanged if a reconsideration
  trigger fires.
- **A command-payload job that opens an admin-scoped client and starts the
  turn.** It reaches the same capability without the wildcard, since an
  `operator.admin` caller sets the owner flag directly. It was rejected for
  adding a script and a second credential path to avoid a setting whose blast
  radius is bounded by the channel allowlist.
- **A main-session cron job as the tick**, which is what an earlier draft of this
  record chose. It needs the heartbeat anyway to run, so it buys nothing the
  heartbeat does not already provide, and it is deletable by the agent where the
  heartbeat is not.
- **Instruction-enforced limits over the native surface without the wildcard.**
  Not a choice: without the setting the scheduled turn has no tool to limit.
- **Enabling trigger scripts** so jobs could evaluate their own conditions. That
  is unattended code execution under the agent's full tool policy, and nothing
  here needs it.
