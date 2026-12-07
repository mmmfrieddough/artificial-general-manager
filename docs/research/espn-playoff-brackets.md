# ESPN Playoff Brackets and Consolation Ladders, Observed

**Research date:** December 6, 2026
**Status:** Dated observation. Not a specification, and it authorizes no
feature.
**Related:** #637, which reads what §5 set up once the playoffs are played;
#614, which §3.3 bears on; #582; `SCHD-C08`, `SCHD-C22`, `SCHD-C30` to
`SCHD-C38`, `WAIV-C40` and `TRAD-C39` in `knowledge/espn-mechanics/`.
**Method:** Three instruments, each named where it is used. Reads of the
project's test leagues from the commissioner test account (§1, §4, §5), whose
only writes created and configured the two leagues of §5. The playoffs and
league settings pages of ESPN's fantasy web client, Kona build
`d7e761657d6d-1.528`, served as public assets from ESPN's CDN (§2, §4). And
sixteen finished seasons of ESPN leagues outside the project, as ESPN
responses other projects have published on GitHub (§3). This project made
none of those requests and read only their schedules, seeds and final ranks.
**Scope:** how ESPN fills the playoff weeks beyond the championship bracket:
the three kinds of playoff matchup, how each pairs its teams from week to
week, how final places are decided, and how a bye is carried; the two settings
that change any of it; and what only a played postseason can settle (§6).

## 1. A schedule entry names its bracket, and ESPN projects the first round

**Observed, December 6, 2026, 7:57 PM Eastern,** in `AGM Test League 4`
(league `490040603`): 12 teams, six in the playoffs, a 14-period regular
season with week 13 in progress. The same moment, three view sets:

| Views | Schedule entries | Entries after period 14 |
|---|---|---|
| `mMatchupScore` | 84 | none |
| `mMatchupScore`, `mProjectedPlayoffMatchups` | 91 | 7, every one `projected: true` |
| `mProjectedPlayoffMatchups` | 91 | 7, each holding only `matchupPeriodId` and `projected` |

Under the pair, every regular-season entry also carries `projected: false`.
The seven, sides cut to `teamId` and `totalPoints`, with each side's
`playoffSeed` from `mTeam` after the bar:

```text
{"home": {"teamId": 5, "totalPoints": 0.0}, "id": 85, "matchupPeriodId": 15, "playoffTierType": "WINNERS_BRACKET", "projected": true, "winner": "UNDECIDED"} | 1 -
{"away": {"teamId": 11, "totalPoints": 0.0}, "home": {"teamId": 7, "totalPoints": 0.0}, "id": 86, "matchupPeriodId": 15, "playoffTierType": "WINNERS_BRACKET", "projected": true, "winner": "UNDECIDED"} | 4 5
{"away": {"teamId": 10, "totalPoints": 0.0}, "home": {"teamId": 12, "totalPoints": 0.0}, "id": 87, "matchupPeriodId": 15, "playoffTierType": "WINNERS_BRACKET", "projected": true, "winner": "UNDECIDED"} | 3 6
{"home": {"teamId": 2, "totalPoints": 0.0}, "id": 88, "matchupPeriodId": 15, "playoffTierType": "WINNERS_BRACKET", "projected": true, "winner": "UNDECIDED"} | 2 -
{"away": {"teamId": 4, "totalPoints": 0.0}, "home": {"teamId": 9, "totalPoints": 0.0}, "id": 89, "matchupPeriodId": 15, "playoffTierType": "LOSERS_CONSOLATION_LADDER", "projected": true, "winner": "UNDECIDED"} | 7 8
{"away": {"teamId": 1, "totalPoints": 0.0}, "home": {"teamId": 8, "totalPoints": 0.0}, "id": 90, "matchupPeriodId": 15, "playoffTierType": "LOSERS_CONSOLATION_LADDER", "projected": true, "winner": "UNDECIDED"} | 9 10
{"away": {"teamId": 3, "totalPoints": 0.0}, "home": {"teamId": 6, "totalPoints": 0.0}, "id": 91, "matchupPeriodId": 15, "playoffTierType": "LOSERS_CONSOLATION_LADDER", "projected": true, "winner": "UNDECIDED"} | 11 12
```

