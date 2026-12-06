# ADR 0082: Every job is timed from an instant ESPN publishes, plus a fixed offset

**Status:** Accepted; amends ADR 0080 on what the scheduling tool takes, and
ADR 0037 on which run re-times the draft's jobs; ADR 0094 replaces its
withdrawal of every trade offer with a withdrawal for a reason; ADR 0107 sets
what the weekly plan job and the checks around a run do; and ADR 0112 bounds
its trade search by the trade deadline  
**Date:** September 28, 2026

## Context

The reconciliation wake's procedure scheduled the draft and nothing else, and
the baseline catalog it was meant to cover named purposes that no longer had a
job to do: ADR 0076 turned trade lifecycle changes and processed waiver runs
into events, and a check after the fact verifies nothing that can still change.

The times the rest of the week turns on are all published by ESPN as absolute
instants: kickoffs, when a player on waivers clears (which is also when a claim
on him processes), when an accepted trade's review ends, when an offer lapses,
and the trade deadline. None of them depends on where it is read from. The one
hour-of-day setting the agent was shown, the waiver process hour, schedules
nothing in a league on standard waivers, and the agent was told claims process
then.

## Decision

**A job is an instant the agent reads fresh at each wake plus an offset the
procedure fixes.** No job is timed from a wall-clock hour or a named zone. The
tool takes the instant and the offset and reports the due time it computed, so
the model does no time arithmetic.

**The week is a fixed set of checks around its waiver run and its kickoffs.** A
weekly plan looks at the weeks ahead and then at the claims, the day after the
last game; the claims are checked with the owner that evening and once more just
before the run; the run is reviewed just after it; trades are searched in each
of those and at the last point an offer can wait out its lapse and still clear
review before the main kickoff; the weekend is prepared once the game
designations are out; and the lineup is checked 30 minutes before each group of
kickoffs, when every game-day inactive in the group is published. Every group
gets one whoever plays in it, since the roster can change between wakes. The
week's anchors are read as league facts, the next waiver run and the NFL's
kickoffs, rather than off one player or the owner's roster.

**Trade discovery recurs**, where the strategy specification had said it had no
recurrence. That line was carried from early design sessions and did not
reflect the owner's intent.

**An offer is withdrawn at the last point it could still clear review before
one of its players plays**, and the job that does it is scheduled when the
offer is sent. The request to send the offer says so, so approving the offer
approves the withdrawal and no new standing authority is needed.

**The wake alone re-times the draft's jobs.** A preparation run reads the
draft settings before acting, and no longer schedules its successors.

**Scheduled checks are not replaced by events.** A turn an event wakes attends
to what woke it; the scheduled checks are the broad reviews.

## Consequences

- Each job's timing lives in one procedure the agent reads, and the workflow
  procedures point to it rather than restating it.
- The weekly plan's offset from the last kickoff stands in for when the coming
  week's projections settle, which the owner's projection record will show.
- Leagues without waivers, and continuous or budget waivers, get no design of
  their own; the anchors are read from the league, so they degrade rather than
  mislead.
- What happens to a trade still in review when one of its players kicks off has
  not been observed; the withdrawal keeps an offer out of that state.
- Several checks run ahead of the procedures they name: waiver claims, trade
  search and the weekly plan are still to be built, so until then a check
  recommends and the owner acts.

## Alternatives rejected

- **Wall-clock times per weekday.** Right for one league on one clock, and
  wrong the first week a game moves or the clocks change.
- **Rechecking an unresolved player until his kickoff.** The inactive list is
  final 90 minutes ahead, so the group check already has the answer.
