# ADR 0047: Scheduling reaches the agent through a restricted adapter

**Status:** Accepted
**Date:** August 19, 2026
**Amends:** ADR 0016 (settles its direct-native-or-adapter question)
**Constrains:** ADR 0029 (how the tick stays non-agent-modifiable)
**Relates to:** ADR 0015 (no deployed web access), ADR 0020 (minimal capability
surface), ADR 0024 (three agent-facing MCP domains), ADR 0029 (declared
reconciliation tick), ADR 0037 (draft-day schedule)
**Evidence:** `docs/research/openclaw-agent-facing-scheduler.md`
**Resolves:** `OQ-SCHED-02`

## Context

ADR 0016 left one question open and named the evidence that would settle it:
inspect the pinned agent-facing scheduler, use it directly if its exposed
operations and fields are acceptably narrow, and add a thin fixed-shape adapter
only if unacceptable control-plane authority cannot be removed through OpenClaw
tool or configuration policy. It also said not to build that adapter
speculatively. The evidence is now recorded, and it decides the question twice
over.

**The native tool is absent from every turn that would schedule.** The release
classes `cron` with `gateway` and `nodes` as a control-plane tool requiring
sender owner identity, and removes it from any turn whose sender is not the
owner. That was observed on a command-line agent run, on a main-session cron
wake, and on a Gateway chat send.

**In the one turn that keeps it, creation is refused.** An agent turn started by
a cron job carries a self-cleanup grant scoped to its own job: it may read
scheduler status, see a list filtered to itself, and remove itself. `add`,
`update`, `run`, and `wake` all fail with "Cron tool is restricted to the current
cron job."

Those two together leave no observed turn in which the deployed agent can create
a scheduled job. The one branch not driven here is a direct message from the
owner, which is expected to keep the tool unrestricted. It does not rescue the
native path: it would place job creation inside owner-initiated conversation,
and a schedule that exists only when the owner happens to send a message is not
a schedule.

**Two of the named authority classes survive anyway.** `delivery.mode:
"webhook"` accepts any HTTP or HTTPS URL, validated as a URL and nothing else,
and the release posts the finished-run event to it. Per-job `model`,
`fallbacks`, `thinking`, `lightContext`, and `allowUnsafeExternalContent` are
writable. No documented configuration key removes either, and the scheduler
takes no per-action policy: it is admitted or denied whole. The webhook field is
the sharper of the two, because it reopens the outbound reach ADR 0015 closed.

What the release does exclude on its own is real and is worth recording: host
commands and watched-process schedules are refused at the tool boundary,
cross-agent targeting is held to the calling agent, a job cannot be given a tool
its creator lacks, and the Gateway target is confined to loopback or an already
configured remote. None of that reaches the two fields above.

## Decision

**The native scheduler stays absent from the model-visible catalog.** No
configuration change follows from this: the deployed tool policy already denies
the automation group and allowlists nothing from it. The agent never holds the
tool, so the trigger-script surface it would otherwise reach is unreachable and
needs no separate switch.

**Scheduling reaches the agent as a fixed-shape adapter in the existing
agent-facing tools domain**, not as a fourth MCP server. It speaks to the
Gateway scheduler over the operator API, holding credentials the model never
sees.

### The fixed shape

The adapter offers three operations and no others: create or converge one owned
job, list owned jobs, and retire one owned job. There is no update, because
convergence is what re-creating an identity means; no forced run; and no wake.

The agent supplies only:

- the **purpose**, which is what the job is for;
- the **instance**, which distinguishes two jobs of one purpose;
- the **instant** the job should fire, absolute and derived from current state;
- the **timezone** that instant was derived in, recorded on the job; and
- the **text** the resulting run receives.

Everything else is fixed by the adapter and is not a parameter: session target,
payload kind, delivery, every model and runtime override, trigger scripts,
agent and session targeting, and the owning identity. A field the agent cannot
name is a field it cannot get wrong and cannot be argued into.

### The ownership contract

Every owned job carries installation, league, season, purpose, and instance.
**The adapter derives the job's declaration identity from those fields rather
than accepting one**, so the agent cannot claim an identity that is not its own,
and cannot collide with a job it was never meant to touch.

The scheduler converges on that identity: creating the same identity twice
leaves one job, whose schedule is the later value. That is the whole of what
idempotent reconciliation needs, and it comes from the release rather than from
us.

List and retire are confined to the owned namespace. A job outside it is not
listed, and retiring one is refused rather than silently doing nothing.
Reconciliation retires expired and duplicate owned jobs, preserves owned jobs it
did not create, and mutates nothing else.

**The reconciliation tick sits outside the owned namespace by construction**, so
it is neither visible nor retirable through the adapter. This is now the whole
of how `FR-SCHED-013` is met: the release's own scope check is per agent rather
than per creator, so a tick sharing the deployed agent's identity would be
removable by any turn holding the native tool. Absence of that tool and absence
of the tick from the adapter are the two halves, and neither alone is enough.

## Consequences

- **The adapter is foundational rather than contingent.** ADR 0016 expected to
  prefer the native tool and treated the adapter as a branch. That branch is
  taken, and no scheduled work of any kind can be created by the agent until the
  adapter exists.
- **ADR 0037's draft day depends on it.** The five derived one-shots are created
  through this surface or not at all.
- **The self-cleanup grant stops mattering.** It restricts the native tool, not
  an MCP tool, so derivation running inside a cron-triggered turn can create
  jobs through the adapter while that grant is in force.
- **The adapter needs Gateway credentials in its own environment**, which an
  MCP child receives only when its server entry declares them. That is
  installation-specific configuration rather than a portable value.
- **The agent loses read access to the scheduler's own state.** It sees the jobs
  it owns and not scheduler status, run history, or anything else. Diagnosing a
  scheduler that misbehaves is an owner-side task through the command line.
- **A release upgrade can change the answer.** Every finding above is pinned to
  one release, and the owner gate in particular is a classification the upstream
  project can revisit. The adapter is not sensitive to that: it speaks the
  operator API, which is where the CLI already lives.

## Alternatives rejected

- **Direct native use with instruction-enforced semantics**, which ADR 0016
  preferred. Ruled out by the evidence rather than by taste: the tool is absent
  from every turn that would schedule, refuses creation in the only turn that
  keeps it, and carries two authority classes no configuration removes.
  Instructions do not remove a webhook field from a schema.
- **Exposing the native tool in owner conversation only.** It is where the
  release would allow it, and it makes the schedule depend on the owner
  remembering to say something.
- **Enabling trigger scripts** so that jobs could evaluate their own conditions.
  That is unattended code execution under the agent's full tool policy, bought
  to avoid writing an adapter.
- **A fourth MCP server for scheduling.** ADR 0024 settled the domain split, and
  scheduling owned jobs is tool work rather than a domain of its own.
- **Accepting an agent-supplied declaration key.** It is the one field that
  decides which job a call converges on, and taking it from the model would put
  the ownership boundary inside the model's discretion.
