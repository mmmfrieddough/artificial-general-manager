# ESPN Waiver Processing

**Research date:** October 14, 2026
**Status:** Dated observation. Not a specification, and it authorizes no
feature.
**Related:** #398, which §2 answers; #77, which §1 answers;
`docs/research/espn-scheduling-inputs.md` §9, whose weekly-run reading §3
retracts; `docs/research/espn-read-capability-matrix.md` §7.1, whose open
question §2 closes.
**Method:** Claims POSTed to the ESPN Fantasy write host from the three test
accounts against `AGM Draft Test 02` (league `2078126874`, four teams, week 6 of
season 2026, `WAIVERS_TRADITIONAL`, `waiverOrderReset: true`, `waiverHours: 24`),
then read back through `mTeam`, `mStatus`, `mPendingTransactions`,
`mTransactions2` and `kona_player_info` by a recorder polling every 15 seconds
across the processing window and every five minutes otherwise. Teams 1, 3 and 4
are the commissioner, third and manager accounts; team 2 belongs to an account
the project does not hold and filed nothing. Every claim names its own drop, so
no claim could fail on legality.

**Scope:** what one run does with several teams' several claims, what it does to
the order afterwards, and when a dropped player clears. When the weekly reset
fires, how a game in progress affects a clearing date, and how the rolling
setting behaves through a run are not covered.

## 1. One run settles claims one at a time from the front of the order

**Observed.** The order before the run, read at 01:24 Eastern on Wednesday
October 14, and the claims filed then, each team's in the priority it set:

| Team | `waiverRank` | 1st | 2nd | 3rd |
|---|---|---|---|---|
| 4 | 1 | Chris Olave | Christian Watson | Brock Purdy |
| 1 | 2 | Parker Washington | Brock Purdy | |
| 3 | 3 | Chris Olave | Christian Watson | |
| 2 | 4 | | | |

ESPN numbered each team's claims by filing order, returning `subOrder` 1, 2, 3
on the write; the pending read carries `subOrder: null`. Each claim was visible
only to the account that filed it, and each carried `processDate` 03:00 Eastern
that morning.

The run executed at 03:41:58.811 Eastern and wrote one `PROCESS` record per
claim, each pointing at its claim through `relatedTransactionId`:

```json
{"id": "a687db28-…", "type": "WAIVER", "status": "EXECUTED",
 "executionType": "PROCESS", "memberId": "NightlyLeagueUpdateTaskProcessor",
 "teamId": 4, "scoringPeriodId": 6, "bidAmount": 0,
 "proposedDate": 1791963718779, "processDate": 1791963718811,
 "relatedTransactionId": "4c94cae9-…",
 "items": [{"playerId": 4361370, "type": "ADD", "fromTeamId": 0, "toTeamId": 4,
            "fromLineupSlotId": -1, "toLineupSlotId": 20},
           {"playerId": 3127306, "type": "DROP", "fromTeamId": 4, "toTeamId": 0,
            "fromLineupSlotId": 20, "toLineupSlotId": -1}]}
{"id": "c41ec7d4-…", "type": "WAIVER", "status": "FAILED_INVALIDPLAYERSOURCE",
 "executionType": "PROCESS", "memberId": "NightlyLeagueUpdateTaskProcessor",
 "teamId": 3, "processDate": 1791963718812,
 "relatedTransactionId": "51053e19-…", …}
```

| `processDate` (Eastern) | Team | Claim | `status` |
|---|---|---|---|
| 03:41:58.811 | 4 | 1st, Olave | `EXECUTED` |
| 03:41:58.812 | 3 | 1st, Olave | `FAILED_INVALIDPLAYERSOURCE` |
| 03:41:58.812 | 1 | 1st, Parker Washington | `EXECUTED` |
| 03:41:58.813 | 1 | 2nd, Purdy | `FAILED_INVALIDPLAYERSOURCE` |
| 03:41:58.813 | 3 | 2nd, Watson | `EXECUTED` |
| 03:41:58.813 | 4 | 3rd, Purdy | `EXECUTED` |
| 03:41:58.813 | 4 | 2nd, Watson | `FAILED_INVALIDPLAYERSOURCE` |

Rows sharing a millisecond are in the order the read returned them, which is
not the order they were decided in. All seven were mirrored identically to all
three accounts.
`status.waiverLastExecutionDate` read 03:41:58.813,
`status.waiverProcessStatus` gained `"2026-10-14T07:41:58.813+00:00": 4`, the
count of claims granted, and `standingsUpdateDate` read 03:41:59.170.

**Derived: the rule.** Repeatedly, the team highest in the order that still has
a claim on an available player takes its highest-priority such claim and, on
success, drops to last at once; a claim on a player already taken fails and
costs its team nothing. The claims were chosen by simulating seven candidate
rules against them before the run, so that the outcome would separate the
rules:

| Rule | Olave | Watson | Purdy |
|---|---|---|---|
| The rule above | 4 | **3** | **4** |
| Rounds of each team's next claim by index, winner demoted at once | 4 | 3 | **1** |
| No demotion until the run ends, by team or by player | 4 | **4** | 4 |
| Rounds by index with the order fixed for the run | 4 | 4 | 1 |
| Player by player, winner demoted, by player id either way | **3** | 4 | 1 or 4 |

Parker Washington goes to team 1 under every rule. Only the first row matches.
Rounds that let a team fall through to its next available claim within its turn
award the same players as the rule above, and are the same rule stated
differently.

What would have shown the opposite: had a win not demoted within the run, team
4 at the front would have taken Watson with its second claim before team 3's
second claim reached him. Team 3 got him.

**Observed: `1` claims first.** Team 4 at rank 1 took Olave over team 3 at rank
3. `docs/research/espn-read-capability-matrix.md` §4.2 had this as inferred
from the value range.

**Observed: the run is one instant.** Every claim was decided within two
milliseconds, 41 minutes 58 seconds after the 03:00 the claims named. The
previous night's run executed at 03:36:49.901, and
`docs/research/espn-scheduling-inputs.md` §9 records completions between 03:08
and 03:47 from September 18 to 29.

## 2. A win sends the team to last under the reset setting too

**Observed.** `waiverRank` before and after, read by the recorder at 01:27 and
03:50:08:

| Team | Before | After |
|---|---|---|
| 2 | 4 | 1 |
| 1 | 2 | 2 |
| 3 | 3 | 3 |
| 4 | 1 | 4 |

That is the order the rule in §1 ends in: team 2, which claimed nothing, then
the winners in the order of their last win (1, 3, 4). It still read the same at
11:53 Eastern. `waiverOrderReset` was `true` throughout, so the reset setting
demotes on a win and the demotion stands after the run; ESPN's help text, that
a claimant drops to last under either setting, holds. This is the observation
§7.1 of the capability matrix said was needed: claims by teams that were not
already last, with every rank read before and after.

**Observed: the reset reorders by the reverse of the playoff seeds.** Before
the run the order was exactly the seeding reversed, with ties on record broken
as the seeding breaks them (`playoffSeedingRule: TOTAL_POINTS_SCORED`):

| Team | Record | Points for | `playoffSeed` | `waiverRank` |
|---|---|---|---|---|
| 2 | 3-2 | 589.84 | 1 | 4 |
| 3 | 3-2 | 587.50 | 2 | 3 |
| 1 | 2-3 | 632.32 | 3 | 2 |
| 4 | 2-3 | 552.56 | 4 | 1 |

It was not the draft's order: the draft ran 3, 2, 4, 1, whose reverse puts team
1 first. `standingsUpdateDate` and `waiverLastExecutionDate` were stamped 0.14
seconds apart by the Tuesday October 13 run, the one that opened week 6.

**Untested:** the instant of the reset, and whether a demotion early in a week
stands at every later run that week rather than only until the next one.

## 3. A player clears at the first run a full waiver period after his drop

**Observed**, reading `waiverProcessDate` straight after each drop:

| Drop | Dropped (Eastern) | `waiverProcessDate` |
|---|---|---|
| DJ Moore, by team 4 | Wed Oct 14 00:39:32 | Thu Oct 15 03:00 |
| Four players, by the claims that took their places | Wed Oct 14 03:41:58 | Thu Oct 15 03:00 |
| Javonte Williams, by team 3 | Wed Oct 14 06:04:17 | Fri Oct 16 03:00 |

A drop by hand clears at the first 03:00 run at least `waiverHours` after it,
which is what ESPN's help text says. A drop made by a run clears the next night
although less than 24 hours separate it from that run, so it is counted from
the run's 03:00 rather than from the moment the run executed. Players nobody
claimed read `FREEAGENT` with no `waiverProcessDate` once the run had executed.

**Observed, twice: the run that opens a week puts the whole pool on waivers.**
At 00:41 on Wednesday September 30 (§9 of the scheduling record) and at 01:24
on Wednesday October 14, `kona_player_info` filtered to `FREEAGENT` returned no
players, and every unrostered player read `WAIVERS` with the Wednesday 03:00
instant, except DJ Moore, dropped 45 minutes earlier, who read Thursday's.

**Retracted: in season every claim processes at the Wednesday run.**
`docs/research/espn-scheduling-inputs.md` §9 drew that from Kenneth Walker III,
dropped by the September 23 run and still on waivers on September 29. The
clearing dates above put runs on Thursday and Friday, and the league's own
dates are what a claim processes at. Why Walker stayed on waivers is
**untested**; he read `FREEAGENT` on October 14.
