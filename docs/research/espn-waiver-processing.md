# ESPN Waiver Processing

**Research date:** October 14, 2026, extended to October 20, 2026 (§4 to §8)
**Status:** Dated observation. Not a specification, and it authorizes no
feature.
**Related:** #398, which §2 answers; #77, which §1 answers;
`docs/research/espn-scheduling-inputs.md` §9, whose weekly-run reading §3
retracts; `docs/research/espn-read-capability-matrix.md` §7.1, whose open
question §2 closes.
**Method:** Claims POSTed to the ESPN Fantasy write host from the three test
accounts against `AGM Draft Test 02` (league `2078126874`, since renamed `AGM
Test League 1`, four teams, week 6 of
season 2026, `WAIVERS_TRADITIONAL`, `waiverOrderReset: true`, `waiverHours: 24`),
then read back through `mTeam`, `mStatus`, `mPendingTransactions`,
`mTransactions2` and `kona_player_info` by a recorder polling every 15 seconds
across the processing window and every five minutes otherwise. Teams 1, 3 and 4
are the commissioner, third and manager accounts; team 2 belongs to an account
the project does not hold and filed nothing. Every claim names its own drop, so
no claim could fail on legality.

**Scope:** what one run does with several teams' several claims, what it does to
the order afterwards and on later nights, under both order settings; when a
dropped player clears, including once his game has started; and when the weekly
reset fires. Other sessions also wrote to the league during the week, and §8
records the one of their writes that moved the order.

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

§4 finds the demotion standing at the next night's run, and §8 times the reset.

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
dates are what a claim processes at. §6 explains Walker: his game had started.

## 4. The next night, and the move-to-last setting

**Observed: Thursday October 15, reset setting.** The order going in was the
one §2 ends with, team 2, 1, 3, 4. The claims, filed on Wednesday:

| Team (rank) | 1st | 2nd |
|---|---|---|
| 1 (2) | DJ Moore, dropping Pickens | Egbuka, dropping Pickens |
| 3 (3) | DJ Moore | |
| 4 (4) | DJ Moore | Nabers |

The run due at 03:00 executed at 03:56:46. Team 1 took DJ Moore, team 3's and
team 4's claims on him failed `FAILED_INVALIDPLAYERSOURCE`, team 4 took Nabers,
and team 1's Egbuka claim failed `FAILED_PLAYERALREADYDROPPED`: its drop had
gone with the earlier win. The order afterwards read team 2, 3, 1, 4. Had the
order been rebuilt overnight, team 4 would have held rank 1 and taken DJ Moore.
So a demotion stands into later nights of the week, a lost claim moves nobody
(team 3 rose only because team 1 fell behind it), and a claim whose drop is gone
fails without cost.

**Observed: Friday October 16, move-to-last setting.** The commissioner set
`waiverOrderReset: false` at 05:00 Thursday, read it back, and set it `true`
again at 05:00 Friday. Going in at team 2, 3, 1, 4:

| Team (rank) | 1st | 2nd |
|---|---|---|
| 3 (2) | Pickens | Hurts |
| 1 (3) | Hurts | |

The run executed at 03:47:35. Team 3 took Pickens, team 1 took Hurts, and team
3's Hurts claim failed `FAILED_INVALIDPLAYERSOURCE`; the order afterwards read
team 2, 4, 3, 1. Without a demotion before its second claim, team 3 would have
taken Hurts as well. So the move-to-last setting runs a night the same way.

Runs that week executed at 03:41:58 Wednesday, 03:56:46 Thursday, 03:47:35
Friday, 03:28:20 Saturday, 03:52:25 Sunday, 03:47:19 Monday and 04:08:11 on
the Tuesday that opened week 7.

## 5. The clearing time is set by the run's scheduled 03:00

**Observed:**

| Drop | Dropped (Eastern) | `waiverProcessDate` |
|---|---|---|
| Hurts, team 1 | Thu Oct 15 02:50:00 | Fri Oct 16 03:00 |
| Chase Brown, team 4 | Thu Oct 15 03:05:00, before that night's run executed at 03:56 | Sat Oct 17 03:00 |
| DeVonta Smith, team 1 | Thu Oct 15 20:31:01 | Sat Oct 17 03:00 |
| Pickens, by Thursday's run | Thu Oct 15 03:56:46 | Fri Oct 16 03:00, and claimed then |
| Fant, team 4, by another session | Fri Oct 16 about 00:35 | Sat Oct 17 03:00 |
| Mevis, team 1 | Tue Oct 20 01:00:01, before the run opening week 7 | Wed Oct 21 03:00 |
| Aubrey, team 3 | Tue Oct 20 04:30:00, after it | Thu Oct 22 03:00 |

