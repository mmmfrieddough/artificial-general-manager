# How ESPN Projects a Backup Once the Starter Is Out

**Research date:** October 17, 2026.
**Status:** Dated observation. Not a specification, and it authorizes no
feature. Nothing here adjusts a projection ESPN has published; everything
estimates a figure ESPN has not published yet. §5's formulas, with their ranges
and later-week rule, are superseded by `docs/research/espn-projection-model.md`
§10.
**Method:** The September 29, 2026 reads of ESPN's PPR league template for
seasons 2018 to 2025 that `docs/research/espn-projection-accuracy.md` §1
describes, as the per-component weekly panel `espn-projection-movement.md`
built, plus a fresh read of the same template for 2026 on October 17 for the
check in §8. Five analyses ran on shared event tables, then an independent
recomputation and an adversarial review; a follow-up asked whether the
averages hide distinct cases, with its own recomputation. The formula was chosen
on 2018 to 2022 and tested on 2023 to 2025; the constants in use were then
fitted on all of 2018 to 2025, and their misses and ranges come from leaving one
season out at a time.

**Scope:** When a starter has no projection for a week his club plays, what ESPN
projects for the player it promotes, and what is visible before ESPN updates
that predicts it. Whether the starter will sit is a separate question; how ESPN
moves projections after a played game is in `espn-projection-movement.md` §4
and ADR 0097.

## 1. Events and definitions

**Derived.** For each club, position and week, the starter is the club's
highest projection at the position in its most recent earlier game week (the
reference week). An event is a week in which he has no projection while his
club plays and he is still on the club. The promoted player is the club's
highest projection at the position that week. Primary events leave out
returning-starter swaps (the reference week's top was himself a fill-in) and
starters who played without a stored projection.

Primary events, 2018 to 2025: RB 265, WR 237, TE 230, QB 199. Week 1 of 2023 has
no projections and is left out; week 18 is left out.

Workload is projected opportunities: carries plus targets for RB, targets for
WR and TE. Projected points rebuild from the components with a correlation of
0.99996.

## 2. How much of the starter's workload the promoted player gets

**Derived.** At RB the promoted player's projected workload is a median 0.89 of
the starter's (10th to 90th percentile 0.62 to 1.23). The more of the work he
already had, the more of the starter's he gets:

| His previous workload, as a share of the starter's | His workload once promoted, as a share of the starter's | Events |
|---|---|---|
| under 20% | 0.71 (middle half 0.63 to 0.81) | 60 |
| 20% to 40% | 0.83 (0.74 to 0.90) | 72 |
| 40% to 60% | 0.93 (0.82 to 1.02) | 66 |
| over 60% | 1.16 (1.02 to 1.33) | 67 |

The last row is mostly committees, where the "backup" was nearly a co-lead.
The promoted player ends with a median 0.60 of the club's RB workload, against
the starter's 0.64.

**Derived.** Everyone moves up a slot. The next back usually takes over the
promoted player's old role, and a clean handover, the promoted player gaining
0.6 or more of the starter's workload while nobody else gains much, is rare: 3%
of RB events on a strict definition, 11% on a loose one, and 5.6% in 2023 to
2025.

**Derived.** Backs ESPN was not projecting before the absence, mostly the
club's own third back, picked up under 10% of the starter's workload in 34% of
RB events, between 10% and 50% in 45%, and a majority in 21%. The spread is
continuous, not two groups. Backs who joined the club after the reference week
took a majority in 5 of 265 events. When a previously unprojected back took a
large part, the promoted player carried about 0.80 of the starter's workload.

## 3. Rates per touch

**Derived.** ESPN keeps the promoted RB's own yards per carry, catch rate and
yards per catch: their pull toward the starter's is 0.12 (interval -0.04 to
0.28). His touchdown rate moves partway toward the starter's (pull 0.43),
consistent with inheriting the goal-line role, and the mix of carries and
targets moves about 0.4 of the way. The promoted back's points per opportunity
end a median 0.97 of the starter's. The gap between the two figures is mostly
workload: workload explains 82% of it at RB, 89% at WR and 94% at TE; at QB the
gap is mostly efficiency (74%).

## 4. Against the starter's projection