The same pair of views, read the same day across the pool, by seed:

| League | Teams | Playoff teams | Winner's bracket | Consolation ladder |
|---|---|---|---|---|
| `AGM Test League 4`, `490040603` | 12 | 6 | 1 alone, 4v5, 3v6, 2 alone | 7v8, 9v10, 11v12 |
| `AGM Test League 6`, `2074324012` | 10 | 6 | 1 alone, 4v5, 3v6, 2 alone | 7v8, 9v10 |
| `AGM Test League 1`, `2078126874` | 4 | 3 | 1 alone, 2v3 | 4 alone |
| `AGM Test League 2`, `284568511` | 4 | 4 | 1v4, 2v3 | none |
| `AGM Test League 7`, `1049852711` | 10 | 6 | none | none |

League 7 was drafted during week 13 and had no decided game.

**Derived.**

- `playoffTierType` names the bracket an entry belongs to. Two values beyond
  `NONE` occur in a first round; the third, `WINNERS_CONSOLATION_LADDER`,
  holds teams the winner's bracket has knocked out, so it starts with the
  second round (§3).
- A first-round bye is a `WINNERS_BRACKET` entry with `home` and no `away`,
  `winner: "UNDECIDED"`. In a six-team field the byes are seeds 1 and 2, the
  teams drawn against an eight-slot bracket's empty slots 7 and 8
  (`SCHD-C22`).
- The consolation ladder's first round pairs neighbouring seeds from the top
  of the teams that missed the playoffs, and with an odd number of them the
  lowest seed is an entry with no `away` (League 1, seed 4). A league whose
  every team makes the playoffs has no ladder (League 2).
- The projection follows the standings and needs a decided game (League 7).
  It exists only under `mProjectedPlayoffMatchups`, which the project's
  adapter does not request, so the adapter's schedule holds no playoff entry
  until ESPN draws the real bracket.

**Untested:** when the real bracket replaces the projection. The expectation is
the nightly run after the last regular-season week, December 15 for these
leagues (§6).

## 2. What ESPN's playoffs page lays out

**Observed in the client bundle,** the playoffs page chunk.

- The page heads the bracket "Projected Playoff Matchups" before the playoffs,
  "Playoff Matchups" during them, and "Final Playoff Results" in the
  offseason.
- It draws three sections, one per tier: "WINNER'S BRACKET",
  "WINNER'S CONSOLATION LADDER" and "CONSOLATION LADDER", the last holding
  `LOSERS_CONSOLATION_LADDER` entries.
- The consolation ladder section lays out `ceil(n / 2)` games a round, where
  `n` is the league size less the playoff team count, numbered C1 onward
  through the rounds. Every game outside the final round carries a label
  saying where its teams go next: with `g` games a round, game `k` sends its
  winner to game `k + g - 1` and its loser to game `k + g + 1`, each held
  inside the next round's first and last game. With six ladder teams that
  reads "GmC1 - W to GmC4, L to GmC5", "GmC2 - W to GmC4, L to GmC6" and
  "GmC3 - W to GmC5, L to GmC6"; with two, "GmC1 - W to GmC2, L to GmC2".
- With `consolationLadderDisabled` true the page leaves the ladder's entries
  out of the bracket and shows them only while the playoff matchups are being
  edited, which takes League Manager powers. Its own count of a round's games
  drops the ladder's share at the same time, and the winner's bracket and
  winner's consolation ladder sections are drawn either way.
- The winner's consolation ladder section is laid out on a 16-team bracket's
  game numbers: in an eight-slot bracket the first-round losers' games are 17
  and 18 in the semifinal round, then 19 and 20 in the final round beside the
  third-place game, 16.

**Derived.** The client encodes a ladder in which each round moves a winner up
one game and a loser down one, held at the ends. That is what ESPN's client
expects, which is weaker than what its server did; §3 is the server. What the
client does not say is whom the server puts in games 17 to 20 when a bracket
has byes.

## 3. Sixteen finished seasons

### 3.1 Where they come from

Raw ESPN responses, or in S4, S8 and S11 one project's summary of them, found
by searching GitHub for `LOSERS_CONSOLATION_LADDER` and then for the settings
of the leagues that turned up. Each file is pinned by its git blob. Seeds are
each team's `playoffSeed` and final places its `rankCalculatedFinal`, from the
same league's team read.

