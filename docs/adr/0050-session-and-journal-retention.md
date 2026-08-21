# ADR 0050: Session and journal retention pinned as one disk budget

**Status:** Accepted; rewrites `docs/architecture.md` §10.5's retention
paragraph  
**Date:** August 21, 2026  
**Evidence:** `docs/research/openclaw-session-retention-levers.md`,
`docs/research/openclaw-session-store-compaction.md`

## Context

`NFR-OBS-014` asks for a durable record of what the assistant did, kept for at
least one full season, and requires that its retention be sized deliberately
rather than defaulted. The record is two artifacts joined by a correlation id:
the session transcripts, and the structured service logs in the journal.

Both were unset. The architecture described retention as a single host-owned
setting chosen against disk, which is true of the journal and not of the
transcripts: the pinned release ships its own session-store retention policy
that runs whether or not anything asks for it, inside the save path, so a turn
on one session maintains the whole store.

What that policy does by default is the reason this record exists. It removes a
session left idle for thirty days, which is well inside a season. Removing it
deletes the runtime's record of what was assembled for those turns, and it
renames the transcript rather than deleting it, which takes the file out of
every session command while leaving its bytes on the disk for a second thirty
days. So the default loses the half of the record that is hard to reproduce and
keeps the half that is merely large.

Age is the only thing those defaults bound. There is no budget on the
directory's size unless one is configured, and on a host whose disk is shared
with everything else that is the bound that matters.

The release's own answer to what happens when the mode is unset is ambiguous.
Its compiled default enforces; the type declarations shipped in the same
package document the default as warning only. Both were read from the pinned
release.

The disk is the constraint that makes this one decision rather than two.
`AS-INFRA-01` names disk as the binding limit on the selected host size, and
the host has 40 GB in a single root filesystem, deliberately unpartitioned so
that capacity can move to whichever side fills first. Deciding the two halves
separately means neither knows what the other took, while `NFR-OBS-014` asks
for a season from the pair.

One quantity is not available, and one destination is not settled. The
structured service logs are not written yet, so nothing can measure what a
season of them costs, and where they will be written is decided by the work
that emits them: the agent host's own output goes to a file rotated separately
rather than to the journal, and its child adapters inherit that. The
architecture names the journal as the record's second half, and this record
sizes the journal on that basis.

## Decision

The deployment gives the activity record 8 GiB of its 40 GB disk as two
ceilings, 6 GiB for the session store and 2 GiB for the journal, and states
every value that governs either. They are limits rather than reservations:
neither consumes anything until something writes it, and the sum is what the
disk has to be able to absorb.

The session store keeps a rolling window of 400 days, holds an entry cap high
enough that the cap cannot bind inside that window, enforces rather than warns,
and is bounded by a 6 GiB budget on its directory with the release's own 80%
high-water target left alone. The budget is per agent, and this deployment runs
one. The journal is capped at 2 GiB and carries no age limit.

### Why the window is 400 days

A season runs from the draft to the championship, and the review the
requirement exists for happens after it. A rolling window of 400 days means
that at any point in the year the record covers the whole of the previous
season, including the following offseason's reading of it, rather than covering
it only when the calendar happens to be favorable. It is set so that age is
never what removes a session inside the period being kept.

The entry cap follows from the same intent rather than from a size concern. The
deploy's context probe opens a session on every run, so entries accumulate
faster than sessions do, and a cap that evicted inside the window would make
the window a claim rather than a fact.

### Why the budget is the second bound

The window promises how far back the record reaches. The budget is what keeps
that promise affordable, and it is the only bound on size the release offers:
its other two sweeps both expire files by age and neither of them looks at how
much has accumulated in the meantime. A window without a budget is a promise
about time made on a disk that runs out of space.

The budget also absorbs a consequence of the window that is otherwise awkward.
A pruned transcript's archive expires a full window after the prune that
created it, so the store's bytes span roughly twice the period its entries do,
and there is no separate setting for that half. Since the budget spends
archives first, the doubling costs nothing until the budget binds, and stops
mattering at the point where it would.

Enforcement spends the cheap things first. Orphans and archives go before any
live session does, oldest first, and the session in use is never taken. So the
budget binding is a graceful degradation of the oldest history rather than a
failure, and it is visible in the maintenance counters when it happens.

