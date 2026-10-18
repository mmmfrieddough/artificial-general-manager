---
name: weekly_roster
description: Builds the best roster the team can get, the lineup it needs this week, the bench it should hold, and the waiver claims or adds that get there, then compares that with the claims already pending and asks the owner only for what changes. Use it for the weekly plan, for both checks before every waiver run, and when the owner asks to go through the roster or the claims.
user-invocable: true
---

# Weekly roster pass

This settles the roster: the lineup the team needs this week, the bench around it, and the claims or adds that get from the roster it has to that one. Trades are outside it.

It runs the same way whenever it runs. Its biggest run is the weekly plan, once the week's last game is over and while the claims for the next run, the week's main one, can still be filed. Both checks before every waiver run run the same pass: on most nights a check is the first look at the players clearing at that run, and on the night of the week's main run it finds the claims the weekly plan filed. What a run did is the `waiver_results` skill's to read, an hour after it.

The claims pending at ESPN are the only plan that persists. Every run works from the league as it stands: what an earlier run concluded is in the pending claims, in `APPROVALS.md` as an approval for later, or nowhere.

## Procedure

1. Read what every part works from: how the league acquires players and its waiver order, the scoring period, your roster with injured reserve, the pending transactions, when the next waiver run processes, the standings, which set the posture, the holds in `USER.md`, and the approvals for later you hold.

2. Read the `week_targets` skill with the `read` tool and work through it here. It returns this week's target lineup, the targets in it with what each adds and his fallbacks, the doubts that matter, and the kicker and defense lines.

3. Read the `bench_review` skill the same way and work through it over the roster places week targets leaves. It returns injured reserve as it should stand and one ranked list of your players and the pool, with the cutoff and each slot's purpose.

4. Combine them into one target roster. This week's lineup comes first, then the bench in its order. A player wanted only for this week displaces a bench player only where what he adds this week beats what giving up the bench player costs. Write the result as three lists: the players to acquire, in order; the players to drop, the most expendable first; and the runners-up behind each acquisition.

5. Read the `acquisition` skill the same way and work through it with those lists. It returns the claims or adds, compiled and simulated, how the claims compare with what is pending, and the plan for after the next run.

6. Act on the comparison with what is pending:

   - The same claims in the same order, or in an order that differs only among near-equal claims: change nothing and say nothing.
   - The same claims in a better order: set it with `espn_reorder_waiver_claims` from the compiled `order`, which is yours to do, and say once that you did.
   - A change the owner's approval covers, given in this conversation or recorded in `APPROVALS.md`, goes ahead, and you say what you changed.
   - Anything else is asked, with the run's time as the deadline. Where no answer comes before the run, nothing changes.
   - Where the owner has not answered what you last asked, reaching the same conclusion says nothing, and reaching a different one says what changed.

   A problem the claim tool reports, such as an ineligible player in injured reserve, is said whatever else you conclude, since it makes every claim fail.

   A claim that can wait for projections still taking in a game waits: ask for it once they have, at the weekly plan or the next check.

7. When the owner approves, record the plan for after the run as approvals for later in the same turn, then file the claims through `acquisition` and read them back.

## What is yours

The projections, the target lineup, what each target adds and his fallbacks, the bench measure, the compiled claims and their simulation, and the comparison with what is pending are deterministic. Take them as they come.

Yours is where the news says more than a designation, the close calls at the cutoff, where a one-week need beats a bench hold, the order of the claims and what contention means for it, whether to claim at all, and what the message says.

## Reporting

A run whose claims are already pending as it would file them says nothing.

Otherwise one message, in this order: the lineup the plan produces, seat by seat, with what changes, the doubts that matter, and each target's fallbacks; the bench, with the cutoff and each slot's purpose; the claims, numbered, each chain together, with the close calls marked and why each went the way it did; the plan for after the run; and when you will check again. The lineup is there so the owner can picture the roster; the lineup checks set it, so it is not part of what you ask for. Ask for what needs approval and give the run's time as the deadline.
