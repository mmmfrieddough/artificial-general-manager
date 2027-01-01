# How Often an NFL Player Sits, by Designation and Check Time

**Research date:** October 17, 2026.
**Status:** Dated observation. Not a specification, and it authorizes no
feature. Its figures come from past official NFL reports, except §8, §9, and
the 2026 rows of §10, §11, and §15, which read ESPN's tags as recorded in 2026; §11
reads the clubs' midweek reports from the web archive's captures of NFL.com,
and §12 and §13 ESPN's injury listings from its captures of ESPN.
**Method:** nflverse's official injury reports, weekly rosters, Pro Football
Reference snap counts, player stats and schedules for the 2016 to 2025 regular
seasons, retrieved October 17, 2026 (nflverse rebuilds them; the 2025 injuries
file was last rebuilt September 7, 2026), built into one table of 100,390
player-weeks, each column labelled by the first check that could see it. Three
analyses and a synthesis ran on it, then two independent recomputations, one on
a table rebuilt from the raw files; their corrections are applied throughout
and listed in §7. Rates are sat/n, then the Wilson 95% interval in points.

**Scope:** How often a QB, RB, WR, TE or kicker sits, given what is visible at
the weekly roster pass on Tuesday and the waiver checks before a Wednesday
waiver run, at the Friday-evening check, and at the lineup checks on game day.
Not team defenses, nor what ESPN projects for the player who replaces him.

## 1. Definitions and what each check sees

**Derived.** A *regular* is a QB, RB, WR or TE whose offensive snap share
averaged 0.5 or more over his last four games on the active roster, counting a
game he did not play as 0 unless he was designated for it and skipping games on
a reserve list, so a starter back from injury keeps his role and a benched
fill-in loses it. Kickers use their special-teams share, 0.15 or more (0.1 in
the Friday kicker row). *Sat* means no offensive snap (kickers: no
special-teams snap), so a partial game counts as played. Week 1 and the final
regular-season week, full of rested starters, are left out.

| Check | Visible then | Reconstructed from |
|---|---|---|
| Tuesday: the weekly roster pass and the waiver checks before a Wednesday run | No report for a Sunday or Monday game until Wednesday afternoon; a Thursday game's Monday and Tuesday practice reports | Last week's final official designation and last practice line, whether he played, his snap share against his usual (his mean share over his last four games played before last week), rest days, reserve status at last week's game |
| Friday evening | The final report for Sunday games: Out, Doubtful, Questionable or no status, and the last practice line. Thursday games had theirs on Wednesday; Monday games get theirs on Saturday | That report as of its own day, from the injury file's last-change date (the day only, since the 2016 to 2020 clock looks shifted by hours); a record changed later (112 of 14,508 in 2016 to 2024) is read as unknown, or as unlisted if he was added after the last practice |
| Game day: a lineup check 30 minutes before each kickoff group | Inactives, out about 90 minutes before each kickoff | Game-day roster status, recorded from 2019 week 5 |

No public archive of ESPN's past tags was found, so the Tuesday rows are keyed
to last week's official final designation; §8 is the first look at the tags
themselves, from this season's recording. That no archive exists, and that the
tag is usually built from that designation, are **Untested**. Also
**Untested** here, since it was reported to the study rather than read from the
recorder §8 uses: in 2026 ESPN showed Breece Hall Out on
Tuesday of week 5 and Doubtful by that evening, and Out on Tuesday of week 6
and Questionable by that evening, leaving last week's designation before any
report. Beyond the tag, news and reserve moves, the Tuesday checks see the same
inputs for a Sunday or Monday game.

## 2. Tuesday, for a Sunday game

**Derived.** Regulars not on a reserve list at last week's game; one moved to a
list since then stays in his row as a sit. Out rows use 2021 to 2025, because
that rate fell in 2020 (§7); the others use 2016 to 2025 and held across eras,
except the two Questionable reduced-share rows, too small to tell (all
positions, 2016 to 2020 against 2021 to 2025: under half his usual 56.3%,
27/48, against 40.4%, 21/52; 50% to 75% 13.6%, 11/81, against 26.7%, 20/75,
p = 0.046). *No designation* is on last week's report without a game status, or
not on it.

