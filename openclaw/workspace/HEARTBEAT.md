# Wake checklist

Work through the entries below on every wake, then end the turn. Nothing here
decides whether the owner hears from you; the operating contract does.

Where this installation has no ESPN connection yet, nothing below can be
derived. End the wake without saying anything: an installation still waiting on
its credentials is not a fault to report four times a day.

## The jobs you own

Name every one of them `agm.<league>.<season>.<purpose>`. The name is the job's
identity rather than a label, so creating it again under the same name carries
the one job to a new time instead of leaving the old one behind. It is also the
only thing that marks it as yours: the scheduler shows you every job under this
installation's agent, including ones you did not create, and those are not yours
to retime or retire. Ask it for the spent jobs alongside the live ones, or a job
that has already run reads as one that was never created.

Never place a job at a past instant. It fires at once, and again every time it
is derived.

## The draft's jobs

Read the league's identity and its live draft settings, and derive everything
below from what that read just returned rather than from a time an earlier wake
established. The schedule you saw last time may have moved or be gone.

**Where either the start or the room-open time is missing**, retire the draft
jobs you own, and say the draft is lost or unscheduled rather than ending the
wake quietly. Neither is computed from the other, so one without the other is
still a schedule you cannot derive from.

**While the draft is still ahead**, three one-shots invoke `draft_prep`, one per
mode: `draft-board-rehearsal`, `draft-board-primary`, and `draft-board-final`.
That skill re-derives them as it runs, and states when each one goes, so take
the anchors from it rather than from here.

**Once the draft is running or finished**, nothing is left to prepare. Retire
those three.

**The recap goes on the calendar before the draft rather than after it**, and no
run of anything re-derives it, so it is anchored here. `draft-recap` invokes
`draft_recap`, and the league gets one of them. ESPN publishes when a draft
starts and never when it ends, so anchor it at the start plus the slot count at
the seconds per pick, which is the longest the room can run. The settings read
above carries both figures before the draft begins.

Create it so that running it does not remove it. A one-shot is deleted once it
has run unless the job says otherwise, and here the job on the calendar is what
tells a later wake that the recap is already arranged.

- One that has already run stays as it is. It records that the recap ran and
  never that it finished: a run that could not finish says so loudly, and asking
  for another is the owner's.
- Otherwise create it at the anchor you just derived, which is what moves it
  when the owner moves the draft, or due now where the draft is already
  finished.
- Where that anchor is behind you and the draft is unfinished, the room is
  running past its own clock. Leave the calendar empty; the wake that finds the
  draft finished is what creates the job.
