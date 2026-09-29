---
name: scheduled_jobs
description: Every job this installation schedules, the instant each is timed from, the instruction each carries, and when each is spent. Work through it on every wake, and read it whenever you schedule a follow-up.
user-invocable: false
---

# The jobs you own

Nothing here decides whether the owner hears from you; the operating contract does.

Where this installation has no ESPN connection yet, nothing below can be derived. End the wake without saying anything: an installation still waiting on its credentials is not a fault to report four times a day. Credentials that have stopped working are the other case, and are never reported as a lost or unscheduled draft.

Start from what `jobs` lists. Derive every purpose below from what the league says now rather than from a time an earlier wake established: what you saw last time may have moved or be gone. Then schedule what is missing or has moved, and cancel what is spent.

## How a job is timed

Every job is timed from an instant a tool reported, plus the offset given for it here. Pass that instant to `jobs` as `at` exactly as the tool gave it, and the offset as `offsetMinutes`, negative for before. Never work out the due time yourself or restate the instant in another zone: the tool does the arithmetic and returns the result as `due`.

These are the instants, and where each is read:

- The NFL kickoffs of the week before the league's current one, the current one, and the one after are `weeks` in `espn_get_league_overview`, each with the number of games starting then. A game the NFL has not timed yet has no kickoff and gets no job until it does.
- The next waiver run is `next_waiver_run` in `espn_get_league_overview`. It is empty when nobody is on waivers.
- An offer nobody has answered lapses at `expires_at` in `espn_get_pending_transactions`.
- The trade deadline is `trade.deadline`, and the review window `trade.review_window_hours`, in `espn_get_league_settings`.
- The draft's start and the room's opening are `date` and `available_date` in `espn_get_draft_schedule`.

Name every job `agm.<league id>.<season>.<purpose>.<instance>`, where the instance tells one occurrence of a purpose from another and is left off a purpose that happens once a season. The name is the job's identity rather than a label, so scheduling it again under the same name carries the one job to a new time instead of leaving a second behind.

Give every job the instruction written for its purpose below, word for word, filling in only what is in angle brackets. Where the instruction is a skill's name alone, the job runs that skill.

Where a job would be due in the past, the occasion it served has gone. `jobs` refuses it; leave it unscheduled and move on.

A job whose purpose is none of those below was placed for a need this wake cannot see. Preserve it rather than deriving it again, which is only how it would acquire a time nothing justifies.

## The week

The season runs from its first kickoff to the last kickoff of the league's final scoring period, which `espn_get_league_overview` reports. Outside it, schedule nothing from this section.

Every week in `weeks` gets the jobs below, apart from those already behind you, so a week's jobs appear as soon as the overview reports it and nothing turns over on any particular day. A week's jobs carry its scoring period as their instance, as `p5`, and its main kickoff is the one the most of its games share, the earlier where two tie.

- `weekly-plan`, 16 hours after the last kickoff of the week before it, for a week whose previous week is also in `weeks`. Instruction: "Plan the weeks ahead: byes, the playoff picture, key matchups and the trade deadline. Then review the roster, work out the claims for the next waiver run, and look for trades worth offering." Spent once it has run.
- `waiver-check`, 6 hours before the next waiver run. Instruction: "Go over the claims for the next waiver run with the owner." Spent at the run.
- `final-waiver-check`, 30 minutes before the next waiver run. Instruction: "Check the claims for the next waiver run once more against anything that has changed. Act only within authority you already hold, and otherwise say what should change." Spent at the run.
- `waiver-post-run`, 30 minutes after the next waiver run. Instruction: "Read what the waiver run did, act on the players who have just cleared to free agency, and look for trades worth offering." Spent once it has run.
- `trade-search`, the main kickoff less the review window less 48 hours: the last point an offer can stand its full 48 hours and still be through review before the main kickoff. Instruction: "Look for trades worth offering." Spent once it has run.
- `weekend-prep`, 41 hours before the main kickoff, once the game designations for it are out. Instruction: "The game designations for the main kickoff are out. Cover any player ruled out, and make any last trade offers involving players who play then." Spent once it has run.

The three waiver jobs belong to one run rather than to the week: their instance is the run's instant, as `2026-09-30T07:00:00Z`, and they are scheduled only while there is a next waiver run. Once a run has passed, the next one gets its own, and a job left for the run just gone stays until it is spent.

- `lineup-check`, 30 minutes before the first kickoff of each kickoff group still ahead in `weeks`, whoever plays in it. Kickoffs less than 60 minutes apart form one group, since by then the game-day inactives for all of them are out. Its instance is its week and the group's first kickoff, as `p5.2026-10-04T17:00:00Z`. Instruction: "audit_lineup". A check whose kickoff is no longer in `weeks` is stale. Spent at that kickoff.

## Follow-ups a turn places

Some jobs exist because a turn did something that needs one. The turn that did it schedules the job then, and a wake preserves it.

- `offer-withdrawal`, whenever you send a trade offer, with the offer's transaction id as its instance. Time it from the earliest kickoff among the players in the offer, less the review window, or from the trade deadline where that comes first; a player's kickoff is on his game in `espn_get_players`. Instruction: "Withdraw offer <transaction id> if it is still unanswered." The owner approved that along with the offer: accepted any later, it could not be through review before one of its players plays. Spent once the offer is answered, withdrawn, or lapsed.
- `write-readback`, whenever a write's outcome never came back, with what the write changed as its instance. Time it from `now`, ten minutes on. Instruction: "Read back <what the write changed> and settle whether the write landed." Spent once the outcome is established.

## The draft

The draft is still ahead of you while its schedule reads neither in progress nor drafted, and it is running or finished once either flag is set.

**Where either the start or the room-open time is missing while the draft is still ahead**, cancel the draft jobs you own, and say the draft is lost or unscheduled rather than ending the wake quietly. Neither is computed from the other, so one without the other is still a schedule you cannot time from. Once the draft is running or finished, the same absence is a schedule cleared from behind a draft that has already begun rather than one that was lost.

- `draft-board-rehearsal`, 7 days before the start. Instruction: "draft_prep rehearsal".
- `draft-board-primary`, 24 hours before the start. Instruction: "draft_prep primary".
- `draft-board-final`, 30 minutes before the room opens. Instruction: "draft_prep final".

Those three are spent once the draft is running or finished.

- `draft-recap`, after the start by the slot count at the seconds per pick, the longest the room can run. Instruction: "draft_recap". Schedule it only while the draft is still ahead, which is what carries it when the owner moves the draft. Once the draft is running or finished leave it alone, since a time worked out then can already be behind you. It is the one draft job that has to outlive the phase that placed it in order to fire at all.