**Derived.** The promoted RB's figure is a median 0.86 of the starter's
reference figure (10th to 90th percentile 0.59 to 1.22; 95% interval for the
median 0.82 to 0.91), below 1 in every season at every position. It is 0.86 at
WR, 0.72 at TE and 0.89 at QB. By the starter's share of the club's RB workload:
1.14 behind a starter under 0.55 (the promoted back outprojected him in 75% of
those events), 0.88 between 0.55 and 0.70 (28%), and 0.71 at 0.70 and over (2%).
Starters projected 16 or more were replaced at 0.72.

**Derived.** Inheriting the starter's figure overshoots ESPN's promoted figure
on 2023 to 2025 by a median 1.96 at RB, 3.22 at WR, 2.87 at TE and 2.13 at QB.

## 5. Estimating ESPN's figure before it updates

**Derived.** With H the starter's and B the backup's final projections for the
reference week, their club's last game before the absence, the first
week of an absence is estimated as:

| Position | Estimate | Median miss (one season left out) | 80% range for a first promotion, ESPN minus estimate |
|---|---|---|---|
| RB | 5.31 + 0.293 H + 0.482 B | about 1.4 | -3.1 to +2.5 |
| WR | 2.59 + 0.203 H + 0.650 B | about 1.0 | -2.2 to +1.8 |
| TE | 2.65 + 0.189 H + 0.613 B | about 1.0 | -1.9 to +1.6 |
| QB | 10.48 + 0.227 H | about 1.2 | -2.4 to +1.7 |

Fitted on 2018 to 2022 alone, the RB constants are 5.70 + 0.297 H + 0.428 B, and
on 2023 to 2025 first promotions ran a median 0.4 under the estimate (range -3.3
to +1.3), so the constants are refit each season. For a repeat promotion the RB
range is -2.6 to +2.7.

**Derived.** For a later week of the same absence, the backup's promoted figure
from the week before is the estimate, with no fitting: median miss 1.41 at RB
against 2.02 for estimating afresh, range -3.5 to +2.9 (147 events). The range
is -2.3 to +1.6 at WR (111 events), -1.9 to +2.1 at TE (129) and -2.3 to +2.1
at QB (113).

**Derived.** Moving that figure by how the promoted game went does better. The
two inputs are his actual share of his club's opportunities at the position in
that game minus the share his promoted projection gave him, and his points
minus that projection; opportunities are carries and targets at RB and targets
at WR and TE. Fitted by median regression, leaving one season out:

| Position | Estimate | Median miss, against the figure alone | Seasons better | 80% range |
|---|---|---|---|---|
| RB | figure - 0.26 + 8.12 × share gap + 0.102 × points gap | 0.94 against 1.41 | 8 of 8 | -2.0 to +1.7 |
| WR | figure - 0.50 + 3.36 × share gap + 0.095 × points gap | 0.77 against 1.09 | 6 of 8 | -1.3 to +1.5 |
| TE | figure + 0.07 + 0.97 × share gap + 0.120 × points gap | 0.75 against 1.01 | 7 of 8 | -1.8 to +1.5 |

At QB neither input moves it. Rerunning the first-week formula on the later
week's figures does worse than the figure alone (2.02 at RB), and blending the
two adds nothing. The inputs are final stored figures, as everywhere here; the
box score is known by Tuesday.

**Derived.** Baselines on 2023 to 2025: inheriting the starter misses by a median
2.5 at RB; a fixed fraction of the starter misses by 2.7 and swings from 3.2 low
behind committee leads to 2.0 high behind bell-cows. A workload-times-efficiency
estimate, the starter's workload at the backup's rates per touch, misses by
about 1.6 and adds nothing to the two-number formula, whose B carries how
clearly the backup is the number two.

**Derived.** Where the backup had no projection in the reference week, a
starter-only formula (RB 9.63 + 0.197 H, WR 5.57 + 0.422 H, TE 4.28 + 0.192 H)
runs high by a median 1.4 at RB, 0.9 at WR and 1.1 at TE.

**Derived.** Against points actually scored, the estimate misses by a median 6.0
at RB against 5.7 for ESPN's own promoted figure. Game noise dominates both.

## 6. What a Tuesday can tell

**Derived.** Two things are predictable before ESPN updates; how much of the
work the promoted player gets is not.

