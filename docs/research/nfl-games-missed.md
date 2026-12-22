# What a player's chance of missing games depends on

**Research date:** December 22, 2026.
**Status:** Dated evidence for #633. Not a specification, and it authorizes no
feature.
**Method:** nflverse's rosters, injury reports, snap counts, and play by play
for 2015 to 2026; the web archive's captures of ESPN's injury listings for
2016 to 2024, as `nfl-designation-sit-rates.md` §12 describes them; ESPN's
stored projections for 2018 to 2025; and one installation's projection history
from September 27 to December 5, 2026. Every section was recounted with
separate code, and its corrections are applied; what was counted only once is
named. Rates are games missed over games, intervals are 95% from resampling
players, and scores are log loss on seasons the figures were not taken from.

## Answers

- **Injury against role loss.** Only the injury part of ADR 0035's rate
  belongs in a chance that multiplies ESPN's line. When a healthy player is
  not going to play, ESPN has taken nearly all of a quarterback's line and
  most of anyone else's by kickoff. The rate should change, most of all for
  the quarterbacks below the top 16 and for kickers.
- **Given exposure.** A healthy player's chance of missing a game through
  injury starts near 0.03 for the next one and climbs to about 0.14 by the
  eighth, less for a kicker. Games already missed and past designations add a
  little across all the seasons, but what was learned from the first five did
  not improve the last five. Age and workload add nothing.
- **A player already out.** His status and the games he has missed say how
  long he stays out, far better than any flat rate (§3). What was measured is
  the players ESPN lists, not its withdrawn projections.
- **The locks.** The reserve minimum is certain. A season-ending absence is
  stated on ESPN's public injury listings, as a date and in words, late but
  reliably (§4).

## 1. Injury against role loss

**Derived.** The games missed behind ADR 0035's rates, 2015 to 2025, split by
cause, in games per 17 with the games themselves in brackets. The causes add
up to its rates within 0.02 games.

| Band | ADR 0035 | Injury | Healthy, on the roster | Off the roster |
|---|---|---|---|---|
| QB 1 to 16 | 2.51 | 2.01 (337) | 0.28 (46) | 0.05 (9) |
| QB 17 to 24 | 4.44 | 1.62 (130) | 2.36 (192) | 0.08 (7) |
| RB 1 to 12 | 3.38 | 2.74 (347) | 0.06 (8) | 0.19 (24) |
| RB 13 to 36 | 3.76 | 2.77 (667) | 0.47 (112) | 0.27 (64) |
| WR 1 to 12 | 2.56 | 2.20 (278) | 0.02 (2) | 0.12 (15) |
| TE 1 to 12 | 3.10 | 2.67 (329) | 0.05 (6) | 0 |
| K 1 to 12 | 3.15 | 1.51 (155) | 0.09 (9) | 1.52 (152) |

The rest is suspension, rest in the final week, COVID, and games played
without a statistic. The deeper quarterbacks miss no more through injury than
the top 16; what sets them apart is losing the job.

- **Derived.** ESPN's line already carries a role loss by the game it affects.
  Across 2018 to 2025, a healthy player who did not play had 98% of his recent
  line removed for a quarterback (176 cases) and 88% for an RB, WR, or TE
  (96). For tight ends alone it was 64%, on 14. A startable line that ended in
  a healthy absence was rare: QB 4/4,034, RB 4/5,844, WR 2/9,328, TE 8/4,038.
- **Derived, counted once and thin.** In 2026 the weekly line went to zero
  before the first game missed in 9 of 9 role losses at quarterback and
  kicker, a median of about four and a half days ahead. A back or receiver
  whose role was cut while he still played kept his line until after that game
  in 8 of 9. That is an error in the line, not in the chance he plays.
- **Derived.** A line for a later week does not allow for a future job loss.
  Read midweek in 2026 for games four to nine ahead, role losses took 45/537
  quarterback games and 45/589 kicker games, 7.3% of the line at each, against
  4/510 for RB, 0/716 for WR, and 0/463 for TE. The quarterback and kicker
  counts are 5 players and 6, so their size is very uncertain. When the player
  did play, his points came to 0.96, 1.02, 1.01, and 1.02 of the line for QB,
  K, RB, and WR, and 0.86 for TE. For the current week a tight end's came to
  0.94 (0.87 to 1.00), counted once.
