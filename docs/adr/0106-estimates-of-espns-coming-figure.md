# ADR 0106: Where ESPN's projection will land may be estimated for a change of role and for a branch ESPN has not priced

**Status:** Accepted; amended by ADR 0115, which estimates every replacement on ESPN's projection arithmetic and retires the fitted formulas, by ADR 0119, which estimates a played game's update on the same arithmetic, and by ADR 0192, which ends the ban on another forecast of the player
**Date:** October 17, 2026
**Amends:** [ADR 0011](0011-espn-projection-authority.md), [ADR 0097](0097-estimated-pending-projection-updates.md)

## Context

ADR 0011 makes ESPN's projection the only forecast of a player. ADR 0097
allowed one estimate beside it, where ESPN's projection will move once it takes
in a played game, because that forecasts ESPN rather than the player. For a
starter who may be ruled out, the strategy then said never to supply a number:
test the decision across the values the backup's figure could take, but name
none of them.

On a Tuesday that leaves the agent with nothing useful. ESPN still projects the
questionable starter and keeps his backup at a backup-role figure until the
ruling, usually after Wednesday's practice report, while the claims for the
week's main run must be filed before 3 AM Wednesday. For the 2026 Jets the
honest range under the old rule ran from the backup's 6.8 to the starter's 16.4,
and the owner corrected the agent by hand both weeks.

The owner's intent behind ADR 0011 is narrower than its wording had become: this
project never claims a better forecast than ESPN's, so "ESPN projects him for X
but he is really worth Y" is never said, whatever the reason. Estimating where
ESPN's own figure will land is a different claim.

`docs/research/espn-backup-promotion.md` measured it over 931 promotions in
2018 to 2025. The promoted player takes over most of the starter's workload,
about nine tenths of it at RB, at his own rate per touch, and two numbers
known on a Tuesday, the starter's and the backup's projections for their club's
last game, estimate ESPN's promoted figure with a median miss of about 1.4 points
at RB, against 2.5 for inheriting the starter's figure. For a later week of the
same absence, the backup's last promoted figure does as well, and moved by how
much of the work he had in that game and how he scored, better: 0.94 at RB.

## Decision

**The line runs between a claim about the player and a claim about ESPN.** A
competing forecast of the player stays prohibited, as ADR 0011 says.

**An estimate of ESPN's coming figure is allowed in two cases:** when something
ESPN has not taken in has already happened, a played game (ADR 0097) or a change
of role such as a starter ruled out; and when a branch ESPN has not priced must be
planned, such as the week in which a questionable starter sits.

**Every such estimate comes from a deterministic tool built on measured ESPN
behaviour**, never from the agent's own view of the player. It is labelled as
this system's estimate of ESPN's coming figure, it gives way to ESPN's figure the
moment that lands, and the tool refuses it once ESPN has re-projected the player.
It is used to plan, to weigh, and for a decision that cannot wait, such as a
claim that processes before the ruling. No add, drop or trade rests on it while
waiting for ESPN's figure is possible.

**The projections tool gives the backup estimate** for a starter ESPN still
projects but who may sit: a central figure, an 80% range, and a warning where
the club's current number two may not be the player ESPN promotes, with the
club-mate who did more of the last game's work as a second, fallback entry. It
uses the fitted two-number formula on both players' projections for their
club's last game, or, where the starter missed that game and ESPN had already
promoted the backup, his figure for it moved by his share of the work and his
points in it. No estimate falls below the backup's figure for the branch in
which the starter plays, since a promotion raises it. A backup never inherits the starter's
projection, and when ESPN projects a starter back after an absence, the backup's
figure that week is ESPN's branch in which the starter plays.

**The players list can be narrowed to those backups**, every player next in
line behind a starter ESPN designates questionable, doubtful or out while still
projecting him, each with the estimate. A backup's worth to a team is his figure in the branch where the starter
sits, whoever rosters the starter, so the search for one runs over the whole
pool in one read rather than over starters the agent thought to name.

## Consequences

- The strategy's line that no number may ever be supplied for a starter ruled
  out is rewritten to this rule.
- The constants drift: 2023 to 2025 ran about 0.4 points under the 2018 to 2022
  fit, so a refit belongs to each season's work.
- The estimate is weakest at WR, where the receiver who enters lineups is often
  deeper than the WR2, and at QB, where benchings mix with injuries.
- The chance that the starter sits is a separate input; this record covers only
  the figure in the branch where he does.

## Alternatives rejected

- **Inheriting the starter's figure.** It overshoots ESPN's promoted figure by
  about 2 points at RB and 3 at WR and TE.
- **The starter's workload at the backup's rates per touch.** It explains the
  mechanism but predicts worse than the two-number formula.
- **Predicting the backup's points directly.** That is the competing forecast
  ADR 0011 rules out, and against points scored the estimate of ESPN's figure
  already misses by about as much as ESPN's own promoted figure does.
