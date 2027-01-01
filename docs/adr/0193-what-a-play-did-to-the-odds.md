# ADR 0193: The matchup page says what a play did to the odds, and how current they are

**Status:** Accepted. Amends ADR 0177 and ADR 0179. Amended by ADR 0197
**Date:** December 31, 2026

## Context

The page showed a whole percent that moved for two reasons that looked alike: a play, and the same moment drawn more often. Nothing said which play had moved it, how closely it was known, or that plays had arrived it did not count yet.

A play redraws its own game alone, so its effect can be measured against the same runs of every other game. That leaves the error of the changed game's own runs, before the play and after it. With several games to come it is a few tenths of a point. In the last game of a matchup it is most of what there is: about 4 points with 1,000 runs on each side, and 1.4 with 10,000.

## Decision

A play's effect on a matchup is the win chance with only its game moved on, less the chance last shown before it, with the other games' runs and the lineups as they were then. Its score and stat lines add to it as they arrive. Plays first shown together share one effect, and the page says how many they are.

An effect is given only when it is at least half a point and well clear of its own error, which is worked out for each. Once given it stays as it is until closer runs differ from it by more than their error. The last play in each game that had one stays on the page under the plays that did not.

A change of projections, rosters, or a player's pregame designation is never counted in a play's effect. A play that arrives with one has no number. An injury report during the game is left out when it arrives apart from a play, and counted when the two arrive together.

The win chance is given to a tenth of a percent. The range that would hold it 95 times in 100 over endless runs is kept with the odds and not shown. It says nothing about how far the model is right, and beside the chance it reads as if it did.

The page counts the plays it has read since the moment each game was last counted, and says so once the first has waited five seconds. Timeouts and the ends of periods are not counted. A play with an effect of a point or more moves the needle quickly and is marked for a moment. Anything else moves it slowly.

## Consequences

- An effect and the change in the number beside it need not match, since other games and closer estimates move the number too.
- Early in the last game's updates only a large play has an effect, and a smaller one can gain it as its runs are drawn.
- Effects are held in memory. After a restart a game has none until its next play.
- The first play of a game has none if it is counted together with the kickoff, before which lineups could still change.

## Alternatives rejected

- The difference between the two numbers shown: it counts every other change, and most of the error of the games that did not change.
- One cutoff for every effect: it would hide real ones with many games to come and invent them with one.
- Drawing the moment between a play and an injury report that arrive together: it would hold up the odds.
