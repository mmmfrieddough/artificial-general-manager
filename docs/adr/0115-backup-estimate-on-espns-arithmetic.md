# ADR 0115: A ruled-out starter's replacement is estimated on ESPN's projection arithmetic

**Status:** Accepted; amends ADR 0106
**Date:** December 5, 2026

## Context

ADR 0106 allows an estimate of the figure ESPN will give the club-mate it promotes when it rules a starter out, from a deterministic tool built on measured ESPN behaviour. The tool used a formula fitted on 2018 to 2025 figures in points: the starter's and the backup's projections for their club's last game.

The model behind ESPN's weekly projections has since been recovered (`docs/research/espn-projection-model.md`). A ruling moves the club's shares of its targets and carries and leaves the club's totals and the promoted player's own rates per touch in place, so his figure follows from the share he takes over. That share is the only unknown before the ruling. A form fitted on ESPN's 2018 to 2022 promotions stands in for it, and the club's arithmetic does the rest. Held out on 2023 to 2026, with every share read from ESPN's own lines as an installation reads them, the median and mean misses against the formula's are:

| Position | Median miss | Mean miss |
|---|---|---|
| Running back | 0.95 against 1.20 | 1.22 against 1.53 |
| Receiver | 0.81 against 1.01 | 1.05 against 1.26 |
| Tight end | 0.71 against 0.91 | 0.87 against 1.10 |

Because points are scored from the rebuilt line, the estimate itself needs no refit for a league scored differently.

## Decision

For a running back, receiver or tight end in the first week of an absence, the estimate is the replacement's line rebuilt on ESPN's arithmetic. It is built from the club's lines and box score for its last game and ESPN's lines for the coming week as they stand before the ruling, scored by the league's own rules. Its range comes from the stand-ins' misses in PPR, with each season left out.

The fitted formula stays for a quarterback, where the rebuilt form only ties it, for a club whose last game shows no passer line, and for a league that scores a stat the rebuilt line does not carry. A later week of an absence keeps the promoted figure moved by how the game went, since the rebuilt form there needs ESPN's post-game update predicted first.

Everything else ADR 0106 decided stands. The estimate is labelled as this system's estimate of ESPN's coming figure, it is never below the replacement's figure for the branch in which the starter plays, and the tool refuses it once ESPN has re-projected the starter. No add, drop or trade rests on it while waiting for ESPN's figure is possible.

## Consequences

- The stand-ins are refit only between seasons, on complete seasons, never on a partial one.
- The estimate reads the club's whole skill group and its opponents' defences for the last game, where the formula read the starter and his position's club-mates.