| Last week | RB/WR/TE sat | Interval | QB sat |
|---|---|---|---|
| Out, missed the game, normal week (6 to 8 days' rest) | 60.4% (183/303) | 54.8 to 65.7 | 73.5% (50/68), 62.0 to 82.6 |
| Out, missed it, after a bye or a Thursday game | 44.0% (40/91) | 34.2 to 54.2 | 63.0% (17/27), 44.2 to 78.5, 2016 to 2025 |
| Doubtful, missed it | 46.4% (58/125) | 37.9 to 55.1 | 67.7% (21/31), 50.1 to 81.4 |
| Questionable, missed it | 32.9% (115/350) | 28.1 to 37.9 | 52.0% (39/75), 40.9 to 62.9 |
| Questionable, played under half his usual snaps | 45.7% (43/94) | 36.0 to 55.8 | 5 of 6 |
| Questionable, played 50% to 75% of his usual | 19.1% (29/152) | 13.6 to 26.1 | 2 of 4 |
| Questionable, played 75% or more of his usual | 7.4% (66/887) | 5.9 to 9.4 | 7.2% (6/83), 3.4 to 14.9 |
| No designation, played under half his usual | 35.2% (203/576) | 31.5 to 39.2 | 72.0% (59/82), 61.4 to 80.5 |
| No designation, played 50% to 75% | 14.2% (174/1226) | 12.4 to 16.3 | 53.6% (45/84), 43.0 to 63.8 |
| No designation, played 75% or more | 3.4% (494/14596) | 3.1 to 3.7 | 4.7% (156/3333), 4.0 to 5.5 |
| No designation, missed the game | 40.9% (38/93) | 31.4 to 51.0 | 82.5% (170/206), 76.8 to 87.1 |

**Derived.** Out with a Limited last practice sat 39.5% (15/38, 25.6 to 55.3),
against 61.4% (267/435, 56.7 to 65.8) after none (all positions, 2021 to 2025);
elsewhere the practice line moves rates 2 to 6 points. Questionable who played,
at any share of his usual, which is what a check sees without snap shares (§7),
sat 12.1% (138/1141, 10.3 to 14.1) at RB/WR/TE and 14.0% (13/93, 8.4 to 22.5)
at QB, the same in both eras (12% and 13%, all positions). Out after four or
more games missed in a row sat 57.9% (11/19, 36.3 to 76.9) for RB/WR/TE in 2021
to 2025, as after one to three (56.7%, 212/374). Doubtful by position: RB 68.2%
(15/22), TE 50.0% (19/38), WR 36.9% (24/65), p = 0.03. **Inferred:** the QB
excess after a miss or a reduced game is mostly benchings, and the last row is
a role change rather than an injury.

**Derived.** Thursday and Monday games, all positions, 2016 to 2025, from last
week's information only:

| Last week | Thursday game | Monday game |
|---|---|---|
| Out, missed it | 83.1% (69/83), 73.7 to 89.7; on four or five days' rest in 2021 to 2025, 88.6% (31/35) | 51.6% (48/93), 41.6 to 61.5 |
| Doubtful, missed it | 66.7% (14/21), 45.4 to 82.8 | 37.5% (6/16), 18.5 to 61.4 |
| Questionable, missed it | 34.3% (12/35), 20.8 to 50.8 | 28.2% (11/39), 16.5 to 43.8 |
| Questionable, played | 15.8% (16/101), 10.0 to 24.2 | 5.5% (6/109), 2.5 to 11.5 |
| No designation, played 75% or more of his usual | 4.2% (68/1626), 3.3 to 5.3 | 3.7% (59/1610), 2.9 to 4.7 |
| This week's final report, regulars, 2016 to 2024 | Wednesday: Out 116/116, Doubtful 12/12, Questionable 26.1% (30/115), 18.9 to 34.8 | Saturday: Out 62/62, Doubtful 17/17, Questionable 25.2% (33/131), 18.5 to 33.3 |

**Derived.** Kickers, all game days, 2016 to 2025: designated last week and
missed 62.2% (51/82, 51.4 to 71.9); Questionable and played 7.3% (4/55, 2.9 to
17.3); undesignated, played 2.2% (96/4296, 1.8 to 2.7), missed 17.9% (20/112).

**Derived.** Regulars on a reserve list at last week's game, all positions and
game days; injured-reserve codes are recorded from 2020.

| List at last week's game | Sat | Interval | Activated by game day, of whom played |
|---|---|---|---|
| Injured reserve, return window not open (R01) | 95.5% (1072/1122) | 94.2 to 96.6 | 53, 50 |
| Injured reserve, return window open (R48) | 68.2% (58/85) | 57.7 to 77.2 | 36, 27 |
| Injured reserve, no code (2016 to 2019) | 96.9% (940/970) | 95.6 to 97.8 | 33, 30 |
| Injured reserve, one or two games into the stay | 99.5% (596/599) | | |
| PUP | 94.9% (150/158) | 90.3 to 97.4 | 9, 8 |
| Non-football injury or illness | 97.3% (73/75) | 90.8 to 99.3 | 3, 2 |
| Suspended, for an announced length | 75.8% (69/91) | 66.1 to 83.5 | 24, 22 |

## 3. Friday evening, for a Sunday game

**Derived.** Regulars, 2017 to 2024 unless a row says otherwise, since 2016's
Questionable rate was an outlier (12.7%, 28/220) and 2025 has no change times
(§7). Players on a reserve list at the Friday check are left out of every row
but the reserve row.

| Final report | Sat | Interval |
|---|---|---|
| Out, QB/RB/WR/TE, 2016 to 2024 | 100% (922/922) | 99.6 to 100 |
| Doubtful | RB/WR/TE 97.4% (111/114); QB/RB/WR/TE in 2016 to 2024, 98.2% (165/168) | 92.5 to 99.1; 94.9 to 99.4 |
| Moved to a reserve list this week, QB/RB/WR/TE, 2016 to 2024 | 98.8% (239/242) | not computed |
| Questionable, RB/WR/TE | 24.4% (299/1226) | 22.1 to 26.9 |
| Questionable, QB | 48.3% (73/151); 57.1% (48/84) in 2021 to 2024, against 34.2% (27/79) in 2016 to 2020, p = 0.003 | 40.5 to 56.3; 46.5 to 67.2 |
| Questionable, K, 2016 to 2024 | 37.1% (26/70); 39.4% (26/66) at a role of 0.15 | 26.8 to 48.9; 28.5 to 51.5 |
| No game status, played last week, 2016 to 2024 | RB/WR/TE 0.6% (79/14165); QB 3.0% (90/3024) | 0.4 to 0.7; 2.4 to 3.6 |
| No game status, back from a designated absence, 2016 to 2024 | RB/WR/TE 4.4% (12/274); QB 21.7% (15/69) | 2.5 to 7.5; 13.6 to 32.8 |
| No game status, missed last week undesignated, 2016 to 2024 | RB/WR/TE 36.1% (26/72); QB 85.1% (154/181) | 26.0 to 47.6; 79.2 to 89.5 |

No player at any role played while Out in 2016 to 2024 (1,952/1,952). The last
row is mostly fill-ins whose starter returned, which the role cannot foresee
(**Inferred**).

**Derived.** Questionable by last practice and last week's game:

| Last practice | RB/WR/TE, played last week | RB/WR/TE, missed it | RB/WR/TE, either | QB, either |
|---|---|---|---|---|
| Did not practice | 45.6% (78/171), 38.3 to 53.1 | 82.6% (19/23), 62.9 to 93.0 | 50.0% (97/194) | 62.5% (10/16) |
| Limited | 15.7% (91/581), 12.9 to 18.8 | 36.6% (94/257), 30.9 to 42.6 | 22.1% (185/838) | 56.2% (59/105) |
| Full | 6.2% (7/113), 3.0 to 12.2 | 12.5% (10/80), 6.9 to 21.5 | 8.8% (17/193) | 13.3% (4/30) |

After a Limited practice a QB sat 47.1% (33/70) if he played last week and
74.3% (26/35) if he missed it. In 2021 to 2024, the seasons of the QB working
figure, a Questionable QB sat 63.2% (48/76, 51.9 to 73.1) after a limited
practice or none and 0 of 8 after a full one. Season rates for all four
positions ran 22.4% to 32.4% in 2017 to 2023, 36.8% in 2024 (57/155) and 28.9%
in 2025 (37/128), about 4 points of real spread; adding 2016 moves each
RB/WR/TE cell above by at most 2.6 points.

## 4. Game day

**Derived.** Inactives are recorded from 2019 week 5. Of the Questionable
regulars who sat from then to 2024, 251 of 263 were inactive or on a reserve
list, and an active Questionable regular took no offensive snap 1.6% of the
time (12/753, 0.9 to 2.8). Of all RB/WR/TE sits in that span, 2.4% (21/870)
were active players without an offensive snap; of QB sits, 42.6% (153/359),
mostly benchings (**Inferred**) that the inactive list does not show, so the
game-day 100% in §5 is assumed rather than measured. A lineup check sees no
inactives for a later kickoff group.

## 5. How much each check removes

**Derived.** Lookup tables fitted on 2016 to 2020 and scored on 2021 to 2024,
regular QB/RB/WR/TE in Sunday games (9,498 player-weeks, 963 sits). Brier skill
is the share of a position-only model's Brier score a view removes; knowing the
inactives is taken as 100%.

| View | Removed | Rebuilt, own cells | RB/WR/TE only |
|---|---|---|---|
| Last week's final designation alone | 12.7% | 12.6% | 13.3% |
| Tuesday, adding whether he played and a bye | 20.3% | 20.0% | 15.2% |
| Tuesday, adding his share of usual snaps | 26.7% | 24.7% | 20.4% |
| Tuesday, if this week's early reserve moves were visible (upper bound) | 34.0% | | 29.4% |
| Friday status and reserve moves (52.9% with moves ignored) | 65.8% | 65.9% | 75.4% |
| Friday, adding the last practice line | 66.8% | 66.7% | 76.1% |
| Friday, adding Tuesday's information | 74.2% | 72.6% | 77.3% |

**Derived.** A call that a player more likely than not sits (a table chance of
0.5 or more) was wrong on Tuesday 35.6% of the time (191 of 537 played), or
38.8% (232/598) in the rebuild's cells, and on Friday 2.5% (16/638) in both.
Players with a Tuesday flag (designated last week, missed the game, or under 80%
of his usual snaps) were 24% of player-weeks and supplied 72.5% of the sits.

**Derived.** Last week's final designation against this week's Friday report,
regular QB/RB/WR/TE in Sunday games, 2016 to 2024, row percentages (*no status*
is on the report without a game status):

| Last week | n | Reserve | Out | Doubtful | Questionable | No status | Not listed | Sat |
|---|---|---|---|---|---|---|---|---|
| Out | 825 | 3.5 | 48.2 | 4.0 | 24.5 | 17.9 | 1.8 | 65.2% (538/825) |
| Doubtful | 149 | 3.4 | 16.1 | 17.4 | 40.3 | 20.1 | 2.7 | 51.0% (76/149) |
| Questionable | 1539 | 1.8 | 6.4 | 1.6 | 31.1 | 32.5 | 26.6 | 18.5% (285/1539) |
| No status | 3126 | 1.4 | 2.8 | 0.4 | 5.6 | 44.4 | 45.5 | 6.8% (213/3126) |
| Not listed | 15074 | 0.9 | 2.1 | 0.5 | 4.5 | 8.4 | 83.6 | 6.6% (990/15074) |

The Out row shifted between 2016 to 2020 and 2021 to 2024 (p = 0.004; Out again
52.5%, then 42.5%), the Questionable row mildly (p = 0.03), the others not.

## 6. What an ESPN tag change could be worth, and the base rate

**Derived.** Sunday regulars who were Out and missed last week's game, by the
status Friday's report then gave them, 2016 to 2024: moved to Doubtful, all sat
(RB/WR/TE 25/25, all positions 33/33); moved to Questionable, about a third
(RB/WR/TE 60/180, and 29/89 in 2021 to 2024; all positions 70/202); cleared to
no status or unlisted, 2% to 4% (RB/WR/TE 5/137: 3/128 with no status, 2 of 9
unlisted; 0/62 with no status in 2021 to 2024). QBs are few: moved from Out or
Doubtful to Questionable, 56.0% sat (14/25, 37.1 to 73.3) in 2017 to 2024,
against 33.8% (70/207) at RB/WR/TE; cleared after Out, 3 of 25 in 2016 to 2024;
cleared after any designated absence, 21.7% (15/69, §3).

**Untested.** A Tuesday tag that fully anticipated Friday's report would carry
the figure for the tag ESPN moves to: about 1.0 from Out to Doubtful, so no
reduction from §2, about 0.33 to Questionable (QB about 0.56), and 0.02 to 0.04
to no designation (QB about 0.2). A tag with no information leaves the §2
figure; §8 is the first measurement of where ESPN's falls between the two. Breece Hall's
2026 moves, to Doubtful and to Questionable, map to about 1.0 and 0.33. The
synthesis's single bound of about 0.20 pooled the Questionable and cleared
groups (35/179 sat, 2021 to 2024) and matches no tag.

**Derived.** The unknown-injury base rate: a regular with no designation last
week who played 75% or more of his usual snaps sat 3.4% of Sunday games at
RB/WR/TE (494/14596, 3.1 to 3.7): RB 3.3% (85/2603), WR 3.6% (302/8348), TE
2.9% (107/3645). QBs sat 4.7% (156/3333, 4.0 to 5.5), and undesignated kickers
who played, on all game days, 2.2% (96/4296).
Of the 650 such sits at all positions, 387 (59.5%) showed up by game day as
Out, Doubtful or a reserve move and 157 (24%) as Questionable players who
sat. After Friday, an undesignated RB/WR/TE who played last week sat 0.6% (§3),
or up to 1.5% with late reserve moves (§7).

## 7. Limits

- **Out four or more games in a row.** The synthesis's 75.7% (84/111) sat in an
  RB/WR/TE table but pooled QBs (28/31) and RB/WR/TE in 2016 to 2020 (45/61).
  §2 gives RB/WR/TE in 2021 to 2025, a small sample; over 2016 to 2025 RB/WR/TE
  is 70.0% (56/80).
- **Friday labels.** Under the synthesis's 2017 to 2024 heading, its Doubtful
  (165/168) and reserve (239/242) rows were QB/RB/WR/TE in 2016 to 2024, as §3
  now says. Its illness comparison, a no-practice for illness sitting 20.7%
  (6/29) against 54.0% (109/202) for any other, covers Questionable regulars at
  all four positions in 2016 to 2024. Its 35.3% (12/34) for Questionable
  regulars coming off a reserve list included 2025 (8 rows, 1 sat); without
  2025 it is 42.3% (11/26), or 40.7% (11/27) rebuilt.
- **2016 regular status.** nflverse's 2015 weekly roster file repeats one status
  every week (925 of 6,056 offensive-snap player-weeks fall on rows labelled
  reserve or departed, against 13 or fewer in 2016, 2019 and 2024), and the role
  skips reserve-labelled games, so early-2016 roles lose the 2015 games of
  players who ended 2015 on injured reserve or with another club: 124
  QB/RB/WR/TE player-weeks change regular status, 111 of them regulars missing
  here. Rebuilt, most cells move by at most 9 player-weeks and 1.3 points
  (Friday Out 922 to 930, 2016 Questionable 13.9%, 31/223). The exceptions are
  Thursday Questionable-and-missed (13/36 against 12/35), illness (7/30 against
  6/29), and the reserve rows, which gain the most rows at nearly the same rates
  (PUP 150/158 to 193/203, non-football injury 73/75 to 83/85).
- **Monday games** get their final report on Saturday (all 2,315 Monday-game
  regular rows): on Friday a Monday player has practice lines and no status, §3
  does not apply, and what those lines add to the §2 Monday row is unmeasured.
- **A return window opening this week** has no figure. The 68.2% (58/85) is for
  windows already open at last week's game, after at least a week of practice;
  players without an open window, this case included, sat 95.5% (1072/1122) and
  4.7% were activated, so 68.2% probably understates how often he sits the week
  his window opens (**Inferred**).
- **Reserve moves** are dated by report presence, not transaction time. A move
  since last week's game counts as a Tuesday sit (if visible, the Tuesday rates
  would fall 0.4 to 3.6 points); activations before Tuesday are unseen. Friday
  rows drop anyone on a list by game day who was not on this week's final
  report (Sunday regulars, 2016 to 2024: 207 never listed that week, 36 listed
  midweek), right for early-week injured reserve but also dropping late
  COVID-19-list moves (41 of the never listed, 47 in all) and suspensions.
  Counting all 133 never-listed undesignated RB/WR/TE regulars who played last
  week (31 of them COVID-19-list moves; 130 sat) lifts the post-Friday rate
  from 0.6% (79/14165) to 1.5% (209/14298); outside 2020 and 2021, 0.6% to
  1.2% (66/11012 to 137/11086), probably near the low end (**Inferred**). The
  Friday Brier skill in §5 rests on the same optimistic side.
