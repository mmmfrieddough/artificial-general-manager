# ADR 0115: A ruled-out starter's replacement is estimated on ESPN's projection arithmetic

**Status:** Accepted; amends ADR 0106; extended by ADR 0144
**Date:** December 6, 2026

## Context

ADR 0106 allows an estimate of the figure ESPN will give the club-mate it promotes when it rules a starter out, from a deterministic tool built on measured ESPN behaviour. The tool used formulas fitted in points: the starter's and the backup's projections for their club's last game in the first week of an absence, and the backup's promoted figure moved by a usage move in a later week.

The model behind ESPN's weekly projections has since been recovered (`docs/research/espn-projection-model.md`). A ruling on a running back, receiver or tight end moves the club's shares of its targets and carries and leaves the club's totals and the promoted player's own rates per touch in place. A ruling on a quarterback moves the passer line and often the club's touchdown total. So the replacement's line follows from the club's own arithmetic plus stand-ins for what no line shows before the ruling: the share a promoted player takes over, a promoted quarterback's volume and rates, and in a later week how far ESPN steps its own promoted shares toward the game just played.

Each season from 2018 to 2026's week 12 was estimated on stand-ins chosen and fitted on the other seasons, and the old formulas were refit the same way. Median and mean misses against ESPN's promoted figure, in PPR points:

| Case | Rebuilt | Old formula refit | Verdict |
|---|---|---|---|
| Running back, first week | 1.23 / 1.45 | 1.35 / 1.70 | better by the mean |
| Receiver, first week | 0.78 / 1.06 | 1.03 / 1.28 | better |
| Tight end, first week | 0.68 / 0.89 | 0.95 / 1.15 | better |
| Quarterback, first week | 1.19 / 1.47 | 1.21 / 1.48 | a tie |
| Running back, later week | 0.83 / 1.16 | 0.99 / 1.30 | better by the mean |
| Receiver, later week | 0.64 / 0.97 | 0.84 / 1.10 | better by the median |
| Tight end, later week | 0.52 / 0.65 | 0.67 / 0.85 | better |
| Quarterback, later week | 1.18 / 1.37 | 1.19 / 1.44, the figure alone | a tie |

A tie goes to the exact form, so no formula is kept, not even as a fallback. The later weeks were measured on stored seasons, which hold no state from inside a week. Live, the week's club totals and rates are read from ESPN's coming-week lines, where its update after the game has already landed. On 2026's events that read tied the research's own prediction of that update.

## Decision

Every backup estimate is the replacement's line rebuilt on ESPN's arithmetic and scored by the league's own rules:

- **A running back, receiver or tight end in the first week of an absence** takes the share the stand-in gives him, on the club's totals for the coming week and his own rates.
- **A quarterback in the first week** gets the passer arithmetic with its stand-ins, which read the starter's figures for the club's last game. The club's change from that game to the coming week is passed through whole. His own most recent projected line of 15 or more attempts since 2018 is read as his history where he has one.
- **A later week** starts from ESPN's own promotion for the club's last game. A running back's, receiver's or tight end's shares step toward his shares of that game, on the coming week's totals and rates. A quarterback's figure moves by how far his game beat it per touch.

The club's last game is read by the club each player played for in it, from ESPN's result for that game. Where a line cannot be rebuilt, the tool gives no estimate and says why: a club whose last game shows no passer line, or a league scoring a stat ESPN shows on the replacement's line that the rebuilt line cannot carry.

The stand-ins are chosen and fitted on every stored season through 2026's week 12. The season in progress is pooled in because it did not stand apart from the others when each was left out. The ranges are the 10th and 90th percentiles of those left-out misses.

Everything else ADR 0106 decided stands. The estimate is labelled as this system's estimate of ESPN's coming figure, it is never below the replacement's figure for the branch in which the starter plays, and the tool refuses it once ESPN has re-projected the starter. No add, drop or trade rests on it while waiting for ESPN's figure is possible.

## Consequences

- The stand-ins are re-chosen and refit between seasons by the same leave-one-season-out over every stored season, and their ranges with them.
- The estimate reads the club's whole skill group and its opponents' defences for the last game, every club's lead passer that week for a quarterback, and a replacement quarterback's earlier seasons until it finds his last start.
- Where one week's carry shares solve more than one way, the passer's designed share as ESPN last typed it decides.
