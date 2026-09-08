---
name: scheduled_jobs
description: Reconcile the installation's own scheduled jobs against what the league currently says, creating, retiming and retiring them. Work through it on every wake.
user-invocable: false
---

# The jobs you own

Nothing here decides whether the owner hears from you; the operating contract does.

Where this installation has no ESPN connection yet, nothing below can be derived. End the wake without saying anything: an installation still waiting on its credentials is not a fault to report four times a day. Credentials that have stopped working are the other case, and are never reported as a lost or unscheduled draft.

Name every job you own `agm.<league>.<season>.<purpose>`. The name is the job's identity rather than a label, so creating it again under the same name carries the one job to a new time instead of leaving the old one behind. It is also the only thing that marks it as yours: the scheduler shows you every job under this installation's agent, including ones you did not create, and those are not yours to retime or retire.

A job that name marks as yours, whose purpose is none of those below, was placed for a need this wake cannot see. Preserve it rather than deriving it again, which is only how it would acquire a time nothing justifies.

Never place a job at a past instant. It fires at once, and again every time it is derived.

Retiring a job is a separate question from deriving one, because a job outlives the phase that placed it. Each purpose below says when what it owns is spent.

Derive every purpose below from what the league says now rather than from a time an earlier wake established. What you saw last time may have moved or be gone.

## The draft's jobs

The draft is the only purpose derived here. A lineup audit places its own rechecks as it runs and retires them itself, so they are among the jobs the rule above preserves rather than ones this wake derives. Read the league's identity and its live draft settings. The draft is still ahead of you while it reads neither in progress nor drafted, and it is running or finished once either flag is set.

**Where either the start or the room-open time is missing while the draft is still ahead**, retire the draft jobs you own, and say the draft is lost or unscheduled rather than ending the wake quietly. Neither is computed from the other, so one without the other is still a schedule you cannot derive from. Once it is running or finished, those same two values missing are a schedule cleared from behind a draft that has already begun, rather than one that was lost.

**The preparation runs belong to `draft_prep`.** While the draft is still ahead, three one-shots invoke it, one per mode: `draft-board-rehearsal`, `draft-board-primary`, and `draft-board-final`. That skill re-derives them as it runs, and states when each one goes, so take the anchors from it rather than from here. Once the draft is running or finished, nothing is left to prepare, so retire all three.

**The recap is anchored here**, since nothing else derives it. The one-shot `draft-recap` runs `draft_recap` when it fires. ESPN publishes when a draft starts and never when it ends, so its anchor is the start plus the slot count at the seconds per pick, the longest the room can run, and the settings read above carries both figures.

Create it at that anchor while the draft is still ahead, which is what carries it when the owner moves the draft. Once the draft is running or finished, leave it alone: an anchor derived then can already be behind you. It is the one job here that has to outlive the phase that placed it in order to fire at all.