- **Snap counts.** No source in this project gives the snap shares the
  reduced-share rows need; without them the Tuesday view removes 20.3%, not
  26.7% (§5).
- **The 2020 drop in the Out rate** (RB/WR/TE, normal week: 72.5%, 232/320, in
  2016 to 2020, which includes the low 2020 season, against 60.4% in 2021 to
  2025; all positions, any rest: 73.2%, 281/384, in 2016 to 2019 against 58.7%,
  331/564, in 2020 to 2025) coincides with the shorter injured-reserve minimum
  of 2020, but the share of missing regulars on injured reserve shows no trend
  (35% to 60% by season), so its cause is not established.
- **2025** comes from a different nflverse source without change times, so its
  Saturday changes cannot be separated; per Sunday club-game it has more Out
  (0.85 against 0.54 to 0.72), fewer Doubtful (0.05 against 0.08 to 0.16) and
  more Out players who had practiced (20.4% against 3.8% to 14.8%). Friday rows
  stop at 2024; Tuesday rows include 2025, which matches 2021 to 2024.
- **Breece Hall's week 6** was unplayed when the study ran. **Derived** by the
  verification from another study's stored weekly data: he sat in week 5.
  **Observed** by the verification: for week 6 ESPN showed him Out with a 0.0
  projection by Saturday afternoon, October 17, for a game at 1:00 PM EDT on
  Sunday, October 18, 2026. Only week 5 is an outcome.
- **Not measured:** practice day by day (one line per week is kept), Saturday
  downgrades and Sunday-morning news (14 regular records changed after Friday's
  report, 7 sat; both builds date statuses by the same rule), and injury type
  at Tuesday. At Friday injury type was explored only: among Questionable
  regulars, 2016 to 2024, hamstring sat 34.6% (73/211) and knee 20.7% (50/241),
  with illness above.
