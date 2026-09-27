# ADR 0059: The wake's procedure is a skill, and the wake file leaves ordinary turns

**Status:** Accepted; amends ADR 0047's placement of the reconciliation
procedure; extends ADR 0020's skill allowlist by one entry and removes the two
memory retrieval tools under it; the wake file and the flag that excluded it
are retired by the release, and ADR 0072 records what carries the wake now;
ADR 0080 makes the wake an injected message  
**Date:** September 5, 2026
**Relates to:** ADR 0019 (purpose-built workspace), ADR 0039 (the tick's
six-hourly cadence), ADR 0049 (workspace-scoped memory write path)

## Context

ADR 0047 made the heartbeat the declared tick and put the reconciliation
procedure in the workspace file the heartbeat prompt reads. That file is a
recognized bootstrap file, so the release injects it into the system prompt of
every conversational turn rather than only heartbeat ones. Measured on the
deployed workspace, an ordinary turn carried 2,371 characters of wake checklist
it had no use for, on every message the owner sends.

Three adjacent levers do not separate the two turn kinds. Context injection is
all or nothing, the heartbeat's light-context option narrows what a heartbeat
run carries rather than what an ordinary turn carries, and the starter-bootstrap
switch drops the release's own files rather than the workspace's.

A fourth does. The flag that suppresses the release's heartbeat section of the
system prompt also excludes the wake file from bootstrap for every run the
release does not class as a heartbeat, and a wake is classed as one. It cannot
be reached by emptying the file instead: the release skips the poll outright,
and silently, once the file reads as empty to it.

That flag alone leaves one gap. Owner setup connects an installation and then
works the wake through in the same turn, because the next wake may be hours away
and that is long enough to sit through a draft. It is a conversational turn, so
the flag takes the procedure away from the one turn that needs it without being
a wake.

## Decision

**Set the flag, and move the wake's procedure into a skill.** A skill is
readable from any turn, which is what the wake, an event-woken run, and owner
setup have in common and what a bootstrap file classed by run kind does not.
The skill is named for what the tick reconciles rather than for the draft, which
is the only purpose scheduled today: the ownership rule, the connection gate and
the derivation discipline are already common to the baseline purpose catalog,
and the draft is one section under them.

**Two short surfaces name that skill**, because neither reaches every wake. The
configured heartbeat prompt is replaced by an event's own body on a run woken by
a cron or exec event, and the wake file is what the release injects on every
wake whatever body it resolved. The file also has to stay non-empty for the
poll to run at all, so the line it keeps is the one worth having.

**Both say to create, retime and retire nothing before the skill has been
read.** A wake that acts without its procedure is worse than one that does
nothing: one observed wake scheduled a draft recap due immediately on a draft
that had already finished, which is the defect anchoring the recap only while
the draft is still ahead had just removed.

**The two memory retrieval tools leave the model-visible catalog.** They answer
`disabled` in this installation, and their own descriptions invite the failure:
one presents as an excerpt read that takes a path, the other as a mandatory
recall step whose description tells the model to surface its unavailability to
the owner. Wakes reached for the first when looking for the skill file, took the
refusal as the file being unreadable, and reported that instead of reconciling
anything. This is ADR 0020's rule applied rather than relaxed, and the memory
layer the agent actually writes is unaffected: it is the workspace-scoped read
and edit pair ADR 0049 settled.

## Consequences

- **An ordinary turn no longer carries the wake.** The wake file is absent from
  it entirely, against 2,371 characters injected before.
- **The wake now depends on a read succeeding**, where the procedure used to
  arrive with the prompt. That is what the prohibition above is for, and what
  made the retrieval tools worth removing rather than tolerating: with them in
  the catalog roughly a fifth of wakes failed to load the procedure, and without
  them none of the wakes measured did.
- **The deploy's assembled-context probe no longer covers the wake file.** It
  renders one ordinary turn, which is now a turn the file is deliberately absent
  from, and the probe passes over a file the runtime never names. A wake is what
  would cover it.
- **The skill allowlist gains an entry** that no menu offers, since the wake is
  not something an owner invokes.
- **The flag is release behavior.** A version that decouples the heartbeat
  section from the bootstrap exclusion puts the file back on every turn, and
  nothing in the deployed installation would say so.

## Alternatives rejected

- **The flag alone, leaving the procedure in the wake file.** It is the smallest
  change and removes the most from an ordinary turn, but it takes the procedure
  away from owner setup, whose whole reason for working the wake through inline
  is that the first scheduled one may be too late.
- **Carrying the procedure in the configured heartbeat prompt.** It arrives as
  the turn's own instruction, which is the most reliable position available, but
  an event-woken run replaces that body with the event's, so the wakes the
  draft's own jobs trigger would be the ones without it. It also puts two
  thousand characters of agent-facing prose on one line of JSON, where no
  wording change is reviewable.
- **Duplicating the procedure across the file and the skill.** Two copies that
  must agree, with nothing enforcing it.
