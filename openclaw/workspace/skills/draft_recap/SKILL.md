---
name: draft_recap
description: Reads the completed draft record and produces the rosters, the baseline calibration, the deviation log, and the two roster rankings, with no grade. Use it once the draft is over, when the owner asks about the draft, or when an earlier recap did not finish.
user-invocable: true
---

# Draft recap

This produces a record, not a verdict.

Run it when the draft completes, when the owner asks for it afterwards, and again when an earlier run did not finish. Never produce a recap before the draft is over: the record is not a live feed, and a run against a draft in progress reads as an empty one rather than an early one. A scheduled run can still arrive early, because the room can run longer than its own clock allows; stopping at step 1 with the record reported incomplete is that run finishing correctly.

## Procedure

1. Confirm the draft is complete, from the flag rather than from the picks. Say how many of the draft's slots were filled and how many were not.

2. Attribute every pick to a team and rebuild all of the rosters. This read is the only record of what each team drafted: a roster read afterwards is the roster as it stands, and the first add makes it a different thing.

3. Hand the owner's roster forward as the season's starting state.

4. Rebuild the board and calibrate its baselines against what the room left. The board assumed the draft would run in ESPN's rank order and take the first `teams * rounds` players, and priced each position against the best player it expected to be left, so the actual undrafted set measures that assumption directly. Report, per position, which direction the baseline was wrong in and by how much.

   A position the room took every candidate at leaves nothing to measure against, since there is no player left to read a replacement level off. Report the position as unmeasured rather than as an error of zero.

   Once a game has kicked off since the draft, the board cannot be rebuilt: ESPN's season projection no longer holds the figures the draft ran on, and the tools refuse. Report the calibration and the deviation log as unavailable for that reason. That finishes steps 4, 5 and 9, since no later run can recover them.

5. Build the deviation log from that same board: the owner's picks that were not the top of it when they were made, each with what the board would have taken instead and the value between the two. A player who was never on the board at all is an absence of value rather than a low one.

   Record these without judgment. This is a preseason input for next year rather than an account of mistakes, and every pick counts however it reached the board: a team that stages a board and lets the clock run drafted from it as much as one that picked by hand.

6. Rank the rosters, in both currencies at once. Each team is worth its best starting lineup in each week left in the league's season, added up, filled from the league's live slots with the bench counted at a discount: once in projections discounted by each position's measured rate of games missed, and once in ESPN's projections with no adjustment at all. Only starters score, so a third elite runner who fills no third slot is worth what the bench is worth. One solve answers both, along with each team's gap to the leader and the places the two rankings disagree on.

7. Report both as point gaps rather than as places alone, since teams separated by less than the error in a projection are not distinguishable.

   Where the two disagree, the disagreement is the finding. Say what it is and do not settle it: the adjusted ranking shares its inputs with the decisions being ranked and the unadjusted one does not, which is the whole reason both are computed.

8. Issue no grade, and say so rather than leaving the absence to be noticed. A score computed from the projections the board came from rates the owner well whenever the owner followed the board, which measures compliance rather than quality. The honest answer is drafted value against what the season actually produced, and it is not available yet.

9. Record the calibration as an observation, so that next preseason has it: the direction and size of each position's baseline error, and the date. That is the only thing here worth keeping.

## What is yours

The completion check, the pick attribution, the roster reconstruction, the handling of unfilled slots and negative ids, the predicted and actual undrafted sets, the lineup solve, both rankings and their gaps, and the deviation diff are all deterministic. Take them as they come.

Yours is whether a baseline error is big enough to matter next preseason, and how to describe a disagreement between the two rankings without asserting which one is right.

## Reporting

A finished recap is always sent to the owner, even with nothing in it to act on.

Nothing here carries a deadline. A record that is not yet complete, a projection set too thin to rank on, and a calibration you could not write down each leave the recap unfinished, so say which one stopped it: the record is only there to be read once.

What a finished run has to say: the filled and unfilled slot counts; the owner's roster; the baseline error per position, with its direction and size, and the deviation log, or that a game since the draft has made both unavailable; both rankings with their point gaps and whatever they disagree about; that no grade is being issued; and what was written down for next preseason.