- **Other game days.** Saturday, Friday and Wednesday games and the 2020 to 2021
  Tuesday games (3,386 player-weeks, 2,919 of them on Saturdays late in the
  season) have no rows of their own; only the kicker and reserve-list rows,
  which pool game days, include them. Their final reports, regulars in 2016 to
  2024, ran like Sunday's: Out 35/35, Doubtful 4/4, Questionable 20.7% (12/58).
- **Population and precision.** Regulars only; the role cannot foresee a
  returning starter. Counting any snap moves rates under 2 points, requiring a
  statistic adds 1 to 8, and inactives sit within 5 except for benched QBs.
  With more than 20 split tests, a lone p between 0.01 and 0.05, like the
  Doubtful position split, may be chance; clustering by player widens the
  intervals by about half a point.

## 8. A first look at ESPN's Tuesday tags, 2026

**Observed.** The projection recorder has kept every change to ESPN's
`injuryStatus` every five minutes since October 3, 2026, 16:32 UTC. Read at
the weekly roster pass (Tuesday 12:15 PM ET) and the waiver checks (9:00 PM
and 2:30 AM) of week 5, with week 6's Thursday game, against nflverse's 2026
reports and snap counts: 184 regular player-weeks, 18 of whom sat. An
independent rebuild matched every count.

- At 12:15 PM, 22 of the 24 tags in force had been set on the player's last
  game day. ESPN re-tagged last week's out players in one batch on Tuesday
  afternoon, at 2:24 PM in week 5 (25 changes: 18 to Questionable, 4 to
  Doubtful, 3 cleared) and 1:13 PM in week 6 (26 changes: 25 to
  Questionable, 1 to Doubtful), so the waiver checks saw tags the noon pass
  did not. A batch that size and that uniform reads as a reset for the new
  week rather than news about each player (**Inferred**).
- **Derived.** As a flag, the tag caught every sit last week's designation
  caught and five more, players hurt in last week's game whom ESPN had tagged
  and the report filed before it could not list: tagged 13 of 24 sat, untagged
  5 of 160; designated 8 of 19, not designated 10 of 165. Ranking players by
  the chance they sit, the tag scored 0.82 at noon and 0.83 later against 0.77
  for §2's table (difference +0.05, 95% interval +0.01 to +0.10).
- **Derived.** The tag's levels did not behave like the final report's: at
  noon out sat 7 of 15 and questionable 5 of 8. Read at the final report's
  rates, the tag scored worse than §2's table at noon (Brier 0.085 against
  0.067) and about the same later (0.064).

One week of games, so every interval is wide; week 6's Sunday and Monday games
add the next.

The roster-and-pool tool behind `week_targets` takes its figures from §3 and §9 to §12.

## 9. ESPN's tags before the final report, weeks 5 to 14 of 2026

**Research date:** December 17, 2026.
**Method:** ESPN's tags and weekly lines from one installation's recorded
history, which polls ESPN's PPR league template every five minutes and holds
the projection recorder's log from October 3, read at fixed checks against
nflverse's 2026 rosters and snap counts, retrieved December 17 (snap counts
last rebuilt December 15). Population and *sat* as in §1: 1,698 regular
player-weeks in the 144 games of weeks 5 to 14, of whom 145 sat. Checks:
Tuesday 12:15 PM, Tuesday 9 PM, and Wednesday 2:30 AM, then noon Wednesday to
Saturday, each kept only while it falls before the game's final report (4 PM
two days before kickoff, one day for a Thursday game). Every check had a poll
within five minutes of it. A value the next poll reverted is a stale serve and
is dropped (42 tags, 2 line states). A player-week counts once in a cell however
many of its checks fall there. ESPN's Tuesday pass is taken as done when it ran
that week, and the first practice report as out at 4 PM two days before the
final one.

**Observed.** ESPN's line follows its tag. Across 1,318 checks of a regular
tagged Out, Doubtful or Questionable, ESPN listed his line at 1,055, had
withdrawn it at 261, and had never listed one at 2; no regular had a line at 0.
On Wednesdays, 92 of the 265 changes from no tag to Questionable came in the 4
PM hour and 222 between 3 and 8 PM, the afternoon the first practice report
for Sunday's games is filed.

**Observed.** ESPN's pass over last week's Out tags ran on Tuesday afternoon in
weeks 5 to 7 (2:24 PM, 1:13 PM, and 12:12 PM) and in the morning from week 8
to 15 (between 7:07 and 10:47 AM, most near 7:30). Later on it moved a club's
Out tags in the week the club plays: none for clubs in their bye week (0 of 24,
weeks 9 to 14), and most for clubs back from one (19 of 24, weeks 10 to 15).

**Derived.** Sat by tag at the check, player-weeks, QB/RB/WR/TE together:

| Tag at the check | Line listed | Line withdrawn |
|---|---|---|
| Out, otherwise | 7/8, 53 to 98 | 34/34, 90 to 100 |
| Out carried over from last week, before the pass | 8/22, 20 to 57 | 4/4, 51 to 100 |
| Doubtful | 4/6, 30 to 90 | 16/18, 67 to 97 |
| Questionable, missed last game | 27/83, 23 to 43 | 15/18, 61 to 94 |
| Questionable, played last game, before the first practice report | 23/57, 29 to 53 | 13/17 at any check, 53 to 90 |
| Questionable, played last game, after the first practice report | 39/222, 13 to 23 | |
| No tag, missed last game | 0/18, 0 to 18 | 6/6, 61 to 100 |

- **Derived.** A carried-over Out sits as a Questionable who missed the game
  does (8/22 against 27/83), which holds up reading it as Questionable until
  ESPN's Tuesday pass. All 22 come from weeks 5 to 7; once the pass ran in the
  morning, the Outs it kept at the noon check had their lines withdrawn and
  sat.
- **Derived.** A Questionable tag on a player who played sat 40% until the
  first practice report and 18% after it, while one who missed the game sat
  about a third throughout (34% from the Tuesday pass to the first report, 29%
  after it). By hours to kickoff after the pass, checks of the played ran 36%
  (108 hours or more), 35% (84 to 108), 21% (60 to 84), and 15% (under 60).
  Before the first practice report the tag marks a player hurt in the game;
  after it, the tag also covers the many listed for limited practice
  (**Inferred**).
- **Derived.** Before the final report a quarterback whose line ESPN listed
  sat no more often than anyone else: Questionable after the pass, QBs 8/32
  (13 to 42) against 66/291 (18 to 28). Every QB in doubt whose line ESPN had
  withdrawn or never listed at a check sat, in 32 of 33 player-weeks, including
  8 of 8 with no tag who missed the last game.

The figures `sit_chance` takes from here before the final report, for a player
ESPN still projects: Out 0.9 stands, since its few listed cases do not
contradict it, and Doubtful is §12's; Questionable after a missed game 0.33;
no tag after a missed game 0.04, the rate after the report, which 0/18 cannot
tell apart; and no extra for a quarterback until the report is out, his
midweek line aside (§11). §10 reads a Questionable who played his last game by
when ESPN set his tag rather than by the day, and each report and each tag
from what the recorder has seen rather than from the clock. The withdrawn
column is the evidence a withdrawal adds.

## 10. Practice lines, byes, ESPN's line, and kickers

**Research date:** December 17, 2026.
**Method:** The table of §1 for the official reports, regulars, the final
regular-season week left out. Rows at the final report are 2017 to 2024 as in
§3, players not on a reserve list then, every game day: 25,806 player-weeks.
Rows for the Tuesday view are 2016 to 2025, keyed to last week's final
designation, Sunday and Monday games. The 2026 rows are §9's, with three more
checks after each final report (5, 20, and 44 hours after it, each before
kickoff). A kicker is a regular at a special-teams share of 0.15 or more, and
sits when he takes no special-teams snap. Illness is the report's primary
reason. Counts are sat/n.

