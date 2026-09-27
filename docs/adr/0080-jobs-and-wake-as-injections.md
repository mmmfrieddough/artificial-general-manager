# ADR 0080: The agent's jobs and the wake arrive as injections, and the heartbeat is off

**Status:** Accepted; supersedes ADR 0047; amends ADR 0029 on what the declared
entry is, ADR 0078 on the wake and the agent's jobs joining its path, ADR 0064
on what the plugin contributes, ADR 0019 on the heartbeat, and ADR 0059 on what
carries the wake  
**Date:** September 27, 2026  
**Evidence:** read from the pinned release's source and run against a local
gateway, while answering issue #453

## Context

ADR 0078 put events in the owner's session, steering into a running turn and
speaking only through the final reply. The agent's own jobs and the
reconciliation wake stayed where ADR 0047 put them, and neither met that bar.

A job the agent made with the native scheduler ran detached from the owner's
session, under a copy of the tool list frozen when the job was made, with a
reduced prompt, and delivered by announce. No native job shape runs as an
ordinary turn in the main session that steers.

The heartbeat carried the wake. It had no scheduler, because the release
withholds that tool from any turn whose sender is not the owner, and with its
target at `none` it could not tell the owner anything, including that the draft
was lost. Giving it a target would have brought a typing indicator for the whole
run, a tool-failure warning that overrides a silent reply, and a busy skip that
loses the whole six-hour slot.

## Decision

**The release's scheduler keeps the timing and nothing else.** Every job is a
command job: when it comes due the scheduler runs a small injector on the
gateway host, which sends the job into the owner's session with the same
`chat.send` an event uses. Persistence, catch-up after a restart, run history,
and failure alerts stay the release's.

**An agent's job steers into a running turn, as an event does.** It gets the
tool list and context of the turn it joins, because it is that turn.

**The wake waits for a running turn to end instead of joining it.** Nothing it
does is urgent enough to interrupt the owner's conversation, and waiting keeps
the slot a busy skip would lose.

**A narrow tool from the repository's plugin replaces the native one.** It
schedules, lists, and cancels, holds jobs by name, and is not owner-gated, so
the wake has it. The plugin also keeps the wake itself in the scheduler,
converging it at every start, and its cadence is plugin configuration.

**The heartbeat is off, and the native scheduler is denied.** The native tool
cannot make a command job, and an owner turn holding it could rewrite what an
existing one runs.

## Consequences

- Every trigger now reaches one session under the same rules. The one-way
  steering ADR 0078 records applies to a job's turn and to the wake's.
- A job whose injector fails is disabled rather than retried, so each carries a
  failure alert to the owner, and the injector retries for a minute first to
  cover a job caught up before the gateway accepts connections.
- A job due while the gateway was down fires on the next start however late.
  Its message carries the instant it was due.
- The plugin now contributes a model-visible tool, which ADR 0064 admitted it
  without.
- The tool makes one-shots only, which is all anything schedules today. The
  weekly plan the specifications still describe would bring recurrence with it.
- A job the native tool made before this runs the old way and nothing can reach
  it, so the plugin carries each one still ahead over under its name at the next
  start and removes the rest.

## Alternatives rejected

- **The events service owning a clock of its own.** It would reimplement what
  the release's scheduler already does, restart catch-up and run history
  included.
- **A native heartbeat with a chat target.** It keeps skip-and-retry, but the
  typing indicator can only be turned off for every turn at once, a failed tool
  overrides the agent's silence, and the heartbeat's own reply rules differ
  from every other turn's.
- **Native agent-turn jobs in the main session.** Each shape either runs
  detached or queues on the session lane without steering, under a frozen tool
  list.