- **Derived, counted once.** In season, ESPN's lines say who has the job now.
  When a hurt starting quarterback was confirmed back in 2026, five times, his
  stand-in's later weeks read zero before and after, and over 2,166 readings
  of a club's later week ESPN never gave two of its quarterbacks more than 5
  points each.
- **Derived.** They do not price who will lose it. Starting quarterbacks
  projected below the top 16 lose the job more often: 38/1,216 the next game
  and 357/3,128 five to eight games ahead (11.4%), against 14/1,922 and
  126/4,805 (2.6%) for the top 16. In 2026's later-week lines it was 54/494
  against 7/666. ADR 0035's deeper quarterback tier is mostly this. It does
  not belong in a chance of injury, but in season it is a loss that nothing
  prices.

## 2. A healthy player's chance of missing a game

**Derived.** Players who held their usual share of the snaps in a game, were
not left hurt by it, and carried no Out, Doubtful, or Questionable tag, 2016
to 2025: the share who then missed each later game of their club's through
injury, by games ahead. A later game lost to the role counts as one not missed
through injury, since leaving it out would keep the hurt players who would
have lost the job and drop the healthy ones who did. The scores below leave
those games out. The final week is left out of both.

| Position | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 13 |
|---|---|---|---|---|---|---|---|---|---|
| QB | 0.024 | 0.061 | 0.079 | 0.093 | 0.107 | 0.117 | 0.122 | 0.130 | 0.174 |
| RB | 0.026 | 0.072 | 0.100 | 0.117 | 0.127 | 0.132 | 0.138 | 0.143 | 0.194 |
| WR | 0.028 | 0.065 | 0.085 | 0.098 | 0.108 | 0.117 | 0.123 | 0.131 | 0.160 |
| TE | 0.025 | 0.066 | 0.091 | 0.110 | 0.123 | 0.134 | 0.134 | 0.142 | 0.175 |
| K | 0.012 | 0.022 | 0.033 | 0.043 | 0.047 | 0.051 | 0.055 | 0.058 | 0.081 |

The counts at one and eight games ahead: QB 108/4,448 and 301/2,311; RB
151/5,854 and 430/2,999; WR 342/12,023 and 816/6,215; TE 144/5,728 and
419/2,954; K 47/4,060 and 122/2,118.

- **Derived.** Against ADR 0035's rate, a curve of this kind gains 110 per
  1,000 for the next game (106 to 114) and 25 for games 2 to 8 (21 to 30), and
  28 (22 to 35) in the quarter of players with the most volume. It won in all
  ten seasons. Part of that is by construction, since the rate also counts
  role loss; scored against every absence it still gains 12 (9 to 15) over
  games 2 to 8. One rate per position costs only 3.3 more than the curve over
  games 2 to 8, but 33 to 43 for the next game.
- **Derived.** Games already missed carry a real association that is weak and
  shrinking: 1.65 times the odds of missing games 2 to 8 in 2016 to 2020 (1.37
  to 1.95), and 1.23 times (1.03 to 1.43) in 2021 to 2025. With each season
  held out in turn they gain 1.7 per 1,000 over games 2 to 8 (0.6 to 2.8).
  Taken from the first five seasons they did not improve the last five (0.5
  worse, from 1.3 better to 2.4 worse); taken from the last five they improved
  the first by 2.2 (1.3 to 3.1). Only the first direction is the one a
  forecast faces, so they are not used. Age and workload did not improve it
  either.
- **Derived, counted once.** Past designations gain the same 1.7 over games 2
  to 8 (0.6 to 2.9) and 0.35 for the next game, with each season held out in
  turn, and were not tested forward. A player's volume gains 1.0 for the next
  game (0.2 to 1.7) and nothing after it. ADR 0033's bar on varying the rate
  by player stands on this evidence.
- **Derived, counted once.** A player named hurt in the game who came back
  into it missed the next one 66/631, against 2.4% otherwise. It says nothing
  about later games, and ESPN's tag and the practice reports take it over
  within days.
