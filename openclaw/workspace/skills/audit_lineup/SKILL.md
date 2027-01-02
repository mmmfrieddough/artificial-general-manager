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

3. A player ESPN publishes no projection for counts as zero, so the optimizer never starts him and leaves a seat empty rather than seat him. Where he is the only body left for a seat, ask for the lineup that requires him, which costs nothing, and say he is there because nothing else could go there.

4. A negative projection is the rare case where an empty seat is the better answer. A low positive number still beats zero, so never leave a seat empty to clinch a matchup. A change worth no points is still worth making where it keeps a seat swappable for longer.

5. `fantasy_search_lineup` finds who to start of the players who lock next, for the best chance to win this week's matchup, on the simulated games behind the matchup page. Recommend `likeliest` where the gain is more than twice its error, and `expected` otherwise, since a smaller gain may be none. It settles only that kickoff and leaves the later ones open, so run it at the lineup check ahead of each. `likeliest` and `expected` part mostly late, when the team is well ahead or behind. Where it gives no chance, recommend the highest-projected lineup and say why there is none.

   `expected` is the highest-projected lineup except where that one would wait on a late player in doubt and starting a surer one now is worth more. Say so where the two differ. `pickups` says what the chance assumes: a free agent your team adds in many of the simulated weeks before the next kickoff is cover worth raising with the owner now, with who he replaces and who is dropped. One added only before a later kickoff can wait.

   For a choice between two starters, ask `fantasy_calculate_win_chance` once with each whole lineup. Compare the two only where both count the same plays, and ask again where a play landed between them.

6. Price the lineup you would field without each selected player who might not play, in one call alongside the optimum it prices against and any lineup the owner has directed. Those prices are in points against the highest-projected lineup, even where you recommend the likeliest one. That is what says whether the doubt matters: where the replacement costs almost nothing, the decision is nearly free and does not need watching.

   His deadline is the earlier of his own lock and the last lock at which the replacement could still be seated. The second is usually the earlier, and missing it is how a fallback quietly becomes unusable while the player it covers is still unresolved, so settle him at the lineup check ahead of that lock rather than his own.

7. Report what you found before asking for anything. Where the owner has directed a lineup the numbers do not pick, give them the difference it costs: their direction stands, and what you owe them is its price.

8. Ask for the write. The deadline is when everything has to be finished rather than when it may start, so the owner's time to answer is inside it and not after it. Run the legality check again immediately before sending: an approval that took ten minutes to arrive was given against a league ten minutes ago, and a kickoff inside that window is what turns an approved change into an illegal one.

9. Send the change once with `espn_move_players`, as the `moves` the check just returned: each player to his `to_slot`, the bench where that is null. Read the roster back where it was accepted and where the outcome never came back: accepted is ESPN's account of what it did, and the account is not the state. A refusal leaves the lineup as it was and a write that never left leaves it the same way, so there is nothing to verify in either.

   Read the reason before calling an unsent write a fault. The lineup already standing as you asked is one of them and needs nothing further; the adapter holding back and writes being switched off are the two that leave a lineup you still have to set.

10. Leave nothing scheduled behind. An unresolved starter is settled at the lineup check ahead of his deadline, and a write whose outcome you still could not establish is read again by the next one; say which it is.

## What is yours

The feasible placements, the optimization and what it totals, the equal-total tiebreak, the likeliest lineup and the chances, the fallback lineups and their prices, the deadlines, the legality check, the write, and the classification of what the write did are all deterministic. Take them as they come.

Yours is whether a missing or aging number is material here, what the smallest useful follow-up is, whether an unfillable seat is worth an acquisition, and how to explain the lineup. What a player is going to score is never yours.

## Reporting

A lineup carries a deadline the owner can still act on, which is what makes a run with a change to make loud. A run that finds the lineup already correct and nothing unresolved says none of this.

What a finished run has to say: the league and the scoring period; the lineup as it stands and the one you recommend, seat by seat; the actionable total and the gain, with the locked contribution kept separate; the constraints that forced a placement; every unresolved starter with his fallback and the time to look again; any seat that cannot be filled; the deadline; where you recommend the likeliest lineup over the highest-projected one, both chances, the error of the gain, and the points it gives up; the cost of any departure the owner directed; and whether the change was approved, applied, and verified.