That ordering is also what settles the mode. Every value here does nothing
unless enforcement runs, and a warning that reaches a log nobody is reading is
not a bound on a disk. The mode is stated rather than inherited because the
release disagrees with itself about which way it defaults, and because a
release upgrade that moved it would fail silently and expensively: the store
would grow unbounded until the disk it shares with everything else filled.

### Why the journal half is a size and nothing else

The journal's volume is unknown, because the logs that fill it are not written
yet. A size cap is the honest lever for an unknown rate: it bounds the disk
now, and how far back it reaches becomes a measurement once there is something
to measure. An age limit alongside it would be a second bound expressing a
confidence nobody has, and its only possible effect would be deleting data the
size cap would have kept.

### What is not promised

The runtime's per-turn record of what it assembled is kept, because the
inspectable-context artifact of `NFR-OBS-013` is built from it and the deploy
reads it at the turn it describes. It is not part of what this record retains.
It is a rolling per-session window that drops its oldest entries while the
session is still live, so a long-running session has already lost its early
assembled contexts before any retention setting could act on them. Retaining it
for a season is not something a retention setting can deliver, and no attempt
is made to.

## Consequences

- The record reaches a full season on both halves by construction rather than
  by the defaults happening to be generous, which is what `NFR-OBS-014` asks
  for.
- A pruned session's bytes are now reclaimable, which they were not under the
  defaults.
- 20% of the disk is committed to observability. The margin is wide at the
  moment and the host is resizable, which is the disposition `AS-INFRA-01`
  already records for disk.
- The transcript half is now governed by the portable configuration rather than
  by the host, which splits retention across two files that are deployed
  together. The architecture states the split so that a reader looking for one
  setting finds both.
- Whether the journal's share holds a season is unknown until the service logs
  exist, and undersizing it is silent: the oldest entries are dropped and the
  loss is visible only to whoever later looks for them.
- The journal's share assumes the service logs arrive there. Today the agent
  host's output and its child adapters' output go to a separately rotated file
  instead, bounded by a number chosen to stop that file growing rather than to
  retain anything, so the work that emits the logs has to settle the sink
  before this half is sized against anything real.
- Session-store maintenance now has more work to do on the save path than it
  did, since a configured budget stats the directory where an absent one
  returned immediately.

## Reconsideration triggers

Revisit this decision if:

- the structured service logs land somewhere other than the journal, or their
  measured rate puts a season outside its share, which are the destination and
  the quantity this record could not settle;
- the session store's budget is observed binding, which would mean the record
  is losing its oldest history to size rather than to age and the split or the
  host needs to move;
- the deployment starts rolling sessions on a schedule, which changes how many
  entries a season produces and is the assumption behind the entry cap;
- a pinned release changes what maintenance does to a pruned session's files,
  which is what makes the budget the reclaiming lever; or
- the disk is resized, since every number here is a share of one that is fixed.

## Alternatives rejected

- **Taking the release's defaults.** The combination they produce is the one
  the Context describes, and `NFR-OBS-014` prohibits defaulting this in any
  case.
- **Warning instead of enforcing.** Preserves everything and bounds nothing. On
  a single disk shared with the system closures, an unbounded store is an
  outage rather than a large directory, and the warning goes to the journal
  that is competing for the same space.
- **An age window matched to a season, around 150 days.** Smaller and
  apparently sufficient, but it makes the record complete only during the
  season and thinnest exactly when the end-of-season review reads it.
- **Keeping every pruned transcript indefinitely.** Switching off archive
  expiry converts the store into an archive that grows monotonically and that
  no session command can read, since a renamed transcript no longer answers to
  its session id. The setting that would do it reaches only half the archives
  in any case.
- **An age limit on the journal as well.** Rejected under "Why the journal half
  is a size and nothing else".
- **Switching the runtime's assembled-context recording off.** It is the input
  the deploy's inspectable-context artifact is built from, so this trades a
  requirement for disk that the per-session window already bounds.
- **Copying the record off the host on a schedule.** The real answer to
  retention beyond what one disk holds, and out of scope here: it needs a
  destination, a credential, and a restore path, none of which this decision
  needs to name to size the disk it has.