- **Derived.** 2026 is running above the curve two to four games ahead,
  668/6,766 against 8.3%, or 1.19 times what it gives (1.00 to 1.39). The
  recount, whose definitions differ slightly, has 1.10 (0.93 to 1.30), so it
  is a high season or chance, and nothing here rescales the curve for it.

## 3. How long a player already out stays out

**Derived**, from ESPN's archived injury listings of 2016 to 2024 joined to
who took a snap, for QB, RB, WR, TE, and kickers who held a role. These are
players ESPN listed. The 2026 withdrawals and reinstatements #633 names (267
and 234 episodes) were not measured, so for them the rows are a proxy: they
follow the status that came with the withdrawal. The *coming game* is the one
a designation is about; game 1 is his club's next after it, byes skipped. Each
cell is the players who missed that game, for any reason, over those who sat
the coming one.

| State before the coming game | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| Out, missed none before | 292/468 | 183/424 | 131/382 | 108/359 | 88/329 | 67/294 | 66/265 | 51/232 |
| Out, missed 1 | 170/258 | 109/240 | 74/217 | 66/204 | 53/182 | 46/162 | 36/145 | 32/128 |
| Out, missed 2 or 3 | 111/171 | 68/149 | 53/132 | 47/124 | 36/115 | 30/96 | 28/85 | 26/76 |
| Out, missed 4 or more | 114/126 | 86/107 | 64/88 | 50/79 | 45/75 | 36/62 | 30/55 | 26/44 |
| Doubtful | 78/135 | 50/128 | 41/119 | 33/108 | 27/96 | 19/82 | 13/70 | 13/61 |
| Questionable, final report in | 125/336 | 90/302 | 75/271 | 64/244 | 57/218 | 47/200 | 39/171 | 39/153 |
| Questionable, Monday or Tuesday | 342/578 | 226/528 | 180/479 | 143/441 | 107/394 | 90/356 | 80/311 | 71/269 |
| Out by Tuesday after playing | 84/91 | 74/85 | 61/77 | 51/69 | 42/65 | 37/58 | 31/49 | 26/43 |
| Doubtful by Tuesday after playing | 40/48 | 29/42 | 21/42 | 15/42 | 12/39 | 10/32 | 8/31 | 7/28 |
| Reserve, 4 games still to serve | 80/80 | 75/75 | 69/69 | 47/58 | 36/53 | 31/49 | 23/44 | 17/32 |
| Reserve, 3 to serve | 133/133 | 123/123 | 90/111 | 68/100 | 56/93 | 48/85 | 36/68 | 29/56 |
| Reserve, 2 to serve | 150/150 | 111/135 | 84/122 | 67/113 | 63/107 | 45/88 | 39/75 | 34/68 |
| Reserve, 1 to serve | 114/139 | 87/127 | 69/114 | 63/106 | 46/88 | 41/76 | 35/69 | 29/60 |
| Reserve, eligible for 0 or 1 | 163/193 | 133/180 | 102/154 | 75/128 | 65/111 | 60/100 | 51/83 | 38/63 |
| Reserve, eligible for 2 to 4 | 136/148 | 97/117 | 79/100 | 69/88 | 59/75 | 45/58 | 34/47 | 25/35 |
| Reserve, eligible for 5 or more | 111/112 | 85/87 | 54/56 | 37/39 | 26/28 | 15/16 | 5/5 |  |

A Questionable who sits between Wednesday and the final report misses game 1
496/936, less than one listed on Monday or Tuesday. A listed player who plays
the coming game misses the next eight 202/2,006, 255/1,823, 255/1,659,
251/1,516, 241/1,351, 237/1,183, 211/1,037, and 201/911; one still
Questionable on the final report who plays misses game 1 147/1,226.

So a player's chance of missing a later game is his chance of sitting the
coming game times his row, plus the rest of the time at the rate of one who
plays. With both parts taken from the other seasons, and the two rows for an
Out or a Doubtful by Tuesday pooled, that scores 0.5629 in log loss on
held-out seasons, against 0.5781 for his status alone and 0.8444 for the flat
rate. The gain over status alone is 0.0152 (95% interval 0.0112 to 0.0195).
Each step has a plain reason: an Out who has missed four games is a long
injury, one ruled out by Tuesday was hurt badly enough to settle it early, and
a player who plays through a listing has shown he can.

