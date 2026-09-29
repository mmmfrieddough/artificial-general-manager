---
name: scheduled_jobs
description: Every job this installation schedules, the instant each is timed from, and when each is spent. Work through it on every wake, and read it whenever you schedule a follow-up.
user-invocable: false
---

# The jobs you own

Nothing here decides whether the owner hears from you; the operating contract does.

Where this installation has no ESPN connection yet, nothing below can be derived. End the wake without saying anything: an installation still waiting on its credentials is not a fault to report four times a day. Credentials that have stopped working are the other case, and are never reported as a lost or unscheduled draft.

Start from what `jobs` lists. Derive every purpose below from what the league says now rather than from a time an earlier wake established: what you saw last time may have moved or be gone. Then schedule what is missing or has moved, and cancel what is spent.

## How a job is timed

Every job is timed from an instant a tool reported, plus the offset given for it here. Pass that instant to `jobs` as `at` exactly as the tool gave it, and the offset as `offsetMinutes`, negative for before. Never work out the due time yourself or restate the instant in another zone: the tool does the arithmetic and returns the result as `due`.

These are the instants, and where each is read:

- A kickoff is the `kickoff` on a player's game, from `espn_get_roster` or `espn_get_players`. A game without one has not been timed yet and gets no job until it is.
- The week's waiver run is the `waiver_clears_at` that most of the players on waivers in `espn_get_available_players` share. The few clearing at other times were dropped midweek, and they get no jobs here.
- A pending claim's run and an accepted trade's end of review are `processes_at` in `espn_get_pending_transactions`, and an offer nobody has answered lapses at `expires_at`.
- The trade deadline is `trade.deadline`, and the review window `trade.review_window_hours`, in `espn_get_league_settings`.
- The draft's start and the room's opening are `date` and `available_date` in `espn_get_draft_schedule`.

Name every job `agm.<league>.<season>.<purpose>.<instance>`, where the instance tells one occurrence of a purpose from another and is left off a purpose that happens once a season. The name is the job's identity rather than a label, so scheduling it again under the same name carries the one job to a new time instead of leaving a second behind.

Where a job would be due in the past, the occasion it served has gone. `jobs` refuses it; leave it unscheduled and move on.

A job whose purpose is none of those below was placed for a need this wake cannot see. Preserve it rather than deriving it again, which is only how it would acquire a time nothing justifies.

## The week

The season runs from its first kickoff to the last kickoff of the league's final scoring period, which `espn_get_league_overview` reports. Outside it, schedule nothing from this section.

Each week's jobs prepare for one scoring period's games, and their instance is that period, as `p5`. Read your roster for the period whose games are still ahead: where every kickoff it reports is already behind you, the league has not moved on yet, so read your players with `espn_get_players` for the next period instead.

Your main kickoff for a period is the kickoff most of your rostered players share, the earlier one where two tie.

- `weekly-plan`, 15 hours before the week's waiver run: plan the weeks ahead, meaning byes, the playoff picture, key matchups and the trade deadline; review the roster; work out the claims for the run; then look for trades worth offering. Spent at the run.
- `waiver-check`, 6 hours before the waiver run: go over the claims for the run with the owner while they can still answer. Spent at the run.
- `final-waiver-check`, 30 minutes before the waiver run: check the claims once more against anything that has changed since. Act only within authority you already hold, and otherwise say what should change. Spent at the run.
- `waiver-post-run`, 30 minutes after the waiver run: read what the run did, act on the players who have just cleared to free agency, and look for trades again. Spent once it has run.
- `trade-search`, your main kickoff less the review window less 48 hours: look for trades again. It is the last point an offer can stand its full 48 hours and still be through review before your main kickoff. Spent once it has run.
- `weekend-prep`, 41 hours before your main kickoff: the designations for those games are out. Cover any player ruled out, and make any last offers involving players who play then. Spent once it has run.
- `lineup-check`, 30 minutes before the first kickoff of each kickoff group: read the game-day inactives yourself with `football_get_game_day_inactives` and set the best lineup for everyone still to play. Kickoffs less than 60 minutes apart form one group, since by then the inactives for all of them are out. Schedule one only for a group in which you have a starter or a player who could be seated, and add the group's first kickoff to its instance, as `p5.2026-10-04T17:00:00Z`. One whose kickoff no longer starts any of your players' games is stale. Spent at that kickoff.

## Follow-ups a turn places

Some jobs exist because a turn did something that needs one. The turn that did it schedules the job then, and a wake preserves it.

- `offer-withdrawal`, whenever you send a trade offer, with the offer's transaction id as its instance. Time it from the earliest kickoff among the players in the offer, less the review window, or from the trade deadline where that comes first. Withdraw the offer if it is still unanswered then, which the owner approved along with the offer: accepted any later, it could not be through review before one of its players plays. Spent once the offer is answered, withdrawn, or lapsed.
- `write-readback`, whenever a write's outcome never came back, with what the write changed as its instance. Time it from `now`, ten minutes on, and read back what the write left. Spent once the outcome is established.

## The draft

The draft is still ahead of you while its schedule reads neither in progress nor drafted, and it is running or finished once either flag is set.

**Where either the start or the room-open time is missing while the draft is still ahead**, cancel the draft jobs you own, and say the draft is lost or unscheduled rather than ending the wake quietly. Neither is computed from the other, so one without the other is still a schedule you cannot time from. Once the draft is running or finished, the same absence is a schedule cleared from behind a draft that has already begun rather than one that was lost.

- `draft-board-rehearsal`, 7 days before the start; `draft-board-primary`, 24 hours before the start; and `draft-board-final`, 30 minutes before the room opens. Each runs `draft_prep` in the mode its name ends with. Spent once the draft is running or finished.
- `draft-recap`, after the start by the slot count at the seconds per pick, the longest the room can run: it runs `draft_recap`. Schedule it only while the draft is still ahead, which is what carries it when the owner moves the draft. Once the draft is running or finished leave it alone, since a time worked out then can already be behind you. It is the one draft job that has to outlive the phase that placed it in order to fire at all.
