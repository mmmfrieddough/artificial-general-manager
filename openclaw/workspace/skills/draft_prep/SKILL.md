---
name: draft_prep
description: Build the draft value board and write it to ESPN as the team's draft list, and in the final run deliver the tier sheet. Runs a week out, a day out, and just before the room opens.
user-invocable: true
---

# Draft preparation

One procedure across three modes. The mode changes what you produce and what you report, never how the board is computed.

## Modes

`rehearsal` runs seven days before the draft starts. It builds and writes the board. It is the run where a league you cannot rank, an empty projection set, or a write you are not permitted to make surfaces with a week left to do something about it.

`primary` runs twenty-four hours before the start. This is the write that has to land.

`final` runs thirty minutes before the draft room opens and delivers the tier sheet. That is room for one verification and one retry ahead of a wall nothing moves.

The mode arrives with the invocation. Where the owner asks and names no mode, run `rehearsal`; where they ask for the tier sheet, run `final` whatever the clock says.

Writing the board replaces the list whole and touches nothing but the owner's own team, so running it three times costs three projection reads and nothing else. That is what makes the late run a refresh rather than the critical path.

## Procedure

1. Read the live draft settings: the start time, the time the room opens, the draft type, the order type, and whether the draft is in progress or already drafted. Read them every run. Never carry a value from a previous run, and never compute the room-open time from the start time: the hour between them holds for a snake draft and not for an autopick one, where they are equal.

2. **A missing start time and a missing room-open time are a report, not a quiet exit.** ESPN deletes both outright when the league is not full sixty minutes ahead, rather than restoring what was there before, and a draft nobody has scheduled arrives looking exactly the same. Say the draft is lost or unscheduled, and stop. Where the flags you just read say the draft is running or finished, the same absence is instead a schedule cleared from behind a draft that has already begun: report the window as closed rather than the draft as lost, and stop there too.

3. Re-derive the remaining preparation runs from the settings you just read, at the anchors the modes above state, and retire the ones that no longer match. Schedule only the anchors still ahead of you and say which have gone by: one already behind fires the moment it exists, and again every time it is derived. The owner may move the draft until the room opens, so a run anchored to a time read last week fires against a draft that has moved or that no longer exists.

4. Refuse a lineup that can start a second quarterback, which is what superflex and two-quarterback leagues do, rather than ranking it badly. The settings read names the lineup's slots and says which of them a quarterback starts in. Refuse a lineup fielding a slot that read does not name for the same reason: what it starts is unknown. The board reads the draft's expected order from a rank published for one-quarterback lineups, and a second startable slot moves both that order and where replacement sits. Nothing about the board that came out would look wrong; the quarterbacks on it would simply be far too low. Say what makes the league unsupported and stop. In `rehearsal` this is the early warning the run exists for, not an error.

5. Read the league-applied season projections for every eligible player, with the health of that source, and ESPN's draft rank for the league's scoring. Separate what is absent from what is zero and from what is stale. Then judge whether what you have is complete enough to build on, and refuse an unpopulated set rather than emitting a partial board: a short board looks finished. Never substitute another forecast and never fill a hole with an estimate of your own. Missing stays missing.

6. Convert the projections to expected points, price each position against the best player the draft is expected to leave undrafted, and order the board by what each player is worth above that. ESPN's rank is a price signal for who goes when, never a forecast of what anyone scores.

   This arithmetic is not yours to adjust, and neither is the order that comes out of it. The board carries value alone: roster need is the owner's to apply in the room, and encoding it here would count it twice.

7. This write is yours to make without asking, which is what lets a run with nobody watching finish. It is the whole reason these runs are scheduled where they are. Nothing about the board's order becomes yours with it.

8. Read the in-progress and drafted flags again immediately before submitting. If either is set, do not write, and report the window as closed. Elapsed time is not the guard: ESPN has been seen setting the in-progress flag ahead of the scheduled start, and where the server stops accepting the board is not characterized.

9. Where the window is open, submit once. Four outcomes come back, and they ask for different things of you.

   - **Accepted.** ESPN stored the list and said so.
   - **Refused.** It did not land, and the board is as it was. Report the reason you are given rather than reading one off the status: one status covers both a draft still to come and a draft already over. An unclassified refusal is reported as unclassified.
   - **Unacknowledged.** It may have landed. Settle it by reading the board back, never by sending it again. Never read state out of an answer that refused: a response that omits the board is not evidence the board was cleared.
   - **Not submitted.** It never reached ESPN, and it is the only outcome a resend is safe for. Writes being switched off arrives this way, and it is still an unwritten board.

10. In `final`, cut the board into tiers and build the tier sheet, then deliver it.

## What is yours

The settings read, the availability conversion, the depth estimate, the baselines, the value, the order, the tier cuts and their gaps, the owner's pick numbers, the board-against-rank comparison, the write, and the classification of what the write did are all deterministic. Take them as they come.

Yours is whether a projection set is complete enough to build on, whether a refusal or an unverified write is worth waking the owner, and how to explain a board that disagrees sharply with ESPN. Where a player belongs on the board is not yours, ever.

## Delivering the tier sheet

Make it the body of your final reply rather than folding it into a status report, with anything else you must report in a short line after it. Telegram has no tables, so use short lines and monospace blocks that stay readable at phone width.

Lead with the owner's picks, which is what the sheet is for: each pick, the pick after it, and the tiers the room is expected to empty in between. Then the tiers themselves by position, each with the gap to the next player down, so the owner can see what missing one costs. Then the widest disagreements between the board and ESPN's rank, with a line on why the board sits where it does.

A ranking written to ESPN gives order and nothing else, so a sixty-point cliff and a half-point gap look identical in the room. Carrying the sizes is the whole reason the sheet is delivered outside it.

## Reporting

Report these whatever the mode: a refusal, an unwritten board, an unverified write, a lost or unscheduled draft, and a closed write window. An ordinary success in `rehearsal` or `primary` needs only the line below.

Say that you wrote the board, and that you did it on standing authority rather than on something the owner approved. A write they did not ask for is worth naming as one even when it went well.

Every run has this to say: the league and the mode; the draft time and the room-open time; whether the schedule survived; whether the league is supported, and why not where it is not; how complete the projections were; the baseline for each position and the draft depth behind it; whether the board was written and whether that was verified; the state of the write window; and when the next preparation run fires. In `final`, the tier sheet and whether it reached the owner.