- **Whether the club's current number two is the player promoted.** In about
  one RB event in five he is not, and the promoted player then lands a median 7
  points under the estimate made for the number two. Test AUC 0.74 from the
  depth chart's shape, 0.82 with every signal. The best single signal is the
  number two's actual share of the club's RB touches in the last game: someone
  else was promoted in 40% to 50% of events when it was 0.24 or less, and in 5%
  to 13% when it was over 0.46. In about a quarter of the misses the number two
  was himself out, which a Tuesday read of his status shows. Naming instead
  the club-mate with the most of the last game's work picks the promoted
  player in 81% of RB events against 79% for the number two by projection
  (265 events, his last game's projection standing in for Tuesday's), 79% against 76% at TE, 70% against 75% at WR: no better
  overall, so he is the fallback rather than the pick. Where his share
  was 0.24 or less, ESPN's figure for him landed from -9.1 to +1.3 around the
  first-week estimate made for him eight times in ten (87 events), leaving one
  season out and counting his figure as nothing where ESPN stopped projecting
  him.
- **Whether a back ESPN was not projecting takes a big part** (0.4 or more of
  the starter's workload): test AUC 0.68 to 0.73. It happened in 49% of events
  when ESPN projected only two club backs, 27% with three and 14% with four.
  Where it projected only two, that range for the number two was -8.3 to +2.5
  (53 events).

For events these signals mark as clean, such as a number two with over 0.46 of
the last game, the range around the estimate narrows from about 10 points to 5
or 6 in 2023 to 2025. No signal visible on Tuesday predicts a
larger share or a clean handover, and conditioning the formula on a "clean
number two" moves the estimate by about 0.1 point without improving it.

## 7. Return weeks and how long absences last

**Derived.** An RB starter returns at about 0.95 of his level after one missed
game, 0.90 after two, 0.85 after three or four, and 0.71 after five or more,
against matched healthy starters. A return figure under 0.7 of his level marks a
timeshare. The backup falls back near his old role figure, keeping a median 12%
of his promotion gain. Absences last a median two club games.

**Derived.** When the starter was at or above the 8-team starter line, his
promoted backup fell below it in 57% of RB events, 58% at WR, 92% at TE and all
QB events. How many of the players in between were available is not measured.

## 8. The 2026 Jets check

**Observed**, from the October 17, 2026 read. Breece Hall had no projection in
weeks 4, 5 and 6, so week 4 was the first week of the absence. Braelon Allen's
projected workload was 0.87, 0.93 and 1.05 of Hall's healthy load in those
weeks; Allen's previous workload was 0.43 of Hall's, the band whose median is
0.93. Isaiah Davis, unprojected in weeks 2 and 3, was projected for about half
of Hall's workload in weeks 4 and 5 and a third in week 6, then dropped out of
the projections. In the games Allen had all 16 Jets RB touches in week 4 and 28
of 32 in week 5, against Hall's usual 20.

**Derived.** With the rule for each week: week 4, the first-week formula gives
13.23 against ESPN's final 12.74; week 5, last week's figure gives 12.74 against
14.10, and moved by his week 4 (all of the work against the 62% projected,
4.0 points under) 15.21; week 6, it gives 14.10 against ESPN's current 14.49. All three fall inside
their ranges.

**Observed**, in an installation's conversations. On the Tuesdays of weeks 5
and 6 ESPN projected Hall (16.36, then a reduced 14.05) and kept Allen at his
backup figure (6.81, then 6.76). Those were ESPN's projections for the branch in
which Hall plays, not stale figures: after Wednesday's practice report ESPN
listed Hall Doubtful, withdrew his projection and raised Allen.

## 9. Limits

- History holds only ESPN's final pregame figures, so every input above comes
  from the reference week, which a Tuesday estimate can read as it is. What
  ESPN shows on a Tuesday, and how long it takes to update after a ruling, are
  seen only in the two 2026 Jets weeks, both later weeks of the absence.
- The chance that the starter sits is not estimated here, and it matters to a
  claim as much as the level.
- At WR the promoted WR2's bump is small (median 1.9 points), and the receiver
  who enters lineups is often deeper or newly projected; the estimate does not
  cover him. QB events mix benchings with injuries, and ESPN has carried token
  or no projections for backup quarterbacks since 2022.
- The constants were fitted on full-PPR figures; a league scored differently
  needs a refit, which the projected components allow.
- Test samples are small: 72 RB events in 2023 to 2025, 24 of them repeats.