**Derived.** Questionable at the final report, by his last practice, a missed
practice counted only where illness was not the reason:

| | Did not practice | Limited | Full | Any |
|---|---|---|---|---|
| RB/WR/TE, played last game | 91/183 | 112/682 | 7/129 | 215/1022 |
| RB/WR/TE, missed it | 21/28 | 111/308 | 12/92 | 147/432 |
| QB, played last game | 9/15 | 35/80 | 0/22 | 44/118 |
| QB, missed it | 2/2 | 28/42 | 4/12 | 34/56 |
| K, played last game | 9/13 | 7/42 | 1/6 | 17/61 |
| K, missed it | 3/3 | 3/8 | 4/6 | 10/17 |

- **Derived.** A Questionable RB/WR/TE who did not practice through illness
  sat 5/28 after playing his last game and 3/4 after missing it. Doubtful at
  the final report sat 133/136 RB/WR/TE, 34/34 QB, and 9/9 K, whatever the
  practice; Out sat every time.
- **Derived.** A bye matters for a player who missed the game before it. On
  the Tuesday view, RB/WR/TE who missed it sat 36/89 after a bye against
  488/769 when last week's designation was Out, 3/12 against 55/122 when
  Doubtful, and 7/39 against 111/339 when Questionable; QBs 8/15 against
  103/143 when Out and 3/8 against 38/72 when Questionable. A Questionable who
  played sat 9/113 after a bye against 118/1112. In 2026, at ESPN's tag with
  his line listed before the final report, a Questionable who missed the game
  sat 3/12 after a bye against 24/71, and one who played 4/18 against 44/223.
- **Derived.** At the final report the practice line carries most of it. A
  Questionable RB/WR/TE who missed the game sat 8/38 after a bye against
  139/394, but 8/26 against 103/282 among those limited in practice.
- **Derived.** After the final report, in 2026, a Questionable whose line ESPN
  listed sat 16/64 after playing and 7/27 after missing the game; with the
  line withdrawn, 6/10 and 2/3. Out with the line withdrawn sat 97/97, and an
  untagged player who missed the game 7/7 with it withdrawn and 0/50 with it
  listed. Across every check before and after the report, a Questionable whose
  line ESPN had withdrawn sat in 34 of 45 player-weeks.
- **Derived.** On the Tuesday view, kickers who missed their last game sat
  11/25 when last week's designation was Questionable, against 111/339 for
  RB/WR/TE, 22/31 when Out, and 7/9 when Doubtful; a Questionable kicker who
  played sat 1/39.
- **Observed.** From October 3 to December 16, ESPN tagged a kicker
  Questionable six times and Out twice, too few to measure, so the figures for
  kickers come from the official reports. nflverse keeps only the final
  report's practice line; §11 reads earlier ones from the web archive's
  captures of NFL.com.
- **Derived.** Before the final report, when ESPN set a Questionable tag
  matters more than the day. A tag counts as from a club's first practice
  report when ESPN set it on that report's day or later: ESPN takes a report
  into its tags hours before NFL.com's page shows it, and in week 15 the
  installation first kept every club's filing at 5:36 PM on Wednesday, after
  ESPN had tagged players from those reports from 3:55 PM. Taking that day as
  Wednesday for a Sunday game in weeks 5 to 14, before the installation kept
  filings, one whose line ESPN listed, after playing his last game, sat 22/58
  when the tag dated from the game or came on an earlier day, near that level
  even once the report was out, and 26/184 when it came on the report's day or
  later; after missing the game, 26/77 and 2/12. A tag still in force at the
  final report on one who played sat 5/14 when it came within a day of the
  game, 6/24 at two to three days, 6/41 at three to four, 2/13 at four to
  five, and 1/16 later.
- **Derived.** An Out on a player who missed his last game that dated from
  that game sat 8/22 with his line listed and 13/13 with it withdrawn, before
  ESPN's Tuesday pass and after it: an Out ESPN kept had its line withdrawn.
  Every other Out sat (7/8 listed, 22/22 withdrawn).
- **Observed.** After the final report, a Questionable whose line ESPN still
  listed sat 23/84 at 36 hours before kickoff, 21/88 at 24, 20/85 at 12 and at
  8, 18/84 at 6, 14/82 at 5, and 12/80 from 4 hours on. The fall is those who
  will sit leaving the tag or the line: of the 84 at 36 hours, by 4 hours ESPN
  had withdrawn the line of 9 of the 23 who sat and moved 2 to Out, and had
  cleared 3 of the 61 who played, leaving 12/70.
- **Derived.** On game day the inactive list settles it. Of regulars with a
  game-day roster status, 2019 week 5 to 2025, every one declared inactive sat
  (Questionable 375/375, Doubtful 162/162, Out 999/999, and with no game
  status, off a reserve list, 144/144), and an active Questionable regular sat
  8/949 RB/WR/TE, 9/89 QB, and 1/47 K; an active regular with no game status
  sat 228/19847. Two Doubtful regulars were left active and both played; two
  left active while Out both sat.

The figures `sit_chance` takes from this: at the final report, the table's
cells by practice for a Questionable player, with the quarterback and kicker
rows their own, a quarterback who practiced fully after playing and one who
missed both the game and practice taking the RB/WR/TE figure that so few
cannot tell apart, and every kicker who missed his last game 0.59; 0.18 after
a DNP through illness for a player who played his last game; and the "Any"
column where no practice is known, or 0.21 for an RB/WR/TE who missed the game
before a bye (8/38). Once his club's final report is in, its designation
stands over a tag ESPN set before that filing, and no status there clears him;
a tag ESPN set since, such as a game-day downgrade, stands over it. Before it,
a Questionable who played his last game is 0.38 when his tag dates from the
game or came before the day of his club's first practice report and 0.14 when
it came on that day or later; one who missed the game is 0.2 after a bye
(10/51 over the Tuesday view and 2026 together), and a kicker who missed it
0.44; and an Out from the game he missed, with his line listed, reads as a
Questionable who missed it. Where his club's midweek practice report lists
him, his latest line there is read: over when ESPN set the tag after a missed
game (§11), and by it after a played one (§12). A line ESPN has withdrawn
makes a Questionable 0.76, and an Out, or an untagged player who missed the
game, 0.98. A report counts as in once the recorder has kept its final filing,
the one carrying game statuses (§14). A tag dates from when the recorder saw it
change, passing over a value the next read took back, or from the recorder's
last read where ESPN shows a tag it has not yet kept. Where nothing says when, because he already
carried it when the recorder first saw him or nothing is recorded, a
Questionable who played his last game is 0.2 (48/242 over every age) and an
Out on one who missed it 0.42 (11/26) where no midweek line is known. From
four hours before kickoff, the odds that a Questionable whose line ESPN lists
after the final report sits are multiplied by 0.55, the share of those who sat
still on the tag with a line by then (12/23) against the share of those who
played (58/61). Once his game's inactive list is out, an inactive player is
ruled out whatever his tag, and an active one in doubt takes 0.01, a
quarterback 0.1, and a kicker 0.02 where his figure is higher, except an Out,
who keeps his.

## 11. Midweek practice lines, 2019 to 2025

**Research date:** December 18, 2026.
**Method:** The web archive's captures of NFL.com's weekly injury page
(`nfl.com/injuries/league/<season>/reg<week>`, and `nfl.com/injuries/` for the
week in play), listed through the archive's CDX index. A capture counts where
it fell between a week's Wednesday report and its Friday report for clubs
playing on Sunday: from 6 PM ET Wednesday to 2 PM ET Thursday as Wednesday's
report, and from 6 PM ET Thursday to 2 PM ET Friday as Thursday's, leaving out
the hours between, when a club may or may not have filed. Each capture was
parsed with Fantasy Data's injury report parser, and the 2019 layout, which
carries each game's rows as script data, by matching that data. Each line
without a game status was joined by club and name to the table of §1 for
whether the player sat, for clubs playing on Sunday only: regulars as in §10,
the final regular-season week left out, and players on a reserve list at the
final report left out. Where a week's Wednesday and Thursday reports were both
captured, Thursday's line stands. Rates are sat/n.