Chase Brown's drop came after 03:00 but before the run had executed, and was
given the run 48 hours on, so the full waiver period is measured to a run's
scheduled 03:00. Pickens joins §3's four in clearing the night after the run
that dropped him. Mevis's Wednesday date fits both the week-opening hold of §3
and the ordinary rule, so it separates neither, and Aubrey shows the ordinary
rule applying straight after the week opens.

## 6. Once a game starts, its players stay put

**Observed: an unrostered player whose game has started stays on waivers until
the Wednesday run after the next week opens.** During the Seattle at Denver game
on Thursday October 15, the 43 unrostered SEA and DEN players read `WAIVERS`
with `waiverProcessDate` Wednesday October 21 03:00, Waddle among them, whom
Thursday's run had dropped with a Friday clearing time. By Saturday evening
those 43 were the only players on waivers. Hampton (LAC), dropped at 13:31 on
Sunday with his 16:25 game not started, was given Wednesday October 21 too,
which both this rule and the week-opening run of §3 give him.

That is Kenneth Walker III's case in §3: dropped by the Wednesday September 23
run, his Seattle game fell inside the week, so he waited for the run after the
next week opened.

**Observed: a rostered player whose game has started cannot be dropped.** Under
`INDIVIDUAL_GAME` roster locks, drops of Derrick Henry at 13:30 on Sunday with
his game in progress, Travis Etienne at 01:00 on Monday and Harold Fannin at
03:30 on Monday, both of whose games were over, each returned `409`. Retried by
hand at 00:30 on Tuesday, Etienne's said "Roster transaction could not be
completed, Travis Etienne Jr. is locked". Each read `rosterLocked: true`.

A Thursday drop of Jaxon Smith-Njigba during his game was refused for a
different reason: `TRAN_ROSTER_PLAYER_NOT_DROPPABLE`, "Jaxon Smith-Njigba is
undroppable", which is ESPN's undroppable list, carried as `droppable: false`
on the player. Justin Jefferson was refused the same way on a bye week.

## 7. A player released within 24 hours of his add goes straight to free agency

**Observed.** Ollie Gordon II was added to team 1 at 19:11:37 on Saturday
October 17 and dropped at 00:05:00 on Sunday, a new calendar day but under 24
hours on the roster. He read `FREEAGENT` with no `waiverProcessDate`. Another
session's add and drop of Javonte Williams within minutes on Friday did the
same. So the boundary is 24 hours rostered, not the calendar day.

## 8. The reset fires as the week opens

**Observed: the order is rebuilt at 03:00 on the Tuesday that opens the week,
from the standings that include Monday night's game.** Going in, team 4 had won
Kittle at Monday's run and read rank 4, so the order was team 1, 3, 2, 4. The
recorder read, at 03:00:13 on Tuesday October 20:

| Team | Week 6 record | `playoffSeed` | `waiverRank` before | after |
|---|---|---|---|---|
| 2 | 4-2 | 1 | 3 | 4 |
| 4 | 3-3 | 2 | 4 | 3 |
| 3 | 3-3 | 3 | 2 | 2 |
| 1 | 2-4 | 4 | 1 | 1 |

`latestScoringPeriod` read 7 and `standingsUpdateDate` 03:00:10, while the
waiver run itself executed at 04:08:11. So the rebuild comes with the period's
turnover at the scheduled 03:00, an hour before the run that settles claims. A
week earlier, §2's October 13 turnover stamped both within a second at 03:36,
so how far apart the two land varies.

**Untested: whether anything is rebuilt at 03:00 on Monday**, the time ESPN's
help text gives. The order going into Monday's run already matched the reverse
of the standings, because of the rebuild below, so a Monday rebuild could not
have shown.

**Observed: a league-manager settings change that recomputes the standings
rebuilds the order mid-week.** Between 16:47 and 16:48 on Saturday October 17,
another session made four commissioner settings changes the activity feed
carries as message type 218, then one as type 141 at 17:45; `playoffTeamCount`
had gone from 4 to 3. `standingsUpdateDate` read 16:48:46, and the order went
from team 2, 4, 3, 1 to team 4, 1, 3, 2, the reverse of the seeding then. The
nightly runs earlier that week also stamped `standingsUpdateDate` and moved
nobody, so it is the settings change, not a standings update as such, that
rebuilt it.
