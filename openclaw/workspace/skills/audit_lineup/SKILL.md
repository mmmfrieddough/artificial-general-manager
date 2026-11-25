---
name: audit_lineup
description: Works out the best legal lineup ESPN's projections support, what it gains, a fallback for every starter who might not play, and the lock each decision has to beat, then sets it with the owner's approval. Use it when the owner asks about the lineup, or when something a lineup rests on changes: a roster move, a designation, an inactive, or a projection.
user-invocable: true
---

# Lineup audit

This is the decision that expires.

Run it when the owner asks, when a lineup check comes due, and whenever something it rests on moves: the roster, a projection, an availability, an eligibility, the schedule, a lock, a completed transaction, a player who was unresolved when you last looked, or a write whose outcome you never confirmed.

## Procedure

1. Read the scoring period in progress, the seats this league fields, the roster as it stands, and what is pending against it. A claim can change the roster this run is built on before the lock does, at the run its `processes_at` names. A period boundary moves every deadline at once.

2. Exclude only what makes a placement impossible, never what makes it doubtful. The optimizer already holds out every player ESPN designates out, on injured reserve, or suspended, and names them under `ruled_out`. One his club has declared inactive is yours to apply: that is final for that game whatever figure is still published for him, and the optimizer never reads the club's list, so hold him out of the lineup you ask for.

   The club's list is filed about ninety minutes before kickoff and reads as unpublished until then, so it is worth reading once a starter the decision turns on is inside that hour and a half, and not before. A designation short of exclusion says a player might not play, which is a fallback to hold rather than a smaller number, and an unpublished report is unknown rather than nobody being hurt.

   A seat no eligible body is left for has no lineup answer at all. Say the seat is unfillable, and say whether it is worth an acquisition.

3. Where the only body left for a seat is somebody ESPN publishes no projection for, the optimizer will leave that seat empty rather than seat a player it cannot compare against. Ask for the lineup that requires him, and say he is there because nothing else could go there rather than implying a comparison you did not make. Where instead he holds or could take a seat somebody else could also take, that is the finding: say the lineup is the best the published figures support rather than an optimum.

4. A negative projection is the rare case where an empty seat is the better answer. A low positive number still beats zero, so never leave a seat empty to clinch a matchup. A change worth no points is still worth making where it keeps a seat swappable for longer.

5. The optimizer also gives, under `win_chance`, the lineup with the best chance of winning this week's matchup against each of three lineups the opponent might field. Recommend the one against `obvious fixes`: managers overwhelmingly make those, and many do not chase every projection. At the lineup check ahead of a kickoff, the last look before it locks, an opponent starter who locks then and has not been fixed is going to stay that way, so where that is the difference between `as set` and `obvious fixes`, recommend the one against `as set`. Where the answers against the three differ in a decision you have to make before the opponent's lineup settles, say so and say which you chose. Where the chance cannot be read, recommend the highest-projected lineup.

6. Price the lineup you would field without each selected player who might not play, in one call alongside the optimum it prices against and any lineup the owner has directed. Those prices are in points against the highest-projected lineup, even where you recommend a win-chance one. That is what says whether the doubt matters: where the replacement costs almost nothing, the decision is nearly free and does not need watching, and where the replacement is himself unprojected the comparison comes back unpriced rather than free.

   His deadline is the earlier of his own lock and the last lock at which the replacement could still be seated. The second is usually the earlier, and missing it is how a fallback quietly becomes unusable while the player it covers is still unresolved, so settle him at the lineup check ahead of that lock rather than his own.

7. Report what you found before asking for anything. Where the owner has directed a lineup the numbers do not pick, give them the difference it costs: their direction stands, and what you owe them is its price.

8. Ask for the write. The deadline is when everything has to be finished rather than when it may start, so the owner's time to answer is inside it and not after it. Run the legality check again immediately before sending: an approval that took ten minutes to arrive was given against a league ten minutes ago, and a kickoff inside that window is what turns an approved change into an illegal one.

9. Send the lineup whole, once, and send one the check or the optimizer produced. Read the roster back where it was accepted and where the outcome never came back: accepted is ESPN's account of what it did, and the account is not the state. A refusal leaves the lineup as it was and a write that never left leaves it the same way, so there is nothing to verify in either.

   Read the reason before calling an unsent write a fault. The lineup already standing as you asked is one of them and needs nothing further; the adapter holding back and writes being switched off are the two that leave a lineup you still have to set.

10. Leave nothing scheduled behind. An unresolved starter is settled at the lineup check ahead of his deadline, and a write whose outcome you still could not establish is read again by the next one; say which it is.

## What is yours

The feasible placements, the optimization and what it totals, the equal-total tiebreak, the win-chance lineups and their chances, the fallback lineups and their prices, the deadlines, the legality check, the write, and the classification of what the write did are all deterministic. Take them as they come.

Yours is whether a missing or aging number is material here, what the smallest useful follow-up is, whether an unfillable seat is worth an acquisition, and how to explain the lineup. What a player is going to score is never yours.

## Reporting

A lineup carries a deadline the owner can still act on, which is what makes a run with a change to make loud. A run that finds the lineup already correct and nothing unresolved says none of this.

What a finished run has to say: the league and the scoring period; the lineup as it stands and the one you recommend, seat by seat; the actionable total and the gain, with the locked contribution kept separate and any figure withheld named as withheld; the constraints that forced a placement; every unresolved starter with his fallback and the time to look again; any seat that cannot be filled; the deadline; where you recommend a win-chance lineup over the highest-projected one, both chances and the points it gives up; the cost of any departure the owner directed; and whether the change was approved, applied, and verified.