- **Observed.** 53 captures fell in those hours across the 124 weeks, and 25
  carried filings: 7 in 2019, 3 in 2020, 8 in 2021, 2 each in 2022 and 2023,
  none in 2024, and 3 in 2025. The rest were captures of another week, or
  pages whose rows the archive did not keep. They gave 4,843 lines without a
  game status, 609 of them on regulars of clubs playing on Sunday, from 198
  Wednesday and 168 Thursday club filings.
- **Derived.** By his latest midweek line:

  | | Did not practice | Limited | Full |
  |---|---|---|---|
  | RB/WR/TE who played his last game | 48/143 | 12/142 | 2/107 |
  | RB/WR/TE who missed it | 34/35 | 16/38 | 3/25 |
  | QB who played his last game | 12/23 | 3/12 | 1/40 |
  | QB who missed it | 7/8 | 9/10 | 2/8 |

  Kickers were listed 15 times after playing and 3 after missing.
- **Derived.** Wednesday's and Thursday's lines read alike. For an RB/WR/TE
  who played his last game, not practicing sat 30/93 on Wednesday and 18/50 on
  Thursday, limited 6/76 and 6/66, and full 1/34 and 1/73; after missing it,
  17/18 and 17/17, 10/22 and 6/16, and 2/9 and 1/16.
- **Derived.** Not practicing after a game he played splits on the final
  report. Of 143 RB/WR/TE, the 39 ruled Out all sat, 3 of 4 Doubtful sat, 6 of
  33 Questionable, and none of the 67 with no status. Leaving out those ruled
  Out, he sat 9/104 after not practicing, 10/140 limited, and 2/107 full, and
  after missing his last game 7/8, 7/29, and 2/24; a quarterback who played,
  4/15, 3/12, and 1/40.
- **Derived.** In weeks 5 to 14 of 2026, of the 37 regulars who played their
  last game and were then ruled Out on the final report, ESPN showed 18 at
  Thursday noon as Questionable with the line listed, 4 as Questionable with
  it withdrawn, 7 as Out, 3 as Doubtful, and 5 with no tag. Of the 37 who
  missed their last game and were then ruled Out, 12 were Questionable with
  the line listed, and the other 25 Questionable, Out, or Doubtful with it
  withdrawn. A Questionable with his line listed at Thursday noon sat 36/167
  after playing his last game, 18/18 of those ruled Out, 4/4 Doubtful, 14/45
  Questionable, and 0/100 with no status or not listed, and 17/62 after
  missing it: 12/12, 5/22 Questionable, and 0/28 with no status.
- **Observed.** NFL.com's reports give a reason only beside a game status, so
  a midweek line has none: none of the 1,459 archived midweek lines on a QB,
  RB, WR, or TE gives one, and in week 15 of 2026 none of the 637 midweek rows
  did, against all 31 rows on final reports. A rest day cannot be told from an
  injury midweek, and illness and the injury itself are known from the final
  report on.
- **Derived.** Each season's share of these regulars who sat falls between 23%
  and 27%: 20/74 in 2019, 33/123 in 2020, 39/158 in 2021, 16/67 in 2022, 18/67
  in 2023, and 28/120 in 2025.

The figures `sit_chance` takes from this, for a Questionable player before the
final report whose club's latest midweek report lists him, and for an Out from
the game he missed, or of an unknown age, which reads as one. Those the final
report went on to rule Out count at the share of them ESPN showed as
Questionable with the line listed at Thursday noon in 2026, the rest reading
as Out, Doubtful, a withdrawn line, or not in doubt: 18 of 37 after playing
his last game and 12 of 37 after missing it. After missing, an RB/WR/TE is
0.94 when he did not practice, 0.31 when limited, and 0.1 when full. The
figures after a played game, and a quarterback's after a missed one, are
§12's, which measures them on ESPN's own Questionables and by when ESPN set
the tag. A kicker keeps the figure his tag gives, since too few were listed to
measure and practice sorted none of those who missed at the final report. A
Thursday game's reports before its final one, which estimate practices not
held, are not read. A filing without a game status is never taken as a club's
final report (§14).

## 12. ESPN's injury listings, 2016 to 2024

**Research date:** December 18, 2026. **Method:** The web archive's captures
of ESPN's NFL injuries page (`espn.com/nfl/injuries`), listed through the
archive's CDX index: 1,720 distinct captures from September 2016 to 2025, of
which 1,527 carry rows; only 2025's first weeks do, so the rates are 2016 to
2024's. Each row gives a player's ESPN id, status, a date, and ESPN's note;
through December 13, 2023 the date is the note's, and from then on ESPN's
estimated return. That is 560,870 listings, joined by ESPN id to the table of
§1 for the player's next game and whether he sat: 143,086 within eight days of
it, on 20,697 player-weeks. From each note a set of patterns takes the injury,
the latest practice line and its day, a reason, and what the note expects;
against 480 notes read by hand they agree on the injury's group in 477, the
practice line in 479, and its day in 179 of 185, and miss about a quarter of
the notes saying he will not play. An earlier set read "head coach" as a
concussion and missed some wordings of a missed practice; it was corrected on
December 22, 2026, and the counts here are from the corrected one. A line it
reads for a Friday practice matches the club's final report in 538 of 544.
Regulars as in §10, the final regular-season week and players on a reserve
list at the final report left out, each player-week counted once at each point
of the week, at his latest capture there. Each finding below was recounted
independently from the listings. The page does not show ESPN's projection, so
each cell mixes players whose line ESPN had withdrawn, whom `sit_chance` reads
apart: in weeks 5 to 14 of 2026 that was 2 of 27 Questionables tagged from a
game they played, and 5 of 72 Questionables who missed their last game.

- **Derived.** When ESPN set a Questionable tag splits a player who played his
  last game at every practice line, before the final report and after it.
  Midweek, by the latest line in ESPN's note, an RB/WR/TE tagged from his last
  game, before his club's first practice report, sat 191/250 after not
  practicing and 33/164 when limited; one tagged from that report on, 85/283
  and 33/587; where the captures cannot say, 86/201 and 24/405. Both seasons'
  halves agree (not practicing, from the game: 53/76 in 2016 to 2019 and
  138/174 from 2020; from the report: 18/61 and 67/222). A tag carried from
  before the game reads as one from it. A quarterback who did not practice sat
  like anyone else, 28/37 tagged from the game and 6/27 otherwise; limited, he
  sat more often, 29/131. The timing counted is when ESPN first listed him,
  whatever tags he carried after, in weeks whose game was not on a Thursday.
- **Derived.** After the final report, by its practice line, an RB/WR/TE
  Questionable who played and was first listed after that game sat 17/20 after
  not practicing, 25/94 limited, and 4/20 full; first listed from the practice
  report on, 25/97, 30/270, and 1/47. A second count on fixed days of the week
  gives 11/14, 22/74, and 4/15 against 12/56, 15/209, and 2/27. Over every
  line, 37/103 against 29/292. Quarterbacks show no split (13/35 from the
  game). The four who sat after a full practice were three of eight with a
  concussion and one of twelve with another injury, and on the final report's
  own Questionables, with tags carried from earlier weeks counted, the cell is
  4/32: 3/12 with a concussion and 1/20 without, against 3/155 first listed
  from the practice report.