| | Repository | File | Blob | Holds |
|---|---|---|---|---|
| S1 | `cwendt94/espn-api` | `tests/football/unit/data/league_matchupScore_2015.json`, with `league_2015_data.json` | `a703a49`, `bada91a` | Schedule; teams and settings, which carry no ladder or reseeding field |
| S2 | `cwendt94/espn-api` | `tests/football/unit/data/league_matchupScore_2018.json`, with `league_2018_data.json` | `fe9d603`, `c9eccc5` | The same league three seasons on, the same way |
| S3 | `ChimoMallous/league_ledger` | `tests/fixtures/2025_mMatchupScore.json`, with `2025_mTeam.json` and `2025_mSettings.json` | `cfa00ba`, `5c4455a`, `8f37e13` | Schedule, teams, settings: ladder on, reseeding off |
| S4 | `drburke-droid/NFL` | `outputs/espn_league_state_2024.json` | `56f5868` | A summary: each game's teams, `winner` and `playoff_tier`, each team's seed, reseeding off; no final places |
| S5 | `srolandmarshall/ffl-draft-2026` | `test/fixtures/files/espn/league_snapshot_2016.json` | `5119ad1` | Schedule, teams, settings: ladder on, reseeding off |
| S6 | `salty-api/whohashim-home` | `workleague/build/data/raw/2016.json` | `7d174f5` | Schedule, teams, settings: ladder on, reseeding off |
| S7 | `JakePartusch/fantasy-tools` | `src/api/response.json` | `a89bb2e` | Schedule, teams, settings without a ladder or reseeding field |
| S8 | `drburke-droid/NFL` | `outputs/espn_league_state_2023.json` | `15cf34f` | As S4 |
| S9 | `nicholas-fierro/espn-league-overview` | `tests/fixtures/espn-2024-final.json` | `cb8d083` | Schedule, teams, settings without a ladder or reseeding field |
| S10 | `srolandmarshall/ffl-draft-2026` | `test/fixtures/files/espn/league_snapshot_2025.json` | `dc841bf` | As S5 |
| S11 | `drburke-droid/NFL` | `outputs/espn_league_state_2025.json` | `1b2a32d` | As S4 |
| S12 | `salty-api/whohashim-home` | `workleague/build/data/raw/2019.json` | `0fa94ee` | As S6 |
| S13 | `salty-api/whohashim-home` | `workleague/build/data/raw/2022.json` | `9425a83` | As S6 |
| S14 | `salty-api/whohashim-home` | `workleague/build/data/raw/2023.json` | `d70749a` | As S6 |
| S15 | `salty-api/whohashim-home` | `workleague/build/data/raw/2024.json` | `19f41bb` | As S6 |
| S16 | `salty-api/whohashim-home` | `workleague/build/data/raw/2025.json` | `59f293e` | As S6 |

Nine of the sixteen carry `consolationLadderDisabled`, every one `false`. A
search for files holding it `true` found none.

### 3.2 The brackets as played

`a>b` is seed `a` beating seed `b`, and `a bye` a seed with no opponent. Weeks
are counted within the playoffs, ESPN's matchup period in brackets, and each
tier's games are in ESPN's own order, which in the consolation ladder is top
game first.

**S1: 2015, 8 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (14) | 1 bye, 4>5, 3>6, 2 bye | none | 7>8 |
| 2 (15) | 4>1, 3>2 | 6>5 | 7>8 |
| 3 (16) | 3>4 | 2>1, 6>5 | 8>7 |

Final order by seed (`rankCalculatedFinal`): 3, 4, 2, 1, 6, 5, 8, 7.

**S2: 2018, 10 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (14) | 1 bye, 5>4, 6>3, 2 bye | none | 7>8, 10>9 |
| 2 (15) | 5>1, 6>2 | 4>3 | 10>7, 8>9 |
| 3 (16) | 5>6 | 2>1, 3>4 | 7>8, 10>9 |

Final order by seed (`rankCalculatedFinal`): 5, 6, 2, 1, 3, 4, 7, 8, 10, 9.

