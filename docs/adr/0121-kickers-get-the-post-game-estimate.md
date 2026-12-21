# ADR 0121: Kickers get the post-game estimate

**Status:** Accepted; amends ADR 0119. Amended by ADR 0143
**Date:** December 8, 2026

## Context

ADR 0119 gave the post-game estimate to skill players and defences and none to kickers, since the steps ESPN takes on a kicker's own figures were not wired. `docs/research/espn-projection-model.md` recovers them (§4, §5): a club's field-goal level follows its attempts per drive when a game is taken in unless it is typed, a review may type it afresh, and every kicker's skill moves with the league's kicks at most full passes.

Held out by week over 2026's weeks 5 to 12, predicting ESPN's lines after a game from the steps still to come missed by 0.365 points per kicker-week against 0.649 for the figure left as it stood, and to the next kickoff, over weeks 5 to 11, by 0.424 against 0.694. Defences gain a little with them, since a defence's points allowed include the opposing kicker's.

## Decision

**A kicker's estimate follows the same rules as every other player's.** His stale week gets this system's prediction of ESPN's coming figure, scored by the league's rules, and there is none for an unknown week or while a game is in play.

**Every input still comes from ESPN.** Each field-goal try's distance and result come from the play text of its game summary, which matched the public play-by-play in every kicker-week of weeks 1 to 12.

**The rules are chosen as ADR 0119's are.** The field-goal level and the kicker skill formula are exact rules. Whether a review leaves a level typed is a stand-in fitted on every recorded week, and past 40 own tries the skill formula is an assumed form until a kicker reaches one (#617).

## Consequences

- The typed field-goal regime's coefficients join the constants fitted on 2026 alone that are read again before 2027 (#616).
