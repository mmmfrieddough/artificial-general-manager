# ADR 0119: The post-game estimate runs the update steps the history shows still to come

**Status:** Accepted; supersedes ADR 0093 and amends ADR 0091, ADR 0097 and ADR 0106; amended by ADR 0121 and ADR 0143
**Date:** December 8, 2026

## Context

ADR 0097 estimates where ESPN's projection will move once it takes in a played game, by a measured share of each stat's surprise. ADR 0091 judges whether it has yet from how the coming weeks' projected roles lean, and ADR 0093 sharpens that with a snapshot of them taken at each final whistle.

`docs/research/espn-projection-model.md` has since recovered the arithmetic behind ESPN's weekly lines and the steps by which it takes a game in (§4): the club's volume and each player's share of it at the first full pass after the game, his rates and the league's re-rating of the defences at the first rate pass at or after that, and a review of typed club and defence values, usually on Monday. The steps land in separate passes at hours that move from week to week, and the projection history every installation keeps (ADR 0114) shows each pass as it lands.

Held out by week over 2026's weeks 5 to 12, predicting ESPN's settled lines from the lines it showed after a game, by running only the steps still to come, missed by 0.63 points per skill player-week, against 0.70 for the per-stat shares and 0.87 for the figure left as it stood. To the next kickoff, over weeks 5 to 11, it missed by 0.85, against 0.96 and 1.12. For defences, which ADR 0097 left alone, the post-game miss fell from 0.40 to 0.31.

## Decision

**The estimate is ESPN's figure itself, predicted, never ESPN's figure plus a move.** From the lines ESPN shows now, the projections tool runs, for the player's club, only the steps the history says have not landed, on ESPN's own arithmetic, and scores the result by the league's rules. A step applied twice moves the figure again, so a club whose steps the history cannot place gets no estimate.

**Every input comes from ESPN**: its lines and their history, each game's box score, drive chart and play text from its public game summaries, the season's results, and each player's fumbles and touches over the four seasons before, from its stored season lines and playoff box scores. Each number in the arithmetic is chosen by the rule settled on #627: an exact rule is kept whatever it scores, a fitted number in ESPN's own formula is fitted on all the data that holds it, and a stand-in for a typed value or an uncracked calculation is whatever predicts ESPN best on weeks held out of its fit.

**Freshness is read from the history, and has three values.** A projection for a week after the played one is `stale` from the kickoff of a game whose clubs' lines it reads, the player's club's or that week's opponent's, until ESPN has run every step of its update for that game; `unknown` where the history cannot place those steps or nothing could be read; and `fresh` otherwise. A week's own projection is the one in force at its kickoff, and is `fresh`. The old check's other verdicts are retired: `likely fresh`, since the history shows each step land; `not played`, since a game not yet played holds nothing ESPN could have missed; and a kicker's own, since his projection moves in his club's passes.

**The estimate is always given.** For every week, the projections tool returns ESPN's own figure where the projection is fresh and the predicted one where it is stale, so it is the figure to read first. There is none where neither can be said: an unknown week, a game still in play, a kicker's stale week.

**Defences get an estimate. Kickers get none yet**, since the steps ESPN takes on a kicker's own figures are not wired.

**The final-whistle snapshots stop**, and the events service no longer watches the games feed: once the history answers whether a game is in, nothing reads them.

What ADR 0097 and ADR 0106 decided about using an estimate stands. It is labelled as this system's estimate of ESPN's coming figure, it gives way to ESPN's figure when that lands, and no add, drop or trade rests on it while waiting for ESPN's figure is possible.

## Consequences

- The estimate reads ESPN without a login, from the installation's own address. The first in an installation reads every game summary of the season so far and four earlier seasons' stored lines and playoff box scores, about 300 reads taking most of a minute. Those are kept for a season, and later estimates reread only the played week's games and the season's results.
- The estimate is figured as of the history's latest read and shared until the next one. A game that ended after that read is `unknown`, and so is every game that ended while the recorder was down.
- The steps are read off the history by thresholds set on 2026's weeks 5 to 12: a full pass is a run of rewrites no more than ten minutes apart touching at least 30 kickers and 30 defences. In three of those weeks the reading took some clubs' typed review for still to come after it had landed, and running it again cost up to two hundredths of a point per skill player-week in the states it misread. A season in which ESPN changes how it batches its passes needs them read again.
- Ten of the arithmetic's inputs have no recovered rule and keep fitted stand-ins, and the constants fitted on 2026 alone are re-read before 2027 (#616).