**S3: 2025, 10 teams, 4 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (16) | 4>1, 2>3 | none | 6>5, 8>7, 9>10 |
| 2 (17) | 4>2 | 3>1 | 8>6, 5>7, 9>10 |

Final order by seed (`rankCalculatedFinal`): 4, 2, 3, 1, 8, 6, 5, 7, 9, 10.

**S4: 2024, 11 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (15) | 1 bye, 4>5, 6>3, 2 bye | none | 8>7, 10>9, 11 bye |
| 2 (16) | 1>4, 2>6 | 5>3 | 10>8, 7>11, 9 bye |
| 3 (17) | 1>2 | 4>6, 5>3 | 10>7, 8>9, 11 bye |

**S5: 2016, 12 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (14) | 1 bye, 4>5, 6>3, 2 bye | none | 8>7, 10>9, 11>12 |
| 2 (15) | 1>4, 2>6 | 5>3 | 10>8, 11>7, 9>12 |
| 3 (16) | 2>1 | 6>4, 5>3 | 10>11, 8>9, 7>12 |

Final order by seed (`rankCalculatedFinal`): 2, 1, 6, 4, 5, 3, 10, 11, 8, 9, 7, 12.

**S6: 2016, 12 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (14) | 1 bye, 4>5, 3>6, 2 bye | none | 7>8, 9>10, 12>11 |
| 2 (15) | 4>1, 3>2 | 5>6 | 9>7, 12>8, 11>10 |
| 3 (16) | 3>4 | 1>2, 6>5 | 9>12, 11>7, 8>10 |

Final order by seed (`rankCalculatedFinal`): 3, 4, 1, 2, 6, 5, 9, 12, 11, 7, 8, 10.

**S7: 2018, 12 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (13) | 1 bye, 4>5, 6>3, 2 bye | none | 8>7, 10>9, 12>11 |
| 2 (14) | 1>4, 2>6 | 5>3 | 8>10, 12>7, 9>11 |
| 3 (15) | 2>1 | 4>6, 5>3 | 8>12, 10>9, 7>11 |

Final order by seed (`rankCalculatedFinal`): 2, 1, 4, 6, 5, 3, 8, 12, 10, 9, 7, 11.

**S8: 2023, 12 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (15) | 1 bye, 4>5, 3>6, 2 bye | none | 7>8, 10>9, 11>12 |
| 2 (16) | 4>1, 3>2 | 5>6 | 10>7, 11>8, 9>12 |
| 3 (17) | 3>4 | 2>1, 5>6 | 11>10, 9>7, 12>8 |

**S9: 2024, 12 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (15) | 1 bye, 4>5, 3>6, 2 bye | none | 8>7, 9>10, 11>12 |
| 2 (16) | 1>4, 3>2 | 6>5 | 8>9, 7>11, 10>12 |
| 3 (17) | 1>3 | 4>2, 5>6 | 7>8, 10>9, 11>12 |

Final order by seed (`rankCalculatedFinal`): 1, 3, 4, 2, 5, 6, 7, 8, 10, 9, 11, 12.

**S10: 2025, 12 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (15) | 1 bye, 4>5, 6>3, 2 bye | none | 7>8, 10>9, 12>11 |
| 2 (16) | 4>1, 6>2 | 3>5 | 10>7, 8>12, 11>9 |
| 3 (17) | 4>6 | 1>2, 3>5 | 10>8, 11>7, 9>12 |

Final order by seed (`rankCalculatedFinal`): 4, 6, 1, 2, 3, 5, 10, 8, 11, 7, 9, 12.

**S11: 2025, 12 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (15) | 1 bye, 5>4, 6>3, 2 bye | none | 8>7, 9>10, 11>12 |
| 2 (16) | 5>1, 2>6 | 3>4 | 8>9, 11>7, 12>10 |
| 3 (17) | 2>5 | 1>6, 4>3 | 8>11, 12>9, 10>7 |

**S12: 2019, 14 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (14) | 1 bye, 4>5, 3>6, 2 bye | none | 7>8, 10>9, 11>12, 13>14 |
| 2 (15) | 4>1, 3>2 | 5>6 | 10>7, 8>11, 9>13, 12>14 |
| 3 (16) | 4>3 | 2>1, 5>6 | 10>8, 7>9, 11>12, 14>13 |

