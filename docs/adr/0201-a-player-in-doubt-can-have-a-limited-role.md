# ADR 0201: A player in doubt can have a limited role

**Status:** Accepted
**Date:** January 2, 2027

## Context

ESPN projects a Questionable player as if he were healthy. Those who played scored 13% less than healthy players with the same projection over eight seasons ([the evidence](../research/playing-through-injury.md)). Most of them had an ordinary game, and a few more than usual were barely used.

## Decision

In simulated games, a back, receiver, or tight end who is Questionable on his club's final injury report and was limited in its last practice, or missed it, can have a limited role. About one run in five has him on the field for less than his usual share of snaps, from most of them down to almost none, and his teammates take the work. His other runs do not change. During a game, the work he has had so far moves the chance either way.

It is drawn from fitted chances and never taken off his projection. Nobody else is marked down: not a player with no designation, one who practiced in full, or one just back from an absence. Marking down a healthy player is the worse mistake, and the evidence did not support it for any of them.

## Consequences

- Chances for this week's matchup and lineup count a player in doubt for less than ESPN does. The season odds do not until they are played on simulated games.
- Before a club's final report nobody on it is marked down, so a chance can move when the report comes in.
- Tight ends and backs have the same chances as receivers, since separate ones predicted later seasons no better.

## Alternatives rejected

- **Cutting every player in doubt by the average.** It takes as much from good games as from quiet ones, and too much from backs and tight ends.
- **One size of limited role.** Roles of several sizes described later seasons better.
- **Fewer touchdowns for receivers in doubt.** They scored fewer even in their usual role, but with the limited role in place, adding it did not clearly improve the forecasts, and it would lower every game they play.