- **Derived.** After a missed game, when ESPN set the tag adds nothing: an Out
  reset to Questionable and a Questionable all week sit alike. Midweek an
  RB/WR/TE sat 234/256 after not practicing and 128/368 limited, as §11 has
  it. A quarterback who missed sat 21/22 after not practicing and 28/52
  limited, which §11's ten could not tell apart.
- **Derived.** ESPN's Doubtful before the final report sat 147/150, 55/57
  after a missed game and 92/93 after a played one, alike in every season. An
  Out that is not last week's carried over sat 130/142, as its 0.9 has it.
- **Derived.** A Questionable after a missed game sat 564/1,114 before the
  final report, 361/616 where last week's official status was Out and 124/351
  where it was Questionable. In 2026, with the line listed, the two sat alike
  (17/45 and 7/22), and 4 of the 5 with a withdrawn line had been Out, so the
  split is the withdrawn line's and the figure stands.
- **Derived.** The injury adds to the tag, the line, and the last game in
  three groups. Midweek, concussion sat 111/195 and hamstring 189/392, against
  about a third for other injuries in the same cells, and illness 10/96; a
  concussed player held out of practice after playing sat 53/59, and one who
  practiced fully 1/37. On the final report's Questionables, concussion sat
  20/55 where its cells give 16%, in both halves of the seasons, hamstring
  68/186 against 27%, and illness 7/46 against 41%, nearly all of it the
  missed practice §10 already reads. The other body parts cannot be told
  apart, and detail words (sprain, tear, fracture, high ankle) are too rare in
  a Questionable's note to measure.
- **Derived.** A midweek absence through illness after playing sat 6/89,
  against 383/785 for an injury. NFL.com's midweek lines give no reason (§11);
  ESPN's note does.
- **Derived.** What the note expects splits the final report's Questionables:
  a note saying he is expected to play sat 30/240 (RB/WR/TE 20/209, QB 10/28),
  a game-time decision 22/46, and one saying he will not play 16/21, against
  255/1,028 with none.
- **Derived.** Leaving his last game early, under 0.8 of his usual snap share,
  about doubles the odds a Questionable sits, beside the practice line, the
  injury, and the tag's timing: after the final report an RB/WR/TE limited in
  practice sat 30/105 against 56/425, and midweek one who did not practice
  141/180 against 142/372. It overlaps the tag's timing, since one tagged from
  the game mostly left it early, and each still adds to the other. No source
  the project reads gives snap shares.
- **Derived.** Wednesday's line adds to Thursday's in one place. An RB/WR/TE
  who played and did not practice Thursday sat 181/286 after also missing
  Wednesday and 14/52 after a limited Wednesday. Once the final report is in,
  neither midweek line adds to its own.
- **Derived.** ESPN's return date says nothing for a Questionable or Doubtful
  player: 1,667 of 1,674 Questionable listings gave his next game. For an Out
  it marks which Outs are fresh: more than 72 hours out, one dated past the
  next game sat 29/29 and one dated to it, last week's carried over, 82/168.
  For how long he is out it is a floor: of those who came back that season,
  438/1,022 were back on the dated game and 43 before it. A date past the
  Super Bowl meant the season was over for all 38 players.
- **Derived.** How long he stays out follows his status late in the week. An
  Out misses his next game after this one 704/1,094 and both of the next two
  427/964; Doubtful 78/138; a Questionable 272/1,563, or 125/337 where he sat
  this one; injured reserve 1,000/1,114. An Out who has already missed four
  games misses the next 118/131. Among Outs who sat, concussion runs short
  (42/94 miss the next) and foot long (34/41); a note of a fracture, surgery,
  or a sprain 22/25, 40/44, and 32/38; multiple weeks 41/44; day to day 19/42.
  Of injuries first listed after a game he played, 447/894 cost a game, about
  a fifth three or more, and about one in twenty eight or more.
- **Derived.** ESPN follows the official reports and does not run ahead of
  them. Three days out it shows 224/830 of the eventual Outs as Out and
  807/830 with some tag; it misses 4 of 1,238 officially designated sits. Its
  status reads alike across the nine seasons and both page layouts. After the
  final report an official Questionable ESPN moves to Out sat 67/67. A club's
  own habit of listing is real midweek and adds about half a percent out of
  sample, too little to use. Day to day, a coach being quoted, a note's age,
  and dropping off the page add nothing beyond the status.

The figures `sit_chance` takes from this. Doubtful is 0.98 before the final
report as after it, whatever ESPN's line. Before the final report, after a
played game, the latest midweek line reads by when ESPN set the tag: an
RB/WR/TE tagged from the game is 0.75 when he did not practice and 0.21 when
limited; tagged from the practice report on, 0.3 and 0.05; where nothing says
when, 0.5 and 0.08, the rate over every timing; 0.02 after a full practice.
The 0.75 allows for the few withdrawn lines in its cell. A quarterback reads
the same, except 0.22 limited at any timing. A quarterback who missed his last
game is 0.95 when he did not practice, 0.5 limited, and 0.25 full. After the
final report, an RB/WR/TE who played and was tagged from the game is 0.8 after
not practicing, 0.27 limited, 0.12 full (the 4/32, since the 4/20 is mostly
concussions), and 0.36 where no line is known; tagged from the practice report
on, 0.25, 0.1, 0.03, and 0.1; §10's cells stand where nothing says when, and
for quarterbacks, kickers, and a missed game. A Questionable is timed from
when ESPN first listed him in an unbroken run of tags. The timing is not read
where he has no last game, nor after the final report of a Thursday game,
whose first report comes the day after his last game, when ESPN tags that
game's injuries too.

Not taken, each for a source the tools did not read when this was measured:
the injury before the final report and the reason for a midweek absence, which
§13 takes; what a note expects, which needs ESPN's note; the return date and the notes' detail words bear on later weeks,
which this chance does not cover; leaving a game early needs snap shares. The
injury on the final report is not added alone, because concussion and
hamstring are twice as common among players tagged from the game and the two
were measured together only midweek. Wednesday's line beside Thursday's waits
on reading more than a club's latest filing.

## 13. The injury before the final report, beside the tag and the line

**Measured December 22, 2026**, on §12's captures of ESPN's injury listings,
2016 to 2024: regulars ESPN lists as Questionable who played their last game,
kickers apart. The injury is the one ESPN's note names, in three groups
against every other. The counts by injury and by line were made twice, with
separate code, before the note patterns were corrected (§12), and once since;
those by when a player was tagged before any practice line, and before a
Thursday game, once.

- **Derived.** With a midweek practice line, 516/2,102 sat: concussion 71/120,
  hamstring 80/217, illness 6/77. In one logistic fit of the line, the tag's
  timing, and the injury, a concussion has 2.8 times the odds of sitting (95%
  interval 1.6 to 4.8), a hamstring 3.4 times (2.2 to 5.3), and an illness 0.2
  times (0.1 to 0.5). Held out by season, the three injuries gain 16 per 1,000
  in log loss over the line and the timing alone (7 to 24), in eight seasons
  of nine; 2018 is 1.9 worse.
- **Derived.** By line, not practicing then limited: concussion 57/68 and
  13/39, hamstring 51/67 and 29/150, illness 6/63 and 0/14, and every other
  injury 282/600 and 77/1,084. One factor per injury is enough: it does not
  differ by practice line, by the tag's timing, or for a quarterback.
- **Derived.** With other injuries, by line, tagged from the game, from the
  practice report, and at an unknown time: not practicing 139/196, 72/223, and
  71/181; limited 25/148, 27/544, and 25/392; full 0/4 over every timing. A
  limited quarterback sat 29/131 with any injury, 2.9 times the odds of anyone
  else at the same timing; one who did not practice sat like anyone else.
