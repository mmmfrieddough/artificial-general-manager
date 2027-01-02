# ADR 0200: Simulated managers decide at each kickoff and can add cover

**Status:** Accepted. Amends ADR 0169 and ADR 0195
**Date:** January 1, 2027

## Context

The matchup page and the lineup tools picked each run's lineup after seeing who sat all week. A Monday scratch brought in a player who had sat on the bench on Sunday. Neither let a manager add anybody, so a scratch with no cover left a seat empty that a real manager fills.

Replaying ESPN's recorded projections for weeks 4 to 16 of 2026 in drafted leagues, with a night-game starter made an even chance to sit, the two errors came to about the same size. Setting lineups at each kickoff without pickups missed a team's expected points by as much as before, now always too low. Adding pickups took most of the miss away.

## Decision

Each manager decides at each kickoff, committing only the players who lock then. He takes the choice with the most expected points, knowing who plays in the games about to start and only the chance of it in later ones. Nothing a run already holds reaches him early. Most absences of players in doubt are known from the club's final report. A healthy player's surprise absence is known from the inactive list, 90 minutes before his kickoff. Where a player's projection turns on a teammate who may not play, it counts as the average over that chance until the news is out.

A player who cannot play, who may not, or a seat nobody can fill can be covered from the bench or by a free agent still to play. That needs an open roster spot, an injured reserve slot for a player ruled out, or a drop of somebody who has not locked. A drop costs what he is expected to add over the rest of the season beyond the best free agent, a point later counting the same as a point now. Cover is added ahead of time where the place would cost more, or the player would have locked, by the time it is known to be needed. Two teams cannot add the same player, and who gets him is drawn for each run.

Every team plays by these rules, and no manager looks at the score or runs the simulation himself. They only have to represent what follows a decision. The decision itself is judged by playing it out.

The lineup search compares the choices at the next kickoff and leaves later ones open. ADR 0195 had it compare whole lineups, which fixes choices the owner can still change.

The tools name the pickups a chance rests on, who is dropped for them, and how often.

## Consequences

- An empty seat on either side now counts as the free agent who would fill it, which moves a matchup more than anything else here.
- A pickup is made only to cover somebody, and then for any gain beyond its cost, however small. It covers somebody where it adds more than it would if nobody were missing, on the same news. Ordinary upgrades, waiver claims, and planning across weeks come with simulated waivers.
- Working the choices out takes longer than drawing none of it did, most of all midweek, when every kickoff and injury report is still ahead. They are kept for as long as rosters, projections, and injuries stand.
- The installed season odds keep seeing every absence until they move onto simulated games.

## Alternatives rejected

- **Hearing a healthy player's absence from the final report.** It is when a real manager often would. Telling those absences apart took about 40% of the midweek work, and over two recorded weeks it moved a win chance by 0.2 to 0.3 points on average and 0.6 at most, less than the error of the draws.
- **Only stopping the hindsight.** It trades a chance that is too high or too low for one that is too low.
- **Letting every team have the best free agent without a place for him.** The totals come out about right, but waiting would always look free, so adding cover early could never be worth it.
- **Judging each choice by the chance to win.** It would run the simulation inside itself at every kickoff.
