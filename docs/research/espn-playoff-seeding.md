# ESPN Playoff Seeding and a Tied Playoff Game, Observed

**Research date:** December 17, 2026; §4's result December 22, 2026
**Status:** Dated observation. Not a specification, and it authorizes no feature.
**Related:** #614; `SCHD-C03` to `SCHD-C06` and `SCHD-C19` in `knowledge/espn-mechanics/schedules-standings-and-playoffs.md`; `docs/research/espn-playoff-brackets.md` §3, whose sixteen seasons §3 here reads again; `docs/research/espn-read-capability-matrix.md` §4.1.2, the first seeding writes.
**Method:** Writes of the seeding tiebreaker and the divisions from the commissioner test account in three test leagues whose regular seasons had ended, each read back three seconds later (§1); reads of every test league's seeds (§2); the sixteen finished seasons of `espn-playoff-brackets.md` §3, seeded again by the season model's own seeding (§3); and one playoff round with every starter benched (§4). Each ordering was also put through the season model's seeding and through a rival reading of each rule, so that what an observation would have looked like had the rule been otherwise is on the page.

## 1. The seeding tiebreaker, written after the regular season

**Observed, December 17, 2026, 12:18 to 12:21 AM Eastern,** in `AGM Test League 3` (league `1218995542`): four teams, all four in the playoffs, one division, the league created partway through the season so that periods 6 to 14 were played. Week 15, the semifinals, had not kicked off. As found:

| Seed | Team | Record | Points for | Points against |
|---|---|---|---|---|
| 1 | 3 | 6-3 | 715.48 | 689.26 |
| 2 | 4 | 4-5 | 764.30 | 687.32 |
| 3 | 1 | 4-5 | 668.98 | 642.96 |
| 4 | 2 | 4-5 | 633.80 | 763.02 |

Every pair met three times. Among the three teams at 4-5, team 1 beat team 4 twice in three, team 4 beat team 2 twice, and team 2 beat team 1 twice, so each stood 3-3 against the other two.

Each write was

```
POST {WRITES}/…/leagues/1218995542/settings?scoringPeriodId=0
{"scheduleSettings":{"playoffSeedingRule":"<rule>"}}
→ 200, the league's settings echoed
```

and each moved `playoffSeed` and `status.standingsUpdateDate` by the read three seconds later, as on October 17 in week 6.

| Written | Teams from seed 1 | What a rival reading gives |
|---|---|---|
| `H2H_RECORD` | 3, 4, 2, 1 | 3, 4, 1, 2 without the restart after each seed |
| `TOTAL_POINTS_AGAINST` | 3, 2, 4, 1 | 3, 1, 4, 2 with fewer points against winning |
| `INTRA_DIVISION_RECORD` | 3, 4, 2, 1 | 3, 4, 1, 2 without the restart |
| `TOTAL_POINTS_SCORED` (as found) | 3, 4, 1, 2 | |

**Derived: the sequence restarts after each seed.** Under `H2H_RECORD` head to head left all three level at 3-3, points for took team 4, and between the two left head to head applied again: team 2, which had beaten team 1 twice, went ahead of a team 1 that outscored it. Carrying on with points for would have put team 1 ahead. `INTRA_DIVISION_RECORD` did the same, the division record in one division being the overall record. Under `TOTAL_POINTS_AGAINST` the team that allowed the most points took the higher seed, and the restart picked the same order as carrying on would.

**Two divisions, the same afternoon.** Teams 3 and 4 were put in one division and 1 and 2 in the other:

```
{"scheduleSettings":{"divisions":[{"id":0,"name":"East","size":2,"teamIds":[3,4]},
                                  {"id":1,"name":"West","size":2,"teamIds":[1,2]}]}}
→ 200
```

`divisionId` read back at once and the seeds did not move until the next seeding write, which also recomputed `record.division`: 3 and 2 at 2-1, 4 and 1 at 1-2.

| Written, two divisions | Teams from seed 1 | Without division winners first |
|---|---|---|
| `H2H_RECORD` | 3, 2, 1, 4 | 3, 4, 2, 1 |
| `INTRA_DIVISION_RECORD` | 3, 2, 1, 4 | 3, 4, 2, 1 |
| `TOTAL_POINTS_AGAINST` | 3, 2, 4, 1 | 3, 2, 4, 1 |
| `TOTAL_POINTS_SCORED` | 3, 1, 4, 2 | 3, 4, 1, 2 |

**Derived: division winners take the top seeds, and the tiebreaker picks the winner of a division whose teams are level.** Teams 1 and 2 were both 4-5. Under points for team 1 won the West and was seeded second, ahead of a team 4 at the same record with more points; under head to head and division record team 2 won it on their meetings; under points against, team 2 on the points it allowed.

One division and `TOTAL_POINTS_SCORED` were written back. The seeds and the week-15 matchups, ids 29 and 30, read as found.

**Unequal meetings, in two ten-team leagues.** In `AGM Test League 6` (league `2074324012`, six in the playoffs, periods 7 to 14 played) and `AGM Test League 7` (league `1049852711`, periods 13 and 14 played), `H2H_RECORD` was written and `TOTAL_POINTS_SCORED` written back three seconds later. Every playoff matchup after period 14 read the same afterwards as before.

| League | Tied | Meetings | Under `H2H_RECORD` | Head to head applied anyway |
|---|---|---|---|---|
| 6 | 1 and 7 at 6-2 | met once, 1 won | 1, 7 (7, 1 under points for) | 1, 7 |
| 6 | 3, 6 and 10 at 5-3 | 3 lost to 6 and to 10; 6 and 10 never met | 3, 6, 10 | 6, 10, 3 |
| 7 | 2, 4, 5 and 8 at 1-1 | 2 beat 4; no other pair met | 4, 2, 5, 8 | 2, 4, 5, 8 |