Final order by seed (`rankCalculatedFinal`): 4, 3, 2, 1, 5, 6, 10, 8, 7, 9, 11, 12, 14, 13.

**S13: 2022, 14 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (15) | 1 bye, 4>5, 3>6, 2 bye | none | 8>7, 9>10, 12>11, 13>14 |
| 2 (16) | 1>4, 3>2 | 5>6 | 8>9, 12>7, 10>13, 14>11 |
| 3 (17) | 1>3 | 2>4, 5>6 | 8>12, 10>9, 7>14, 13>11 |

Final order by seed (`rankCalculatedFinal`): 1, 3, 2, 4, 5, 6, 8, 12, 10, 9, 7, 14, 13, 11.

**S14: 2023, 14 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (15) | 1 bye, 5>4, 3>6, 2 bye | none | 8>7, 9>10, 11>12, 13>14 |
| 2 (16) | 1>5, 2>3 | 4>6 | 8>9, 11>7, 13>10, 14>12 |
| 3 (17) | 1>2 | 5>3, 4>6 | 11>8, 13>9, 14>7, 10>12 |

Final order by seed (`rankCalculatedFinal`): 1, 2, 5, 3, 4, 6, 11, 8, 13, 9, 14, 7, 10, 12.

**S15: 2024, 14 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (15) | 1 bye, 5>4, 3>6, 2 bye | none | 7>8, 9>10, 12>11, 13>14 |
| 2 (16) | 1>5, 3>2 | 4>6 | 9>7, 12>8, 10>13, 11>14 |
| 3 (17) | 1>3 | 2>5, 4>6 | 9>12, 10>7, 11>8, 13>14 |

Final order by seed (`rankCalculatedFinal`): 1, 3, 2, 5, 4, 6, 9, 12, 10, 7, 11, 8, 13, 14.

**S16: 2025, 14 teams, 6 in the playoffs.**

| Week | Winner's bracket | Winner's consolation ladder | Consolation ladder |
|---|---|---|---|
| 1 (15) | 1 bye, 4>5, 6>3, 2 bye | none | 8>7, 9>10, 11>12, 14>13 |
| 2 (16) | 4>1, 6>2 | 3>5 | 8>9, 7>11, 14>10, 13>12 |
| 3 (17) | 6>4 | 2>1, 5>3 | 8>7, 9>14, 11>13, 10>12 |

Final order by seed (`rankCalculatedFinal`): 6, 4, 2, 1, 5, 3, 8, 7, 9, 14, 11, 13, 10, 12.

### 3.3 What they show

**Derived: the consolation ladder moves a winner up one game and a loser down
one.** Number a week's ladder games from the top. A game's winner plays the
next week in the game one higher and its loser in the game one lower, nobody
moving above the top game or below the bottom one, and a team with no opponent
counts as a winner. Fourteen of the sixteen seasons follow it in every ladder
game: 29 of the 31 changes from one week to the next. In 26 of those, ladders
of three or four games, the rule picked one pairing out of at least fifteen,
which agreement by chance does not explain. S4 is the odd-sized case: the
bottom game holds one team each week, that team moves up, and the team losing
into the bottom game sits out the week after.

**The two exceptions are 10-team leagues, both in their final week.**

- S2, four ladder teams: week 3 repeated the first week's pairings, 7 v 8 and
  10 v 9, where the rule pairs week 2's winners, 10 v 8, and its losers, 7 v 9.
- S3, six ladder teams and two playoff weeks, the ladder on: week 2 paired the
  winners of 5 v 6 and 7 v 8, their losers, and 9 v 10 again, where the rule
  gives 6 v 8, 5 v 9 and 7 v 10.

Neither is a pattern any other season follows, and nothing in the files can
show whether a League Manager edited the games, which ESPN allows at any time
(`SCHD-C11`). S2's league followed the rule in S1, with a two-team ladder that
cannot tell. #637 reads the four-team ladders of Leagues 6 and 7 for it.