- **Derived.** The Out rows run high for a current player from game 3 on. Outs
  have grown shorter: off reserve, game 3 was missed 176/426 in 2016 to 2021,
  68/224 in 2022 and 2023, and 12/79 in 2024.
- **Derived.** The injury moves an absence, multiplying the odds of missing a
  game. Two separate fits agree on: a concussion, 0.44 and 0.50 over games 1
  and 2 and nothing from game 3; foot or Achilles, 2.1 and 2.4 over games 1
  and 2, then 2.9 and 2.9; a note of a fracture, tear, or surgery, 1.9 and 2.4
  over games 1 and 2; and day-to-day, 0.5 in both over games 1 and 2. On
  reserve, a hamstring, calf, groin, or quadriceps is 0.46 and 0.49, and a
  fracture, tear, or surgery 14 and 15 over games 1 and 2, then 3.2 and 5.2. A sprain points the same way in both, fewer games missed from game 3,
  but the second fit's interval reaches no effect; "multiple weeks" rests on
  ten players.
- **Derived.** By position, a quarterback who sat has 1.5 and 1.6 times the
  odds of missing games 1 and 2, and 1.8 and 2.1 times from game 3. Few
  quarterbacks are behind it, and some of it may be the job rather than the
  injury.
- **Derived.** ESPN's return date adds little. Inside the reserve minimum the
  games are certain without it. Past the minimum, games before the dated one
  were missed 79/93, from eight players in 2024; off reserve it rests on two
  players. On a Questionable or a Doubtful it is a placeholder.
- **Derived.** ESPN shows players on a reserve list as Out as well as Injured
  Reserve, so the list has to be read before the status.

## 4. The absences that are certain

- **Derived.** The reserve minimum is four games, and three in 2020 and 2021.
  Nobody ESPN listed on injured reserve returned inside it: 396/396 in 2022 to
  2024, 153/153 in 2020 and 2021. At the first game he may play he still
  misses 362/443, then 275/405, 223/371, 197/342, and 142/276.
- **Observed.** The NFL's transactions date the move to reserve, and ESPN's
  finer status tells the lists apart. **Inferred.** Its `IR-R` marks a player
  designated to return.
- **Derived.** ESPN states a season-ending absence as a return date after his
  club's last regular-season game, on its public injury listings. Of the 44
  player-seasons so dated, 34 had a later game left, and they missed all 149.
  The date has to be compared by week: one player dated the day after his
  club's last game played it. It comes late, with 11 of the 44 dated by week
  10, all in 2024, and it appears only from late 2023. With 11 players, an
  early date could still be wrong up to about a quarter of the time.
- **Derived, counted once.** ESPN's notes state it in words. No player whose
  note affirmed it took another snap that season (0/52). A pattern alone is
  not enough: of 89 player-seasons matching a wide one, 14 played again, 12 of
  them where the note denied it or meant something else and 2 where it was
  hedged. Team announcements and other news were not checked as a source.

## 5. What it supports

- **ADR 0035's rate, in season:** replace it with §2's figures for a healthy
  player and §3's for one who is listed or out. Its deeper quarterback tier is
  mostly job loss, so it does not carry into a chance of injury.
- **The chance he plays:** injury, illness, and the reserve lists. Benching,
  release, and suspension stay with ESPN's line.
- **A quarterback's or kicker's future job loss:** ESPN's later lines leave it
  out, for the quarterbacks below the top 16 above all. Pricing it would take
  a separate figure, and ADR 0035's rate stops covering it once it is
  replaced. The shares in §1 size it.
- **Withdrawn weeks:** §3's rows give the chance he plays in each later game,
  at zero only inside the reserve minimum and once the season is stated to be
  over.

## Limits

- The curve is for a healthy player in his role. One who played through a
  listing reads §3's rate for those who play. One just back from an absence
  does too, except a quarterback, who missed the game after his return 29/154
  (19%), above it.
- The listings reach 2024, and injured reserve on them is fitted from 2020,
  when the rules on returning were loosened.
- Inactive lists are not recorded before week 5 of 2019, so earlier causes
  rest on injury reports and snap counts, and a player hurt and then replaced
  can be counted either way.
- The final regular-season week and the playoffs are outside every count.
