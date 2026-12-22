# ADR 0122: A week ESPN pulled shows what ESPN projected before

**Status:** Accepted; amends ADR 0113; amended by ADR 0152, under which a hurt player's pulled weeks count for the chance he is back
**Date:** December 10, 2026

## Context

ADR 0113 counts a projection ESPN does not publish as zero everywhere, and leaves the chance that a player still plays to an estimate of ESPN's figure changing. ESPN pulls weeks often and gives many back. Over 2026's weeks 1 to 13 it pulled 807 player-weeks of skill players and kickers before kickoff; it restored 381 before kickoff, and 330 of those players played, as did 72 more in a week it never restored. ESPN's zero says nothing about what such a player scores when he plays, which is what pricing a return, a trade or a stash needs, and what the season model needs where a player is set to play.

Two ways of predicting the figure ESPN restores were measured on running backs, receivers and tight ends. ESPN's own last figure before the pull missed it by 1.35 points per restored week, over 386 weeks. A rebuild on ESPN's arithmetic, the club's lines while the week was pulled with the player's share from before put back, could be built for 142 of them, and there missed by 1.33 against 1.45 for the earlier figure: an edge within noise once counted player by player, at the cost of a second reading of ESPN's lines at every pull.

## Decision

**A week ESPN pulled, withdrawn or cut to a token, shows beside ESPN's figure what ESPN projected before it pulled the week**, in the league's scoring and with when it pulled it: the points the player scores if he plays after all. ESPN's figure still counts as zero wherever it stands for ESPN's projection; the earlier figure never replaces it.

**A player set to play in such a week scores it** in the season model, rather than nothing.

**The earlier figure is ESPN's own, and nothing is rebuilt.** A week pulled before the installation's history began shows none.

## Consequences

- What a player scores if he plays is half of what a pulled week is worth; the other half, the chance that he plays, stays the agent's judgement until a later decision gives it a number.