**Derived: the final week alone decides the places.** In all 13 seasons
carrying `rankCalculatedFinal`, each final-week game decided two neighbouring
places, in ESPN's own order: the title game first and second, the winner's
consolation ladder's games third and fourth and then fifth and sixth, and the
consolation ladder's games downward from the place after the playoff field.
No earlier result entered. In S1 seed 7 beat seed 8 in weeks 1 and 2, lost to
them in week 3, and finished eighth; in S2, S6, S9 and S16 the first-round
losers' week-2 winner lost their week-3 rematch and finished sixth. Had places
come from records or points over the playoffs, those five would have gone the
other way.

**Derived: in a six-team field the first-round losers meet twice.** In all 15
seasons with a six-team field, the two first-round losers played each other in
the semifinal week and again in the final week, and the semifinal losers met
in the final week. With reseeding off, the semifinals were seed 1 against the
winner of 4 v 5 and seed 2 against the winner of 3 v 6 every time. So in an
eight-team league with six in the playoffs, S1, seeds 7 and 8 met three times
and the first-round losers twice, and the final week's meetings set the
places.

**Derived: a bye is a scored matchup nobody decides.** Seeds 1 and 2 had the
byes in all 15 six-team fields. Each is an entry with `home` alone and
`winner: "UNDECIDED"` after the season too, its `totalPoints` still scored:
139.4 and 112.4 in S2, 113 and 89 in S1, and 3.0 for one bye team in S10. S4's
consolation bye looks the same in its summary and counted as a win (above).

**Not in any of the sixteen:** a field of seven or eight teams, so whom the four
first-round losers of a full eight-slot bracket play; the ladder off;
reseeding on; and a tied playoff game.

**Limits of the source.** Other projects captured these, with requests,
accounts and moments of their own. A League Manager's edit to a game would not
show. Three of the sixteen are one project's summaries rather than ESPN's
payloads, and they carry no final places.

## 4. The two settings

### 4.1 Consolation Ladder

**Observed in the client bundle,** the league settings page: a Yes or No
setting labelled "Consolation Ladder", writing
`scheduleSettings.consolationLadderDisabled`, Yes when that is `false`. Its
help text: "When enabled, teams that don't make the playoffs continue to play
games in a consolation ladder. When disabled, only winners' brackets are
included in the playoffs."

**Observed in reads:** `false` in all six format templates
(`leaguedefaults/1`, `3`, `5`, `6`, `7` and `8`, read December 6), in every
league of §1, and in the nine finished seasons that carry it. ESPN's
lock-time article does not name it.

What the playoffs page does with it is §2. **Untested:** whether ESPN's server
still schedules the teams that missed the playoffs when it is off, and how it
places them.

### 4.2 The playoff transaction lock

**Observed in the client bundle,** the same page:

- "Lock Transactions for Eliminated Teams During Playoffs", Yes or No, writing
  `acquisitionSettings.transactionLockingEnabled`. Its help text: "Do not
  allow teams that have not made the playoffs or have been eliminated from the
  playoffs from adding, dropping, proposing or accepting trades for players
  during playoff weeks. Once the season is over, all teams are eligible to make
  transactions."
- "Lock Teams Not Eligible for", writing
  `acquisitionSettings.finalPlaceTransactionEligible`. It offers the odd
  places from first up to the playoff team count. Switching the lock on sets
  it to the highest of them, 5 with six playoff teams and 3 with four, and
  switching it off sets 0. Read-only, it reads "Teams that are not eligible for
  5th Place are locked from making transactions".
- The client disables a team's add, drop and trade controls where its
  `teams[].isTransactionLocked` reads `true`, and counts a team able to trade
  only where it is `false`, trades are allowed, and the team is under the trade
  limit.

**Observed in reads:** `false` and `0` in all six format templates and every
league of §1, and `isTransactionLocked` `false` on every team read so far.
ESPN's lock-time article names neither setting.

**Derived from the client:** at the default place a team is locked once it can
no longer finish fifth, so with six playoff teams that is the teams that
missed the playoffs and no playoff team. **Untested:** all of it on ESPN's
server.

### 4.3 Writing them

**Observed, December 6, 7:55 PM.** Leagues created with `createAsTypeId=1`
and eight teams read back ESPN's defaults for that size:

```json
{"consolationLadderDisabled": false, "matchupPeriodCount": 14, "matchupPeriodLength": 1, "periodTypeId": 1, "playoffMatchupPeriodLength": 0, "playoffMatchupPeriodLengthByRound": {"1": 1, "2": 2}, "playoffReseed": false, "playoffSeedingRule": "TOTAL_POINTS_SCORED", "playoffSeedingRuleBy": 0, "playoffTeamCount": 4, "variablePlayoffMatchupPeriodLength": true}
```