**Derived: head to head is skipped unless every tied team met every other equally often.** In League 6 it decided the pair that met once, and the order moved within seconds, so the write was read. Among 3, 6 and 10 it would have put team 3 last; ESPN seeded team 3 first, on points for. League 7 shows the same, but its order under `H2H_RECORD` is also its order under points for, so it cannot show on its own that the write was applied.

**Observed in passing: the bracket follows the seeds after the regular season.** In League 3 each write that moved the seeds redrew both semifinals to the new seeds, the same two matchup ids holding new teams, and writing the rule back restored them. ESPN accepted both settings with the playoffs drawn.

## 2. The test leagues as they finished

**Observed, December 17, 2026.** Every test league read, eight in all, from four teams to twelve and all on `TOTAL_POINTS_SCORED`, one with two divisions. In each, the season model's seeding of the regular season's results gave ESPN's `playoffSeed` order exactly. Fifteen groups of teams were level on record, two to four teams each; points for settled every one.

Seven of the eight were created partway through the season, and their earlier matchups stay on the schedule unscored, `UNDECIDED` at 0 to 0. ESPN's records leave them out: League 3 reads 6-3 and 4-5 in a fourteen-week regular season.

## 3. The sixteen finished seasons, seeded again

The seasons and their pinned files are in `docs/research/espn-playoff-brackets.md` §3.1. S6 and S12 to S16 carry two divisions and no team's `divisionId`; for each, exactly one split of the teams reproduces every team's `record.division`, and that split is used. S8, a summary with two divisions, carries neither, so it is left out.

**Derived: the season model's seeding gives ESPN's `playoffSeed` order in all fifteen.** Fourteen are on `TOTAL_POINTS_SCORED` and S7 on `H2H_RECORD`. Where a rival reading of a rule would have given a different order:

| Rule | Seasons where the rival reading changes the order | What changes |
|---|---|---|
| Division winners take the top seeds | S6, S7, S9, S14, S15, S16 | The seeds inside the field. In S6 a 7-6 division winner was seeded second, ahead of a 9-4 team; in S16 an 8-6 winner ahead of teams at 11-3 and 10-4 |
| Head to head only when the tied teams met equally | S7 | Which teams make the field: seven teams finished 7-5 |
| The sequence restarts after each seed | S7 | Seeds 7 and 8 |

No season tests the points against rule, which only decides a tie its own criterion reaches.

## 4. A tied playoff game

**Set up December 17, 2026, 12:19 AM Eastern,** in League 3: every starter on all four teams moved to the bench for week 15, before any game. Both semifinals, seed 1 against seed 4 and seed 2 against seed 3, the higher seed at home in each, should end 0 to 0. The league's `playoffMatchupTieRule` reads `NONE`, as in every league read, which is the case `SCHD-C19` says still advances the higher seed.

**Observed December 22, 2026.** At 1:32 AM Eastern, after the week's last game, both semifinals stood at 0 to 0 and `UNDECIDED`, and the schedule held no later round. At 7:27 PM the league was in matchup period 16, with `status.standingsUpdateDate` at 3:01 AM that morning, and the schedule from period 15 read, sides cut to `teamId`, `totalPoints` and `tiebreak`, with each side's `playoffSeed` after the bar:

```text
{"home": {"teamId": 3, "totalPoints": 0.0, "tiebreak": 0.0}, "away": {"teamId": 2, "totalPoints": 0.0, "tiebreak": 0.0}, "id": 29, "matchupPeriodId": 15, "playoffTierType": "WINNERS_BRACKET", "winner": "HOME"} | 1 4
{"home": {"teamId": 4, "totalPoints": 0.0, "tiebreak": 0.0}, "away": {"teamId": 1, "totalPoints": 0.0, "tiebreak": 0.0}, "id": 30, "matchupPeriodId": 15, "playoffTierType": "WINNERS_BRACKET", "winner": "HOME"} | 2 3
{"home": {"teamId": 3, "totalPoints": 0.0, "tiebreak": 0.0}, "away": {"teamId": 4, "totalPoints": 0.0, "tiebreak": 0.0}, "id": 31, "matchupPeriodId": 16, "playoffTierType": "WINNERS_BRACKET", "winner": "UNDECIDED"} | 1 2
{"home": {"teamId": 1, "totalPoints": 0.0, "tiebreak": 0.0}, "away": {"teamId": 2, "totalPoints": 0.0, "tiebreak": 0.0}, "id": 32, "matchupPeriodId": 16, "playoffTierType": "WINNERS_CONSOLATION_LADDER", "winner": "UNDECIDED"} | 3 4
```

**Derived: under `NONE` the higher seed wins a tied playoff game, with nobody acting on it.** Both semifinals went to the higher seed, and ESPN drew the next round from that. The winner is written as `HOME`, never `TIE`, and nothing in the entry says a tie was broken: `tiebreak` stays 0.0 on both sides. Each higher seed was also the home team, so the two readings are not separated.

## 5. What this did not settle

- **The coin flip,** and anything the sequence reaches after division record or points against. Every tie here was settled by the third criterion at the latest.
- **Every playoff tie rule but `NONE`,** and whether `NONE` advances the higher seed or the home team: every playoff matchup in the eight test leagues puts the higher seed at home.
- **A tie in a consolation game.** League 3 had none in week 15.
- **When the seeding settings lock.** Both were still accepted with the semifinals drawn and unplayed; whether they still are once a playoff game is played is not tried.