- **Derived.** On Monday and Tuesday before a Sunday game, before any practice
  report, 349/767 sat: concussion 67/103, hamstring 49/74, illness 1/2, other
  injuries 199/491, and 33/97 where the note names none. A concussion is 2.7
  times the odds (1.7 to 4.3) and a hamstring 2.9 (1.7 to 5.0), so the factors
  are those with a practice line. Every tag then dates from the game. Until
  Wednesday afternoon, with no line in the note, other injuries tagged from
  the game sat 184/458. On Wednesday, those tagged from the practice report
  sat 43/301, most with a line already.
- **Derived.** Before a Thursday game fewer sat, 41/196: concussion 5/6,
  hamstring 6/14, illness 0/2, and others 29/169. Of the others, 8/24 sat
  tagged from the game, 7/92 from the practice report, and 14/53 where it
  cannot be told. ESPN tags the last game's injuries the day the first report
  comes, so an installation often cannot tell either, and the pooled rate is
  near the figure for an unknown time.
- **Derived.** The injury adds nothing after a missed game, nor for a Doubtful
  or an Out. After the final report a concussion (16/54) and a hamstring
  (48/154) sat more often than others, and reading them does not beat §12's
  figures on held-out seasons.

The figures `sit_chance` takes from this, before the final report, for a
Questionable who played his last game and whose injury ESPN names. With an
injury other than the three, tagged from the game, from the practice report,
and at an unknown time: 0.72, 0.31, and 0.41 not practicing; 0.13, 0.045, and
0.05 limited, or 0.3, 0.12, and 0.13 for a quarterback; 0.02 after a full
practice; and with no line §12's 0.38, 0.14, and 0.2. The odds are then
multiplied by 3 for a concussion, 3.5 for a hamstring, and 0.2 for an illness,
whether or not a line is known. Where ESPN names no injury, §12's figures
stand. The installed tools read the injury ESPN types on its listings, and an
illness from its note as well, since the typed injury is not always why he
missed a practice. Before a Thursday game a Questionable reads as tagged at an
unknown time.

## 14. When NFL.com shows a club's report, weeks 14 to 16 of 2026

**Research date:** December 24, 2026.
**Method:** One installation's recorded filings, polled every five minutes from
December 11, 1:55 AM ET, to December 24, 2:46 PM ET. The page does not say
which day a filing is for. A club's versions are counted from its first with
any rows; times are ET.

- **Observed.** After the first poll, which caught every club at once, each
  new version appeared between midnight and 10 AM or between 3 PM and 11 PM.
  None of the morning's carried a game status. Tuesday's reports for week 15's
  and week 16's early games were first seen at 12:05 and 12:07 AM on
  Wednesday, and two clubs' changed again at 9:46 AM.
- **Derived.** In weeks 15 and 16, read as the day before's when first seen
  before noon, a club's first report falls on Tuesday for Thursday, Friday, and
  Saturday games, on Wednesday for Sunday games, and on Thursday for Monday
  games.
- **Observed.** On a Tuesday, a new Questionable tag comes from that day's
  report. From October 6 to December 22, among clubs that had played on Sunday
  or Monday, ESPN newly tagged 11 players over the 13 club-weeks before a Friday
  or Saturday game, all but one at 4 PM or later, and 2 over the 271 before any
  other.
- **Observed.** Game statuses came one day before Thursday games and two days
  before Saturday, Sunday, and Monday games. For the Friday games of December
  25 every club's Wednesday filing lacked them, and ESPN reported Green Bay's
  on Thursday.
- **Observed.** Of 64 final reports, one gave nobody a status: Cincinnati's in
  week 14. ESPN had cleared the players it had listed there as Questionable
  the day before.

The figures `sit_chance` takes from this: a report is final only where it
carries a game status, so a club that gives nobody one leaves ESPN's tags to
stand until ESPN clears them. A club's first report of the week is for the day
before when it was first seen before noon, which sets whether a tag came from
it.

## 15. Players practicing while on injured reserve

**Research date:** December 31, 2026.
**Method:** The table of §1 for 2020 to 2025: players on injured reserve at last
week's game, with return window open or not (R48 and R01), who are on this
week's report, all game days, the final regular-season week left out. For 2026,
one installation's recorded ESPN tags, projections, and results in weeks 4 to
16, for a QB, RB, WR, TE, or kicker ESPN still had on injured reserve, with the
club's report from nflverse through week 13 and from the installation's own
record from week 14. *Sat* in 2026 means ESPN gave him no result. The regular
of §1 stands beside a 2026 player ESPN projected for the week, since those are
the ones a lineup can use. Rates are sat/n.

- **Observed.** A player on injured reserve whose window is open is on his
  club's report. Before 2023 few were: 11 of the 270 such lines in the table.
- **Observed.** ESPN dropped the tag of 54 players who returned in 2026. For a
  Sunday game, 42 of 44 went on Saturday, none after 4:53 PM ET, and the other
  two earlier in the week. For a game on Monday or Saturday night, all seven
  went on the day of the game, between 4:05 and 4:22 PM. For a Friday afternoon
  game both went on Thursday, one of them at 6:14 PM,
  and for a Thursday night game the one went on Tuesday.
  **Inferred:** a club has until 4 PM ET the day before a game to activate him,
  or the same day for a night game other than Sunday's.
- **Derived.** An hour after that deadline, 11 of 12 whom ESPN still had on
  injured reserve and whose clubs had them Questionable sat; three hours after
  it, all of them.
- **Derived.** Three hours before the deadline, Questionable or practicing
  without a status on the final report:

  | | 2020 to 2025 | 2026 |
  |---|---|---|
  | Regular, or projected by ESPN | 16/57 | 4/31 |
  | Everyone | 92/186 | 10/50 |

  Regulars sat 8/34 after a full last practice and 8/22 after a limited one,
  too close to tell apart. All 11 Doubtful and 99 Out sat, both spans together.
- **Observed.** In weeks 14 to 16 every one of the 20 players ESPN had on
  injured reserve when his club's final report came in had a status on it. One
  without a status later had usually been activated, and the report changed.
- **Derived.** By his last practice of the week, whatever status followed:

  | | Did not practice | Limited | Full |
  |---|---|---|---|
  | Regulars, 2020 to 2025 | 6/7 | 26/40 | 13/39 |
  | Projected by ESPN at noon the day before the deadline, 2026 | 1/2 | 4/9 | 7/24 |

- **Derived.** The 2026 players ESPN did not project sat no differently enough to
  show: 6/18 Questionable at the final report, and at noon the day before the
  deadline 4/13 after a full last practice and 7/15 after a limited one.
- **Derived.** In weeks 14 to 16, of 8 whose line at noon two days before the
  deadline was limited, 4 sat, and 3 ended the week practicing fully.
- **Observed.** All 642 whom ESPN had on injured reserve three hours before the
  deadline, and whose clubs did not list them, sat. So did all 6 listed as not
  practicing and given no status.
- **Derived.** The 2020 to 2025 rates alone (0.28 at the final report; 0.33 after
  a full practice and 0.65 after a limited one before it) score a Brier of 0.17
  on the 50 players of 2026 at the final report, and 0.24 on 61 at noon the day
  before the deadline, where a certain sit scores 0.80 and 0.64.

The figures `reserve_sit_chance` takes from this, for a player ESPN still has on
injured reserve, whether or not ESPN projects him: 0.23 (20/88) where the final report lists him as Questionable;
before it, 0.32 (20/63) after a full practice; and 0.5 after a limited one, which
is between the 0.61 (30/49) of a last practice and the 0.32, since some limited
midweek go on to practice fully. Doubtful takes the 0.98 it has off the list, and
so does anyone in one of these rows still on the list an hour after the deadline.
A player the final report lists without a status keeps the figure for his
practice, since none was seen in that state. Ruled Out, not practicing without a
status, or not on the report, he sits. The line of a Thursday game's early report
is read here, though it estimates a practice not held, because being on it at all
says the window is open.