| `POST {league}/settings` | Result |
|---|---|
| `scheduleSettings`: `playoffTeamCount: 6`, `playoffMatchupPeriodLength: 1`, `playoffReseed: true`, `consolationLadderDisabled: true` | `409 SETTINGS_SCHEDULE_INVALID_PLAYOFF_MATCHUP_PERIOD_LENGTH_BY_ROUND`, "Must configure a valid matchup period length for each playoff round."; that league was deleted |
| the same with `variablePlayoffMatchupPeriodLength: false` and `playoffMatchupPeriodLengthByRound: {}` | `200`, read back: six teams, three one-week rounds in weeks 15 to 17, reseeding on, the ladder off |
| `scheduleSettings` as above without reseeding or the ladder; `acquisitionSettings`: `transactionLockingEnabled: true`, `finalPlaceTransactionEligible: 3`; `tradeSettings.deadlineDate` `1802710800000` | `200`, read back |

**Derived.** A playoff team count the variable round lengths cannot hold is
refused rather than reshaped, and fixed one-week rounds take it. Leagues 4, 6
and 7 hold the same fixed shape. The lock's place is stored as written, not
reset to the client's default.

## 5. Two leagues set up for the playoffs

**Observed, December 6.**

| League | Id | Teams | Settings | For |
|---|---|---|---|---|
| `AGM Playoff Test: Ladder Off` | `152176649` | 8: the commissioner 1, the manager 7 | Six playoff teams in weeks 15 to 17, the ladder off, reseeding on | What ESPN gives seeds 7 and 8 with the ladder off; whether week 16 pairs seed 1 with the lowest seed left, which shows only if a lower seed wins in week 15 |
| `AGM Playoff Test: Lock` | `352282561` | 8: the commissioner 7, the manager 1 | Six playoff teams in weeks 15 to 17, the ladder on, the lock on with place 3, trade deadline February 15, 2027 | Who locks when and what a locked team is refused; the place of 3 should lock the first-round losers after week 15 and never the semifinal losers. Also a live two-team ladder |

Both drafted by autopick at 8:00 PM and read `currentMatchupPeriod` 13 after,
so weeks 13 and 14 seed them. They are outside the test league pool, so no
checkout claims them.

Neither holds a team of the third test account. A ten-team league
`just league create` tried first was refused at that account's join,
`409 LEAGUE_MAX_TEAMS_OWNED`, "This member manages the maximum allowed number
of teams.  Maximum allowed is 25.", and deleted: the account holds 25 teams
across the pool, ten of them in League 4 and eight in League 6. Read by an account holding no team, a
private league answers `401`, "You are not authorized to view this League.",
which is why `tools/season-end-probe` now reads each account's transaction
history only for the accounts holding a team. Its second instance runs in the
Lock league from 8:05 PM, and that evening's round of moves drew `200` for all
of them.

## 6. What this did not settle

- **The ladder off.** Whether the server still schedules the teams that miss
  the playoffs, and how it places them (§4.1). The Ladder Off league answers
  it.
- **The playoff transaction lock.** When `isTransactionLocked` turns, for whom,
  what a locked team is refused and with what token, and when it turns back
  (§4.2). The Lock league answers it.
- **Reseeding on.** No finished season had it. The Ladder Off league answers it
  only if a lower seed wins in the first round.
- **The two 10-team exceptions** (§3.3). Leagues 6 and 7 each play a
  four-team ladder this year.
- **A field of seven or eight teams:** whom the first-round losers play, which
  the client lays out as games 17 to 20 (§2).
- **When the real bracket replaces the projection** (§1), which the
  season-end probe's snapshots in League 4 and the Lock league will date.
- **A tie in a consolation game**, and whether the league's playoff matchup tie
  rule decides it.
- **Whether `eliminated` and `eliminationMatchupPeriod` move for a team the
  bracket knocks out.** The client reads them beside the knockout format's
  elimination message; the season-end probe records both in League 4.
- **When either setting locks.** ESPN's lock-time article names neither.
