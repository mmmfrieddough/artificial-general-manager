---
name: bench_review
description: Fills the bench slots this week's lineup leaves with the players likeliest to become starters for this roster, ranked together with every player the team can get, after putting injured reserve right. Use it as the second part of the weekly roster pass, when the pool gains a player worth judging against the bench, and when the owner asks about the bench.
user-invocable: true
---

# Bench review

Points scored on the bench count for nothing, so a bench slot holds a player likely to start for this roster later. The slots are scarce because any player not on one can be taken by another team.

## Procedure

1. Put injured reserve right first, because an ineligible player in an injured reserve slot makes every claim and add fail.

   A player there whose designation has gone leaves the roster invalid: activate him into a free roster place, with room at his position under the league's position limit, or, with none free, move an eligible player into the slot in the same move. Move a player of yours designated out or on injured reserve into an empty slot; a questionable or doubtful player may stay in one but may not move in. Fill an empty slot with the best eligible player you can get, judged on his later weeks: he lands on the bench first, so the add needs a free bench place at that moment, and the move into the slot comes after. With no free place, a player you picked up in the last 24 hours, as a free agent or by a claim, makes one for an eligible free agent: drop him on his own, add the free agent, move the free agent into the slot, and add the first player straight back, since a player dropped that soon goes to free agency rather than waivers. A claim cannot do this, since a player its drop releases at the run goes to waivers.

   A player in the slot is ranked with the bench on his later weeks. ESPN's first week projecting him is his expected return, and a week with no projection counts as zero for that week alone.

2. The candidates are your bench players this week's lineup does not need and the players nobody holds. Rank them together by the gap to the league's starter line per game, over the weeks each is projected to play: `espn_find_players` sorted by `line_gap` at each position, deep enough to reach well past your cutoff. Its default sort, points above the line, answers a different question and orders the top of a list differently.

3. Your players and the pool are judged on the same numbers. That the team holds a player is never a reason to keep him.

4. The cutoff is the number of bench places left once this week's required players and injured reserve are counted. Above it, keep or acquire; below it, release or pass. Every place is filled: an empty one is worth less than any player on the wire.

5. Weigh each close call at the cutoff: the gap per game first, then what each would add to this roster's lineup in the next few weeks on his weekly projections, such as a bye covered or a standout week.

6. Apply the holds in `USER.md`. Retire any whose end condition is met. A live hold keeps its player; where it blocks a move you would otherwise make, say what it costs.

## What is yours

The gaps to the starter line, the weekly projections, and every designation are deterministic. Take them as they come.

Yours is the close calls at the cutoff, how far a player stands clear of his position's pool, whether a rental is worth its slot, and whether a hold's condition still holds.

## Reporting

Run inside another skill, return your findings and send the owner nothing. The findings are injured reserve as it should stand, then one list of your players and the pool sorted by the bench measure, with the cutoff marked, each slot's purpose, and each close call with why it went the way it did.

Run on its own, give the owner the same. Where the bench should change, carry on with the `acquisition` skill, which asks for the write.
