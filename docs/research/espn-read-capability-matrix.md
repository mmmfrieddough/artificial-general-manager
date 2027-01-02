# ESPN Read Capability Matrix

**Research date:** August 18, 2026
**Method:** Direct authenticated API calls against the private test league
`AGM Draft Test 02` (league `2078126874`, season 2026) using the project's own
transport adapter and a raw prober sharing its request profile. The league is
four teams, drafted (64 picks), and preseason: `scoringPeriodId` 1,
`latestScoringPeriod` 1, no 2026 NFL game played. Two accounts hold teams: the
league creator on team 1 and an ordinary manager on team 4. A small write
battery ran against the same league for the sole purpose of creating read-side
state that did not otherwise exist (an executed free-agent add, a pending waiver
claim, a pending trade, and both waiver-order configurations).

**This league has been written to.** `waiverOrderReset`, `revisionHours` and
`vetoVotesRequired` were each set and then restored to the values §4.1 reports,
and the completed draft record is untouched. What stands is one executed
free-agent add and drop, one declined trade, one vetoed trade, a waiver claim
still pending its next processing run, and a trade accepted and inside its
review window. §9 says which of those are still being waited on.

That costs less than `docs/testing-strategy.md` §3.2 implies. Its concern is
that an untouched league is a perishable record of ESPN's defaults, and §4.6
shows the defaults are a canonical read from `leaguedefaults` that no write can
spend. The rule still points at a fresh league for experiments, and league
`1612301858` now exists for that.

The matchup and schedule surface, §4.5 and §4.8, was read in a later session
the same day through the same transport adapter and raw prober. §4.5 carries a
retraction that read produced.

The projection and actual-result surface, §4.4, was re-read on **August 19,
2026** against the same league in the same preseason state, over 705 player
entries and 7,883 stat records. It carries two retractions and upgrades the
zero discriminator from inferred to observed. §4.3 carries a third.

The team and roster surface, §2, §4.2 and §4.3, was read on **August 19,
2026** against the same league in the same preseason state, through the
project's own library reads rather than a prober. It adds five observations
and retracts nothing.

§4.4 was read again on **September 8, 2026** against the same league at
`scoringPeriodId` 1, before any 2026 game had been played, through the
project's own library reads. It adds two observations about which projections
ESPN suppresses, and retracts nothing.

The league-configuration surface, §4.1, was read on **August 19, 2026** against
the same league in the same preseason state, through the project's own library
read. It adds five observations and retracts nothing.

A configuration and transaction battery ran on **August 21, 2026** against the
same league, to reach the three things a populated league was thought to be
needed for: divisions, a veto threshold above 1, and a FAAB bid on a claim.
§4.9, §7.6 and §7.7 hold what it found, and the first of those retracts §4.7's
explanation of why the first two had not been seen. §7.1 carries three
corrections from it.

**This battery restored everything it changed.** Divisions, `vetoVotesRequired`,
`acquisitionType` and `isUsingAcquisitionBudget` were each read before the
write and read again after the restore, and every one matches §4.1. The trade
it staged was vetoed rather than left to execute, the claim it filed was
cancelled rather than left to process, and all four rosters ended at the 16
entries they started with. The completed draft record was not touched.

The lineup slot id space, §4.10, was read on **August 30, 2026** against the
same league, through the project's own library read over 250 pool entries. It
adds one section and retracts nothing.

The waiver-time rows in §4.1 and the zone note in §7.7 were revised on
**September 1, 2026** from `docs/research/espn-scheduling-inputs.md`, which
takes up the fixed-offset limit §7.7 named and reads `processorTasks`, which §3
lists and no section here had opened. That work re-read §4.5 and reproduced its
counts unchanged; no other section here was re-read.

The availability surface, §4.3, was re-read on **September 2, 2026** against
the same league, over 1,036 player-pool entries, with week 1 still unplayed.
It retracts one August 19 claim and adds §4.3.1.

The member surface, §4.2.2, was read on **September 6, 2026** from the
deployed installation's read cache rather than through a live call, against
the production league and the September 5 test capture. It adds one section
and one row to §4.2 and corrects that table's reading of `displayName`.

The roster sub-resource in §2 was read for every team in the league on
**September 6, 2026**, which settles that it is not scoped to the reading
account the way the draft board on the neighbouring view is.

The player filter grammar, §5, gained two rows on **September 6, 2026**, read
against the same league through the project's own transport adapter:
`filterSlotIds` narrows the pool by lineup eligibility, and a key ESPN does not
recognize is dropped rather than refused.

The scoring-category names, §4.1.1, were read from the client bundle on
**September 6, 2026**, because no league read carries them and a rule reaches a
reader as a bare id without them.

The trade lifecycle in season, §7.9, was staged on **October 4, 2026** against
the same league in week 4, with all three test accounts. It retracts nothing,
and finds §7.5's review deadline deferred in season. The trades it executed
stand, and the two it left in review executed at their deferred deadline.

Where a traded player lands, §7.11, was staged on **October 18, 2026** against
a twelve-team test league in week 6. It retracts the help text's account that
traded players go to the bench.

A second instrument was added on August 18: the first-party web bundle at
`cdn1.espn.net/kona/{build}/_next/static/commons/main-*.js`, read as a public
asset. What it yields is what ESPN's own client believes, which is **weaker than
a wire observation**: it shows the shapes the client sends and the enums it
knows, not what the server accepts. Every claim sourced that way is marked
**Client bundle** below, and the ones that were then exercised against the wire
say so.

**Status:** Observed evidence. Not a specification, and it authorizes no feature.
**Related:** `docs/research/README.md`, `docs/research/espn-draft-api.md`,
`docs/research/espn-api-traffic-policy.md`, `docs/research/espn-credential-lifecycle.md`,
`OQ-ESPN-01`, `OQ-ESPN-03`, `AS-ESPN-01`, `AS-ESPN-03`, `AS-ESPN-04`

## 1. How to read this

Evidence states are the ones in `docs/research/README.md`. Sizes are rounded and
indicative rather than exact wire bytes, recorded because `FR-READ-004` bounds
result size and several of these are large. §9 is the register of what the
instrument could not exhibit, and the rows below point at it rather than
repeating it.

## 2. Addresses

`READS` and `WRITES` below are the two hosts `espn-draft-api.md` §2 records.

| Address | Returns | Notes |
|---|---|---|
| `GET {READS}/seasons/{season}/segments/0/leagues/{id}?view=…` | One league document per view | The whole surface below except the two rows after it |
| `GET {READS}/seasons/{season}/segments/0/leagues/{id}/teams/{teamId}?view=mRoster` | `{id, roster}` only | 110 KB against 486 KB for the whole-league `mRoster`. The only way to read one roster without the other three, since the filter grammar has no `teams` key: see §5. The roster it returns is identical to that team's entry in the whole-league read. **It answers for any team in the league**, not the reading account's own alone: all four teams read on September 6, 2026, each with its own 16 entries, and an id the league does not hold returns `404`. That is unlike `?view=mTeam`, whose `draftStrategy` is scoped to the reading session's own team (§7) |
| `GET {READS}/seasons/{season}/segments/0/leagues/{id}/transactions/?view=mTransactions2` | A **bare JSON array**, not `{"transactions": […]}` | Same records as the league-level view |
| `GET {READS}/seasons/{season}/segments/0/leagues/{id}/transactions/?view=mPendingTransactions` | `200` with a **zero-byte body** | Pending items are not served here even when they exist; use the league-level view |
| `GET {READS}/seasons/{season}/segments/0/leagues/{id}/communication/?view=kona_league_communication` | `{topics}` | Accepts a `topics` filter; see §8 |
| `GET {READS}/seasons/{season}?view=proTeamSchedules_wl` | NFL teams, bye weeks, games | `Cache-Control: max-age=300`, unlike every league read |
| `POST {WRITES}/seasons/{season}/segments/0/leagues/{id}/settings?scoringPeriodId=0` | A settings object that is **neither a subset nor a superset** of the read | See §4.1 |
| `POST {WRITES}/seasons/{season}/segments/0/leagues/{id}/transactions/` | The created transaction | Used only as an instrument here |
| `GET {READS}/seasons/{season}/segments/0/leaguedefaults/{formatId}` | A league format template, with a full settings object | **ESPN's own defaults, readable without creating anything.** See §4.6 |
| `POST {WRITES}/seasons/{season}/segments/0/leagues?createAsTypeId={formatId}` | A new league | `createAsTypeId` is a **query parameter**; the body is `{members, settings}`. Omitting it returns `409 INVALID_DEFAULT_LEAGUE` |

## 3. View inventory

**Observed, and this is the trap in the whole surface: an unrecognized view is
not an error.** A control view named `notThere_control` returned `200` with a
response body byte-identical to the request carrying no `view` at all, and so
did `mSquads` and `mGameState` when checked the same way. Every name in the
lower table did the same. A probe that reads only the status code cannot tell a
working view from a name ESPN has never heard of, and the recognizable signal is
that a honoured view changes the response.

| View | Adds | Size | Authoritative for |
|---|---|---|---|
| *(no view)* | `gameId`, `id`, `members`, `scoringPeriodId`, `seasonId`, `segmentId`, `settings.name`, `status`, `teams` | 1 KB | The baseline every unrecognized name also returns |
| `mSettings` | `settings.*` | 9 KB | League configuration, but **not completely**: see §4.1 |
| `mTeam` | `teams[].*`, `members[].notificationSettings`, expanded `status` | 16 KB | Teams, owners, records, `waiverRank`, `transactionCounter` |
| `mRoster` | `teams[].roster` | 486 KB | Every roster with full player records |
| `mMatchup` | `schedule[]` with `rosterForMatchupPeriod` | 237 KB | Matchup rosters |
| `mMatchupScore` | `schedule[]` with `totalProjectedPoints`, `pointsByScoringPeriod`, `winProbability` | 103 KB | Matchup scoring and projected totals |
| `mBoxscore` | `schedule[]` with `rosterForCurrentScoringPeriod`, `cumulativeScore.scoreByStat` | 113 KB | Per-slot scoring detail |
| `mScoreboard` | `schedule[]` with `totalPointsLive`, `winner` | 146 KB | Live matchup state |
| `mStandings` | `teams[].currentSimulationResults`, reduced `schedule[]` | 6 KB | Standings and playoff simulation |
| `mDraftDetail` | `draftDetail.picks[]`, `settings.draftSettings` | 17 KB | Completed draft record (`docs/research/espn-draft-api.md` §4) |
| `mTransactions2` | `transactions[]` | 30 KB | Transaction history and pending items, **session-scoped**, one scoring period per request: §7, §11.9 |
| `mPendingTransactions` | `pendingTransactions[]` | 1 KB with items, 0.7 KB without | Pending items only, **session-scoped**: §7 |
| `mStatus` | `status.creationInfo`, `status.lastUpdateInfo` | 0.9 KB | League lifecycle and waiver processing state |
| `mNav` | `members[].isLeagueCreator`, `teams[].name`, partial settings | 3 KB | Which member is the league creator |
| `mLiveScoring` | `schedule[].matchupPeriodId`, expanded `status` | 1 KB | Nothing further in preseason |
| `mPositionalRatings` | `positionAgainstOpponent.positionalRatings` | 1 KB | Positional strength of schedule |
| `mSchedule` | Expanded `status` only, and **no `schedule` key** | 0.7 KB | Nothing. `mMatchup` carries the schedule |
| `modular` | Expanded `status` only | 0.7 KB | Nothing observed |
| `kona_player_info` | `players[]`, `positionAgainstOpponent`; replaces the league body | 190 KB to 3.7 MB | The player pool. Size depends entirely on the filter: §5 |
| `players_wl` | `players[]` with names and `ownership` only | 15 KB | Player identity |
| `kona_league_communication` | `communication.topics[]` | 44 KB | Activity and chat: §8 |
| `kona_game_state`, `proTeamSchedules_wl` | `teams[].name` only | 1.1 KB | Nothing at league level. `proTeamSchedules_wl` is a **season-level** view: §5 |
| `allon` | Everything above plus `draftRecap`, `invited`, `processorTasks`, `scheduleSimulations`, `lastAccessInfo` | 4.2 MB | The widest single read, and the only one returning complete settings |

Read the Adds column as what the view is for, not as baseline plus this: some
honoured views measure *smaller* than the baseline because they drop `teams`,
`members` and `settings`, and the player and communication views replace the
league body outright.

**Returned the no-view baseline byte for byte (unrecognized):** `mRosterSettings`,
`mTeamsForWeek`, `mSquads`, `player_wl`, `mProTeamSchedules_wl`, `mGameState`,
`mSettingsHistory`, `mSpecialEvents`, `mTradeRegime`, `mCommunication`,
`mAggregateScore`, `mDraftBoard`, and the control. Others unprobed.

## 4. Field matrix

### 4.1 League settings and status

**Derived**, by diffing the three payloads. `mSettings` is the natural read for
`FR-READ-001` and it is **not the complete settings object**: `allon` is a
strict superset, and the `POST …/settings` echo is neither. Nothing observed
indicates which is canonical, so a field absent from `mSettings` is not absent
from the league.

**Observed:** `mSettings` returns the **expanded `status`**, 21 keys against
the baseline's 3, so the season bounds, lifecycle and waiver rows below all
arrive with the settings and need no second view. Only `creationInfo` and
`lastUpdateInfo` still want `mStatus`. It **drops `teams` and `members`**,
which the no-view baseline returns, so a league overview naming its teams or
their owners does need a second read. It also carries `settings.draftSettings`
and a `draftDetail` reduced to `{drafted, inProgress}`, with no `picks`.

**The hour does not schedule claims under Standard waivers.**
`waiverProcessHour` read `11` while every claim observed under
`WAIVERS_TRADITIONAL` was scheduled for, or processed by, the nightly task at
`03:00` Eastern (§11.9). The only task ESPN set at `11:00` in this league was created
while it was switched to `WAIVERS_CONTINUOUS` for §7.7, so the hour and the day
list are read as the continuous-waiver schedule.
`docs/research/espn-scheduling-inputs.md` §3 and §4 carry the tasks, and
`waiverLastExecutionDate` is the nightly task finishing.

| Field | View | Present | Populated when | Authoritative for |
|---|---|---|---|---|
| `settings.acquisitionSettings.acquisitionType` | `mSettings` | yes | always | **The only field that establishes whether the league has waivers at all.** Three writable values, and the waiver fields below stay populated under all of them: §4.7 |
| `…waiverOrderReset` | `mSettings` | yes | always | **The waiver order model.** A successful claimant goes to last under both; `true` also rebuilds the order from the reverse of the playoff seeds each week. Both values observed as written: §7.1. The effect of `true` is observed in `docs/research/espn-waiver-processing.md` §2 |
| `…waiverHours` | `mSettings` | yes | always | Waiver period length, `24` observed |
| `…waiverProcessDays`, `…waiverProcessHour` | `mSettings` | yes | always | When a waiver run is scheduled. Day names and an integer hour; the hour is **derived** to be Eastern in `docs/research/espn-scheduling-inputs.md` §2, under the fixed-offset limit §7.7 names. Read as the continuous-waiver schedule: see above |
| `…isUsingAcquisitionBudget`, `…acquisitionBudget`, `…minimumBid` | `mSettings` | yes | always | FAAB. `false`/`100`/`1` observed; a budget league was not exercised |
| `…acquisitionLimit`, `…matchupAcquisitionLimit` | `mSettings` | yes | always | Transaction limits. `-1` observed for no limit |
| `…transactionLockingEnabled`, `…finalPlaceTransactionEligible` | `mSettings` | yes | always | Absent from the write echo. The playoff transaction lock, and the place a team must still be eligible for to stay free of it. `false` and `0` observed: `docs/research/espn-playoff-brackets.md` §4.2 |
| `…isUsingVickreyRules` | `allon`, write echo only | **absent from `mSettings`** | always | Bid rules |
| `settings.tradeSettings.revisionHours` | `mSettings` | yes | always | Trade review window, `24` observed |
| `settings.tradeSettings.vetoVotesRequired` | `mSettings` | yes | always | Veto threshold, `1` observed |
| `settings.tradeSettings.deadlineDate`, `…max` | `mSettings` | yes | always | Trade deadline (epoch ms) and trade cap |
| `settings.tradeSettings.acquisitionBudgetTradingDisabled` | `allon` only | **absent from `mSettings`** | always | FAAB trading |
| `settings.rosterSettings.lineupSlotCounts` | `mSettings` | yes | always | Slot structure, keyed by slot id. Every slot the game defines is present whether or not the league uses it: 25 keys here, 9 of them non-zero, so a slot reading `0` is one this league does not field rather than one ESPN omitted |
| `…lineupLocktimeType`, `…rosterLocktimeType` | `mSettings` | yes | always | Lock granularity. `INDIVIDUAL_GAME` observed |
| `…isUsingUndroppableList` | `mSettings` | yes | always | Whether `player.droppable` can be false |
| `…positionLimits` | `mSettings` | yes | always | The most players of each position a roster may hold, keyed by `defaultPositionId` rather than slot id, with every id from `0` to `17` present: `1` (QB) `4`, `2` (RB) `8`, `3` (WR) `8`, `4` (TE) `3`, `5` (K) `3`, and `16` (D/ST) `3` here, `-1` under every other id but `0`, which reads `0` and which no player in the pool carries. **Observed December 15, 2026:** `-1` is no limit. In AGM Test League 3 (league `1218995542`), a kicker limit of `1` refused a trade bringing a team a second kicker, and `-1` let the same offer stand |
| `…allowHealthyIRPlayer`, `…autoPilotEnabledForInactivity` | `allon` only | **absent from `mSettings`** | always | IR legality, auto-pilot |
| `settings.scoringSettings.scoringItems` | `mSettings` | yes | always | League-applied scoring (`docs/research/espn-draft-api.md` §8.1) |
| `…scoringItems[].statId` | `mSettings` | yes | always | The category, by id. **No read of ESPN's carries the names**, and the client bundle is where they were taken from (§4.1.1) |
| `…scoringItems[].pointsOverrides` | `mSettings` | yes | **populated on most rules** | **Per-position scoring, and it carries the figure rather than qualifying it.** 27 of 46 rules here, every one keyed `16`, and 20 of those read `points: 0.0` with the real value only in the override. A scorer reading `points` alone gives a defence nothing on those 20. **Untested:** `16` is a defence in the position and lineup-slot id spaces alike, so which one keys this map is not distinguished by any league read so far |
| `…scoringSettings.scoringType` | `mSettings` | yes | always | How a matchup is decided. `H2H_POINTS` observed |
| `settings.scoringSettings.usingFractionalScoring`, `…maxDecimalsUsed` | `allon` only | **absent from `mSettings`** | always | How a point value should be read |
| `settings.scheduleSettings.matchupPeriodCount`, `…playoffTeamCount`, `…divisions` | `mSettings` | yes | always | Schedule and playoff structure |
| `settings.scheduleSettings.consolationLadderDisabled` | `mSettings` | yes | always | Whether the teams that miss the playoffs play a consolation ladder, the inverse of ESPN's Yes or No. `false` observed in every league and format template read: `docs/research/espn-playoff-brackets.md` §4.1 |
| `settings.scheduleSettings.playoffSeedingRule`, `…playoffReseed` | `mSettings` | yes | always | The one configurable seeding tiebreaker, and whether the bracket reseeds after each round. `TOTAL_POINTS_SCORED` and `false` observed. The values are §4.1.2 |
| `settings.scoringSettings.matchupTieRule`, `…matchupTieRuleBy`, `…playoffMatchupTieRule`, `…playoffMatchupTieRuleBy` | `mSettings` | yes | always | How a level score is decided, in the regular season and the playoffs. `NONE` and `0` observed. `…By` names the slot or stat the rule compares (§4.1.2) |
| `teams[].divisionId` | `mTeam` | yes | always | The team's division, an id in `scheduleSettings.divisions` (§4.9) |
| `status.firstScoringPeriod`, `…finalScoringPeriod` | any expanded view | yes | always | Season bounds, `1` and `17` observed |
| `status.currentMatchupPeriod`, `…latestScoringPeriod` | *(no view)* | yes | always | Current period, and **Derived** in `docs/research/espn-scheduling-inputs.md` §1: neither says the season has started |
| `status.waiverLastExecutionDate` | expanded `status` | yes | always | Last waiver run (epoch ms). **Derived** in `docs/research/espn-scheduling-inputs.md` §3 to be ESPN's nightly league task finishing, which advances daily whether or not a claim was resolved |
| `status.waiverNextExecutionDate` | expanded `status` | yes | **once a waiver run has been scheduled**; the traditional-waiver format defaults omit the key | The waiver run ESPN last **scheduled**, not a maintained next-run time: under traditional waivers it is a completed one-shot's due time and reads in the past. What schedules one is **untested**: `docs/research/espn-scheduling-inputs.md` §4 |
| `status.waiverProcessStatus` | expanded `status` | yes | **only once a run processes something** | The latest run that processed a claim, as `{ISO-8601 run time: count}`, not a history: §11.9. It stayed `{}` through a run with nothing to do and read `{"2026-08-19T07:00:49.760+00:00": 1}` after one that had a claim. That entry is the 03:00 nightly rather than a run at `waiverProcessHour`: `docs/research/espn-scheduling-inputs.md` §4 |
| `status.isWaiverOrderEdited` | expanded `status` | yes | always | Whether a commissioner has hand-edited the order. Stayed `false` across a model flip |
| `status.transactionScoringPeriod` | expanded `status` | yes | always | Which period a transaction is filed under |
| `status.isActive`, `…isFull`, `…isExpired`, `…isViewable`, `…teamsJoined` | expanded `status` | yes | always | League lifecycle |
| `settings.isPublic`, `settings.size`, `settings.restrictionType` | `mSettings` | yes | always | Visibility and size |

There is **no trade-review-mode field.** `FR-READ-012` requires the review mode
to come from authoritative settings, and the authoritative settings do not name
it. `revisionHours` and `vetoVotesRequired` are two independent integers, and
each was written separately and read back unchanged, including the combination
`revisionHours: 0` with `vetoVotesRequired: 2` that the web form does not offer:

```
POST {WRITES}/…/leagues/2078126874/settings?scoringPeriodId=0
{"tradeSettings":{"revisionHours":0}}
→ 200, echo: {"allowOutOfUniverse":false,"deadlineDate":1796230800000,"max":-1,
              "revisionHours":0,"vetoVotesRequired":1}

{"tradeSettings":{"vetoVotesRequired":2}}
→ 200, echo: {…,"revisionHours":0,"vetoVotesRequired":2}
```

**Derived.** The pair admits states no mode enumerates, and `allon` and the
write echo carry no mode field either, so this is not an artifact of picking the
wrong view. What should establish the mode instead is `OQ-ESPN-07`; this record
does not answer it.

#### 4.1.1 The scoring categories are named only in the client bundle

**Client bundle, September 6, 2026.** A league's scoring names each category by
`statId` alone, and nothing in `mSettings`, the player views, or any other read
here carries a name for one. The fantasy client holds the table:
`cdn1.espn.net/kona/{build}/_next/static/commons/main-*.js`, 222 football
entries each with an `abbrev`, a `description`, and the `id` the wire uses.
`espn_fantasy.stats` is that table, and 46 of 46 of the test league's rules are
covered by it.

**The bundle carries one table per sport over a shared id space**, so a naive
extraction returns another sport's names rather than missing: taking the first
match for each id gave `3` as `Assists` and `53` as `Team Offensive Rebounds`,
where football has `Passing Yards` and `Each reception`. Anchor on the football
array, which is the one holding the passing categories, or the result is
plausible and wrong throughout.

Spot-checked against this league's own values: `3` `Passing Yards` at `0.04` is
a point per 25 yards, `53` `Each reception` at `1.0` is full PPR, and `89`
`0 points allowed` carries five points to a defence in its override.

**Derived, December 24, 2026**, from every actual weekly line in the season
files for 2018 through 2025. The categories for every so many yards, attempts,
completions, or catches are the game's total divided by that size and rounded
down, and a negative total gives none. The bands for a yardage game, points
allowed, and yards allowed are read off the game's total. `2` is `0` less `1`,
`41` equals `53`, `73` is `20` plus `72`, and `100` is twice `99`. Of 274,097
such figures, the 28 that disagree are all from 2018: `73` on 20 lines, and
`89` on the 8 shutouts, whose lines leave out `120`.

From 2019 `74` is `198` plus `201`, and the same holds for attempts and misses.
A touchdown of 50 yards or more counts in both its 40+ and its 50+ category,
and the four shorter bands with the 40+ one account for every touchdown on
all but 35 of 10,881 lines.

**Derived, January 1, 2027**, from the 4,254 defense lines for the same seasons
and nflverse's play by play. Total return touchdowns, `105`, equal `93` plus
`101` to `104` on every line. Points allowed, `120`, leave out touchdowns on
interception and fumble returns, safeties, and returned tries. They count
touchdowns on kickoff, punt, and blocked-kick returns, and the extra point after
any touchdown. A kick returner's touchdown is on his own line and on his
defense's. No line has a one-point safety, `209`.

#### 4.1.2 The tiebreaker settings are explained only in the client bundle

**Client bundle, October 17, 2026.** The league settings page chunk,
`cdn1.espn.net/kona/{build}/_next/{id}/page/football/league/settings.js`,
holds the controls that write the tiebreaker fields, with their options and
help text.

- **Playoff Seeding Tie Breaker** writes `scheduleSettings.playoffSeedingRule`.
  For `H2H_POINTS` it offers `H2H_RECORD`, `TOTAL_POINTS_SCORED`,
  `INTRA_DIVISION_RECORD` and `TOTAL_POINTS_AGAINST`; the category formats get
  the first and third only. Its help text: "Pick a tiebreaker for teams with
  identical records at season's end. If that doesn't settle it, we'll use
  head-to-head record, points scored, division record, points allowed, then a
  coin flip." One value is all the league stores, so the sequence after it is
  ESPN's, not the league's.
- **Matchup Tie Breaker** writes `scoringSettings.matchupTieRule` and
  `…matchupTieRuleBy`. The values are `NONE`, `HOME_TEAM_WINS`, `SLOT_POINTS`
  ("Most {slot} points", `…By` a lineup slot id), `STAT_POINTS` ("Based on Stat",
  `…By` a stat id, offered in points and most-categories leagues) and
  `HIGHEST_PLAYOFF_SEED`. The help text says it can change "anytime before your
  playoffs start". The playoff pair is the same control over
  `…playoffMatchupTieRule`.
- **Allow for Playoff Bracket Reseeding** writes `scheduleSettings.playoffReseed`:
  "After each playoff round ends, the bracket resets so the top seed plays the
  lowest seed in the next round."

**Observed, the same afternoon**, as the commissioner on league `2078126874`
in week 6, with two divisions standing (§4.9): East teams 1 and 2, West teams 3
and 4. Two pairs were level on record, 2 and 3 at 3-2 and 1 and 4 at 2-3, and
each pair had split its two meetings. Each write of `playoffSeedingRule`
returned `200`, stamped `status.standingsUpdateDate` within seconds, and moved
`playoffSeed` at once, with no nightly run between:

| Written | `playoffSeed`, teams 1 to 4 | What separated 1 (632.3 for, 623.5 against) from 4 (552.6 for, 624.5 against) |
|---|---|---|
| `TOTAL_POINTS_SCORED` (as found) | 3, 1, 2, 4 | points for, first |
| `INTRA_DIVISION_RECORD` | 3, 1, 2, 4 | level at 0-1 in division and 1-1 head to head, then points for |
| `H2H_RECORD` | 3, 1, 2, 4 | level at 1-1, then points for |
| `TOTAL_POINTS_AGAINST` | 4, 1, 2, 3 | points against, first |

So the configured criterion applies in season, the sequence continues past
it, and points for comes ahead of points against, as the help text says.
Teams 2 and 3 led on both points figures, so they separate nothing. The rule
was set back to `TOTAL_POINTS_SCORED`.

**Untested:** a tie separated by head-to-head record as the second step, which
needs a pair level on the first criterion with one side ahead head to head.

### 4.2 Teams and the waiver order

| Field | View | Present | Populated when | Authoritative for |
|---|---|---|---|---|
| `teams[].id`, `…abbrev`, `…name`, `…logo` | `mTeam` | yes | always | Team identity. `name` is one field, with `location` and `nickname` null beside it. **`abbrev` is not unique:** two of the four teams read `JST`, so only `id` identifies a team |
| `teams[].primaryOwner`, `…owners[]` | `mTeam` | **on a claimed team only** | a team has an owner | Owner SWIDs. Match against `members[].id`. The value is the `SWID` cookie verbatim, braces and case included, so an installation's own credential names the team it owns: the manager account's `SWID` matched exactly one team's `owners`. **Both keys are absent outright, not null, on a team nobody has claimed** (§4.2.1) |
| `teams[].waiverRank` | `mTeam` | yes | always | **The league-wide waiver order.** One integer per team, `1` through `4` observed across four teams. This is the whole exposure; there is no separate order document. `1` claims first, **observed** through a processing run in `docs/research/espn-waiver-processing.md` §1 |
| `teams[].isTransactionLocked` | `mTeam` | yes | always | Team-level transaction lock, `false` throughout. ESPN's client disables a team's add, drop and trade controls while it reads `true`: `docs/research/espn-playoff-brackets.md` §4.2 |
| `teams[].transactionCounter.{acquisitions,drops,trades,moveToIR,acquisitionBudgetSpent}` | `mTeam` | yes | always | Counts against the limits in §4.1. See the caveat below |
| `teams[].record.{overall,home,away,division}` | `mTeam` | yes | zeroed in preseason | Standings inputs |
| `teams[].playoffSeed`, `…currentProjectedRank`, `…draftDayProjectedRank` | `mTeam` | yes | always | Seeding and ESPN's own projection of finish. `playoffSeed` is distinct per team and ran `1` through `4` across four teams in preseason, so it orders the standings before a game has been played |
| `teams[].tradeBlock` | `mTeam` | yes | `{}` here | Players offered for trade. Never populated |
| `teams[].currentSimulationResults` | `mStandings` | yes | always | Playoff odds |
| `members[].id`, `…displayName` | *(no view)* | yes | always | Member identity. `displayName` is a generated handle on every account seen (§4.2.2) |
| `members[].firstName`, `…lastName` | `mTeam` | **absent from the view-less body** | always | The member's name as typed (§4.2.2) |
| `members[].isLeagueCreator` | `mNav` | **absent from `mTeam`** | always | Which member is the commissioner |

**Observed, and not understood.** After one executed free-agent add and drop,
team 4 read `drops: 1` and `acquisitions: 0`. After a waiver claim also
processed, giving that team two successful adds and two drops by two different
routes, it read `drops: 2` and `acquisitions` still `0`. The adds are both in
`mTransactions2` as `EXECUTED` with the players on the roster, so the counter is
not lagging, and it is not specific to free agency. The neighbouring counters do
work: `drops` tracked both, and `transactionCounter.trades` reached `1` for each
side of the executed trade. Whether `acquisitions` advances at a period boundary
or means something other than its name is **untested**. A limit check built on it should not be trusted before that is
resolved.

#### 4.2.1 An unclaimed team omits its owner keys

**Observed August 30, 2026.** `owners` and `primaryOwner` are absent keys on a
team nobody has taken, not present-and-empty. `watchList` goes with them, and a
team that has never been opened also drops `draftStrategy` and `tradeBlock`.
Key presence across three leagues held by one account, one `mTeam` call each:

| League | Teams | Claimed | Absent on an unclaimed team |
|---|---|---|---|
| `AGM Draft Test 02` (`2078126874`) | 4 | 4 | nothing: every team claimed |
| `AGM Capability Test 03` (`1612301858`) | 4 | 1 | `owners`, `primaryOwner`, `watchList` |
| `AGM Draft Test 01` (`118441700`) | 12 | 1 | those three, plus `draftStrategy` and `tradeBlock` on teams 5 through 12 |

`id`, `name`, `abbrev`, `record`, and `playoffSeed` are present on every team in
all three, claimed or not. An unclaimed team carries ESPN's default name,
`Team 2` through `Team 12`.

**Untested:** whether a league in which no team is claimed returns `teams` at
all, and whether an abandoned team that once had an owner keeps the keys.

#### 4.2.2 A member's name arrives with `mTeam`, and no handle is a chosen one

**Observed September 6, 2026**, from the deployed installation's read cache
rather than a live call: the `mTeam` document of the production league
(eight members), two minutes old, beside the September 5
capture of a completed-draft test league (four members). `mTeam` carries
`members[].firstName` and `members[].lastName` on every member. The view-less
body carries `members[].displayName` and `members[].isLeagueManager` and no
name at all.

Every `displayName` across the twelve accounts is generated: `ESPNFAN` and
ten digits, once in lower case, or `espn` and eight digits on the two oldest
accounts. None was chosen by its holder, so nothing here identifies a person
the way the name does.

Both are stored as typed. One `lastName` is a lone `*`, and one `teams[].name`
carries four leading spaces.

**Untested:** whether an account that has set its own display name reports it
here, and whether a member can lack `firstName` and `lastName` in `mTeam`.

### 4.3 Roster entries and players

| Field | View | Present | Populated when | Authoritative for |
|---|---|---|---|---|
| `roster.entries[].playerId`, `…lineupSlotId` | `mRoster` | yes | always | Slot assignment |
| `roster.entries[].acquisitionType`, `…acquisitionDate` | `mRoster` | yes | always | How the player arrived. `DRAFT` and `ADD` observed; the added player read `ADD` |
| `roster.entries[].status` | `mRoster` | yes | always | Roster status. `NORMAL` observed; IR unobserved |
| `roster.entries[].injuryStatus` | `mRoster` | yes | always | `NORMAL` observed. **A different enum from `player.injuryStatus`** |
| `roster.entries[].pendingTransactionIds` | `mRoster` | yes | `null` unless the player is in a pending item | Links a roster entry to a pending claim or trade |
| `roster.tradeReservedEntries` | `mRoster` | yes | `0` throughout, including with a trade pending | Unknown; a pending proposal did not move it |
| `playerPoolEntry.status` | `mRoster`, `kona_player_info` | yes | always | Pool status: `ONTEAM`, `FREEAGENT`, `WAIVERS` observed |
| `playerPoolEntry.onTeamId` | both | yes | always | Owning team, `0` when unowned |
| `playerPoolEntry.lineupLocked`, `…rosterLocked`, `…tradeLocked` | both | yes | **all `false` throughout** | Per-player locks. No true value was observable in preseason |
| `playerPoolEntry.waiverProcessDate` | `kona_player_info` | **only on `WAIVERS` rows** | when status is `WAIVERS` | When an unclaimed player clears to free agency |
| `playerPoolEntry.droppedByEliminatedTeam` | `kona_player_info` | only on `WAIVERS` rows | when status is `WAIVERS` | Waiver provenance |
| `playerPoolEntry.ratings` | both | yes | keyed `"0"` | `totalRating` equalled the prior-season applied total, not a projection |
| `player.fullName`, `…firstName`, `…lastName`, `…jersey` | `kona_player_info` | yes | `jersey` absent from `mRoster` | Player identity |
| `player.proTeamId` | both | yes | always | NFL team. Join key to §5 |
| `player.defaultPositionId`, `…eligibleSlots[]` | both | yes | always | **Eligibility.** `eligibleSlots` is the authoritative list |
| `player.injuryStatus` | both | **not always** | absent on defences, and on some players ESPN carries as free agents | Six tokens observed in preseason, and `DOUBTFUL` since (§4.3.1). Distinct from the entry-level field. §4.3.1 carries the distribution and retracts the August 19 reading of what the absence means |
| `player.injured`, `…active`, `…droppable` | both | yes | always | `droppable: false` observed on three players, which is the undroppable list. `active` is true on out, injured-reserve and suspended rows alike, so it separates nothing about availability; `injured` is true on only two of the six tokens (§4.3.1) |
| `player.ownership.percentOwned`, `…percentStarted`, `…averageDraftPosition`, `…auctionValueAverage` | both | yes | always | Market signal, league-independent |
| `player.seasonOutlook` | both | yes | always | ESPN prose |
| `player.lastNewsDate`, `…lastVideoDate` | both | yes | always | Freshness of ESPN's own coverage |
| `player.draftRanksByRankType` | `kona_player_info` | yes | always | Format-keyed ranks, not league-computed (`espn-draft-api.md` §9) |
| `player.stats[]` | both | yes | see §4.4 | Projections and actuals |
| `player.stats[]` under `mRoster` | `mRoster` | yes | always | **The set is ESPN's choice, not the caller's.** No `X-Fantasy-Filter` applies to this view, and it returned 318 records across four 16-player rosters in preseason: season actual and season projection for 2025 and 2026, and a weekly projection whose `externalId` is the `{season}{period}` form rather than the game id §4.4 records for a weekly actual. In season a weekly actual arrives here keyed by game id once the player's game has started (§11.8) |

#### 4.3.1 The availability tokens, and the two flags beside them

**Observed September 2, 2026.** One `kona_player_info` call over the whole
pool, 1,036 entries, `scoringPeriodId` 1 and no 2026 NFL game played.
`player.injuryStatus` carries six tokens, and its absence is a seventh state:

| Token | Entries | `player.injured` | `player.active` | Positions carrying it |
|---|---|---|---|---|
| `ACTIVE` | 807 | false | true | QB, RB, WR, TE, K |
| `QUESTIONABLE` | 122 | false | true | QB, RB, WR, TE, K |
| `INJURY_RESERVE` | 54 | true | true | QB, RB, WR, TE |
| absent | 42 | false | true | D/ST, QB, RB, WR |
| `OUT` | 9 | true | true | RB, WR, TE |
| `DAY_TO_DAY` | 1 | false | true | RB |
| `SUSPENSION` | 1 | false | true | WR |

`DOUBTFUL` was not observed, a week out from the first game and with no club
having filed one. **Observed September 27, 2026:** Puka Nacua read `DOUBTFUL`,
with `injured: false` and `active: true`. `DAY_TO_DAY` is not an NFL game designation, and the one row
carrying it read `injured: false`.

**Retracted:** the August 19 reading that the field is absent on exactly the
position-16 rows. That read counted 63 absences over 705 entries and called
them all position 16; this one counts 42 over 1,036, of which 32 are position
16. Neither count is recoverable from the other and the earlier one is not
reconciled here, so both stand as read. What the absence means is what is
retracted: it is absent on the 32 defences and on ten other rows: Adam
Thielen, Derek Carr, Amari Cooper, Mike Williams, C.J. Ham, David Bell, Robert
Woods, Jordan Travis, Trishton Jackson and Chris Conley. All ten are
`FREEAGENT` in the pool; six carry a `proTeamId` and four carry `0`.
**Inferred:** these are players with no current NFL club whom ESPN still
lists, which is why it publishes no designation for them.

Every one of those ten reads `active: true`, as does every `OUT`,
`INJURY_RESERVE` and `SUSPENSION` row. `player.active` therefore says nothing
about whether a player can play, and `player.injured` marks only `OUT` and
`INJURY_RESERVE`. The absence of `injuryStatus` is a designation ESPN did not
publish, not an available player.

### 4.4 Projections and actual results

**Observed.** A stat record's `id` is the concatenation
`f"{statSourceId}{statSplitTypeId}{externalId}"`, and the two identifier
schemes differ by source, which is the part that will trip a parser:

| Record | `statSourceId` | `statSplitTypeId` | `externalId` | Example `id` |
|---|---|---|---|---|
| Season projection | 1 | 0 | season | `102026` |
| Season actual | 0 | 0 | season | `002026` |
| Weekly projection | 1 | 1 | `f"{season}{period}"` | `1120261`, `11202617` |
| Weekly actual | 0 | 1 | **the NFL game id** | `01401772825` |

The 2026 season actual, verbatim, because it is what the zero question below
turns on. Its `stats` map is empty, against 44 entries on the same player's 2025
record:

```json
{"appliedAverage": 0.0, "appliedTotal": 0.0, "externalId": "2026",
 "id": "002026", "proTeamId": 0, "scoringPeriodId": 0, "seasonId": 2026,
 "stats": {}, "statSourceId": 0, "statSplitTypeId": 0}
```

| Question | Answer | Evidence |
|---|---|---|
| Is the pregame weekly projection exposed? | Yes, `statSourceId 1` / `statSplitTypeId 1` / `appliedTotal` | Observed |
| Which periods carry one? | **The requested period alone.** `scoringPeriodId` 2, 3, 8, 17 and 18 each returned exactly one weekly row, the requested one | Observed, **retracting** the earlier claim that `=8` returned weeks 7 and 8. That reading does not reproduce; a caller relying on the previous week arriving unasked gets nothing |
| Are future weeks populated? | Yes. Weeks 2, 3, 8, 16, 17 and 18 all carried a projection before week 1 was played. Week 18 is **past this league's `finalScoringPeriod` of 17**, so the window is ESPN's rather than the league's. **It stops at 18:** 19 and 22 each returned the four season rows and no weekly row | Observed |
| Are recent actuals reachable? | Yes, through `filterStatsForTopScoringPeriodIds: {"value": N}`, which returned the last N **games** and crossed the season boundary into 2025 | Observed |
| What does that filter cost? | **It replaces the stat set rather than adding to it.** Sending it returned the N weekly actuals and nothing else: no weekly projection, no season row, despite `scoringPeriodId` naming a week on the query. `additionalValue` is what restores them, and it takes the stat `id` of each surface wanted. `{"value": 2, "additionalValue": ["002026"]}` returned two weekly actuals and the 2026 season actual, and the week-1 projection stayed absent until `1120261` was named too | Observed. **This is the trap in the whole surface for `FR-READ-010`:** one read carries both a projection and recent results only if every surface is named, and an unnamed one is missing from the response with no sign it was dropped |
| Can a real zero be told from no data? | **Yes, and this is now observed rather than inferred.** Over 5,890 weekly actuals from 400 players, 1,329 read `appliedTotal: 0.0`. 962 carry an empty component map and 367 carry a populated one, so the case the discriminator had to survive, a player who appeared and scored nothing, is present 367 times and is separated correctly. The split is exact: over every weekly actual, a populated component map always contains stat `210` and an empty one never does, with no row in between (4,928 and 962). Across all 7,883 stat records captured, **no record with an empty component map carried a total other than `0.0`**, so emptiness alone is a safe discriminator and needs no help from the total | Observed |
| Are the high-component zeros a counterexample? | No. Zeros carrying 40 to 47 components are all position-16 D/ST rows, which accrue yards-allowed and points-allowed components whatever they score | Observed |
| Can a weekly actual be negative? | Yes. 110 of the 5,890 were below zero, so a truthiness check on the total conflates a real negative, a real zero and no data at once | Observed |
| Is `appliedAverage` populated? | On season records only. Every weekly record, projection and actual alike, carried `null` | Observed |
| Is the projection league-applied? | Yes, established by direct experiment in `espn-draft-api.md` §8.1 and consistent here | Observed elsewhere |
| Are raw components present? | Yes, where `espn-draft-api.md` §8.1 records them, keyed by stat id: 44 to 45 on season records, 18 to 28 on weekly actuals, 0 on a season nothing has been played in | Observed |
| Is `appliedStats` present? | **No.** Absent from every record in both views. Only `appliedTotal` and `appliedAverage` are returned | Observed |
| Does every player carry a projection? | No. 3 of 300 rows in a percent-owned-sorted page carried neither a weekly nor a season projection, so a missing projection is an ordinary case rather than a malformed response, and `FR-REASON-010` applies to it | Observed |
| Does a club's bye suppress the weekly projection? | **Everywhere except D/ST.** Read for the bye week of thirteen rostered players: every offensive one returned the weekly row with an empty component map, leaving the total unknown rather than zero, while `Broncos D/ST` returned `7.42` over 47 components in Denver's bye week and `Rams D/ST` returned `7.46` over 46 in the Rams'. The emptiness discriminator above cannot null a defence, because a D/ST row accrues yards-allowed and points-allowed components whatever it scores. A consumer reading a projection beside a bye gets a positive figure for a unit with no game | Observed, September 8, 2026. Read as future periods from week 1; whether the figure survives into the bye week itself is untested |
| Does an excluding designation suppress it? | **Nearly always, and not reliably.** Over 1,036 pool players, 64 carried `OUT`, `INJURY_RESERVE` or `SUSPENSION`, and 62 of those carried no projection value, through an absent weekly row or an empty component map. Two carried a positive one: `0.43` over 23 components and `0.01` over 4. ESPN does almost all of this work itself, so a projection sitting beside an exclusion is rare and small rather than routine | Observed, September 8, 2026 |
| Is `statsOfficial` usable as a game-state signal? | Not yet. It is **absent from every record**, not `false`, so preseason cannot distinguish "ESPN says these are unofficial" from "ESPN has not said". §9 keeps the row | Observed |
| Does a past period preserve the in-force projection? | No guarantee. §11.7 records changes after kickoff | Observed |

**Observed September 27, 2026**, against the local installation's league through the
project's own transport: naming the weekly projection ids of weeks 3, 4 and 5 in
`additionalValue` with `scoringPeriodId=3` returned week 3's alone, so a read
covers one week whatever ids it names. `filterStatsForTopScoringPeriodIds` with
a `value` of `0` is refused with `400`. An unbounded pool read returned 1,044
players and about 4 MB decoded, of which the stat records are about a seventh
and `rankings` the largest part; `filterActive` did not narrow it. Two
identical reads a second apart both returned `200`, never `304`.

**Observed the same day**, without credentials: the league's own pool read
answers `401` ("You are not authorized to view this League."), while
`leaguedefaults/1` and `leaguedefaults/3` answer the same pool read with `200`
and the same 1,044 players (`/2` and `/4` answer `404`). For weeks 3, 4 and 5,
every weekly projection record in the league's read carried exactly the stat
components of the same record in both templates. Totals matched `/3` for every
player and `/1` for about half, so a projection is one set of stat lines that
each league scores. The template answers with `Cache-Control: max-age=5`
against the league's `must-revalidate`. `GET /apis/v3/games/ffl`, also without
credentials, names the current season and scoring period under
`currentSeason`.

**Observed October 2, 2026, without credentials: the template has no
one-week limit.** With `scoringPeriodId=4`, naming the weekly projection ids of
weeks 4 to 18, `102026` and `122026` in `additionalValue` returned every one of
them from `leaguedefaults/3`, and its weeks 4 to 7 equalled one-week reads of the
same weeks for 64 of 64 players. The same
filter against the test league returned week 4 alone. Over the whole pool that
read was 1.86 MB on the wire, against about 3.2 MB for the four one-week reads.
Whether the template answered this way on September 27 is not known.

**Observed December 17, 2026**, against a test league in week 15: a template
read naming the 65 rostered players by id in `filterIds`, defences' negative ids
among them, with weeks 16 and 17 named, returned all 65, each with exactly the
stat components of the league's one-week read of the same week. Scoring those
components by the league's scoring items reproduced the league's `appliedTotal`
to within 5e-9 on every line, for both weeks and for the current week's
projection on the `mRoster` entries.

### 4.5 NFL games, byes and locks

**Observed.** This is a season-level read, not a league one, and it is where
kickoff, bye and the lock signal live.

```
GET {READS}/seasons/2026?view=proTeamSchedules_wl
→ 200, Cache-Control: max-age=300, 33 proTeams
```

```json
{"abbrev": "IND", "byeWeek": 13, "id": 11, "location": "Indianapolis",
 "name": "Colts", "universeId": 1,
 "teamPlayersByPosition": {"14": -14011, "15": -15011, "16": -16011},
 "proGamesByScoringPeriod": {"1": [{"awayProTeamId": 33, "date": 1789318800000,
   "homeProTeamId": 11, "id": 401872659, "scoringPeriodId": 1,
   "startTimeTBD": false, "statsOfficial": false, "validForLocking": true}]}}
```

Four of those fields carry more than their names say. `byeWeek` is
corroborated by `proGamesByScoringPeriod` omitting that period outright.
`validForLocking` is the lock signal. `statsOfficial` read `false` on every
game, as preseason requires. `id` is the NFL game id, which is also the
weekly-actual `externalId` in §4.4, and `teamPlayersByPosition` gives the
negative team-level player ids matching the D/ST ids in
`espn-draft-api.md` §4.3.

**Retracted the same day, by reading the whole document instead of one team.**
This section previously said `validForLocking` read `true` on every game. It
does not. The document carries 33 `proTeams` rows, 32 real teams and an `FA`
placeholder at `id: 0`, and 272 distinct games, each appearing once under each
side. 24 of those games read `validForLocking: false`, and they are exactly the
24 reading `startTimeTBD: true`. The two sets are identical, and both sit in
the weeks the NFL schedules late:

| Scoring period | Games | `startTimeTBD` and not lockable |
|---|---|---|
| 1 to 15 | 224 | 0 |
| 16 | 16 | 4 |
| 17 | 16 | 4 |
| 18 | 16 | 16 |

**A game with no start time still carries a `date`.** Every undated game in a
week shares one placeholder timestamp: `2026-12-27T08:01:00Z` for week 16,
`2027-01-03T08:01:00Z` for week 17, `2027-01-10T08:01:00Z` for week 18. Reading
`date` without checking `startTimeTBD` yields a kickoff no game has, which is
what a lock would then be computed against.

**Observed, and the two bye signals never disagreed.** For each of the 32 real
teams, the set of periods 1 through 18 absent from `proGamesByScoringPeriod`
was exactly `{byeWeek}`. No team had two games in one period. The `FA` row
carries `byeWeek: 0` with no games at all, so a reader taking absence alone as
a bye reports that row as idle for all 18 weeks.

### 4.6 League format defaults

**Observed.** `GET .../segments/0/leaguedefaults/{formatId}` returns a full
settings object for a named format, under the same views as a league. It needs
no league and nothing writes to it, so **ESPN's defaults are a canonical read
rather than a perishable property of an untouched league**.

| `formatId` | `settings.name` | `size` | `scoringType` | `acquisitionType` |
|---|---|---|---|---|
| 1 | FFL Standard Scoring | 10 | `H2H_POINTS` | `WAIVERS_TRADITIONAL` |
| 3 | FFL PPR Scoring | 10 | `H2H_POINTS` | `WAIVERS_TRADITIONAL` |
| 5 | FFL All Play PPR Scoring | 10 | `WEEKLY_ALL_PLAY_POINTS` | `WAIVERS_TRADITIONAL` |
| 6 | FFL Knockout | 18 | `WEEKLY_ALL_PLAY_POINTS` | **`WAIVERS_CONTINUOUS`** |
| 7 | FFL Gridiron Gauntlet PPR Scoring | 10 | `H2H_POINTS` | `WAIVERS_TRADITIONAL` |
| 8 | FFL Half PPR Scoring | 10 | `H2H_POINTS` | `WAIVERS_TRADITIONAL` |

Ids 2, 4, and 9 through 12 return `404 GENERAL_NOT_FOUND`, so the set is sparse
rather than a range. `Cache-Control: max-age=5`, unlike league reads.

Format 6 supplies the second `acquisitionType` this record had recorded as
unobserved. The enum is still not closed: two values are now seen, and the
"no waivers" configuration named in `OQ-ESPN-01` is not among them.

**Observed December 23, 2026**, without credentials. These were the scoring
items for made field goals of 50 yards or more in formats 1, 3, and 8.

```
GET {READS}/seasons/2026/segments/0/leaguedefaults/{formatId}?view=mSettings
HTTP 200
settings.scoringSettings.scoringItems (selected entries)
{"isReverseItem":false,"leagueRanking":0.0,"leagueTotal":0.0,"points":5.0,"pointsOverrides":{},"statId":198}
{"isReverseItem":false,"leagueRanking":0.0,"leagueTotal":0.0,"points":6.0,"pointsOverrides":{},"statId":201}
```

Of the 45 items in format 1 and 46 each in formats 3 and 8, none scored
stat 74.

**Derived.** The category table described in §4.1.1 distinguishes 74 (50
yards or more), 198 (50 to 59), and 201 (60 or more). A line carrying only
74 for a long make scores zero under those three sets of rules. Other
leagues can set their own scoring items.

### 4.7 Configuration variation

**Observed**, on league `1612301858`, created for this and varied one setting at
a time from a known state with a read back after each. This is the half of
`OQ-ESPN-01` that a single league cannot show, since what is in question is how
the read surface moves when a league is configured differently.

**`acquisitionType` has three writable values, and one constraint between them.**
`WAIVERS_TRADITIONAL_FAAB` appears as a string in the client bundle but is
refused on write with the same bare `400 Invalid Input` as a value invented for
the purpose, so it is a display key rather than an enum member. The control
matters: without it the refusal would look like a server rule rather than an
unknown name.

| Written | Result |
|---|---|
| `WAIVERS_TRADITIONAL`, with or without a budget | accepted |
| `FREEAGENCY` | accepted. This is the "no waivers" setting `OQ-ESPN-01` names |
| `WAIVERS_CONTINUOUS` alone | `409 SETTINGS_FAAB_NO_ACQUISITION_BUDGET` |
| `WAIVERS_CONTINUOUS` with `isUsingAcquisitionBudget: true` | accepted |
| `WAIVERS_TRADITIONAL_FAAB` | `400 Invalid Input` |
| An invented value | `400 Invalid Input`, indistinguishable from the row above |

So continuous waivers imply a budget, while FAAB is orthogonal to traditional
waivers and can be turned on under either.

**The waiver fields do not go away when there are no waivers.** Under
`FREEAGENCY` the league still reports `waiverHours: 24`, six `waiverProcessDays`,
and `waiverOrderReset: true`, unchanged and meaningless. `teams[].waiverRank`
persists as well. A consumer therefore **cannot** detect the immediate-add branch
by the absence of waiver configuration, and must read `acquisitionType`. The
client agrees: it derives "uses waivers" as `acquisitionType !== "FREEAGENCY"`
rather than by inspecting any waiver field.

**Other families.**

| Setting | Result |
|---|---|
| `draftSettings.keeperCount`, `keeperCountFuture` | accepted, read back as written, alongside `keeperOrderType: TRADITIONAL` |
| `rosterSettings.lineupSlotCounts` slot `21` | accepted. Slot 21 is IR and takes a count like any other slot |
| `allowHealthyIRPlayer` | present and `false`, in `allon` only, never in `mSettings` |
| `scheduleSettings.divisions`, two of them | `409 SETTINGS_SCHEDULE_INVALID_DIVISION_TEAM_IDS` |
| `tradeSettings.vetoVotesRequired: 3` | `409 SETTINGS_TRADE_VETO_VOTES_REQUIRED_INVALID` |

**Retracted.** This record previously explained the last two rows as the limit
of a freshly created league, needing a populated one to get past. Both were
re-sent against `2078126874`, four teams and every slot joined, on **August 21,
2026**, and both were refused there identically. Whether the league was
populated was never what either refusal was about. §4.9 has what each one is.

### 4.8 Matchups and the fantasy schedule

**Observed.** The whole season's matchups arrive in one league read, and the
period in progress is the only one ESPN scores or projects.

```
GET {READS}/seasons/2026/segments/0/leagues/2078126874?view=mMatchupScore&view=mSettings
→ 200, must-revalidate, ETag present, 100 KB
```

Two views compose in one request, which matters because the schedule and the
map that makes it readable live in different ones.

The matchup in progress, `rosterForCurrentScoringPeriod` and
`rosterForMatchupPeriodDelayed` elided for length, then a period 14 matchup
verbatim and entire:

```json
{"id": 1, "matchupPeriodId": 1, "playoffTierType": "NONE",
 "winner": "UNDECIDED",
 "home": {"adjustment": 0.0, "cumulativeScore": {"losses": 0, "statBySlot": null,
   "ties": 0, "wins": 0}, "cumulativeScoreLive": {"losses": 0, "statBySlot": null,
   "ties": 0, "wins": 0}, "eliminationMatchupPeriod": 0,
   "pointsByScoringPeriod": {"1": 0.0}, "teamId": 4, "tiebreak": 0.0,
   "totalPoints": 0.0, "totalPointsLive": 0.0,
   "totalProjectedPoints": 124.43397179, "totalProjectedPointsLive": 124.43397179,
   "winProbability": 0.45}}
```

```json
{"id": 27, "matchupPeriodId": 14, "playoffTierType": "NONE",
 "winner": "UNDECIDED",
 "home": {"adjustment": 0.0, "cumulativeScore": {"losses": 0, "statBySlot": null,
   "ties": 0, "wins": 0}, "eliminationMatchupPeriod": 0, "teamId": 2,
   "tiebreak": 0.0, "totalPoints": 0.0}}
```

**A matchup period is not a scoring period, and the map is in `mSettings`.**
`matchupPeriodCount` is 14 while `matchupPeriods` carries 16 entries, and the
last of them spans two weeks:

```json
"matchupPeriodCount": 14, "matchupPeriodLength": 1,
"matchupPeriods": {"1": [1], ..., "15": [15], "16": [16, 17]},
"playoffMatchupPeriodLengthByRound": {"1": 1, "2": 2},
"playoffTeamCount": 4, "variablePlayoffMatchupPeriodLength": true
```

So periods 15 and 16 are the playoffs, period 16 covers scoring periods 16 and
17, and code keyed on the two ids being interchangeable is wrong from the final
round onward. The `matchupPeriods` keys are strings and arrive unordered.

**Only the current period is scored, and the schedule stops at the regular
season.** `schedule[]` held 28 entries, ids 1 through 28, two per period across
periods 1 to 14, `playoffTierType: "NONE"` and `winner: "UNDECIDED"` on every
one. The four sides in period 1 carried `totalProjectedPoints`,
`totalPointsLive`, `pointsByScoringPeriod`, `winProbability` and both roster
keys; the other 52 sides carried none of them. **No matchup exists for periods
15 or 16**, so the playoff bracket is absent before it is determined rather
than present and empty.

**Which fields a view returns, same league, same moment.** The four views
differ by more than detail: two drop keys the other two need.

| View | Entry keys | Every side | The current period's sides add |
|---|---|---|---|
| `mMatchup` | `id`, `matchupPeriodId`, `winner` | `teamId`, `totalPoints`, `cumulativeScore`, `gamesPlayed` | `rosterForMatchupPeriod`, `rosterForCurrentScoringPeriod`, `rosterForMatchupPeriodDelayed` |
| `mMatchupScore` | those plus **`playoffTierType`** | `teamId`, `totalPoints`, `tiebreak`, `adjustment`, `eliminationMatchupPeriod`, `cumulativeScore` | `totalProjectedPoints`, `totalProjectedPointsLive`, `winProbability`, `pointsByScoringPeriod`, `totalPointsLive`, `cumulativeScoreLive`, `rosterForCurrentScoringPeriod`, `rosterForMatchupPeriodDelayed` |
| `mScoreboard` | `id`, `winner`, and **no `matchupPeriodId`** | `teamId`, `totalPoints`, `tiebreak`, `cumulativeScore` | `totalPointsLive`, `totalProjectedPointsLive`, `rosterForCurrentScoringPeriod`, `rosterForMatchupPeriod` |
| `mStandings` | `matchupPeriodId` only, **no `id` and no `winner`** | `teamId`, `totalPoints`, `gamesPlayed` | `totalProjectedPoints`, `totalProjectedPointsLive` |

`mScoreboard` returning no `matchupPeriodId` is the one that bites: its entries
cannot be grouped into weeks without joining back to another view by `id`.

**The `schedule` filter works, and an unknown key inside it is ignored.**
Measured against `mMatchupScore` alone, which is 92 KB unfiltered.

| `X-Fantasy-Filter` | Result |
|---|---|
| `{"schedule":{"filterMatchupPeriodIds":{"value":[1]}}}` | 2 entries, period 1 only, 82 KB |
| `{"schedule":{"filterMatchupPeriodIds":{"value":[1,2]}}}` | 4 entries, periods 1 and 2 |
| `{"schedule":{"filterIds":{"value":[1]}}}` | 1 entry, matchup `id` 1 |
| `{"schedule":{"notAField":{"value":[1]}}}` | **200, all 28 entries, byte-identical to no filter** |

The last row is §3's trap one level down. A misspelled filter key is not a
`400` the way a fifth collection name is: it returns the unfiltered document,
so a read meant to be bounded is silently unbounded. Filtering saves less than
its arithmetic suggests, 92 KB to 82 KB for 2 entries against 28, because the
current period's rosters are most of the payload and a period filter keeps
them.

**Observed October 3, 2026**, against the test league through the project's
own transport, with week 4 being played after its Thursday game. Naming a week
with `scoringPeriodId` changes what these views carry for a period other than
the one in progress, so the rule above that ESPN projects only that period holds
for a read naming no week.

- **`mMatchupScore` scores and projects the period covering the week named.**
  Read for weeks 1, 2, 3 and 6, the sides of that week's period carried
  `totalProjectedPoints`, `pointsByScoringPeriod` and
  `rosterForCurrentScoringPeriod`, as the period in progress does. On 20 of 20
  sides, weeks 1 to 4 and 6, `totalProjectedPoints` equalled the sum of the
  starters' weekly projections in the same read to within 0.00001. In week 4 it
  stayed the pregame figure while `totalProjectedPointsLive` moved.
- **`rosterForCurrentScoringPeriod` is the lineup as it stood that week.** For
  weeks 1 to 3, 5 of the 12 sides held players or slots that differ from the
  current `mRoster`. Each entry carries the week's projection line and, once
  his game has started, its actual line, and the roster's `appliedStatTotal`
  is the starters' total: equal to `totalPoints` on all 12 past sides, and the
  running 16.7 on the week 4 side whose players had played. Under
  `mMatchupScore` an entry carries `stats` alone. `mBoxscore` adds `fullName`,
  `defaultPositionId`, `proTeamId` and `eligibleSlots`, and no injury or pool
  status. Read together, the two views merge into one entry.
- **A starting slot nobody filled has no entry.** Team 3's week 2 lineup held
  eight starters and nothing in slot 0, the league's one quarterback seat.
- **A week still to come answers with the lineup as it stands now.** For week
  6, all four lineups matched `mRoster` slot for slot, with week 6 projections
  and `totalProjectedPoints` and no `pointsByScoringPeriod`.
- **`mBoxscore` alone does not carry the running score.** In week 4 its sides
  read `totalPoints` 0.0 and no `totalPointsLive`; the running total is in the
  roster's `appliedStatTotal`, and in `pointsByScoringPeriod` under
  `mMatchupScore`.
- **`rosterForMatchupPeriod` is not a lineup.** Every entry reads `lineupSlotId`
  0 with one stat line, `id` `01null` and `scoringPeriodId` 0, and only starters
  who recorded a line appear: 6 to 9 of 9 in week 2, where the three missing
  from team 1 carried an empty actual line.
- **`mMatchup` naming a week carries no stat lines** on its lineup entries, and
  returns every team's whole roster beside the schedule: 866 KB, against
  182 KB for `mBoxscore` and `mMatchupScore` together over the same period.
- **Read together, those two** carry `settings` with `scheduleSettings` and
  `scoringSettings` but not `rosterSettings`, and `teams` with `name`, `abbrev`
  and `record` but no owners. Unfiltered, the read is 249 KB, the other
  periods' 26 matchups carrying no lineups.
- `filterMatchupPeriodIds` naming a period that does not cover the week returns
  its matchups without lineups. `filterScoringPeriodIds` under `schedule` is
  ignored: all 28 matchups came back.

**Untested:** what `totalProjectedPoints` and `pointsByScoringPeriod` hold for a
week of a period covering two.

### 4.9 Divisions and the veto threshold, on a populated league

**Observed**, on league `2078126874`, four teams with every slot joined, as the
commissioner on **August 21, 2026**. Each write was read back, and every setting
below was restored to the value §4.1 reports.

**A division write is refused for its payload, not for the league.** A
division carrying no team ids is refused here exactly as §4.7 was, and that is
what `SETTINGS_SCHEDULE_INVALID_DIVISION_TEAM_IDS` is reporting:

```
POST {WRITES}/…/leagues/2078126874/settings?scoringPeriodId=0
{"scheduleSettings":{"divisions":[{"id":0,"name":"East","size":2},
                                  {"id":1,"name":"West","size":2}]}}
→ 409 {"messages":["The teamIds for the requested divisions are invalid."],
       "details":[{"type":"SETTINGS_SCHEDULE_INVALID_DIVISION_TEAM_IDS"}]}
```

Adding `teamIds` to each division is accepted, and the assignment is what the
league stores:

```
{"scheduleSettings":{"divisions":[{"id":0,"name":"East","size":2,"teamIds":[1,2]},
                                  {"id":1,"name":"West","size":2,"teamIds":[3,4]}]}}
→ 200
```

Read back, `scheduleSettings.divisions` held both divisions and
`teams[].divisionId` read `{1: 0, 2: 0, 3: 1, 4: 1}`. So `teamIds` is
write-only: it is how the partition is expressed on the way in, and
`divisionId` on each team is how it comes back. Nothing echoes `teamIds`.

| Sent | Result |
|---|---|
| Two divisions, no `teamIds` | `409 SETTINGS_SCHEDULE_INVALID_DIVISION_TEAM_IDS` |
| `[1,2]` and `[3,4]`, every team once | accepted |
| `[1,2]` and `[3]`, team 4 left out | the same `409` |
| `[1,2]` and `[3,4,5]`, no team 5 in the league | the same `409` |

The partition has to be total, and one error type covers a missing key, an
unassigned team, and an id that names nothing, so a writer cannot tell those
apart from the refusal.

**A division write is accepted mid-season.** On **October 17, 2026**, in week
6 with five periods settled, the same two-division write returned `200` and
`teams[].divisionId` read back `{1: 0, 2: 0, 3: 1, 4: 1}` at once. Each team's
`record.division` did not move: it still equalled the overall record, which is
what a single division makes it, so ESPN computes it later than the write.
The seeding writes in §4.1.2, minutes later, recomputed the standings, and
`record.division` then read each team's record against the other team in its
division (2 and 3 at 1-0, 1 and 4 at 0-1). The test league was left with the
two divisions.

**The schedule was not regenerated.** Read while the two divisions stood,
`schedule[]` still held 28 entries, ids 1 to 28, with the period 1 and period 14
pairings §4.8 recorded three days earlier. Division membership and the fantasy
schedule move independently, at least on a league whose season has not started.
The comparison is against §4.8 rather than a reading taken the same hour, so it
bounds the change at nothing visible in ids or pairings.

**`vetoVotesRequired` has a ceiling, and four teams put it at 2.** Each value
was sent alone and read back:

| Written | Result |
|---|---|
| `0` | accepted, read back `0` |
| `2` | accepted, read back `2` |
| `3`, `4`, `5` | `409 SETTINGS_TRADE_VETO_VOTES_REQUIRED_INVALID`, read back unchanged |

`0` is accepted, so review voting can be switched off while `revisionHours`
still holds a trade. **Untested:** what the ceiling is a function of. Two rules
fit a single four-team league equally: teams not party to a trade, `n - 2`, and
half the league, `n / 2`. One league cannot separate them, so do not write
either into code from this.

### 4.10 The lineup slot id space

**Derived**, from 250 pool entries read on August 30, 2026.

`eligibleSlots` is every slot a player may be placed in, so the set of positions
carrying a slot id is the set that slot admits. Setting aside the two variations
recorded at the end of this section, six sets covered the pool, one per
position, and every player of a position carried its whole set:

```
defaultPositionId  1 (QB)    eligibleSlots [0, 7, 20, 21]
defaultPositionId  2 (RB)                  [2, 3, 7, 20, 21, 23]
defaultPositionId  3 (WR)                  [3, 4, 5, 7, 20, 21, 23]
defaultPositionId  4 (TE)                  [5, 6, 7, 20, 21, 23]
defaultPositionId  5 (K)                   [17, 20, 21]
defaultPositionId 16 (D/ST)                [16, 20, 21]
```

Inverting that gives the positions each id admits, and the slot catalogue in
`knowledge/espn-mechanics/rosters-and-eligibility.md` [ROST-C03, ROST-C04] holds
exactly one slot admitting each of those sets:

| Slot id | Admits | Slot |
|---|---|---|
| `0` | QB | QB |
| `2` | RB | RB |
| `3` | RB, WR | RB/WR |
| `4` | WR | WR |
| `5` | WR, TE | WR/TE |
| `6` | TE | TE |
| `7` | QB, RB, WR, TE | OP |
| `16` | D/ST | D/ST |
| `17` | K | K |
| `23` | RB, WR, TE | FLEX |

`20` and `21` are the two ids this inversion cannot separate: both admit every
position, so it says only that the pair is Bench and IR. Which is which comes
from §4.7 and from `espn-draft-api.md` §6.7 instead, and is unchanged here.

**`7` is the superflex slot and `23` is not**, which is the distinction a value
board turns on. No quarterback carried a slot outside `0`, `7`, `20`, `21` and
the rookies' `25`, so `7` is the only slot besides `QB` that starts one. The
opposite result was distinguishable and did not occur: had `23` been the slot
superflex leagues field, it would have appeared on the quarterback rows and `7`
would not have. That much rests on the eligibility sets alone. The
abbreviations in the table rest on the catalogue as well, and it is an
unreviewed record, so a wrong name there would survive this.

The eight ids `espn-draft-api.md` §6.7 recovered through the socket's roster
slot index agree on every id the two share.

**A two-way player carries defensive slots.** One WR row read
`[3, 4, 5, 7, 12, 14, 15, 20, 21, 23]` where every other read
`[3, 4, 5, 7, 20, 21, 23]`. `12`, `14` and `15` are the three slots that
catalogue says admit a cornerback, `CB`, `DB` and `DP`, but one player cannot
say which id is which, so none of the three is decoded here.

**`eligibleSlots` carries an id `lineupSlotCounts` does not list.** `25`
appeared on every 2026 rookie row and on no other, across QB, RB, WR, TE and K
alike, while `lineupSlotCounts` runs `0` to `24`. What `25` means is
**unobserved**; that it is not a slot this league can field follows from its
absence there.

## 5. Pagination and result size

**Observed.** `X-Fantasy-Filter` accepts exactly four collections, and ESPN
names them itself when handed a fifth:

```
GET …?view=mRoster   X-Fantasy-Filter: {"teams":{"filterIds":{"value":[4]}}}
→ 400 {"messages":["Invalid parameter for 'LeagueFilterParams'."],
       "cause":"Unrecognized field \"teams\" … (4 known properties:
                \"players\", \"transactions\", \"communication\", \"schedule\")"}
```

So `teams` cannot be filtered or paged at all, and a single roster is reachable
only through the `/teams/{teamId}` sub-resource in §2. Filtering of
`transactions` exists but was not exercised. `schedule` was, and §4.8 records
its grammar and the trap in it.

#### 5.1 A filter ESPN does not recognize is not refused

Two of the rows below were read on **September 6, 2026** against the same test
league, through the project's own transport adapter. They are what a pool read
narrowed to one position rests on, and the second is why the adapter validates
a slot before sending it: the wire cannot be relied on to reject a filter it
does not implement.

**Observed.** `players.filterIds` selects an exact set and is the one player
filter that needs neither a `limit` nor a sort: `{"filterIds":{"value":
[4429795,-16033]}}` returned those two rows and no others. Negative ids work,
which is how a D/ST is addressed.

The rules below are from `kona_player_info`, the only view returning a
collection large enough to page, measured against this header:

```
X-Fantasy-Filter: {"players":{"filterStatus":{"value":["FREEAGENT","WAIVERS"]},
                              "limit":5,"offset":0,
                              "sortPercOwned":{"sortPriority":1,"sortAsc":false}}}
```

| Rule | Behaviour |
|---|---|
| `limit` without a sort | `400`, `FILTER_LIMIT_MISSING_SORT`, "Filter: Limit request must be accompanied by a sort" |
| `limit` with a sort | Honoured exactly, from 1 to 963. That set is `FREEAGENT` **and** `WAIVERS`, 962 plus 1, which is what the filter asked for rather than free agents alone |
| `limit` above the result size | Clamped to the result size. `5000` returned the same 963. No ceiling below the full pool was found |
| `offset` | Pages disjointly. Pages `0..4` and `5..9` shared no id, and their concatenation equalled a single ten-row page |
| `offset` past the end | `200` with an empty `players` array |
| Total count | **Not exposed anywhere.** The response carries only `players` and `positionAgainstOpponent`, so a short page is the only completeness signal |
| Row order under a sort | The body arrives in the order the sort asked for, rather than merely selecting by it. `sortPercOwned` descending at bounds of 12 and 51 came back descending by `player.ownership.percentOwned` throughout, ties adjacent. Observed September 6, 2026. That makes the last row the one the bound reached, which is what lets a read ask for one past its bound to learn whether the pool continues |
| No filter header at all | A default page of **50 rows**, 190 KB. Not the whole pool |
| A filter with no `limit` | **The whole matching set, unbounded.** `FREEAGENT` plus `WAIVERS` was 963 rows and 3.2 MB; every status was 1027 rows and 3.7 MB. Sending a filter is what removes the default page |
| `filterSlotIds` | Narrows to players **eligible at** any of those lineup slots, which is wider than the position a player is listed at. `[2]` returned 8 rows all eligible at slot 2 where the same request without it returned 2 of 8; `[2,6]` returned a mix of both. Observed September 6, 2026 alongside `filterStatus`, `limit` and `sortPercOwned`; whether it stands alone without a sort is untested. The name is ESPN's own client's rather than anything published (§5.1) |
| A key inside `players` that ESPN does not recognize | **Dropped in silence.** `filterNonsenseXyz` returned the same 8 rows as no filter at all, `200` and no warning. Unlike an unrecognized *collection*, which `400`s and names the four it knows, so a misspelled player filter reads as one that matched everything |

Status distribution over the full pool: `FREEAGENT` 962, `ONTEAM` 64,
`WAIVERS` 1, summing to the 1027 an all-status read returns.

## 6. Authentication, and what a failure means

**Observed, and it corrects a standing assumption.** `espn_s2` alone
authorizes these reads. `SWID` is not validated.

| Cookies sent | Result |
|---|---|
| Both, valid | `200` |
| `espn_s2` only | `200` |
| Valid `espn_s2`, **wrong** `SWID` | `200`, body identical to the valid pair |
| `SWID` only | `401` |
| No `Cookie` header | `401` |
| Valid `SWID`, corrupted `espn_s2` | `401` |
| Valid `espn_s2` truncated by one character | `401` |

**Observed.** No read is scoped to the `SWID` value. `mNav` was identical
under a real and a non-member `SWID`, and `allon` differed only in a
`creationInfo.date` that also differs between two consecutive calls made with
identical cookies. Identity therefore comes from the `espn_s2` session, which
is what makes the session-scoping in §7 consistent with this.

**Observed.** Both cookies together authorized every write in the battery and no
other cookie was sent, which answers `OQ-DRAFT-06` for settings and transaction
writes; that question's own record carries the answer. None of this makes `SWID`
disposable: it is mandatory in the draft-transport token
(`espn-draft-api.md` §2.2).

### 6.1 Error taxonomy

| Condition | Status | `type` | Distinguishes |
|---|---|---|---|
| No or invalid credentials | 401 | `AUTH_LEAGUE_NOT_VISIBLE` | Nothing on its own: see below |
| Valid credentials, a league the account is not in | 401 | `AUTH_LEAGUE_NOT_VISIBLE` | Identical to the row above |
| Valid credentials, an ordinary manager attempting a commissioner action | 401 | `AUTH_NOT_LEAGUE_MANAGER` | **A healthy credential.** Role, not authentication |
| Existing league, wrong season | 404 | `GENERAL_NOT_FOUND` | Addressing |
| A league that was deleted | 404 | `LEAGUE_NOT_FOUND_DELETED` | A league that is gone, not one that is hidden |
| Unparseable league id | 400 | *(none)* | Client error |
| Malformed filter | 400 | `FILTER_LIMIT_MISSING_SORT` | Client error |
| Roster full | 409 | `TRAN_ROSTER_LIMIT_EXCEEDED_ONE` | Business rule, with a `resolution` string and `metaData` |

**Consequence for `AS-ESPN-01`.** Under `FR-READ-011` the only case narrowing
to credential invalidation is `AUTH_LEAGUE_NOT_VISIBLE` on the configured league
after that same read has previously succeeded. Every other type in the table is
consistent with a healthy credential. What a classifier does with that is
`espn-credential-lifecycle.md`'s to say, not this record's.

**Observed October 14, 2026**, against `2078126874` with `espn_s2` truncated by
one character: the activity feed (`kona_league_communication`) refuses with 401
`AUTH_COMMUNICATION_NOT_VISIBLE`, "You are not authorized to view this
communication group.", while the league read at the same moment refuses with
`AUTH_LEAGUE_NOT_VISIBLE`. The feed's refusal has a type of its own, and whether
a valid pair outside the league draws the same one was not tried.

**Observed.** Three distinct error envelopes are in use, and a parser has to
tolerate all three:

```json
{"messages":["…"],"details":[{"message":"…","shortMessage":"…","resolution":null,"type":"…","metaData":null}]}
{"messages":["Invalid parameter for 'leagueId'."],"cause":"For input string: \"999999999999\""}
{"messages":["Invalid Input."]}
```

### 6.2 Caching

**Observed.** The conditional-request contract in
`docs/research/espn-api-traffic-policy.md` holds on authenticated private-league
reads, which that record established only against a public league. Two things it
does not carry: the entity tag is per normalized request, since the same `ETag`
sent on a **different** view returned `200` rather than `304`, and the
season-level `proTeamSchedules_wl` read returns `Cache-Control: max-age=300`
where every league read returns `must-revalidate`.

**Observed December 13, 2026**, without credentials, through the project's own
transport: the template's pool read (`leaguedefaults/3`, `kona_player_info`,
every remaining week's projections with the season's and the rest of the
season's) answered three identical reads six seconds apart with `200`, each
under a different weak `ETag` and 12.5 MB decoded, so a stored copy of it is
never confirmed with a `304`.

### 6.3 Declared cookie lifetime

**Observed**, read from the browser's own cookie record on August 18, 2026,
which is the only place this is visible:

| Cookie | Declared expiry |
|---|---|
| `SWID` | Wed, 18 Aug 2027 06:18:49 GMT |
| `espn_s2` | Thu, 23 Sep 2027 00:09:59 GMT |

Both carry a real expiry roughly a year out rather than being session cookies,
so the metadata `AS-ESPN-01` asks about does exist. It is **not a lifetime
guarantee**: `espn-credential-lifecycle.md` records that a server can invalidate
a cookie before its stated time, and nothing here tests that. The two dates also
differ by five weeks, so one expiry cannot be assumed for the pair.

## 7. Transactions, pending items and trades

**Observed.** Before the battery the league held only `DRAFT` transactions, so
every state below had to be created. `mPendingTransactions` was indistinguishable
from a broken view until then, which is the point of the next paragraph.

**The `pendingTransactions` key is absent entirely when nothing is pending.**
The view returns `200` and a body carrying only `status` and `draftDetail`. A
client that reads the key without checking presence sees a missing view; a
client that treats absence as an error reports a failure that is not one.

| State observed | `type` | `status` | `isPending` | `executionType` |
|---|---|---|---|---|
| Draft pick | `DRAFT` | `EXECUTED` | `false` | `EXECUTE` |
| Immediate free-agent add with a paired drop | `FREEAGENT` | `EXECUTED` | `false` | `EXECUTE` |
| Waiver claim awaiting processing | `WAIVER` | `PENDING` | `true` | `EXECUTE` |
| Trade offered and not yet answered | `TRADE_PROPOSAL` | `PENDING` | `true` | `EXECUTE` |
| Trade declined, the decline itself | `TRADE_DECLINE` | `EXECUTED` | `false` | `EXECUTE` |
| Trade declined, the mirror record it creates | `TRADE_PROPOSAL` | `CANCELED` | **`true`** | `CANCEL` |
| Trade accepted, the acceptance itself | `TRADE_ACCEPT` | **absent** | `false` | `EXECUTE` |
| Trade accepted, the original offer | `TRADE_PROPOSAL` | `PENDING` | `true` | `EXECUTE` |
| Trade executed after its review window | `TRADE_ACCEPT` | `EXECUTED` | **`true`** | `PROCESS` |

**The client knows a wider enum than these.** From the bundle: `ACTIVATE`,
`ACQUISITION_BUDGET_TRADE`, `ADD`, `CANCEL_TRADE`, `CLAIM`, `DRAFT_PICK_TRADE`,
`DRAFT_TRADE`, `DROP`, `FREEAGENT`, `FUTURE_ROSTER`, `MANAGEIR`, `MOVE`,
`ROSTER`, `ROSTER_FIX`, `TOIR`, `TRADE`, `TRADE_ACCEPT`, `TRADE_AND_COUNTER`,
`TRADE_DECLINE`, `TRADE_PROPOSAL`, `TRADE_REVIEW`, `TRADE_UPHOLD`, `TRADE_VETO`,
`WAIVER`, `VETO_VOTING`, `LM_REVIEW`, with execution type `CANCEL` alongside
`EXECUTE`. **Client bundle**, so it is what the client can send rather than what
the server returns. The server adds one the client has no reason to send:
`executionType: PROCESS`, on records its own nightly job writes.

**A drop with no add is a `ROSTER` transaction.** Observed on October 14,
2026, from team 4 in scoring period 6. `FREEAGENT` carrying a single `DROP`
item is refused with `409`, "TransactionType FREEAGENT may only contain one
item for MoveType: ADD". The same item under `type: ROSTER`, with
`fromTeamId` 4 and `toTeamId` 0, returned `200` and `status: EXECUTED`, and
the player read as on waivers immediately afterwards. A fresh `mRoster` read
taken within seconds still listed him on the team, so a drop can lag on the
roster view while the player read already reflects it.

| Field | Present on | Authoritative for |
|---|---|---|
| `id` | all | A UUID, stable across reads |
| `teamId` | all | The team that filed it |
| `memberId` | **non-`DRAFT` only** | The filing member's SWID, **except when ESPN filed it**: a processed waiver claim carries the literal `NightlyLeagueUpdateTaskProcessor`. Joining this to `members[].id` fails on every server-generated record |
| `items[].{playerId,type,fromTeamId,toTeamId,fromLineupSlotId,toLineupSlotId}` | all | What moved. `ADD`, `DROP`, `TRADE`, `DRAFT` observed |
| `proposedDate` | all | Epoch ms |
| `scoringPeriodId` | all | The period it is filed under |
| `bidAmount` | all | FAAB bid. `0` throughout here because nothing had bid; §7.7 files one and it is stored and validated |
| `isLeagueManager`, `isActingAsTeamOwner` | all | Whether a commissioner filed it |
| `expirationDate` | `TRADE_PROPOSAL`, and inherited by its mirrors | **The offer's** expiry, observed as `proposedDate` plus 48 hours, to within 19 ms rather than exactly. Not the review deadline, and **no settings field carries the 48**, so it is readable here and not computable from the league. A mirror record carries the original's rather than deriving one from its own `proposedDate` |
| `acceptedDate` | trades that reached acceptance | When the counterparty accepted. **The review window is this plus `revisionHours`** unless that would outlast a traded player's kickoff, when it runs to the period's end; `processDate` carries the deadline either way (§7.6, §7.9.4) |
| `processDate` | records ESPN's own job created, **and pending items ESPN has scheduled** | When a claim was processed. On a pending claim or a trade under review it is the deadline instead, published ahead of time (§7.6, §7.7) |
| `teamActions` | the trade family | Per-team response, keyed by team id, holding each team's latest action. **It is also the veto tally**, which retracts what this row said: §7.6 records `VETOED` arriving in the same map from a team party to nothing, and from a participant who had accepted. `rating` read `0` throughout and carries nothing |
| `rating` | all | `0` throughout, meaning unobserved |

### 7.2 Three traps in the trade records

**Observed, by driving a decline and an acceptance and reading back.** All three
would pass a casual parser and produce a wrong answer.

**Declining does not touch the offer it declines.** The original
`TRADE_PROPOSAL` still reads `status: PENDING`, `isPending: true`, with the same
id and `proposedDate`, indefinitely. What a decline creates is *two* new records
pointing at it through `relatedTransactionId`: a `TRADE_DECLINE`, and a second
`TRADE_PROPOSAL` carrying the same items with `status: CANCELED`. So filtering
for a live offer by type and `isPending` returns offers that were refused hours
earlier, and the only way to tell is to correlate every record's
`relatedTransactionId` back to the proposal.

**`isPending` and `status` disagree.** The `CANCELED` mirror record reads
`isPending: true`. Whatever `isPending` means, it is not "this is still open",
and `status` is the field to trust.

**`TRADE_ACCEPT` records carry no `status` key at all.** Every other type has
one. Reading `record["status"]` raises rather than returning a value, which is
how this was found.

**Accepting is not executing.** After team 1 accepted, the rosters were
unchanged and the offer still read `PENDING`. With `revisionHours: 24` the trade
enters a review period, and `teamActions` continued to show only the proposer's
own auto-accept rather than recording the acceptance. The executed state was not
reached inside this session, so what a trade looks like after review is
**untested**.

### 7.3 The trade and claim action protocol

**Client bundle**, and every row marked below was then exercised against the
wire. Each action is an ordinary `POST` to the transactions endpoint naming the
target through **`relatedTransactionId`**, which is the field this record
previously guessed at as `id`:

| Action | `type` | Other fields | Exercised |
|---|---|---|---|
| Accept an offer | `TRADE_ACCEPT` | `relatedTransactionId`, `teamId` = accepting team | yes |
| Decline an offer | `TRADE_DECLINE` | `relatedTransactionId`, optional `comment` | yes |
| Offer a trade | `TRADE_PROPOSAL` | one `TRADE` item per player, each naming both teams | yes, §7.3.2 |
| Withdraw your own offer | `TRADE_PROPOSAL` | `relatedTransactionId`, `executionType: CANCEL` | yes, §7.3.1 |
| Cancel a waiver claim | `WAIVER` | `relatedTransactionId`, `executionType: CANCEL` | yes, §7.7, §7.10 |
| League manager approves | `TRADE_UPHOLD` | `relatedTransactionId`, `isLeagueManager: true`, the commissioner's own `teamId` | yes, §7.9.3 |
| Vote to approve | `TRADE_UPHOLD` | `relatedTransactionId`, `isLeagueManager: false`, or acting as another team's owner | yes, §7.9.2 |
| Vote to veto | `TRADE_VETO` | `relatedTransactionId`, optional `comment` | yes, §7.5 |

`memberId` is the acting account's `SWID`. This is the path the earlier cancel
attempts failed on: they sent `id`, and the server reported looking for an id it
found null.

#### 7.3.1 Withdrawing your own offer

**Observed on September 7, 2026**, filling the row the bundle left unexercised.
Team 3 proposed a two-player trade to team 1, and `mPendingTransactions`
returned it with `status: PENDING`. The withdrawal is the same endpoint with the
proposal's own type:

```
POST {WRITES}/…/leagues/2078126874/transactions/
{"type":"TRADE_PROPOSAL","memberId":"{SWID}","teamId":3,"scoringPeriodId":1,
 "executionType":"CANCEL","relatedTransactionId":"7ae92f06-…","items":[]}
→ 200, status CANCELED
```

`items` was sent empty and ESPN did not require the offer's own items back.
`mPendingTransactions` returned to empty immediately afterwards, so a withdrawn
offer leaves the pending view the same way a cancelled claim does.

One field is worth noting for anyone reading a fresh proposal: the created
record already carries `teamActions: {"3": "ACCEPTED"}`, the proposing team
counted as having accepted its own offer. A reader treating that map as
counterparty answers reads an unanswered offer as half agreed.

#### 7.3.2 Making the offer

**Observed on September 8, 2026**, filling the one row §7.3 never held: the
table above says how to answer an offer, and the payload that creates one was
never written down. Team 3 offered Jahmyr Gibbs for team 1's Puka Nacua and
ESPN answered `200` at the first attempt:

```
POST {WRITES}/…/leagues/2078126874/transactions/
{"isLeagueManager":false,"teamId":3,"memberId":"{SWID}","type":"TRADE_PROPOSAL",
 "executionType":"EXECUTE","scoringPeriodId":1,
 "items":[{"playerId":4429795,"type":"TRADE","fromTeamId":3,"toTeamId":1,
           "fromLineupSlotId":2,"toLineupSlotId":20},
          {"playerId":4426515,"type":"TRADE","fromTeamId":1,"toTeamId":3,
           "fromLineupSlotId":4,"toLineupSlotId":20}]}
→ 200, id 8c363307-…
```

**One item per player, each naming both teams.** The item type is `TRADE`, the
one §7.1 lists among the actions a read reports. `fromTeamId` and `toTeamId`
run opposite ways on the two sides of the exchange, so the direction is carried
per player rather than by the offer as a whole. Nothing in the body names the
counterparty apart from those item fields.

`fromLineupSlotId` was sent as the slot each player actually held, read
immediately before the write, and `toLineupSlotId` as the bench for both.
Whether ESPN requires either is untested: the accepted shape is the one that
was sent, and no narrower one was tried.

`mPendingTransactions` returned the offer immediately, carrying both items with
the same player ids and team directions.

The withdrawal in §7.3.1 was then exercised again through the same path and
answered `200`, and the pending view went back to empty. So the whole
propose-and-withdraw round trip leaves no roster changed and nothing
outstanding, which is what makes it the cheapest live exercise of this surface.

**A decline was exercised the same day** and answered `200`, and the pending
view went back to empty. The offer it declined still reads `PENDING` in the
history, as §7.2 records.

**One refusal type on this surface is now named.** Accepting an offer that
would leave the receiving roster over a position limit was refused
`409 TRAN_ROSTER_POSITION_LIMIT_EXCEEDED`, "Too many players with default
position RB (maximum 8)." The limit is the roster's rather than a lineup
slot's, so it is a different type than the `TRAN_ROSTER_SLOT_LIMIT_EXCEEDED`
a lineup write meets, and the side that breaches it is the one receiving.

### 7.4 What a team outside the trade sees

**Observed**, with a third account holding team 3, party to neither trade. This
is `FR-READ-012`'s actual question and the answer is yes, through exactly one
view.

| Read as | `mPendingTransactions` | `mTransactions2` |
|---|---|---|
| Team 4, proposer | 3 items | 8 non-draft records |
| Team 1, counterparty | 2 items | 7 |
| **Team 3, not party to either** | **1 item: the trade under review** | **3, and not the trade** |

The single item team 3 sees carries the tally:

```json
{"type": "TRADE_ACCEPT", "status": "PENDING", "teamId": 4,
 "teamActions": {"4": "ACCEPTED", "1": "ACCEPTED"},
 "items": [{"playerId": 4723086, ...}, {"playerId": 4431459, ...}]}
```

Two consequences, and the second is a trap.

**`mPendingTransactions` is the only view that works for this.** A
non-participant sees the trade under review there and **not** in
`mTransactions2`, which hides every `TRADE_PROPOSAL` family record it is not
party to. A reader built on the transaction history alone concludes no such
trade exists.

**The same transaction id reports a different `type` in the two views.** Id
`765c3dea` is `TRADE_ACCEPT` with `status: PENDING` in `mPendingTransactions`
and `TRADE_PROPOSAL` with `status: PENDING` in `mTransactions2`, for every one
of the three accounts. `type` therefore describes the stage a view is showing
rather than a property of the transaction, and correlating records across the
two views on `type` mismatches.

**Observed October 3, 2026**, reading the test league's history a period at a
time through the development installation's account. Another team's waiver
claim never appeared as the claim itself, but the record ESPN's nightly run
wrote for it did, and so did the record its cancellation wrote. Another team's
offers appeared only through their withdrawal records. So a record answering
another can be present while the record it answers is not, and a reader that
folds answers into what they answer has to stand without the original.

### 7.5 Resolving a transaction never touches the original

**Observed** on every outcome a transaction has: a decline, a veto, a waiver
claim processed by ESPN's own job, and a trade that completed review and
executed. Four paths, one of them not a trade at all. An outcome creates
records; it does not mutate the one it resolves.

| Path | Action record | Mirror record | The original |
|---|---|---|---|
| Declined by the counterparty | `TRADE_DECLINE` / `EXECUTED` | `TRADE_PROPOSAL` / `CANCELED` | unchanged, still `PENDING` |
| Vetoed during review | `TRADE_VETO` / `EXECUTED` | `TRADE_ACCEPT` / `CANCELED` | unchanged, still `PENDING` |
| Waiver claim processed | none | `WAIVER` / `EXECUTED` | unchanged, still `PENDING` |
| Trade executed after review | none | `TRADE_ACCEPT` / `EXECUTED` | unchanged, still `PENDING` |

**Four records read `PENDING` while nothing is outstanding.** Once all of the
above had resolved, `mPendingTransactions` returned empty and `mTransactions2`
still showed a `PENDING` waiver claim, a declined offer, a vetoed offer and an
executed trade. That is the whole trap in one reading: the history view's
`status` describes the stage a record was created at and never advances, and
`isPending` does not help, reading `true` on `CANCELED` and on `EXECUTED`
records alike.

`mPendingTransactions` going empty is the one reliable signal that nothing is
outstanding. Beyond that, resolving a record takes a scan for any other record
whose `relatedTransactionId` names it, since the mirror carries the type of the
**stage the transaction had reached** rather than the type of the original.

**The review window is computable and was exact.** The executed record carries
`processDate` equal to `acceptedDate` plus `revisionHours` to the second. That
was before the season; §7.9.4 finds the sum deferred in season. The
same stamp appears on the **vetoed** trade's mirror at the moment its review
would have ended, so the clock runs to completion whatever the outcome.

**A veto vote is writable as an ordinary transaction.** Team 3, a
non-participant, posted `TRADE_VETO` with `relatedTransactionId` and received
`200`. With `vetoVotesRequired: 1` that single vote ended the trade, the players
never moved, and `teamActions` left the pending view with the record. That
answers the vote-writability half of `OQ-ESPN-06`. How a tally reads at two or
more required votes is **untested**.

**Observed, and it constrains every transaction read: pending items are scoped
to the reading session.** With one pending waiver claim filed by team 4 and one
trade between teams 4 and 1 outstanding:

| Read as | `mPendingTransactions` | `mTransactions2` | `allon.transactions` |
|---|---|---|---|
| Team 4, party to both | 2 items | 67 records | 67 records |
| Team 1, party to the trade only | 1 item, the trade | 66 records | 66 records |

The commissioner account is the league creator and still did not see team 4's
waiver claim in any of the three views, including the widest one. Executed
transactions were visible to both.

### 7.1 The waiver order model, in both configurations

**Observed.** `waiverOrderReset` was written in both directions as the
commissioner and read back each time:

```
POST {WRITES}/…/leagues/2078126874/settings?scoringPeriodId=0
{"acquisitionSettings":{"waiverOrderReset":false}}   → 200, read back false
{"acquisitionSettings":{"waiverOrderReset":true}}    → 200, read back true
```

The same write from the ordinary manager account returned
`401 AUTH_NOT_LEAGUE_MANAGER`, which is the role gate `AS-ESPN-04` describes,
observed here on a settings write rather than on the draft board.

`teams[].waiverRank` was unchanged by the flip, in both directions, and
`status.isWaiverOrderEdited` stayed `false`.

A claim has since processed under `waiverOrderReset: true`, and the order still
did not move: the claiming team held rank 4 before and after, and no team's rank
changed. **Retracted, September 30, 2026:** this was recorded as showing
that the regenerated-each-period model does not demote on a successful claim.
It cannot show that. In this four-team league rank 4 is last, so a claimant
sent to the back reads exactly as one left in place. Whether a successful claim
demotes under this setting, for the rest of the period, is unobserved, and
ESPN's help text says a claimant drops to the back under either setting. The
move-to-last configuration also remains unobserved through a run, so the two
are still distinguished by their configuration field rather than by an
observed difference in effect.

**Observed, October 14, 2026: a successful claim demotes under
`waiverOrderReset: true`.** Three teams won claims in one run from ranks 1, 2
and 3, and each ended behind the team that claimed nothing, which went from
rank 4 to rank 1; the order held hours later.
`docs/research/espn-waiver-processing.md` §2 has the ranks. The move-to-last
configuration is still unobserved through a run.

**Observed, and it corrects a possible over-reading of `espn-draft-api.md` §3.5.**
The post-draft settings freeze recorded there applies to `draftSettings`.
`acquisitionSettings` and `tradeSettings` were both written successfully in this
league **after** its draft had completed.

### 7.6 A partial veto tally, and who may cast a vote

**Observed** on **August 21, 2026**, against `2078126874` with
`vetoVotesRequired` temporarily at 2 and `revisionHours: 24`. Team 4 offered
Colston Loveland for team 1's Tyler Warren, team 1 accepted, and the trade
entered review. Timestamps below are epoch ms as ESPN sent them.

**`teamActions` is the veto tally.** §7.1 recorded it as participant accept and
reject only, and that is **retracted**. One vote from team 3, party to nothing,
lands in the same map:

```json
{"id": "102d9494-…", "type": "TRADE_ACCEPT", "status": "PENDING",
 "isPending": true, "teamId": 4,
 "acceptedDate": 1787292809657, "processDate": 1787379209657,
 "teamActions": {"1": "ACCEPTED", "3": "VETOED", "4": "ACCEPTED"}}
```

One vote against a threshold of two, and the trade stayed `PENDING`. That is
what a partial tally reads as: no count, no threshold, no separate structure,
just the map with one more key in it. All three accounts saw the identical
record, and `mPendingTransactions` remains the only view carrying it: read as
team 3, `mTransactions2` returned `teamActions: null` on all eight of its
non-draft records, this trade's among them.

**Retracted: the review deadline is exposed.** §7.1 says nothing carries
`acceptedDate` plus `revisionHours`. `processDate` does, on the pending record,
before anything has processed: 1787292809657 plus 24 hours is 1787379209657 to
the millisecond. So `processDate` is not only a stamp ESPN's own job leaves
behind; on a trade under review it is the deadline, published in advance.

**A party to the trade can vote to veto its own trade.** Team 1, which had
accepted the offer moments earlier, posted `TRADE_VETO` and received `200`.
That second vote met the threshold and ended the trade immediately rather than
at `processDate`. Its own entry in the tally moved from `ACCEPTED` to `VETOED`,
so a team holds one value that is its latest action rather than one entry per
action.

The mirror record the veto created, carrying the final tally:

```json
{"id": "5c7d1540-…", "type": "TRADE_ACCEPT", "status": "CANCELED",
 "isPending": true, "executionType": "CANCEL", "teamId": 4,
 "relatedTransactionId": "102d9494-…",
 "proposedDate": 1787292866793, "acceptedDate": 1787292809657,
 "processDate": 1787379209657,
 "teamActions": {"1": "VETOED", "3": "VETOED", "4": "ACCEPTED"}}
```

Its `proposedDate` is the second vote's timestamp and its `processDate` is the
review end that never arrived, which refines §7.5: the mirror is written when
the outcome is decided and carries the deadline as data rather than being
written at it. Rosters were unchanged, the original offer still read `PENDING`,
and §7.5's rule that resolving a transaction never touches the original holds.

**`pendingTransactions` distinguishes empty from invisible.** While the offer
was outstanding and not yet visible to team 3, team 3's read returned the key as
an **empty array**. With nothing pending in the league at all, the key was
**absent** entirely, as §7 records. So absence means the league has nothing
pending, and an empty array means it has something the reading session may not
see.

### 7.7 A FAAB bid on a claim

**Observed** on **August 21, 2026**. `bidAmount` read `0` on every record §7.1
saw because nothing had ever bid; the field is real and ESPN validates it.

A claim needs its target actually on waivers, which is what makes this awkward
to stage under `WAIVERS_TRADITIONAL` in preseason. A `filterStatus` of
`WAIVERS` returned an empty `players` array, so there was nothing to claim, and
a claim on a free agent is refused outright.

```
POST {WRITES}/…/leagues/2078126874/transactions/
{"type":"WAIVER", … ,"items":[{"playerId":4372016,"type":"ADD", …}]}
→ 409 {"messages":["Jaylen Waddle is not on waivers"],
       "details":[{"type":"TRAN_PLAYER_NOT_WAIVERS"}]}
```

Switching `acquisitionType` to `WAIVERS_CONTINUOUS` with
`isUsingAcquisitionBudget: true` moved the whole pool: the same player read
`WAIVERS` immediately afterwards, with no waiting period and nothing dropped.
That is the cheapest way to stage a claim, and it needs no roster change.

The claim, filed by team 4 with `bidAmount: 7` against a budget of 100:

```json
{"id": "bb95c842-…", "type": "WAIVER", "status": "PENDING", "isPending": true,
 "executionType": "EXECUTE", "teamId": 4, "bidAmount": 7, "subOrder": 1,
 "proposedDate": 1787292996379, "processDate": 1787324400000,
 "items": [{"playerId": 4372016, "type": "ADD", "fromTeamId": 0, "toTeamId": 4,
            "toLineupSlotId": 20},
           {"playerId": 5081335, "type": "DROP", "fromTeamId": 4, "toTeamId": 0,
            "fromLineupSlotId": 17}]}
```

**The bid is stored on the transaction and nowhere else yet.** Team 4's
`transactionCounter.acquisitionBudgetSpent` read `0` before the claim and `0`
while it was pending, so nothing is reserved at filing and a reader summing
committed bids has to sum the pending claims itself.

**Both bounds are enforced by ESPN, each with its own type.**

| `bidAmount` | Result |
|---|---|
| `7`, inside a budget of 100 | accepted, echoed back |
| `500`, above the budget | `409 TRAN_ACQUISITION_BUDGET_EXCEEDED`, "Acquisition budget of 100 exceeded." |
| `0`, below `minimumBid: 1` | `409 TRAN_ACQUISITION_BUDGET_MINIMUM`, "Transaction bid of 0 is less than the minimum of 1." |

Neither refusal left a record behind.

**A claim is cancellable, which §7.3 had recovered but never sent.** `WAIVER`
with `executionType: CANCEL` and the claim's `relatedTransactionId` returned
`200` and a `status: CANCELED` record, and `mPendingTransactions` went back to
absent. The cancelling record carries `bidAmount: 0` rather than the bid it
cancels.

**Derived, from one reading: `waiverProcessHour` is US Eastern.** The claim's
`processDate` was 1787324400000, which is 15:00 UTC, and the league's
`waiverProcessHour` is `11`. Eleven o'clock Eastern is the only ordinary
reading of that, but a single observation inside one offset cannot separate a
fixed zone from a fixed offset, and nothing here has crossed a daylight-saving
boundary. `docs/research/espn-scheduling-inputs.md` §2 adds a standard-time
reading and still cannot separate the two; §3 and §4 there identify the task
this `processDate` belongs to.

**Untested:** what a claim carrying a bid looks like once it processes, and
whether `acquisitionBudgetSpent` then advances. The claim was cancelled rather
than left to run, so that its settings could be restored in the same session.

### 7.8 The lineup write protocol

**Client bundle, September 7, 2026.** Recovered while building the lineup
write, from the same asset §1 describes, so this is the shape ESPN's own client
sends rather than anything the server has been seen accepting. Nothing below
has been exercised against the wire.

A lineup change is an ordinary transaction, `POST` to the same
`…/leagues/{id}/transactions/` address every other action uses, carrying one
item per player who moves:

```json
{"isLeagueManager": false, "teamId": 4, "memberId": "{SWID}",
 "type": "ROSTER", "executionType": "EXECUTE", "scoringPeriodId": 5,
 "items": [{"playerId": 4372016, "type": "LINEUP",
            "fromLineupSlotId": 20, "toLineupSlotId": 2}]}
```

**It amends rather than replaces**, which is the property `draftStrategy` does
not have. A player no item names keeps the slot he holds, so a partial payload
truncates nothing. `fromLineupSlotId` is still state the sender supplies, and
it has to name the slot the player currently holds.

**A period past the one the league is on is a different type.** The client
sends `ROSTER` for the current period and switches to `FUTURE_ROSTER` when the
requested `scoringPeriodId` exceeds `status.latestScoringPeriod` and the draft
is neither running nor pending. The two are not interchangeable and only the
first is implemented here.

**The item builder names its inputs `fromSlotId` and `toSlotId`** and emits
`fromLineupSlotId` and `toLineupSlotId`, matching what a read returns. Only the
emitted pair is on the wire. `fromTeamId` and `toTeamId` are omitted on a
lineup item, since the builder writes them only when truthy.

**The refusal type space is not recoverable from the bundle.** The client
enumerates one family, the roster-limit types §7.7 already met, and displays
`details[].message` verbatim for everything else. What it does carry is a
`transactionStatusTypes` table naming the conditions the server can fail on:
`FAILED_LINEUPLOCK`, `FAILED_ROSTERLOCK`, `FAILED_INELIGIBLESLOT`,
`FAILED_SLOTLIMIT`, `FAILED_IRSLOT` and twenty-odd more. Those are transaction
**statuses**, not the `details[].type` tokens a refusal carries, so mapping one
onto the other would be a guess. A lineup refusal is classified here only where
there is a grounded type for it, and ESPN's own message carries the rest.

**Exercised against the wire on September 7, 2026**, twice, from the ordinary
manager account holding team 3, in scoring period 1 with the roster locked by
nothing. The payload above is what went out and ESPN answered `200` with a
661-byte body each time, in 0.22s and 0.33s, first attempt. A follow-up read
showed the moved players in their new slots both ways, so a lineup change is
reversible by sending the reverse change.

That settles two things this record previously listed as unknown. **The type is
`ROSTER` and the item shape is right**: the bundle's reading of both is
confirmed rather than merely plausible. **An accepted change answers with the
created transaction record.** The body parsed as an object carrying a string
`id`, and its `status`, if it carried one, was not among the thirty-odd ESPN
counts as failures; the implementation reports `accepted` only when both hold,
and it reported `accepted`. The exact field list was not captured, since writes
do not pass through the read cache that records bodies.

**Exercised against the wire on December 15, 2026**, from 22:07 to 22:12
Eastern, from the ordinary manager account holding team 4 of
`AGM Test League 2` (league `284568511`), in week 15 with none of the week's
games started, so nobody was locked. Each transaction sent the player taking a
seat ahead of the one leaving it, and ESPN executed all six, so **it weighs a
transaction's items as one set** rather than in the order they are sent:

| Items, in the order sent | Result |
|---|---|
| Brock Purdy, bench to QB; Drake Maye, designated `OUT`, QB to IR | `200 EXECUTED` |
| Maye, IR to QB; Purdy, QB to bench | `200 EXECUTED` |
| Chuba Hubbard, bench to RB; Ashton Jeanty, RB to bench | `200 EXECUTED` |
| Jeanty, bench to RB; Hubbard, RB to bench | `200 EXECUTED` |
| Jeanty, RB to FLEX; Jaylen Warren, FLEX to RB | `200 EXECUTED` |
| Warren, RB to FLEX; Jeanty, FLEX to RB | `200 EXECUTED` |

Read back three seconds after each, every player stood where the items put
him. The first row is also an `OUT` player entering the IR slot on a Tuesday
evening, before the week's first practice report, and the second a player
leaving IR straight for a starting seat with a roster place free.

**Still untested:** whether a refusal can arrive as a `200` carrying a failed
`status` rather than as a `4xx`, which ESPN's own client would report as a
success since it reads the HTTP status alone; what `details[].type` a lock, an
ineligible slot and an over-seated slot produce, none of which this run
provoked; and whether `fromLineupSlotId` is validated against the slot the
player holds or ignored.

### 7.9 Offer retention, the approval vote, and the review deadline in season

**Observed on October 4, 2026**, against `2078126874` at `scoringPeriodId` 4,
between 11:44 AM and 12:53 PM EDT, with Thursday's game played, the 9:30 AM
game in progress, and every other week 4 game still to start. Three accounts:
the manager on team 4, the commissioner on team 1, the third account on team 3.
Team 2 belongs to a member with no test credentials. `vetoVotesRequired` read
`1` except for offer I in §7.9.2, and was restored to it. `revisionHours` read
`24`, was set to `1`, `2` and `3` for §7.9.4, and was restored to `24`. Team 4
made eight offers, each one player for one, with the payload §7.3.2 records:

| Offer | Id | With | What was staged |
|---|---|---|---|
| A | `a42eb96a` | team 1 | Declined |
| B | `3f08efdb` | team 1 | Withdrawn by team 4 |
| C | `54ac6c6c` | team 1 | Accepted, approved by team 3, left to execute at its deferred deadline |
| D | `cf2a5e50` | team 3 | Accepted, approved by team 1, then upheld by the commissioner |
| E | `aea37365` | team 1 | Accepted, approved by teams 2 and 3, left to execute |
| F | `c60539e2` | team 1 | Accepted, left to execute at its deferred deadline |
| G | `b9ff86a2` | team 3 | Accepted, approved by team 1, then vetoed by team 1 |
| H | `63e5f92d` | team 3 | Accepted, upheld by the commissioner |

#### 7.9.1 Every offer stays in its proposer's history

**Observed.** Read as team 4, `mTransactions2` with `scoringPeriodId=4`
returned all eight originals, each `TRADE_PROPOSAL` / `PENDING` under its own
id with its `proposedDate` and an `expirationDate` 48 hours later to within
25 ms. That held whatever had become of the offer: declined, withdrawn, vetoed,
executed, or still in review.

A lapsed offer is retained the same way. Read as team 3, both of its offers
that expired unanswered are still there beside the mirror ESPN's expiry task
wrote:

```
period 2  ed7c9a30  TRADE_PROPOSAL  PENDING   EXECUTE  {SWID}              proposed 09-19 21:18:48.213Z  expires 09-21 21:18:48.234Z
period 2  6757033b  TRADE_PROPOSAL  CANCELED  CANCEL   TradeTaskProcessor  proposed 09-21 21:19:39.511Z  related ed7c9a30
period 3  861ebcf3  TRADE_PROPOSAL  PENDING   EXECUTE  {SWID}              proposed 09-26 03:46:56.639Z  expires 09-28 03:46:56.660Z
period 3  fa24f8dd  TRADE_PROPOSAL  CANCELED  CANCEL   TradeTaskProcessor  proposed 09-28 03:46:01.473Z  related 861ebcf3
```

The first lapse was written 51 seconds after the `expirationDate` it enforces
and the second **55 seconds before** it. The expiry task is due at the expiry
truncated to the minute and has finished up to 99.5 s after that (§11.9), so an
offer can be gone up to a minute before the instant its record names, or still
open well over a minute after it.

The decline itself is retained in the same way: `3e2cc250`, `TRADE_DECLINE` /
`EXECUTED`, filed under team 1 with the declining member's SWID and its own
`proposedDate`, and returned to all three accounts.

**Derived: a team's offers in a period are countable from its own history.** The
count is the `TRADE_PROPOSAL` records in that period's read whose `teamId` is
the team's and that carry no `relatedTransactionId`. A decline mirror and a
withdrawal mirror are both `TRADE_PROPOSAL` records under the proposer's
`teamId`, and filtering on `memberId` instead does not separate them: the
decline mirror `2fc7f44f` carries the declining member's SWID, but the
withdrawal mirror `eb03907e` carries the proposer's own. Reading several periods
takes one request each (§11.9). The eight offers carried the `scoringPeriodId`
they were sent with; whether ESPN would file one under a period other than the
one sent is **untested**. So is a counter-offer: the bundle knows a
`TRADE_AND_COUNTER` type (§7), and whether one is filed as a fresh
`TRADE_PROPOSAL`, as another type, or with a `relatedTransactionId` that this
count would drop was not tried.

**Observed December 18, 2026:** ESPN refuses `TRADE_AND_COUNTER` as a request,
and its client counters with a decline and a fresh `TRADE_PROPOSAL` carrying no
`relatedTransactionId`, which this count finds. A proposal sent naming the
offer it answers is taken with the link, and this count drops it.
`docs/research/espn-trade-counter-and-expiry.md` §4 and §5 hold both.

**What the other teams saw.** The same view read as each account, once E had
executed and before offer I was made:

| Read as | Trade records returned | Of offers A to H |
|---|---|---|
| Team 4, proposer of all eight | 29 | all eight |
| Team 1, party to A, B, C, E, F | 23 | its own five |
| Team 3, party to D, G, H | 22 | its own three |

**Derived, and it held for all 29 records against all three readers:** a record
carrying `teamActions` is returned only to a team party to the trade, and a
record without it is returned to every team. That is the shape §7.4 describes
from the other side. A non-party sees the decline, the withdrawal, every
acceptance and every vote, and never the offer they answer. It also does not see
the executed or cancelled mirror that ends a trade it is not party to, even
where its own action ended it: the commissioner's read lacks the mirrors its own
uphold of D and veto of G wrote.

#### 7.9.2 An approval is recorded apart from abstaining, and decided nothing

**Observed.** Team 3, an ordinary member party to nothing, posted the bundle's
`TRADE_UPHOLD` against trade C, which was in review:

```
POST {WRITES}/…/leagues/2078126874/transactions/
{"isLeagueManager":false,"teamId":3,"memberId":"{SWID}","type":"TRADE_UPHOLD",
 "executionType":"EXECUTE","scoringPeriodId":4,
 "relatedTransactionId":"54ac6c6c-…","items":[]}
→ 200
{"id":"d5f64ea4-…","type":"TRADE_UPHOLD","status":"EXECUTED","isPending":false,
 "isLeagueManager":false,"teamId":3,"relatedTransactionId":"54ac6c6c-…",
 "items":[],…}
```

The trade stayed in review, and its tally in `mPendingTransactions` gained
team 3, read the same by all three accounts:

```
before  {"4": "ACCEPTED", "1": "ACCEPTED"}
after   {"4": "ACCEPTED", "1": "ACCEPTED", "3": "APPROVED"}
```

So the tally holds three values: a party's `ACCEPTED`, and a voter's `APPROVED`
or `VETOED`. A team that has not voted has **no key**, which is what abstention
reads as. That difference is in the record only: in the probes below an
approval changed no outcome that abstaining would have left differently.

| Probe | Result |
|---|---|
| Team 1 approved G, then vetoed it | Both `200`. Team 1's entry moved from `APPROVED` to `VETOED`, and with a threshold of one the veto ended the trade at once. The latest vote is the one that counts |
| Every team outside E approved it, team 2 through the commissioner acting as its owner | Both `200`. The tally read `APPROVED` for both and E stayed in review until its deadline. Unanimous approval does not end review early |
| With `vetoVotesRequired` at 2, team 4 offered I (`f3c7c0c8`) to team 1, which accepted. Team 3 approved, team 2 vetoed through the commissioner acting as its owner, then team 1 vetoed | All `200`. After one veto the trade stayed in review; the second ended it, the mirror reading `{"4": "ACCEPTED", "1": "VETOED", "3": "APPROVED", "2": "VETOED"}`. An approval does not offset a veto |
| Team 1 voted on G after G had ended | `409 TRAN_NOT_FOUND`, "Transaction with ID b9ff86a2-… could not be found." |
| Team 3 sent `TRADE_UPHOLD` with `isLeagueManager: true` | `401 AUTH_NOT_LEAGUE_MANAGER`, "This action can only be performed by the League Manager." |

The vote records are retained in the history like any other, carrying the
voting team's `teamId`, the casting member's SWID, and an empty `items` list.

#### 7.9.3 A league manager's uphold executes the trade at once

**Observed.** The commissioner, party to neither, upheld H as league manager
without having voted on it:

```
POST {WRITES}/…/leagues/2078126874/transactions/
{"isLeagueManager":true,"teamId":1,"memberId":"{SWID}","type":"TRADE_UPHOLD",
 "executionType":"EXECUTE","scoringPeriodId":4,
 "relatedTransactionId":"63e5f92d-…","items":[]}
→ 200, status EXECUTED
```

The players moved immediately, and the history gained the mirror that ends the
trade:

```json
{"id": "e61c0f35-…", "type": "TRADE_ACCEPT", "status": "EXECUTED",
 "executionType": "PROCESS", "isLeagueManager": true, "memberId": "{SWID}",
 "teamId": 4, "relatedTransactionId": "63e5f92d-…",
 "proposedDate": 1791128884934, "processDate": 1791128884953,
 "acceptedDate": 1791128822197, "teamActions": {"4": "ACCEPTED", "3": "ACCEPTED"}}
```

H's deadline had been 03:00 on Tuesday (§7.9.4). The mirror's `processDate` is
instead the uphold itself, 19 ms after it, and the commissioner gained **no**
entry in the tally: an uphold is not a vote. D, upheld the same way after the
commissioner had approved it as a member, executed the same way, and its tally
kept the member approval: `{"4": "ACCEPTED", "3": "ACCEPTED", "1": "APPROVED"}`.

**Derived:** a trade pushed through is told apart from one whose review ran out
by the executed mirror's `isLeagueManager: true` and a member's SWID, against
ESPN's own author on a trade that completed review: E's mirror, below.

The flag alone does not make an uphold. The commissioner's approval of E for
team 2 was sent with `isLeagueManager: true` and `isActingAsTeamOwner: true`,
and it was recorded as team 2's `APPROVED` vote.

E completed review on its own, and the mirror carries ESPN's trade task as
its author, the same one §11.9 records on a lapse, rather than a member:

```json
{"id": "cc320f26-…", "type": "TRADE_ACCEPT", "status": "EXECUTED",
 "executionType": "PROCESS", "isLeagueManager": false,
 "memberId": "TradeTaskProcessor", "teamId": 4,
 "relatedTransactionId": "aea37365-…", "acceptedDate": 1791128766207,
 "proposedDate": 1791132360125, "processDate": 1791132366207,
 "teamActions": {"4": "ACCEPTED", "1": "ACCEPTED", "3": "APPROVED", "2": "APPROVED"}}
```

Its `proposedDate` is 12:46:00.125 EDT and its `processDate` the deadline,
12:46:06.207: the trade executed **six seconds before** its published
deadline, the same truncation to the minute §7.9.1 finds on a lapse. The
players had moved by the next read.

#### 7.9.4 In season, a review that would outlast a kickoff waits for the week

**Observed.** Under a 24-hour window, C's deadline read 03:00 EDT on Tuesday
October 6, not the Monday 11:44 AM the sum of `acceptedDate` and
`revisionHours` gives. The window was then shortened and a trade accepted under
each, and each deadline read back from `mPendingTransactions`. Times are EDT on
October 4 unless named:

| Trade | `revisionHours` | Accepted | Accepted plus window | Kickoffs of the two players | `processDate` |
|---|---|---|---|---|---|
| C | 24 | 11:44:53 | Mon 11:44:53 | DAL 1:00, DEN 4:25 | Tue 03:00:00 |
| D | 24 | 11:44:54 | Mon 11:44:54 | NYG 1:00, BUF 1:00 | Tue 03:00:00 |
| E | 1 | 11:46:06 | 12:46:06 | TB 1:00, KC 4:25 | **12:46:06**, the sum |
| F | 2 | 11:46:24 | 1:46:24 | PHI 1:00, BAL 1:00 | Tue 03:00:00 |
| G | 3 | 11:46:50 | 2:46:50 | MIA 4:05, LV 4:25 | **2:46:50**, the sum |
| H | 3 | 11:47:02 | 2:47:02 | LAC 4:25, NYG 1:00 | Tue 03:00:00 |

Every deferred trade carries the same value, `1791270000000`, 03:00 EDT on the
Tuesday after week 4's last game, which is Monday night's.

**Derived.** A deadline is the plain sum unless the sum falls after the kickoff
of a game, in the current period, of **any** player in the trade, and then it
is 03:00 Eastern on the Tuesday that ends the period. G and H share a window
and nearly an acceptance time, and differ only in H holding a player whose game
starts inside the window. G's window also contains the 1:00 PM slate, so it is
the trade's own players' games that matter rather than the league's. H holds
one early and one late game, so one player is enough.

**Untested:** whether the trigger is the kickoff or the player's lock, which
were the same instant here; the boundary case of a window ending at a kickoff;
a period whose last game is not on a Monday; an acceptance after the period's
last game but before the run that ends it; and an offer made after every one of
its players has kicked off.

**Observed, October 16 to 20, 2026: an offer holding a player whose game has
started can be made and accepted, and it waits for the period's end like any
other deferred trade.** Three offers in `2078126874` at `scoringPeriodId` 6,
each made by one test account and accepted by the receiving one, under
`revisionHours: 24` and `vetoVotesRequired: 1`, with no vote cast. Times are
EDT:

| Trade | Offered | Accepted | State of the players' games at acceptance | `processDate` |
|---|---|---|---|---|
| `cd00d13d`, team 4's Skattebo (NYG, Sun 1:00 PM) for team 1's Smith-Njigba (SEA) | Fri Oct 16 10:57:45 AM | 10:57:45 AM | Smith-Njigba's had finished on Thursday night | Tue Oct 20 3:00:00 AM |
| `8a43ad7b`, team 3's Hall (NYJ) for team 4's Judkins (CLE) | Sun Oct 18 12:45:01 PM, before kickoff | 1:20:00 PM | both 1:00 PM games in progress | Tue Oct 20 3:00:00 AM |
| `4e1a492e`, team 1's Jacobs (GB, Sun 8:20 PM) for team 4's Taylor (IND) | Sun Oct 18 1:22:01 PM | 1:22:01 PM | Taylor's in progress when the offer was made | Tue Oct 20 3:00:00 AM |

Every offer and acceptance returned `200`. At the second and third, the players
in progress read `rosterLocked: true` and `tradeLocked: false`. The first is
deferred although the plain sum, Saturday 10:57 AM, falls before Skattebo's
kickoff, so a game that has already been played counts as the derived rule
above says. All three executed in one pass of ESPN's trade task:

```
105016f2  TRADE_ACCEPT  EXECUTED  PROCESS  TradeTaskProcessor  related 8a43ad7b  period 7  proposed Tue Oct 20 03:04:06  processDate Tue Oct 20 03:00:00
7d71fe18  TRADE_ACCEPT  EXECUTED  PROCESS  TradeTaskProcessor  related cd00d13d  period 7  proposed Tue Oct 20 03:04:06  processDate Tue Oct 20 03:00:00
a11bd14b  TRADE_ACCEPT  EXECUTED  PROCESS  TradeTaskProcessor  related 4e1a492e  period 7  proposed Tue Oct 20 03:04:06  processDate Tue Oct 20 03:00:00
```

The players had moved by 04:30. So a manager who sees how a player's game went
can still accept an offer holding him, and the trade then executes when the
week's games are over.

**A deferred trade executes at its deferred `processDate`.** C and F were left
in review, and read again on October 12 both had executed. Each gained a mirror
written by ESPN's trade task at 03:04:01 EDT on October 6, four minutes after
the deadline it carries:

```
428a5647  TRADE_ACCEPT  EXECUTED  PROCESS  TradeTaskProcessor  related 54ac6c6c  period 5  proposed 1791270241761  processDate 1791270000000
cfc844c5  TRADE_ACCEPT  EXECUTED  PROCESS  TradeTaskProcessor  related c60539e2  period 5  proposed 1791270241761  processDate 1791270000000
```

The players had moved. **Both mirrors are filed under period 5**, the week the
run opened, while the offers and acceptances they resolve are under period 4.
A reader of period 4 alone sees C and F still accepted and in review.

The deadline is carried by the pending record and by the mirror that resolves
the trade, never by the acceptance record in the history, and in season it is
not computable from the settings. So `processDate` is the only source for when
a trade under review is due to execute.

#### 7.9.5 An accepted trade cannot be withdrawn

**Observed on October 13, 2026**, at `scoringPeriodId` 5 with
`vetoVotesRequired` 1. Team 4 offered `68a55480` to team 1, which accepted, and
each party then tried to back out. Every attempt was refused and left the trade
in review with its tally unchanged:

| Sent by | `type` / `executionType` | Result |
|---|---|---|
| Team 4, proposer | `TRADE_PROPOSAL` / `CANCEL`, the §7.3.1 withdrawal | `409 TRAN_TRADE_NOT_PROPOSAL`, "The transaction is not a trade proposal." |
| Team 4 | `CANCEL_TRADE` / `EXECUTE`, from the bundle's enum | `400`, "Invalid Input." |
| Team 4 | `TRADE_ACCEPT` / `CANCEL` | `409 TRAN_INVALID_EXECUTIONTYPE`, "Transaction ExecutionType CANCEL is not supported for this Transaction Type." |
| Team 1, accepter | `TRADE_ACCEPT` / `CANCEL` | the same `409` |
| Team 1 | `TRADE_DECLINE` / `EXECUTE` | `409 TRAN_TRADE_NOT_PROPOSAL` |
| Team 4 | `TRADE_VETO` / `EXECUTE` | `200`, and the trade left the pending view |

So once an offer is accepted, a party's only exit is a veto, as §7.6 found for
the accepting side and this for the proposer. It ends the trade alone only
where the league needs a single veto.

### 7.10 A team's claims in order, and reordering them

**Observed on October 16, 2026**, against `2078126874` at `scoringPeriodId` 6,
between 12:52 and 12:54 AM EDT, from team 4 on the manager account. Three, then
two, `WAIVER` claims with no drop and `bidAmount: 0` were filed, read, reordered
and cancelled, leaving nothing pending.

**Each claim has a place in its team's order, and only one read reports it.**
The write answers with `subOrder` 1, 2, 3 in filing order. `mPendingTransactions`
alone returns every claim with `subOrder: null`, in an order matching neither
filing nor priority, which is what `docs/research/espn-waiver-processing.md` §1
saw. The same league address asked for `mPendingTransactions` and `mTeam`
together returns the same claims with `subOrder` filled in. The team address
`/teams/4?view=mPendingTransactions` returned no claims at all.

**Reordering is one `POST` of the whole order to the team's pending claims.**
From the client bundle, then exercised:

```
POST {WRITES}/…/leagues/2078126874/teams/4/pendingTransactions
[{"id": "<second claim>", "subOrder": 1}, {"id": "<first claim>", "subOrder": 2}]
→ 200, an array of the claims in their new places, each carrying `subOrder`
  and its items but no `id`
```

The combined read then reported the two claims swapped.

**Cancelling a claim moves the ones behind it up.** With the claims at 1 and 2,
cancelling the one at 1 left the other reading `subOrder: 1`.

**From the client bundle, not exercised:** a pending claim's bid is changed by a
`POST` of `{"bidAmount": n}` to
`{WRITES}/…/leagues/{id}/teams/{teamId}/pendingTransactions/{transactionId}`,
and on removing a claim the client renumbers only the claims sharing its bid,
which suggests that in a league that bids, `subOrder` orders claims of equal
bid rather than every claim.

### 7.11 Where a traded player lands

**Observed on October 18, 2026**, against `AGM Test League 4` (league
`490040603`, twelve teams, its autopick draft run that night) at
`scoringPeriodId` 6, between 1:05 and 1:20 AM EDT, with Thursday's game played
and every other week 6 game still to start. The lineup is one QB, two RB, two
WR, one TE, one flex (slot 23, RB/WR/TE), D/ST, K, seven bench and one injured
reserve, and the roster holds 16. The commissioner holds team 1, the manager
team 6 and the third account every other team. `revisionHours` was set from
`24` to `1` and left there. Team 6 made every offer with the §7.3.2 payload,
the other side accepted, and the commissioner upheld each as league manager,
which executes it at once (§7.9.3), except R1, left to complete its review.
Rosters were read through `mRoster` immediately before and after each trade.

ESPN's help text says a traded player goes to the bench until his manager moves
him into the lineup. It does not:

| Trade | What moved | Where the arrivals landed |
|---|---|---|
| T1 | QB and TE starters for QB and TE starters | Each in the QB or TE slot the departing player held, on both teams |
| T2a | A bench WR for a starting WR | The starter in the WR slot the other team's departing starter held; the bench WR on the bench, his new team's two WR slots held by players staying |
| T2b | As T2a, with the starter's `toLineupSlotId` sent as `4`, the WR slot, rather than `20` | The same as T2a: the starter went to the bench |
| T4 | A flex RB for a flex WR | Each in the flex the other had held |
| T4b | A starting RB for a starting WR | Both on the bench, neither fitting the slot vacated, and each team's vacated slot left empty |
| T6 | A bench RB for a starting RB, into team 6 with an RB slot T4b had left empty | The starter in that empty RB slot; the bench RB in the RB slot his new team's starter vacated |
| T3 | A starting RB and a starting WR for a starting RB, after team 7 made room | Team 7: the RB in its vacated RB slot, the WR on the bench behind two WRs staying. Team 6: the RB in its vacated RB slot, its vacated WR slot left empty |
| T8 | A bench WR for a WR designated injured reserve and held in the IR slot, each team having an empty WR slot | Both in the empty WR slot; the injured reserve player took a starting slot, not the IR slot left free on his new roster |
| T9 | A bench RB for a starting WR, into team 6 with both a WR slot and the flex empty | The WR slot |
| T10 | Two bench WRs for two bench WRs, into team 6 with only the flex empty | The first the offer listed in the flex, the second on the bench |
| T11 | As T10, with the order the offer listed them reversed against player id | The first the offer listed in the flex again |

**Derived:** each player a trade brings takes a starting slot his new roster has
open and he is eligible for, whether the trade emptied it or it was already
empty, and the bench where none is. His own position's slot is taken ahead of
the flex. Players are seated one at a time in the order the offer lists them,
so a later one finds a slot an earlier one took. A slot the trade empties that
no arrival fits stays empty, and nothing arrives in the IR slot. Designations
do not change it: T4's runner was `OUT` and took the flex, and T8's receiver
was on injured reserve and took a WR slot. The offer's `toLineupSlotId` is
ignored.

**A locked player stops a trade executing.** T5 offered team 4's Jaylen Waddle,
locked by Thursday's game in his WR slot, for team 6's Justin Jefferson,
starting at WR and not locked. The acceptance was taken, and the commissioner's
uphold refused:

```
POST {WRITES}/…/leagues/490040603/transactions/  {"type": "TRADE_UPHOLD", "isLeagueManager": true, …}
→ 409 TRAN_TRADE_UPHOLD_ROSTER_LOCKED,
  "Trade uphold can not be completed at this time, Jaylen Waddle is locked"
```

The trade stayed in review with a `processDate` of 03:00 EDT on Tuesday
October 20, §7.9.4's deferral, so no player locked for the period arrives
mid-period.

**A two-for-one needs room first.** T3's first acceptance was refused
`409 TRAN_ROSTER_LIMIT_EXCEEDED_ONE`, "Too many players on roster (maximum
16).", for the team receiving two; it succeeded after that team dropped a bench
player. A drop alone is a `ROSTER` transaction carrying one `DROP` item: sent as
`FREEAGENT` it was refused `409`, "TransactionType FREEAGENT may only contain
one item for MoveType: ADD."

**A trade completing its review seats players the same way.** R1, team 6's
Dak Prescott for team 12's Lamar Jackson, each starting at QB, was accepted at
1:05 AM EDT under the one-hour window with no game near, given a `processDate`
of 2:05:07 AM, and left alone. The read at 2:07 AM had each in the QB slot the
other had held, with no uphold sent.

**Not observed:** the order among slots other than a position's own and the
flex, such as RB/WR, WR/TE and OP; a trade executing at the overnight run that
opens a period, where T5 was left in review; and whether ESPN's own web client
sends a destination slot at all.

## 8. The activity feed

**Observed.** `GET …/leagues/{id}/communication/?view=kona_league_communication`
accepts a `topics` filter and returns one topic per event:

```json
{"topics": {"filterType": {"value": ["ACTIVITY_TRANSACTIONS"]},
            "limit": 25, "offset": 0,
            "sortMessageDate": {"sortPriority": 1, "sortAsc": false}}}
```

Topic types present at league level: `ACTIVITY_STATUS`, `ACTIVITY_SETTINGS`,
`ACTIVITY_TRANSACTIONS`, `CHAT_ALL_MEMBERS`, `CHAT_DIRECT_MESSAGE`.

**Client bundle.** The bundle carries the whole `messageTypeId` table, 140
entries spanning 100 to 239, which decodes this feed without guessing. The ids
this record observed, with their real names, and the neighbours a transaction
reader needs:

| `messageTypeId` | Name | Observed here |
|---|---|---|
| `119` | `DRAFT_STATUS_DRAFT_COMPLETE` | yes, on pre-existing topics |
| `176` | `TRADE_SETTINGS_REVISION_HOURS_CHANGE` | no |
| `177` | `TRADE_SETTINGS_VOTES_REQ_CHANGE` | no |
| `178` | `TRANSACTION_FREEAGENT_ADD` | yes, `targetId` = added player, `to` = team |
| `179` | `TRANSACTION_FREEAGENT_DROP` | yes, `targetId` = dropped player |
| `180` | `TRANSACTION_WAIVER_ADD` | no |
| `181` | `TRANSACTION_WAIVER_DROP` | no |
| `182` | `TRANSACTION_TRADE_ACCEPT` | no |
| `183` | `TRANSACTION_TRADE_DECLINE` | no |
| `184` | `TRANSACTION_TRADE_PROPOSAL` | no |
| `185` | `TRANSACTION_TRADE_UPHOLD` | no |
| `186` | `TRANSACTION_TRADE_VETO` | no |
| `187` | `TRANSACTION_TRADE_PROCESSED` | no |
| `188` | `TRANSACTION_ROSTER` | no |
| `189` | `TRANSACTION_DRAFT` | no |
| `230` | `TRANSACTION_TRADE_PROPOSAL_TRADE` | yes, one per traded player |

Note `184` and `230` are different ids for a trade proposal, and the one this
league emitted was `230`. Reading `184` alone would miss the event.

Both the executed add and the **pending** trade produced topics, so this feed is
not restricted to completed transactions. The trade proposal additionally
created a `CHAT_DIRECT_MESSAGE` topic. Message ids and topic ids are UUIDs, and
each message carries `author`, `date`, and `creationInfo.platform`
(`espn-fantasy-web` on messages this battery generated, `null` on older ones).

**Observed, and it matters because §7 makes the feed the obvious workaround.**
The feed is **not** session-scoped, except for trade offers (§11.9): read as team 4 and as team 1 it returned
byte-identical bodies, including the topic for team 4's own executed add and
drop. It is not a way around §7 either, because **the pending waiver claim
produced no topic at all**, for anyone, including the team that filed it. So the
feed carries executed transactions and trade proposals, and a pending claim is
visible only through `mPendingTransactions`, only to its owner.

Both accounts were party to the trade. §11.9 answers what a team outside one
sees: the acceptance, the veto votes and the execution, never the offer.

`AS-ESPN-02` assumes activity ids are stable and ordered enough. Ids were stable
across repeated reads within this session. Ordering was requested through
`sortMessageDate` rather than relied on, and long-run id stability is
**untested**.

**Observed October 17, 2026: a topic is not edited once posted.** The test
league's feed back to October 4 held 125 topics, 97 `ACTIVITY_TRANSACTIONS` and
28 `ACTIVITY_SETTINGS`, and each carries `isEdited`, `dateEdited`,
`creationInfo.date` and `lastUpdateInfo.date` beside its `date`. On every one,
all four dates were equal, `isEdited` was `true` regardless, and
`totalMessageCount` matched the messages returned. A trade's acceptance, veto,
decline and withdrawal each arrived as a topic of its own rather than as a
message added to the offer's. Every page was in descending `date` order, which
for these topics is also their newest message's.

**Observed October 17, 2026: every answer carries `Polling-Interval: 10`.**
Twenty-nine requests to this path from one installation, `200` and `304`
alike, all returned it.

**Observed December 22, 2026: one request returns a season's feed.** A `limit`
of 5000 with this filter returned every topic in each of seven test leagues, 16
to 1,280 of them. In the six whose feed was also paged to its end 25 at a time,
the topics were identical. The 1,280 came to 1.4 MB, about 130 KB compressed.
Beyond `author`, a topic and each of its messages carry the acting member's SWID
in `creationInfo.source`, and a topic in `lastUpdateInfo.source`.

## 9. What was not observed

Named so none of it is mistaken for established.

| Not observed | Why | What it blocks |
|---|---|---|
| Any `true` value of `lineupLocked`, `rosterLocked`, `tradeLocked`, or `isTransactionLocked` | Preseason: no game had started | Confidence that the lock fields are the ones that move. **Taken up on September 27, 2026** in §11.8: the first two turn `true` by the scheduled kickoff, before the game starts, and the last two stayed `false` with games in progress |
| Live game state, and any value of `statsOfficial` at all | Same. The field is absent from every record rather than `false` | The live half of `FR-REASON-011`. **Taken up on September 27, 2026** in §11.8: still absent from every stat record during and after play, while the game-level field on `proTeamSchedules_wl` turns `true` some time after a game ends |
| Any 2026 weekly actual | Same | Nothing yet; the 2025 records show the shape. **Taken up on September 26, 2026** in §11.8 |
| A `DOUBTFUL` value of `player.injuryStatus` | Read a week out from the first game, before any club files one | Whether ESPN spells that designation the way it spells the three beside it (§4.3.1). **Taken up on September 27, 2026** in §4.3.1: it does |
| A claim processing under `waiverOrderReset: false` | Claims processed under `true` on October 14 demoted their winners (§7.1), so only the move-to-last setting is unobserved through a run | Proof that move-to-last demotes as `true` does. Processing behaviour is `docs/research/espn-waiver-processing.md` §1 |
| A trade a league manager upheld | Every other outcome is now observed (§7.5, §7.6, and a lapse in §11.9). `TRADE_UPHOLD` has still never been sent | Whether it produces a record shape the observed paths do not. **Taken up on October 4, 2026** in §7.9.3: it executes the trade at once, and its mirror carries the commissioner's flag and SWID |
| A claim carrying a bid, processed | §7.7 cancelled its claim rather than leave it to run, so that the settings it needed could be restored the same day | Whether `transactionCounter.acquisitionBudgetSpent` advances, and what a losing bid leaves behind |
| A veto tally needing three or more votes | Four teams cap `vetoVotesRequired` at 2 (§4.9), so this league cannot stage one | Nothing: §7.6 answers how a tally reads. What stays open is what the ceiling is a function of, which needs a league of another size |
| The withdraw and veto paths | Their shapes are recovered in §7.3 but were not sent | Nothing here; they belong to `OQ-ESPN-02`. Both have since been sent: §7.3.1, §7.5 and §7.9 |
| Postponement, cancellation, relocation, rescheduling | No such NFL game existed, and the schedule document carries no status field that would express one | The four disruption cases the canonical game record has to represent. A start time ESPN has not set yet, §4.5, is a game not scheduled rather than one moved, and covers none of them |
| A decided matchup | Preseason: `winner` read `UNDECIDED` on all 28 | What the won, lost and tied tokens are, and whether a tie is one of them. **Taken up on October 15, 2026** with `mMatchupScore` in week 6: all ten matchups of periods 1 to 5 read `HOME` or `AWAY`, each side's `totalPoints` its final score with no `totalPointsLive`, and periods 6 on read `UNDECIDED`. No tie has occurred, so its token is still unobserved |
| A playoff matchup | Periods 15 and 16 hold none before the bracket is set | `playoffTierType` beyond `NONE`, and how a two-week round reports its weeks. **Taken up on December 6, 2026** in `docs/research/espn-playoff-brackets.md` §1 and §3: a projected first round reads `WINNERS_BRACKET` and `LOSERS_CONSOLATION_LADDER`, and finished seasons other projects published add `WINNERS_CONSOLATION_LADDER` from the second round. A two-week round is still unread |
| A league whose team count leaves a team unpaired | This league is four teams | Whether an unpaired matchup omits `away`, carries a null, or is not published. **Taken up on December 6, 2026** in `docs/research/espn-playoff-brackets.md` §1 and §3: a playoff bye and the odd team in a consolation ladder omit `away`, with `winner: "UNDECIDED"` for good, and a published eleven-team season leaves one team unpaired in every regular-season period |
| Any upstream failure: a `403`, a `5xx`, a timeout | None occurred under this workload | The `upstream_unavailable` half of the credential-health states. §6.1 is an **authorization** taxonomy only, and `docs/research/espn-api-traffic-policy.md` already records that a `403` is not diagnostic |
| A `draftStrategy` board write from the ordinary manager account | Out of scope here, and the draft is complete so the board is closed | `AS-ESPN-04`'s actual question. §7.1 shows the role gate exists on a settings write, which is not the same operation. **Taken up on August 20, 2026** in `espn-draft-strategy-writes.md` §5: the board write is gated on ownership rather than role, and the completed draft closes the board under its own type |
| Whether a declared cookie expiry is honoured | The dates in §6.3 are a year out; nothing waits that long | Only the metadata clause of `AS-ESPN-01` is closed, not the lifetime |
| Whether `transactionCounter.acquisitions` ever advances | See §4.2 | Any limit check built on it. **Taken up on January 1, 2027:** it advances in season. In one league's recorded weeks 14 to 17, every team's `matchupAcquisitionTotals`, keyed by period, equaled its executed adds in `mTransactions2` |
| What slot ids `1`, `8` to `15`, `18`, `19`, `22`, `24` and `25` are | This league fields none of them, and one two-way player carries three (§4.10) | Naming a slot in a league that fields an individual defensive, team-quarterback or head-coach slot. Every id such a league would meet is undecoded |
| A roster read through `mMatchup` outside the regular season | §11.19 read it in week 14 only, every league in the test pool is drafted and in season, and on December 13, 2026 ESPN refused to create one to read before its draft: `409` `SEASON_LEAGUE_CREATION_NOT_ALLOWED`, "League creation is not allowed at this time" | Whether a preseason or undrafted league's `mMatchup` carries `teams[].roster` as the regular season's does, which the recorder's roster reads rely on. §3's 237 KB for it in August fits a roster of preseason records but does not show one |

## 10. Revalidation triggers

Revisit this record when the season starts and the unobserved rows above become
reachable, when a view returns something other than what §3 records, when the
`X-Fantasy-Filter` contract in §5 changes, or when a `401` classification built
on §6.1 misfires in operation.

## 11. Additions observed September 19, 2026

**Method for this section:** the same test league, season 2026 at
`scoringPeriodId` 2 with one week played, read with the cookies from a logged-in
browser profile: `tools/espn-draft-harness/src/session.js` exports `readCookies`
for exactly that, beside the `espnFetch` header set these reads need. View names
were recovered by reading the Kona page bundles a DevTools capture stored, then
requested directly. A trade
proposal and a waiver claim were filed against this league to create pending
state, as §7 did before.

Everything below was absent from this record before. Where an observation
refines a row that already exists, §11.6 says so rather than restating it.

### 11.1 Fourteen view names §3 does not list

Each was requested alone against the league document and measured against the
944 byte baseline an unrecognized name returns.

| View | Size | Adds beyond baseline |
|---|---|---|
| `mRosterRecommends` | 758 KB | `teams[].roster` with full player records, including `outlooks`, `seasonOutlook`, `rankings`, `lastNewsDate` |
| `kona_playercard` | 291 KB | `players[]` with `ratings`, `keeperValue`, `keeperValueFuture`, `draftAuctionValue`, `transactions` |
| `mPositionalRatingsStats` | 270 KB | `positionAgainstOpponent` |
| `kona_communication_league_index` | 178 KB | `communication` |
| `kona_league_messageboard` | 117 KB | `communication` |
| `kona_communication_topic` | 35 KB | `communication` |
| `kona_draft_detail` | 15 KB | `draftDetail` |
| `kona_playerAvailability` | 14 KB | `players[]` reduced to `{id, onTeamId, status, lineupLocked, rosterLocked, tradeLocked}` and a minimal `player` |
| `kona_history_standings` | 6.0 KB | `draftDetail` |
| `mMatchupScoreLite` | 4.4 KB | `schedule[]`, `draftDetail` |
| `mTopPerformers` | 3.1 KB | `schedule[]`, whose entries carried only `away` and `home` in this state |
| `mProjectedPlayoffMatchups` | 1.9 KB | `schedule[]` where every entry carries a `projected` boolean |
| `mStatCorrections` | 1.1 KB | nothing at league level: 117 bytes over baseline and no new top-level key |

All thirteen returned `200`. A fourteenth, `chat_unreads`, belongs to
`GET lm-api-communication.fantasy.espn.com/apis/v3/communication/lastReadByMember`
rather than to the league document; `docs/research/espn-session-scoped-endpoints.md`
§1 owns that endpoint and does not record the view name.

**`mProjectedPlayoffMatchups` is what the `/football/league/playoffs` page
requests**, alongside `mMatchupScore`, `mScoreboard`, `mSettings`, `mTeam`,
`mNav` and `modular`. **Untested:** every `projected` value read `false` here.
A four team league two weeks into the season has no projected bracket, so a
`true` was never seen and the shape of a projected entry is unknown. **Taken
up on December 6, 2026** in `docs/research/espn-playoff-brackets.md` §1: with
the view beside `mMatchupScore`, a league with decided games gains the first
round as the standings would draw it, each entry `projected: true` with its
`playoffTierType`; alone, the view returns entries holding only
`matchupPeriodId` and `projected`.

**Untested for the rest:** these were measured for size and top-level shape
only. `mRosterRecommends` is named for a recommendation this record did not find
in it; what it returns is a roster read.

### 11.2 Query parameters and filter keys not in §2 or §5

Observed on the requests the first-party pages send.

| Carried as | Name | Observed value and effect |
|---|---|---|
| query parameter | `rosterForTeamId` | `3` on the team page. Scopes the roster the league document returns |
| query parameter | `peek` | `true` on the fantasy home page, alongside a one team schedule filter |
| query parameter | `rand` | An epoch milliseconds value, a cache buster |
| query parameter | `filter` | The same JSON `X-Fantasy-Filter` carries, sent in the URL instead. Observed on the fantasy home page |
| `schedule` filter | `filterCurrentMatchupPeriod` | `{"value":true}`. Sent by fantasycast, league, scoreboard and standings |
| `schedule` filter | `filterTeamIds` | `{"value":[3]}`, with `filterCurrentMatchupPeriod`, to fetch **one matchup** |
| `players` filter | `filterStatsForSourceIds` | `{"value":[0]}` on the standings page |
| `players` filter | `filterStatsForSplitTypeIds` | `{"value":[1]}` on the standings page |
| `transactions` filter | `filterType` | `{"value":["WAIVER","WAIVER_ERROR"]}` on the waiver report page. §5 records that transaction filtering exists and was not exercised; this is it exercised |

**Observed.** `filterType` on `transactions` returned `0` rows while the league
held no waiver transaction and `1` immediately after a claim was filed, so the
filter works and an empty result means no matching record rather than an
unrecognized key. That distinction matters because §5.1 records that an
unrecognized key inside `players` is dropped in silence.

**A sort key that is not recognized reveals itself.** Because a `limit` without
a sort is refused, sending one with a candidate sort distinguishes the two
cases: `sortLastNewsDate` and `sortNewsDate` both answered
`400 FILTER_LIMIT_MISSING_SORT`, so neither is a sort ESPN knows, while
`sortDraftRanks` answered `400 FILTER_MISSING_VALUE` and therefore is one.

### 11.3 Fields §4 does not carry

| Field | View | Authoritative for |
|---|---|---|
| `positionAgainstOpponent.positionalRatings[{positionId}].ratingsByOpponent[{proTeamId}]` | `mPositionalRatings` | `{average, rank}`. The `rank` is the **OPRK** the lineup page shows against each player |
| `player.ownership.percentChange` | `mRoster`, `kona_player_info` | The **+/-** column. §4.3 records `percentOwned` and `percentStarted` beside it and not this one |
| `teams[].playoffClinchType` | `mStandings` | Clinch state, sent both on the team and inside `currentSimulationResults`. See below |
| `teams[].valuesByStat` | `mTeam` | Present, contents not decoded here |
| `teams[].pointsAdjusted`, `…pointsDelta` | `mTeam` | Present, contents not decoded here |
| `teams[].rankFinal` | `mTeam` | Read `0` throughout a season in progress |
| `teams[].record.{overall,division}.{gamesBack,streakType,streakLength}` | `mTeam` | Games behind and the current run of results. See below |
| `player.outlooks.outlooksByWeek[{week}]` | `mRoster`, `kona_player_info`, `mRosterRecommends` | Per-week analyst prose. §4.3 records `seasonOutlook` and not this one. `docs/research/espn-live-game-and-news-surface.md` §5 covers both and their coverage across the pool |

**`positionalRatings`, derived December 5, 2026.** Each `average` is the
defense's fantasy points allowed per game, in the league's own scoring, to
players whose default position is `positionId`, through the last completed
week. AGM Test League 3's 192 ratings were rebuilt to within 0.000001 points
from the league template's weekly results (`statSourceId` 0, read without
credentials as §11.10 describes) and the league's `scoringItems`, and every
`rank` matched except among tied averages. AGM Draft Test 02's, in a league
paying a point per catch, ran 3 to 16 points a game higher at RB, WR and TE the
same week, and ordered the defenses differently for 25 or 26 of the 32 at each,
so a league's ratings are its own.

**`playoffClinchType`, observed October 17, 2026** in the test league, four
teams in two divisions, six weeks into a fourteen-week regular season. It is on
`mStandings` and absent from `mTeam`. All four teams read `PLAYOFFS` while the
playoff field was four teams, which is every team in by construction. A
commissioner write taking the field to three changed all four to `UNKNOWN` on
the next read, with `playoffPct` recomputed beside it, so the value follows a
settings change at once rather than at the nightly run.

ESPN's standings page names the rest of the vocabulary. Its Kona bundle
(`449ae61ae2f5-1.520`, read the same day) maps `TOP_SEED_BYE`, `TOP_SEED`,
`DIVISION_BYE`, `DIVISION`, `PLAYOFFS_BYE`, `PLAYOFFS`, `ELIMINATED`, and `BYE`
to standings markers, labelling `ELIMINATED` "Eliminated From Playoff
Contention". No token says a team can no longer earn a bye.

**`gamesBack` and the streak, observed December 13, 2026** in two test leagues
of four teams, mid-season, one in two divisions. Every record object carried
all three, as the simulation's `modeRecord` does zeroed (§11.17). The overall
`gamesBack` counts from the league's best record whatever the divisions: at
3-10 against a leader at 10-3 it read `7.0` overall and `4.0` in the division,
and a division winner at 8-5 read `2.0`. `streakType` read `WIN` or `LOSS`,
and `NONE` with a `streakLength` of `0` in `modeRecord`.

### 11.4 The notification catalogue

§3 records that `mTeam` carries `members[].notificationSettings` and does not say
what is in it. **Observed**, fifteen entries per member, each
`{id, type, enabled, forId}` where `forId` is the team id:

`TEAM_PLAYER_INJURY`, `TEAM_PLAYER_AVAILABILITY`, `TEAM_PLAYER_NEWS`,
`TEAM_PLAYER_STARTBENCH`, `TEAM_TRADE_OFFER`, `DRAFT`, `TEAM_MATCHUP_SCORE`,
`KEY_PLAY`, `ACHIEVEMENT`, `REDZONE`, `ADD_DROP`, `WEEKLY_RECAP`, `WAIVERS`,
`CELEBRATION_SHARE`, `TEAM_LIVE_ACTIVITY`.

All read `enabled: true` except `TEAM_LIVE_ACTIVITY`. **These are subscription
preferences, not a delivery channel.** `docs/research/espn-live-game-and-news-surface.md`
§6 records that no Kona bundle contains any web-push registration, so nothing in
a browser consumes them.

### 11.5 The activity feed emits ids the client's own table cannot name

§8 records that the bundle carries the whole `messageTypeId` table, 140 entries
spanning 100 to 239. **Observed:** the table is still exactly that, 140 entries
from 100 to 239, and the live feed emits seven ids outside it.

Reading fifty topics from this league, every id present, with the bundle's name
where it has one:

| Id | Name | Id | Name |
|---|---|---|---|
| 103 | `ACQUISITION_SETTINGS_TYPE_CHANGE` | 178 | `TRANSACTION_FREEAGENT_ADD` |
| 105 | `DIVISION_ADD` | 179 | `TRANSACTION_FREEAGENT_DROP` |
| 106 | `DIVISION_MODIFY` | 180 | `TRANSACTION_WAIVER_ADD` |
| 107 | `DIVISION_REMOVE` | 181 | `TRANSACTION_WAIVER_DROP` |
| 111 | `DRAFT_SETTINGS_DATE_CHANGE` | 188 | `TRANSACTION_ROSTER` |
| 119 | `DRAFT_STATUS_DRAFT_COMPLETE` | 219 | `ACQUISITION_SETTINGS_WAIVER_ORDER_RESET_ENABLED` |
| 120 | `DRAFT_STATUS_IN_PROGRESS` | 220 | `ACQUISITION_SETTINGS_WAIVER_ORDER_RESET_DISABLED` |
| 121 | `DRAFT_STATUS_RESET` | 224 | `TRANSACTION_TRADE_ACCEPT_TRADE` |
| 163 | `TEAM_DIVISION_CHANGE` | 230 | `TRANSACTION_TRADE_PROPOSAL_TRADE` |
| 176 | `TRADE_SETTINGS_REVISION_HOURS_CHANGE` | 236 | `TRANSACTION_TRADE_VETO_TRADE` |
| 177 | `TRADE_SETTINGS_VOTES_REQ_CHANGE` | | |

`244`, `266`, `270`, `271`, `272`, `273` and `281` carry 17 messages between
them and appear in no table the client ships.


**Derived.** A reader that decodes this feed from the bundle's table leaves
seventeen of these messages unnamed, and has no way to learn what they are from
anything the client ships.

#### 11.5.1 What the seven are

Read September 24, 2026: every topic type at once, 117 topics, and each unnamed
message placed beside what else happened at the same moment. Six of the seven
are ESPN posting into league chat as `LM`, the league manager account. They
carry no `content`, except one, so the id is the whole message and the client
renders the text itself.

| Id | Topic | Written by | What it is | Evidence |
|---|---|---|---|---|
| `244` | `ACTIVITY_TRANSACTIONS` | `TradeTaskProcessor`, platform `lm-processor` | A trade executing once review ends. One message per player, with `from`, `to` and `targetId` like the other transaction types | Only the one accepted trade that was not vetoed got them, 24 hours after its acceptance, which is the league's review window. The three vetoed trades got none |
| `271` | `CHAT_DIRECT_MESSAGE` | `LM` | The notice to both parties that a trade was offered. The topic's `viewableBy` names the two members | One landed at the second the trade this record's session proposed was filed |
| `272` | `CHAT_ALL_MEMBERS` | `LM` | The announcement to the league that a trade was accepted | Four of four at exactly the instant of a `224` acceptance |
| `273` | `CHAT_ALL_MEMBERS` | `LM` | The waiver results post | Two of two, each 2 to 3 ms after a processed claim's `180` and `181` pair, which `NightlyLeagueUpdateTaskProcessor` writes |
| `270` | `CHAT_ALL_MEMBERS` | `LM` | The weekly recap post, and the one carrying text: "What a matchup! Check out your league's recap in the Fantasy app." | Two Tuesdays, each paired with a `281` at the same millisecond |
| `281` | `CHAT_ALL_MEMBERS` | `LM` | The recap's companion, with no text | Always beside a `270` |
| `266` | `CHAT_ALL_MEMBERS` | `LM` | **Unknown** | Twice. One is the instant the league's chat topic was created; the other lines up with nothing else in the feed |

The meanings are **Derived** from timing, apart from `244`, which the payload
itself ties to a trade. Everything but `244` sits in a chat topic, so reading it
means reading league chat.

**Observed.** A trade proposal filed during this session produced its topic
within one minute, carrying `messageTypeId` 230 once per traded player, which
reproduces §8's note that 230 rather than 184 is what this league emits.

### 11.6 Two refinements to rows that already exist

**The power rankings the league home page renders are `mTeam` fields.** §4.2
records `teams[].draftDayProjectedRank` and `…currentProjectedRank` as ESPN's own
projection of finish. They are also exactly what the league home page's Power
Rankings widget draws: the two ends of each row, with the difference between
them as the trending up or down figure. Nothing else is fetched for it, and no
bundle contains the string `powerRank`.

**`waiverProcessDate` and a pending claim's `processDate` read the same
instant.** §4.3 records `playerPoolEntry.waiverProcessDate` as when an unclaimed
player clears to free agency. Observed here: thirty four players carried
`waiverProcessDate: 2026-09-23T07:00:00.000Z`, and a waiver claim filed against
one of them came back with `processDate: 2026-09-23T07:00:00.000Z`. Whether
these are one nightly run doing both jobs or two descriptions that happen to
coincide is **untested**; nothing here separates them. That claim executed at
`07:27:26Z`, so `processDate` names the scheduled run and not the moment the
claim is decided.

### 11.7 A past week's stored projection can change after kickoff

**Observed.** The 64 players rostered in the test league were read on
September 16, 2026, before week 2 was played, and again on September 25, after
it. For the 58 who played and stayed projected, the stored week 2 projection
moved a median of 0.06 points, against a median gap between projection and
result of 5.03. The moves carried 1.3% of the result's surprise: Jaxon
Smith-Njigba went from 18.46 to 18.49 and scored 42.50. The week 1 projection,
already played on September 16, did not move at all between then and
September 25.

**Observed.** Projections do move before a game. Between the same two reads,
the week 3 projection changed for all 56 players whose game had not been played,
by a median of 0.80. **Untested in September:**
a read at kickoff against one after the game, which would show whether the
value is exactly unchanged across the game itself.

**Correction, December 23, 2026.** The September comparison could not date the
week 2 changes. It cannot establish that the archive preserves kickoff values.

**Observed.** For example, in week 6 C.J. Stroud's projected pass attempts
(stat 0) and touchdowns (4) before the October 18 game and in the recorder's
3:12 PM EDT update after its scheduled 9:30 AM EDT kickoff were, respectively:

```jsonl
{"0":34.73812547,"4":0.986666757}
{"0":33.90337326,"4":1.350701689}
```

**Derived.** In a partial 2026 sample from weeks 4 to 13, compare the last
projection from a read finished by scheduled kickoff with the December PPR
pool's stored weekly source 1 line. Use QB, RB, WR, and TE with actual stat 210,
recorded history before kickoff, a positive projection on either side, and at
least five hours of log after kickoff. Score both stat lines with the same PPR
weights, counting a withdrawal as zero. Of 2,939 player-weeks, 2,452 agreed
rounded to cents, 115 differed by at least 0.10 points, and 10 by at least one
point. All 115 material differences also appeared in the recorder after
kickoff. The first moves of at least 0.10 fell in 11 batches. Mean absolute
error against the result was 4.169 at kickoff and 4.170 in the archive. This
sample differs from the historical accuracy study's population. Include
defensive returns for two-way players when using the PPR template. The
scoring functions in `tools/espn-projection-model/model.py` reproduce the
archived totals within 0.00001. With the same filters applied separately,
14 of 264 kicker lines and 23 of 264 D/ST lines differed by at least 0.10.

**Derived.** A second check over weeks 13 to 15 in the continuing history
overlaps the first check in week 13. Do not add them together. Of 1,006
player-weeks under the same filters, 14 differed by at least 0.10 (zero in
week 13, one in week 14, and 13 in week 15). Five differed by at least a
point. Mean absolute errors were 4.034 at kickoff and 4.030 in the archive.

**Observed.** Before the Chargers' week 15 game, the recorder saw Tre' Harris
listed OUT on December 17 at 6:55 PM EST. At the scheduled 8:15 PM EST kickoff
his projection still carried 4.90 targets and 7.14 PPR points. His line was
withdrawn on December 18 at 7:37 AM EST. His actual line was empty, so this
comparison of players with stat 210 omits him.

**Derived.** In that same Friday batch the team's projected targets stayed at
30.611. Derius Davis went from 0.61 targets to 2.45 and from 1.19 PPR points
to 4.06. KeAndre Lambert-Smith went from 1.22 targets to 3.06. Four teammates
each gained about 0.31. Their gains account for Harris's targets to rounding.
The following week's projections for these receivers did not move in that
read. This is consistent with a delayed update for an absence already known
at kickoff.

**Derived.** Several inputs moved. In the same October 18 batch, Seattle's
projected pass attempts went from 30.076 to 31.832. Jaxon Smith-Njigba kept
33% of the team's projected targets, going from 9.391 to 9.940. On November 8
at 3:31 PM EST, Kevin Coleman Jr.'s projected targets went from 2.046 to 2.558,
8% to 10% of a team total that moved from 25.580 to 25.583. Both games had
started. See the update steps in `espn-projection-model.md` §4.

**Inferred.** The timing is consistent with batch recalculation reaching games
already under way or finished. A common multiplier alone cannot explain a
changed target share. Which inputs incorporated game results, and how often
this affected other seasons, remain untested. See #914.

**Observed.** Last season's weekly projections are still served: the
league-independent read `…/seasons/2025/segments/0/leaguedefaults/3` with
`view=kona_player_info` returns both the projection and the result for every
week. Those lines carry no `appliedTotalCeiling` and no `variance`.

### 11.8 Live matchup totals and the projection's spread

**Observed**, September 25, 2026. While a period is being played, `mMatchupScore`
carries `totalPointsLive`, `totalProjectedPointsLive` and `winProbability` on
each side and leaves `totalPoints` at zero until the period is scored: after the
Thursday game one test-league side read `totalPoints` 0.0 and `totalPointsLive`
63.7. §4.8's view table lists the fields; this is what they hold mid-period.

**Observed.** The projected stat line on `mMatchupScore` and `mRoster` carries
`appliedTotalCeiling` and a per-stat `variance` map, which `kona_player_info`
does not. For 43 of 59 rostered players the ceiling was exactly 1.7 times the
projection; the other 16 sat between 1.52 and 1.70 times and are not a fixed
multiple of the spread their `variance` implies. How ESPN derives it is not
recoverable from the payload.

**Observed**, September 26, 2026, after the Thursday game. `mRoster` and
`kona_player_info` both carry the week's actual line for each player whose game
had been played (`statSourceId` 0, `statSplitTypeId` 1, `scoringPeriodId` 3,
`id` `01` and the NFL game id, `externalId` the game id), and none for a player
whose game had not kicked off: 3 of the league's 64 rostered players had one.
It is the same line `filterStatsForTopScoringPeriodIds` returns as the newest
recent result, whichever `scoringPeriodId` the query names (2 and 4 were read
beside 3), and the 2026 season actual already counted it. The side reading
`totalProjectedPointsLive` 144.08 had a pregame `totalProjectedPoints` of
115.31, and two starters who had played, projected 19.54 and 15.39 and scoring
35.3 and 28.4: 115.31 - 19.54 - 15.39 + 35.3 + 28.4 = 144.08. How the line
behaves while a game is in progress was **taken up on September 27, 2026**,
below.

**Observed**, September 27, 2026, from 2:36 to 4:13 PM EDT, across the 1:00 PM
games' second halves and the 4:05 PM kickoffs. The test league was read every
two minutes, 50 times: `mRoster`, `mMatchupScore` and `mStatus` in one request,
then `kona_player_info` naming every rostered player. Each read sat beside the
games feed of `espn-live-game-and-news-surface.md` §2, read the same second,
and a subscription to the football FastCast topic (§1.4.1 there).

- **The weekly actual line exists from the moment a player's game starts.**
  Every rostered player whose game was in progress carried one, including
  players with no statistic yet, at `appliedTotal` 0.0. The read at 4:05:36 PM
  carried a 0.0 line for the four players in San Francisco at Arizona, which
  FastCast had marked in progress at 4:05:33, and none for the two in Tampa
  Bay at Minnesota, which it marked in progress at 4:06:01. The line follows
  the actual start, not the scheduled one.
- **`mRoster` and `kona_player_info` agree.** All 1,828 readings carrying a
  weekly actual carried the same `appliedTotal` in both.
- **The league reads are not behind the game.** A play's statistics reached
  FastCast with its text or up to about ten seconds after it, and every league
  read carried the patches pushed before it, occasionally a second or two ahead
  of FastCast: Justin Jefferson's catch, patched at 4:11:31 PM, read 5.2 at
  4:11:39. Against the games feed read the same second, the league agreed on
  1,532 player readings and differed on 152, and in 150 of those the feed held a
  value the league had shown at an earlier read. The feed is what lags, by
  about one read.
- **`totalPointsLive` is the sum of the starters' weekly actuals,** on 200 of
  200 side readings to the cent. A D/ST counts at its full live figure.
- **`totalProjectedPointsLive` prorates as the FastCast page does**: each
  starter's live points plus the fraction of his game left, from
  `percentComplete`, times his pregame projection, with a D/ST's live points
  scaled by the fraction of its game played and nothing left for a player
  marked `OUT`. With FastCast's `percentComplete` for each game, the first
  capture matched within 0.05 on 177 of 196 side readings through 4:12 PM, and
  on 58 without the D/ST scaling. A second capture from 6:29 to 7:57 PM read
  the league every 30 seconds beside a FastCast client holding the topic's
  whole document: over 708 side readings the recomputation matched within 0.05
  on 689 and within 0.28 on all, the misses being a game clock that moved
  between ESPN's computation and the read. No D/ST started in a game live
  during that window, so it tests the rest of the rule and not the scaling.
- **A player ruled out during his game drops out of the projection at the
  ruling, not at the injury.** De'Von Achane was hurt on a first-quarter carry
  at 1:12 PM with 1.7 points, and Miami ruled him out at about 2:52. Until the
  2:54:59 read his share of the projection was 1.7 plus 19.42 times the
  fraction of his game left, 9.85 at 2:50:57, and from that read to his game's
  end it was 1.70 on 28 of 33 reads and within 0.35 on the rest: the team's
  `totalProjectedPointsLive` fell from 108.00 to 98.77 with its live points
  unchanged at 48.1. Breece Hall's share dropped the same way at the 3:31 read.
  Justin Jefferson was ruled out between the captures, and throughout the
  second his share was his points alone; without the rule its recomputation
  missed by up to 5.6.
- **`injuryStatus` follows the game.** Achane went `QUESTIONABLE` to `OUT` and
  Hall `ACTIVE` to `OUT` at their rulings, and both moved to `QUESTIONABLE`,
  next week's status, at the 4:11 PM read once their games had ended. Zay
  Flowers and Brock Bowers went `QUESTIONABLE` to `ACTIVE` between 2:59 and
  3:03 PM for 4:25 PM kickoffs, within minutes of the 90-minute inactives
  deadline. Each change reached this read before FastCast's `injury.status`,
  by at least 2 minutes for Achane and 11 for Hall; two-minute reads make those
  lower bounds.
- **In this sample the pregame projection held steady.** No rostered player's
  weekly projection changed across the 50 reads while his game was in progress
  or after it ended.
- **`lineupLocked` and `rosterLocked` turn `true` before the actual kickoff
  and stay `true` after the game.** The two Tampa Bay at Minnesota players read
  `true` at 4:05:36, 25 seconds before their game started, and at 4:03:35 both
  flags read `false` on every player whose game had not started. The two-minute
  reads place the flip between those two reads, consistent with the scheduled
  kickoff rather than the actual one. `tradeLocked` read `false` throughout,
  and so did `teams[].isTransactionLocked` on `mTeam`, read once at 4:15 PM.
- **`statsOfficial` is still absent from every stat record,** in progress and
  final alike. The game-level field on `proTeamSchedules_wl` (§4.5) moves: at
  4:15 PM it read `true` on every week 1 and week 2 game and on Thursday's,
  and `false` on the seven games that had finished that afternoon.

### 11.9 What each transaction view shows, a lapse, and the waiver hour

**Observed**, September 26, 2026, reading as team 3.

**`mTransactions2` answers for one scoring period.** With no `scoringPeriodId`
it returned the current period's 2 records; with `scoringPeriodId=1` it
returned 83, the draft among them. A list of periods returned the first period
alone, and a `filterScoringPeriodIds` filter was ignored, so reading several
weeks takes one request per week.

**The activity feed shows another team's trade from acceptance onwards.** The
trade between teams 1 and 4 in August reads in team 3's feed as its acceptances
(`224`), veto votes (`236`) and execution (`244`), and never as an offer
(`230`), though the feed reached back to August 2. Team 3's own declines and
withdrawals, several of each, produced no feed message at all.

**A lapsed offer leaves a record.** Team 3's offer of September 19, with
`expirationDate` 21:18:48 UTC on September 21, gained a `TRADE_PROPOSAL`
`CANCELED` mirror with `executionType: CANCEL` and the offer's id as
`relatedTransactionId`, written at 21:19:39 UTC by `TradeTaskProcessor`, which
stands where a member's SWID goes. That is the shape a withdrawal takes except
for the author: §7.3.1's withdrawal carries the owner's SWID. The expiry task
was due at 21:18:00, the expiry truncated to the minute as
`docs/research/espn-scheduling-inputs.md` §5 records, and completed 99.5 s
later rather than within the 0.2 to 1.7 s seen there.

**A claim under Standard waivers is scheduled for the nightly task.** A claim
filed on Saturday September 26 came back with `processDate` Wednesday September
30 03:00 Eastern, the `waiverProcessDate` every player then on waivers carried,
while `waiverProcessHour` read `11`. No task was scheduled at 11:00 and
`waiverNextExecutionDate` did not move. The claim was cancelled. Switching the
league to `WAIVERS_CONTINUOUS` to see the hour act was refused with
`AUTH_NOT_LEAGUE_MANAGER`, since this account is not the league's manager.

**`waiverProcessStatus` holds the latest run that processed a claim, not a
history.** After nightly runs on September 24, 25 and 26 that processed nothing,
it held only the September 23 run, `{"2026-09-23T07:27:26.924+00:00": 1}`. The
August 19 entry §4.1 recorded, also a run that processed a claim, was gone.

### 11.10 Past seasons back to 2018, and the season projection in season

**Observed**, September 29, 2026, without credentials. The league template
serves every past season from 2018 whole. `GET
…/seasons/{season}/segments/0/leaguedefaults/3?view=kona_player_info` with
`X-Fantasy-Filter:
{"players":{"filterStatus":{"value":["FREEAGENT","WAIVERS","ONTEAM"]}}}` and no
`limit` returned 1,044 to 1,136 players for each season from 2018 to 2025, 11
to 12 MB decoded, each carrying every weekly projection and result of that
season. 2010 to 2017 answered `404`.

**Observed.** Three seasons depart from the scheme §4.4 describes.

- **2018.** A weekly projection's `externalId` is an NFL game id rather than
  `f"{season}{period}"`, and it names a game of the club the player ended the
  season with: Amari Cooper's week 1 to 6 projections name games other than
  the Oakland games his results carry. 1,462 projection records carry
  `statSplitTypeId` 1 with `scoringPeriodId` 0. No weekly line carries stat
  210, which appears only on season-level records. Every rostered player whose
  club played has a weekly actual line, and one who recorded nothing carries
  his club's result alone, 155 for a win, 156 for a loss and 157 for a tie:

  ```json
  {"appliedTotal": 0.0, "externalId": "401030691", "id": "01401030691",
   "proTeamId": 29, "scoringPeriodId": 2, "seasonId": 2018, "statSourceId": 0,
   "statSplitTypeId": 1, "stats": {"156": 1.0}}
  ```

  So §4.4's discriminator, measured on later seasons, fails for 2018: a
  populated component map there is not an appearance.

  **Derived**, October 3, 2026, from the same read: the season projection
  record keeps its preseason total, but its stat 210 is the number of games the
  player actually played, not the number ESPN projected. It is a whole number
  for all 490 players with a record, and equals the player's appearances for
  54.3% of them, against 0 to 7.2% in 2019 to 2024 and 18.5% in 2025, whose
  counts behave as projections. Its `appliedAverage`, the total over that
  count, therefore uses the outcome. Jimmy Garoppolo's, with its 52 components
  left out, beside his actual record; both carry stat 210 of 3.0:

  ```json
  {"appliedAverage": 87.27423576599999, "appliedTotal": 261.8227073,
   "externalId": "2018", "id": "102018", "proTeamId": 0, "scoringPeriodId": 0,
   "seasonId": 2018, "statSourceId": 1, "statSplitTypeId": 0}
  {"appliedAverage": 16.006666666666664, "appliedTotal": 48.02,
   "externalId": "2018", "id": "002018", "proTeamId": 0, "scoringPeriodId": 0,
   "seasonId": 2018, "statSourceId": 0, "statSplitTypeId": 0}
  ```

  A 2018 preseason per-game rate is best approximated by the total over the
  16-game schedule, which ignores games ESPN expected him to miss.
- **2021, weeks 1 to 14.** The line for an appearance with no statistic, which
  carries stat 210 beside the club's result and nothing else, almost never
  appears: 0 to 15 a week, against 71 to 78 in weeks 15 to 18 and 51 to 86 in
  every week of 2022.
- **2023.** Week 1's weekly projections and the season projection records were
  overwritten with a placeholder that holds stat 210 alone and scores zero: 454
  of the 545 week 1 projection lines with components, and 482 of 612 season
  records. This is Tyreek Hill's, in a week he scored 44.5:

  ```json
  {"appliedTotal": 0.0, "externalId": "20231", "id": "1120231", "proTeamId": 0,
   "scoringPeriodId": 1, "seasonId": 2023, "statSourceId": 1,
   "statSplitTypeId": 1, "stats": {"210": 0.882352941}}
  ```

**Observed.** A completed season's season projection record carries the
preseason figure. A player lost for the season in its first weeks keeps a full
one: Saquon Barkley's 2020 record reads 288.62, and he scored 15.40.

**Derived**, from reads of September 5 to October 2, 2026: when it is
updating, the record is the sum of the player's weekly projection records over
the weeks still to come. It was not updating from about September 13 to at
least September 20 (below). The reads behind this all carry it beside weekly
projections:

- the test league on September 5 after the draft, on September 15 at 11:12 PM
  EDT with every week for its 64 rostered players (03:12 UTC on the 16th, the
  read §11.7 dates September 16), and in local runs on September 8 and from
  September 19 to October 2;
- the owner's league, through the deployed host's observation record: about
  660 reads from September 5 to 27, in a copy taken off the host on
  September 28;
- the template, with every weekly projection, at 9:12 PM on September 28 for
  its 300 most-owned players, and for the whole pool at 7:04 PM on September 29,
  1:48 AM on September 30 and 12:09 AM on October 2;
- the deployed agent's own tool results, where `season_projected_points` is
  this record's `appliedTotal`.

Wherever two of them read the same player at the same time they served the same
figure. The owner's projection recorder, polling every five minutes from
September 27, read weekly projections and the rest-of-season record but not
this one.

Jahmyr Gibbs's, read from the template on September 29 with its 45 stat
components left out:

```json
{"appliedAverage": 26.122354579285712, "appliedTotal": 365.71296411,
 "externalId": "2026", "id": "102026", "proTeamId": 0, "scoringPeriodId": 0,
 "seasonId": 2026, "statSourceId": 1, "statSplitTypeId": 0}
```

Its `appliedTotal` for six players, beside their weekly projections summed as
read on September 29:

| Player | Sep 5 | Sep 15, 11:12 PM | Sep 29 | Sep 30 | Weeks 4 to 18 | Weeks 1 to 18 |
| --- | --- | --- | --- | --- | --- | --- |
| Jahmyr Gibbs | 365.67 | 372.20 | 365.71 | 365.71 | 365.71 | 437.64 |
| Josh Allen | 370.55 | 379.70 | 316.05 | 316.05 | 316.05 | 381.58 |
| Ja'Marr Chase | 336.95 | 337.32 | 286.88 | 286.88 | 286.88 | 344.78 |
| CeeDee Lamb | 293.63 | 294.53 | 243.81 | 243.81 | 243.81 | 296.37 |
| A.J. Brown | 249.71 | 176.00 | 140.15 | not read | 140.15 | 154.33 |
| Broncos D/ST | 130.78 | 130.67 | 92.74 | 92.74 | 88.49 | 104.46 |

**Derived: how it is built.**

- Every counting component of a non-defence record, and its total, is the sum
  over the weekly records in the window. Threshold, ratio and per-game
  components are recomputed from those sums rather than summed. The totals agree
  within half a point for every such player with components: 253 of 253 on
  September 28, 422 of 422 on September 29 and on September 30, and 433 of 433
  on October 2. On September 29 only 19 of the 422
  also fit the weeks 1 to 18 sum.
- Stat `210` is the sum of the weekly records' `210`, except for the four
  quarterbacks below. A weekly record carries 1 for a week ESPN expects the
  player to play, 0.5 for one it treats as uncertain, and none for one it
  expects him to miss through injury, suspension or a bye. A missed week is a
  record with `appliedTotal` 0.0 and no components, which is what A.J. Brown's
  weeks 2 to 7 are on September 29, as they were on September 15.
  `appliedAverage` is `appliedTotal` over stat `210` rounded down, at every read.
- A week at 0.5 keeps its full projected points: against the nearest full
  projection of the same player-week, the median ratio is 1.000 over 139 pairs.
  It lowers the game count and so raises the average, not the total.
- **Observed: by the last read before a game, the projection follows the
  designation.** A designation is about a player's next game and stays until
  the club's next injury report, so early in a week it still describes the game
  just played. Taking each player's last read before each kickoff in the
  deployed host's pool reads from September 5 to October 3, a median of 33 hours
  before it: injured reserve had no projection in 126 of 126, suspension in 3 of
  3, `OUT` in 97 of 108 and `DOUBTFUL` in 9 of 11, while `QUESTIONABLE` kept a
  projection in 47 of 61. Every excluded player still projected was a depth
  player under 5 points, and none of those whose game is played took the field;
  six were read in the 15 minutes before week 1 kickoffs. A questionable player
  keeps his full points. The host reads only when the agent does, so a status
  that changed after the last read is missed; the projection recorder's status
  log, from October 3, read every five minutes, as an installation's history
  now does.
- A week already played stays in at its projection, not its result, until the
  window moves past it.
- Before the season the record is the projection guide's line: on September 9
  it equals the guide's September 9 edition for 432 of 434 players, and Cooper
  Rush and Carson Beck differ only in carrying 4 games where the guide has 2.
  Players expected to miss games already counted fewer: Zach Charbonnet 11 and
  Josh Jacobs 11 on September 5.
- **Inferred:** that the preseason record is the weekly sum over the whole
  season too. No read before September 15 held every weekly projection; the
  support is the game counts, which follow the weeks projected, and the next
  point.
- Before September 13 a change moved the total by the changed week's projection,
  not by the per-game average. Brock Bowers's fell 15.594 on September 9 when his
  week 1 projection of 15.599 went to zero. In 19 of 20 such changes a weekly
  sum fits better, with a median error of 0.023 points against 1.41 for a
  per-game rate times games.

**Observed: it stopped updating for a week.** For players with live
projections it stopped changing during week 1's Sunday games: one roster read
through that day puts the last change between 12:30 and 6:55 PM EDT on
September 13. Every value read from then until 3:39 PM on Sunday September 20
held, across 576 players; the only changes were five records going to zero for
released or injured-reserve players. The test league's read at 11:12 PM on
September 15 was this frozen record, identical for all 64 players in every
component to the owner's league. That is why it still counted week 1 and
matched almost no sum of that night's weekly projections. ESPN had re-projected
every player's week 2 between 10:43 and 11:12 PM, no later week was read before
then, and by 11:43 PM the rest-of-season record, which sums the weeks after
week 1, had moved too. Bowers's frozen 16 games
counted week 2 in full, though week 2 later went to questionable and then to
zero.

Two kickers pin what was frozen, because their weekly projections vary by
opponent and a per-game rate would not reproduce them. Harrison Butker's and
Brandon Aubrey's frozen totals equal their week 1 projection plus the
rest-of-season record read at 12:06 PM on September 14, which counted the 16
games of weeks 2 to 18, within 0.0001 in the total and every component.

**Observed: the rest-of-season record carried the weeks still to come
meanwhile.** `statSplitTypeId` 2 first appears between 7:48 PM on September 13
and noon on September 14, counting 16 games, weeks 2 to 18. Read at 11:43 PM
on September 15, it equalled that night's weekly projections summed
over weeks 2 to 18 for 59 of 59 non-defence players, with a median difference of
0.00. It then stopped updating between 12:48 and 3:39 PM on Sunday September 20
and has not changed since, through October 2, except to go to zero where a
player's projections were withdrawn. On September 30 it read 386.30 for Gibbs
and 362.01 for Josh Allen, against season records of 365.71 and 316.05. On
completed seasons it is a one-game total: its `appliedTotal` over its
`appliedAverage` has a median of 1.0 in 2019, 2022 and 2025. The projection
recorder's period 0 is this record.

**Observed: the season record resumed by September 22.** The first read after
the gap, at 3:06 PM EDT on Tuesday September 22, counted 15 games, weeks 3 to
18 by the count. Nothing read either record between 3:39 PM on Sunday September
20 and then, so whether it ever held weeks 2 to 18 is unobserved. Since then it
has changed through the week, during games included.

**Observed: the window moves by scoring period, not by game, and not at the
league's turnover.** Players whose week 3 game was over kept week 3 in the
total. Week 3 left between 7:57 PM on Sunday September 27, the last read
counting 15 games, and 8:05 PM on Monday September 28, when the deployed agent's
reads of 87 players all equalled the next read's figures, its 74 non-defence
players at the weeks 4 to 18 sum, seven of them in the Monday game, which kicked
off ten minutes later. That is before the league's Tuesday 3:00 AM
turnover, and the nightly run that morning moved nothing. At 12:09 AM on
Friday October 2, after Thursday's week 4 game, every non-defence player still
counted week 4. Only that one move is timed, so the day it happens is not
established.

**Derived: defences.** A defence's counting statistics are the sum of its weekly
records over the window, leaving out its bye week, in which ESPN still projects
it (§4.4). Its points-allowed and yards-allowed statistics are not weekly sums
but a projection over the same stretch of games, so its total never equals the
weekly sum without its bye week: on September 29 the two differed by a median
of 8.2 points either way, from 12.2 under to 18.9 over, varying by team. The
table's Broncos figure for weeks 4 to 18, 88.49, includes their bye week; the
sum without it is 81.07. Its stat `210` stays at 17, so its `appliedAverage` is
the total over 17.

**Observed: doubled game counts for four quarterbacks.** In every read from
September 28 that carries their weekly projections, Marcus Mariota, Tyson
Bagent, Jalon Daniels and Case Keenum carry a stat `210` twice their weekly sum
while the total equals it, which halves their average. Earlier reads holding
only the current week show the same doubling. Why is not established.

**Untested:** whether a record updating normally would have dropped week 1 on
its own after week 1; whether the preseason record equals a weeks 1 to 18 sum,
since no read before September 15 held every weekly projection; and when a
completed season's record goes back to the preseason figure Barkley's shows.

### 11.11 A finished week read for every player

**Observed**, October 4, 2026, around noon Eastern, with week 4's Thursday game
and morning game played and `scoringPeriodId` 4 current. `kona_player_info` at
`scoringPeriodId` 3, `filterStatus` `["FREEAGENT","WAIVERS","ONTEAM"]` and no
`limit` returned 1,050 players, about 6.2 MB decoded with
`filterStatsForTopScoringPeriodIds` at 2, rising to 6.7 MB at 4.

**Observed.** `filterStatsForTopScoringPeriodIds` counts back from the latest
week each player has a result in, not from the `scoringPeriodId` asked for. At
a value of 1, 370 players carried both a week 3 projection and a week 3 result;
at 2, 426 did, and 3 and 4 added none. The 56 missing at 1 had already played
in week 4.

**Observed.** `onTeamId` is the team holding a player now whatever
`scoringPeriodId` is asked for: reads at periods 1, 3 and 4 agreed for every
player. `status` does not. The same 901 unrostered players read `WAIVERS` at
periods 1 and 3 and `FREEAGENT` at period 4, so only a read at the current
period says whether an unrostered player is on waivers.

### 11.12 How the feed files a move

**Observed**, October 13, 2026, reading fifty `ACTIVITY_TRANSACTIONS` topics as
team 4.

**Each move is a topic of its own.** A free-agent pickup is one topic holding
its `178` and `179`, a trade's execution one topic holding a `244` per player,
and an offer, an acceptance and a veto vote on the same trade each a separate
topic.

**A drop names the dropping team in `to`.** `178` and `179` both carry the
acting team in `to` and no `from`, so the drop's `to` is the team the player
left. A waiver claim's `180` carries `from` `0`, and its `181` matches `179`.

**`244` carries both ends.** Each message has `from`, `to` and `targetId` for one
player. Four of the six trades read were written by `TradeTaskProcessor`; the
other two carry a member's SWID as their author.

### 11.13 What a veto, a decline and a withdrawal leave behind

**Observed**, October 13, 2026, driving trades between teams 4 and 1 with
`revisionHours: 24` and `vetoVotesRequired: 1`, and reading as team 3, party to
none of them, and as team 4.

**A veto leaves a team outside the trade only a vote.** While the trade was
under review, team 3's pending view carried it as a `TRADE_ACCEPT` with
`processDate` the review end, and its history carried nothing of the trade. Team
1's veto, the one vote required, emptied team 3's pending view at once. Team 3's
history still carried nothing, and its feed held the acceptance (`224`) and the
vote (`236`) and no message saying the trade had ended. Team 4's history gained
the `TRADE_ACCEPT` / `CANCELED` mirror §7.5 records, with the voter's SWID as
its author; the `TRADE_VETO` record itself was not in it.

**A vote short of the threshold writes nothing to the feed.** With
`vetoVotesRequired` raised to 2 and a trade between teams 3 and 1 under review,
team 3's vote put `"3": "VETOED"` in the tally team 4 and team 3 both read, and
no `236`. Team 1's vote, the second, ended the trade and wrote one `236` topic
with team 1's SWID as its author. So `236` marks the veto rather than each vote,
and a vote that does not decide the trade is in the pending view's tally and
nowhere else.

**A decline and a withdrawal, as the owner reads them.** Team 1 declining team
4's offer put two records in team 4's history: a `TRADE_DECLINE` / `EXECUTED`
with team 1 as its team and no items, and a `TRADE_PROPOSAL` / `CANCELED` copy
of the offer with team 4 as its team and team 1's SWID as its author. Team 1
withdrawing its own offer to team 4 put one: the `CANCELED` copy, with team 1 as
its team and its author. An offer to team 4 sat in team 4's pending view until
withdrawn. Neither ending reached the feed.

**One feed read carries both topic types.** A `filterType` of
`["ACTIVITY_TRANSACTIONS", "ACTIVITY_SETTINGS"]` returned both, interleaved by
date. A settings message carries the new value in `to` and, where ESPN gives
one, the old in `from`, in the setting's own encoding: hours for `176`, a vote
count for `177`, an epoch instant for `111`, and for `163` a team abbreviation and a division.

### 11.14 When a played game reaches the weeks after it

**Method:** the standalone projection recorder's log. The recorder read the whole
pool from `leaguedefaults/3` every five minutes and kept each change to a weekly
projection, its points and its stat components, from September 27 to October
13, 2026, covering the games of weeks 3 to 5. Each
game's final whistle is the wall clock of its last play in the ESPN Site API's
game summary. A game counts as absorbed once its players' projected shares of
their team's targets and carries for the next two weeks move in line with the
shares they actually saw. [tools/projection-history/backtest.py](https://github.com/mmmfrieddough/artificial-general-manager/blob/f26d6a1b33b45cb51e4a90c7a4fb7c1059c8b269/tools/projection-history/backtest.py)
replays it.
Times are Eastern.

**Observed.** ESPN takes a played game into later weeks' projections in a few
batches, not as each game ends:

| Batch | Week 3 | Week 4 | Week 5 | Took in |
| --- | --- | --- | --- | --- |
| Sunday afternoon | none seen | 3:13 PM | 3:28 PM | the Thursday game and the morning game |
| Sunday night | 10:38 PM | 11:17 PM | 11:06 PM | every game then over |
| Next day | Mon 1:46 PM | Mon 12:58 PM | Mon 11:47 and 11:52 AM | the Sunday-night game, and kickers |
| Following morning | Tue 12:40 PM | Tue 9:32 AM | Tue 9:37 AM | the Monday-night game |

**Observed.** Each batch took in every game already over when it ran, and none
still in play: in finish order, the absorbed games were always the earliest.
The soonest ESPN absorbed a game was 2.2 hours after its final whistle. From a
whistle until its batch, a game's players' projected shares barely moved.

**Observed.** A kicker's projection moved in the next day's pass in weeks 4 and
5: the Sunday-night batch moved 4 of 28 and 1 of 26 kickers whose games were
over, and the next day's pass moved all of them, in line with each kicker's own
result. In week 3 the Sunday-night batch moved 22 of 28, in line with their
teams' offensive results, and the next day's pass moved them again.

**Observed.** The current scoring period rolled over at about 3:00 AM on each
Tuesday, so for the hours until the Monday-night game was absorbed, the new
current week's projections for that game's players predated it.

### 11.15 How far a played game moves the weeks after it

Superseded as a description of how ESPN updates after a game by
`docs/research/espn-projection-model.md` §4, which recovers the steps these
shares summarize.

**Method:** the same log as §11.14, weeks 3 to 5, 913 quarterbacks, running
backs, receivers and tight ends with a projection for the following week. Each
player's following-week projection was read on the first poll after his game's
final whistle and again fourteen hours after the week's last game, once every
batch had landed, and each projected stat's move was set against how far his
result for that stat beat or missed its projection.
[tools/projection-history/fit_update_rates.py](https://github.com/mmmfrieddough/artificial-general-manager/blob/f26d6a1b33b45cb51e4a90c7a4fb7c1059c8b269/tools/projection-history/fit_update_rates.py)
fits the shares, and each was
also tested on a week held out of its fit.

**Observed.** ESPN's projected points for a week are exactly its projected
stats scored by the league template's rules, to the hundredth, at every
position.

**Observed.** ESPN moved each projected stat by a steady share of its surprise,
the same in every week after the game, and the share depends on the stat far
more than on the week:

| Position | Carries | Targets | Receptions | Yards | Touchdowns |
| --- | --- | --- | --- | --- | --- |
| RB | 0.26 | 0.19 | 0.17 | 0.11 rushing, 0.12 receiving | 0.02 to 0.07 |
| WR | 0.18 | 0.16 | 0.14 | 0.10 | 0.02 to 0.04 |
| TE | 0.19 | 0.18 | 0.16 | 0.12 receiving | 0.04 to 0.05 |
| QB | 0.10 | | | 0.05 passing, 0.08 rushing | 0.07 to 0.08 |

A quarterback's pass attempts, completions and interceptions moved about 0.07
to 0.08. In points, the next week moved about 0.1 of the points surprise at
every position from quarterback to tight end, 0.07 for kickers and 0.02 for
defences, and the season projection about 1.3 with 13 or 14 weeks left: the
same 0.1 for each week still to come.

**Observed.** On weeks held out, applying those shares and scoring the moves
cut the typical miss on next week's points from 0.57 to 0.45, and from 1.37
to 0.65 for players who beat or missed their projection by ten points or more.
Every stat informed by every other did no better held out (0.41 overall, 0.74
on the large surprises), and adding the team's offence and the next opponent's
defence changed nothing. Kickers' and defences' own stats left their misses
where no adjustment left them.

**Observed.** What an estimate from the result leaves is mostly news taken in
by the same batches. Moving next week's points by a tenth of the points
surprise, the root-mean-square miss was 0.97 where neither the player nor a
teammate changed injury status between the two reads, 1.8 where the player's
own status changed, and 1.5 where a teammate's did.

### 11.16 The client's table now, a drop with no add, and another team's trade

**Observed**, October 14 to 17, 2026, reading the test league as team 4 and as
team 3, and the web client's bundle served on October 17.

**The client's `messageTypeId` table has grown.** It carries 152 entries: every
id from 100 to 247, and 252, 284, 286 and 290, where §8 and §11.5 recorded 140
from 100 to 239. It now names `244` `TRANSACTION_TRADE_PROCESSED_TRADE`. Among
the new entries are a league manager's veto (`240` to `243`), the drop a trade
forces at each of its stages (`225`, `228`, `231`, `234`, `237`, `245`), budget
traded (`284`, `286`, `290`) and `252` `TRANSACTION_LIKELY_TO_TRADE`. None of
those has been seen in the feed. The chat ids §11.5.1 decodes, `266` and `270`
to `281`, are in no table still. The feed also emitted five settings ids that
are in the table and were not named here before: `104`
`ACQUISITION_SETTINGS_WAIVER_HOURS_CHANGE`, `131`
`ROSTER_SETTINGS_LINEUP_LOCKTIME_CHANGE`, `132`
`ROSTER_SETTINGS_LOCKTIME_CHANGE`, `166` `TEAM_OWNER_JOIN` and `218`
`SCHEDULE_SETTINGS_PLAYOFF_SEEDING_RULE_CHANGE`.

**A drop with no add is `239`, `TRANSACTION_ROSTER_DROP`.** It carries the
dropped player in `targetId`, the team in `for`, the lineup slot the player
left in `from` and `-1` in `to`. The eleven in fourteen days matched, to the
second, the eleven `ROSTER` records in the history whose only item is a `DROP`.
`179` appeared only beside a `178`.

**A lineup change reaches the feed as `188`,** one message per player moved,
the team in `for` and lineup slot ids in `from` and `to`. §8 had not observed
it.

**A league manager's uphold writes `244` at once,** authored by the manager's
SWID and carrying `isAlternateFormat: true`. A review that ends writes it as
`TradeTaskProcessor`.

**A waiver run leaves one record per claim it processed, and only the granted
ones reach the feed.** The run of October 14 at 07:41 UTC wrote each with
execution type `PROCESS` and the run's processed time: `EXECUTED` where the
claim was granted, `FAILED_INVALIDPLAYERSOURCE` where another team won the
player. The run of October 15 also wrote a `FAILED_PLAYERALREADYDROPPED` for a
team's claim whose drop a claim of its own granted earlier in the run had
already made. Every team's processed claims were visible to team 4, the failed
ones included. The feed held a `180` and `181` pair for each granted claim and
nothing for a failed one.

**What a member's history shows of a trade it is not party to follows one
rule.** Every member reads the records that carry no items, whoever filed them:
an acceptance (a `TRADE_ACCEPT` with no status), a decline (`TRADE_DECLINE`),
and each veto vote (a `TRADE_VETO` per vote, the voter as its team, stamped
when it was cast). Every member also reads the `CANCELED` copy a proposer's
withdrawal writes, items and all. Only the two parties read the offer itself,
the copy a decline writes, and the `TRADE_ACCEPT` / `CANCELED` copy that marks
a veto. Every record a party cannot see names the offer by an id the history
never returns to anyone else.

Read on October 17 across every trade of weeks 5 and 6 as teams 4, 3 and 1, the
split held for trades between teams 1 and 4 and between 1 and 3. It held again
for three trades staged that day between teams 3 and 4, neither of them the
league manager's, read as team 1: a withdrawn offer showed team 1 its copy with
both players, a declined one only the decline, and an accepted one vetoed by a
single vote only the acceptance and the vote. That differs from §11.13, where
team 3's history held nothing of a trade under review between teams 4 and 1.

**The feed's `224` is stamped 32 to 41 ms after the acceptance record,** across
the five acceptances compared, which is what ties a trade's feed messages to
the records of a trade whose players the history does not give. A `230` trails
its offer record by a similar margin.

### 11.17 ESPN's season simulation, and the clinch tokens in play

**Observed**, December 2, 2026, during week 13 of a fourteen-week regular
season, in the six test leagues `AGM Test League 1` to `6` (leagues
`2078126874`, `284568511`, `1218995542`, `490040603`, `1861307530`,
`2074324012`), read as the commissioner with `view=mStandings&view=mSettings&view=mStatus&view=mTeam`
and again with `view=allon`. Four leagues have four teams, one has ten and one
twelve; playoff fields are three, four, four, six, four and six. An earlier
`allon` read of October 2, 2026, kept locally under
`captures/season-record-2026/`, showed the same shape in a four-team league.
Times are Eastern.

**ESPN simulates the rest of the season, playoffs included, and serves the
whole result only on `allon`.** `allon` carries a top-level
`scheduleSimulations` with `currentResults` and `draftDayResults`, each one
simulation run:

```json
{"creationInfo": {"clientAddress": null, "date": 1796201327476, "platform": null, "source": null},
 "possiblePermutations": 0.0, "simulationCount": 4000.0, "simulationType": "RANDOM_WEIGHTED",
 "teams": [ ... ]}
```

Each team's entry has 21 members, and `teams[].currentSimulationResults` on
`allon` is the same object as that team's entry in `currentResults`, member for
member, in all six leagues. League `490040603`, seed 1, verbatim:

```json
{"avgLosses": 0.0, "avgPlayoffSeed": 0.0, "avgPointsAgainst": 0.0, "avgPointsFor": 0.0, "avgTies": 0.0,
 "avgWins": 0.0, "championPct": 0.217, "currentMatchupProjectedPoints": 0.0,
 "currentMatchupProjectedPointsStandardDeviation": 0.0, "divisionWinPct": 0.50425,
 "futureMatchupProjectedPoints": 0.0, "futureMatchupProjectedPointsStandardDeviation": 0.0, "id": 5,
 "modeRecord": {"gamesBack": 0.0, "losses": 2, "matchupCount": null, "percentage": 0.0, "pointsAgainst": 0.0,
 "pointsFor": 0.0, "streakLength": 0, "streakType": "NONE", "ties": 0, "wins": 7},
 "playoffByePct": 0.78475, "playoffClinchType": "PLAYOFFS", "playoffPct": 1.0, "playoffTopSeedPct": 0.0,
 "rank": 1, "totalPointsAgainst": 0.0, "totalPointsFor": 0.0}
```

**`mStandings` trims the same object to five members**: `divisionWinPct`,
`modeRecord` (without `matchupCount`), `playoffClinchType`, `playoffPct` and
`rank`. Its `playoffPct` equalled `allon`'s for every team. `championPct` and
`playoffByePct` are on no narrower view: `mSimulation`, `mSimulations`,
`mScheduleSimulations`, `mPlayoffs` and `kona_league_simulations` each answered
`200` with the baseline body and no simulation, and `mSchedule` as §3 records.
§4.2's row for `currentSimulationResults` describes the trimmed object.

**What the members hold.** Derived from the six reads:

| Member | Holds | Check |
|---|---|---|
| `championPct` | The share of simulated seasons the team wins the title | Sums to `1.0` in every league |
| `playoffPct` | The share in which it makes the playoff field | Sums to the playoff team count: 3, 4, 4, 6, 4, 6 |
| `playoffByePct` | The share in which it earns a first-round bye | Sums to the bye count: 1 where three teams make the field, 2 where six do, and `0` on every team where four of four do |
| `divisionWinPct` | The share in which it wins its division | Sums to the division count: 2 in the league with two, 1 in the five with one |
| `modeRecord` | The most frequent final regular-season record | Wins and losses add to the games the team plays, played and still to play |
| `rank` | An order of the teams, not the seed | It differs from `playoffSeed` in two leagues |
| `playoffClinchType` | As on the team, below | Matches the team-level field |

Read `0.0` on every team in every league: `avgWins`, `avgLosses`, `avgTies`,
`avgPlayoffSeed`, `avgPointsFor`, `avgPointsAgainst`, `totalPointsFor`,
`totalPointsAgainst`, `currentMatchupProjectedPoints`, `futureMatchupProjectedPoints`
and both standard deviations, and `playoffTopSeedPct`, including for a team that
had already clinched the top seed. `possiblePermutations` read `0.0` on both
runs. These are unpopulated rather than decoded as zero.

**The title share follows more than the record.** League `490040603`, twelve
teams, six in the field, two byes, current run:

| Seed | Record | `playoffPct` | `playoffByePct` | `championPct` |
|---|---|---|---|---|
| 1 | 6-1 | 1.0 | 0.78475 | 0.217 |
| 2 | 6-1 | 1.0 | 0.6315 | 0.16425 |
| 3 | 5-2 | 0.94475 | 0.20575 | 0.08525 |
| 4 | 5-2 | 0.91675 | 0.325 | 0.20075 |
| 5 | 4-3 | 0.7475 | 0.0375 | 0.11975 |
| 6 | 4-3 | 0.484 | 0.0155 | 0.06 |
| 7 | 3-4 | 0.37775 | 0 | 0.071 |
| 8 | 3-4 | 0.2625 | 0 | 0.04375 |
| 9 | 3-4 | 0.237 | 0 | 0.0315 |
| 10 | 2-5 | 0.02975 | 0 | 0.00675 |
| 11 | 1-6 | 0 | 0 | 0 |
| 12 | 0-7 | 0 | 0 | 0 |

In league `2078126874`, three in the field, the third seed at 5-7 read
`championPct` 0.328 against 0.12675 for the second seed at 7-5, and the first
seed 0.53675. **Inferred:** the run weights each simulated game by something
about the rosters, which `RANDOM_WEIGHTED` names and which a record alone would
not produce; ESPN publishes nothing on what the weight is, and it is untested
whether it is the weekly projection.

**When it is recomputed.** `currentResults.creationInfo.date` read 3:48 to
4:02 AM on December 2 in five leagues, the hour of the nightly run. League
`2078126874` read 8:04 PM the same day, so a run also follows something during
the day, which was not identified; §11.3 saw `playoffPct` recompute at once on a
playoff settings write. The
`draftDayResults` runs are dated at each league's draft, September 5 for
`2078126874` and October 17 or 18 for the rest, and stand unchanged beside the
current one: league `490040603`'s draft-day `championPct` ran from 0.032 to
0.11375 across the twelve teams.

**The web client does not show it.** The standings page served on December 2
(Kona `d7e761657d6d-1.528`) reads `currentSimulationResults.playoffPct` into a
playoff percent column and `playoffClinchType` into its markers; no bundle it
loads contains `championPct`, `playoffByePct` or `scheduleSimulations`. The
mobile app was not read.

**What `allon` costs now.** §3's 4.2 MB was a preseason read. On December 2 the
body measured 11.3 MB decoded in a four-team league and 25.8 MB in the twelve,
most of it `schedule` (13.4 MB in the twelve) and `teams` (7.9 MB); sent with
`Accept-Encoding: gzip` the twelve-team body was 3.9 MB on the wire, in 2.1
seconds, and the four-team bodies 1.7 MB.

**The clinch vocabulary §11.3 had only from the bundle, now on the wire.**
`playoffClinchType` read `ELIMINATED` on the two teams of league `490040603`
with `playoffPct` 0, at 1-6 and 0-7 with seven weeks played and two to go;
`TOP_SEED` on the 6-1 first seed of league `284568511`; `DIVISION` on the 9-3
first seed of league `2078126874`; beside `PLAYOFFS` and `UNKNOWN` as before.
`TOP_SEED_BYE`, `DIVISION_BYE`, `PLAYOFFS_BYE` and `BYE` remain unobserved.

**`teams[].eliminated` is not the clinch state.** Both teams reading
`ELIMINATED` carry `eliminated: false` and `eliminationMatchupPeriod: 0` on
`allon`. What sets the boolean is unobserved; a team knocked out of a bracket is
the case still to read.

### 11.18 One read of four views, and what a league weighs in season

**Observed December 11, 2026**, reading as the manager's team of a four-team
test league in week 14.

**One read carries several views.**
`?view=mSettings&view=mTeam&view=mTransactions2&view=mPendingTransactions`
returned the settings, the teams, and the period's transactions, each
identical to the same view read alone, in every period that had moves (1, 6, 8,
11, and 12), at 5.1 KB on the wire.

**A period with no moves answers without `transactions`, and a team with
nothing pending without `pendingTransactions`.** Read alone or together, period
14 came back with neither key, so for these two views an absent key is none
rather than an unanswered view.

**The history shows other teams' lineup moves.** Read as team 2, the
transactions of periods 1 to 14 held 8 `ROSTER` records filed by team 1, beside
team 2's own 2. A lineup move's items are typed `LINEUP`, against `DROP` on a
drop filed as `ROSTER`, `ADD` on a free agent's, and `TRADE` on a trade's.
`status.transactionScoringPeriod` read 14, the same as `scoringPeriodId`.

**What each read weighed**, gzipped on the wire and decoded:

| Read | Wire | Decoded |
|---|---|---|
| `mTeam` | 3.6 KB | 14 KB |
| `mSettings` | 1.8 KB | 8 KB |
| `mStandings` | 1.0 KB | 6 KB |
| `mMatchupScore` | 21 KB | 82 KB |
| `mBoxscore`, the current period | 21 KB | 184 KB |
| `mRoster`, the league, 65 entries | 319 KB | 1.85 MB |
| `mRoster`, one team | 87 KB | 495 KB |
| `kona_player_info`, the 41 players on waivers | 72 KB | 558 KB |
| `kona_player_info`, every free agent and player on waivers, 1,002 | 1,089 KB | 8.9 MB |

The roster reads are heavy because each entry carries the player's record with
every result and projection of the season so far, about 28 KB decoded an
entry, against the 486 KB §3 measured for the whole league in preseason. The
pool read keeps about 13 KB decoded a player even with
`filterStatsForTopScoringPeriodIds` set to `{"value": 1, "additionalValue": []}`,
which cut it from 662 KB, and it refused a `limit` sent without a sort with
`400`.

### 11.19 Lighter league reads, and which ones revalidate

**Observed December 13, 2026**, between 9:49 and 10:07 PM EST, reading the
four-team test league of §11.18 as the manager's team in week 14 while the
Sunday night game was being played. Every read went out with the project's
request profile and the manager's cookies.

**No filter trims the roster view.** Against one team's
`/teams/{id}?view=mRoster`, each of these `X-Fantasy-Filter` values left the
body byte-identical to the unfiltered read, 84,211 bytes on the wire:
`filterStatsForTopScoringPeriodIds` set to `{"value": 1, "additionalValue": []}`;
`filterStatsForExternalIds` naming `[1999]`; `filterStatsForSourceIds` and
`filterStatsForSplitTypeIds` naming `[9]`; `filterRanksForScoringPeriodIds` and
`filterRanksForSlotIds` naming `[99]`; and the first of them under a `roster`
key rather than `players`. So did `scoringPeriodId` naming the current period,
and naming the next one changed only 3 KB of stats. A team's read does not
parse the filter at all: `filterRanksForRankTypes` naming `NONE` came back
`200` there, where the league's `?view=mRoster` answered `400`:

```json
{"messages":["Invalid parameter for 'LeagueFilterParams'."],"cause":"Cannot deserialize value of type `com.espn.fantasy.lm.model.game.season.settings.PlayerRank$RankType` from String \"NONE\": not one of the values accepted for Enum class: [PPR, SUPERFLEX, PRO_POSTSEASON, ROTO, STANDARD, ELIMINATION]\n at [Source: REDACTED (`StreamReadFeature.INCLUDE_SOURCE_IN_LOCATION` disabled); line: 1, column: 52] (through reference chain: com.espn.fantasy.lm.filter.LeagueApiFilter$LeagueFilterParams[\"players\"]->com.espn.fantasy.lm.filter.PlayerPoolEntryFilter$PlayerPoolFilterParams[\"filterRanksForRankTypes\"]->com.espn.interactive.filter.ApiFilter$ParamValue[\"value\"]->java.util.ArrayList[0])"}
```

The league's read parses the filter, but its player filters do not reach the
roster: each filter above, and `filterRanksForRankTypes` naming `ELIMINATION`,
left its 323,520 bytes unchanged.

**`mMatchup` carries the same rosters with lighter player records.** Its
`teams[].roster.entries` matched `mRoster`'s in every field but
`playerPoolEntry`, for all 65 entries of the four teams, read with and without
`scoringPeriodId`, and for one team at `/teams/{id}`. Its player record keeps
`rankings`, about 12 KB decoded, and leaves out `stats`, `outlooks`,
`seasonOutlook`, `ownership`, and `draftRanksByRankType`, where the roster
view's weighs about 29 KB: 16 KB of `rankings`, 7 KB of `stats`, and 7 KB of
`outlooks`. The rank filters left `mMatchup`'s `rankings` as they were. Under
`schedule`, `filterMatchupPeriodIds` naming period 0, which no matchup has,
leaves the schedule out, where an empty list returns all 28 matchups.

| Read | Wire | Decoded |
|---|---|---|
| `mRoster`, the league | 324 KB | 1.87 MB |
| `mMatchup`, the league | 81 KB | 2.0 MB |
| `mMatchup`, the league, `filterMatchupPeriodIds` naming `[0]` | 34 KB | 806 KB |
| `mRoster`, one team | 84 KB | 475 KB |
| `mMatchup`, one team | 8.7 KB | 203 KB |

**Nothing else read carries a roster whole.** `mBoxscore` and `mScoreboard`
carry lineups without `acquisitionType`, `acquisitionDate`, or `status`, and
`mMatchupScore`'s are without `playerId` as well. `kona_player_info` filtered to
`ONTEAM` carries no lineup slot. `mTeam` carries no roster. `/teams/{id}/roster`
and `/rosters` answered `404` with `{"messages":["Resource not found."]}`, and
`/teams?view=mRoster` with the league's four teams as a bare list, rosters as
heavy as the league's read.

**Both views show a move at once.** On the manager's team a starter was
benched and started again, and on a team the third test account holds a bench
player was dropped and a free agent added and dropped again. Every read of
both views, one team's and the league's, from 0.1 seconds after each write to
40 seconds after, showed the move.

**The player pool does honour the rank filters.** Against the waiver list as the
recorder read it (`kona_player_info` with `filterStatus` naming `WAIVERS`, a
`limit` and a sort, and `filterStatsForTopScoringPeriodIds` set as above), 596
players at 10:12 PM, `filterRanksForScoringPeriodIds` naming `[99]` emptied
every player's `rankings`, from about 7.6 KB decoded a player, and cut the read
from 893,557 bytes on the wire and 7.09 MB decoded to 579,840 and 2.58 MB.
`filterRanksForRankTypes` naming `ELIMINATION`, or `filterRanksForSlotIds`
naming `[99]`, left 63 bytes of it. The league template's pool read as the
recorder sends it, 1,068 players, fell from 1.93 MB on the wire and 12.6 MB
decoded to 1.48 MB and 6.1 MB. What remains of a record is mostly `outlooks`,
about 2.5 KB decoded a player on the waiver list and 2 KB in the template.
`filterStatsForExternalIds` naming `[1999]`, or `filterStatsForSourceIds`
naming `[9]`, sends no stat line at all, 552,073 bytes for the same 596
players, where `filterStatsForTopScoringPeriodIds` keeps the current period's.
Under the same `filterStatus`, `view=players_wl` named the same 596 players in
21,952 bytes, each entry carrying only `player`: identity, eligibility,
`ownership.percentOwned`, `lastNewsDate`, and `lastVideoDate`, without
`status`, `waiverProcessDate`, or `droppedByEliminatedTeam`.

**Which reads revalidate, and how often they change.** Each read sent again four
seconds later with the `ETag` of its first answer as `If-None-Match` came back
`304` with no body for the league's four-view read, the closed period's
`mTransactions2`, `mMatchupScore`, `mMatchup` for the league and for one team,
`mRoster` for one team, and the waiver list with and without the rank filter.
The season simulation's `view=allon` came back `200` again, with a new `ETag`
and 2 MB on the wire. Read once a minute, each with the `ETag` of its last full
answer, while the Sunday night game was being played:

| Read | Minutes | Re-reads | `304` |
|---|---|---|---|
| `mMatchup`, the league, schedule left out | 9:59 to 10:06 PM | 7 | 7 |
| `mMatchup`, one team | 9:59 to 10:06 PM | 7 | 7 |
| The four-view read | 10:14 to 10:24 PM | 10 | 10 |
| `mMatchup`, the league, schedule left out | 10:14 to 10:24 PM | 10 | 10 |
| `mMatchupScore` | 10:14 to 10:24 PM | 10 | 4 |
| The waiver list with the rank filter, 596 players | 10:14 to 10:24 PM | 10 | 1 |

A waiver list answered in full weighed 566 KB on the wire each time. Read twice
a minute apart, at 10:34 and 10:35 PM, it named the same 596 players, and the
one field that differed was one player's `stats`: the current period's line of
a player in the game being played.

**A move reaches a conditional read at once.** Sent with the `ETag` of an answer
from before a lineup move, which had just come back `304`, the league's and the
team's `mMatchup` and the four-view read came back `200` with the move 0.1 to
0.3 seconds after the write, each under a new `ETag`. So did all three after
the move was undone.

### 11.20 The recorder's other reads, and what each costs a poll

**Observed December 13, 2026**, between 11:55 PM and 12:10 AM EST, each read sent
twice two seconds apart, the second with the first's `ETag` as `If-None-Match`:

| Read | Wire | Decoded | Second read |
|---|---|---|---|
| The game's season state, `{READS}` | 0.2 KB | 0.4 KB | `304`, `Cache-Control: max-age=300` |
| `proTeamSchedules_wl` for the season | 10.4 KB | 106 KB | `304`, `Cache-Control: max-age=300` |
| The league template's pool as the recorder sends it, 1,068 players | 1,811 KB | 12.0 MB | a new `ETag`, as §6.2 records |
| The same with `filterRanksForScoringPeriodIds` naming `[99]` | 1,374 KB | 5.7 MB | not sent |
| A test league's `allon` | 1,976 KB | 12.1 MB | `200` again, under a new `ETag` |
| The same with `players` filtered by `filterIds` naming `[0]` and `schedule` by `filterMatchupPeriodIds` naming `[0]` | 226 KB | 1.76 MB | `200` again |

The trimmed template named the same 1,068 players as the whole one read a
second before it, each with the same `fullName`, `proTeamId`,
`defaultPositionId`, `eligibleSlots`, `injuryStatus`, `lastNewsDate`,
`ownership`, and `stats`, and an empty `rankings`. The trimmed `allon` carried
`scheduleSimulations` byte for byte as the whole one did, 5.6 KB of `currentResults` and `draftDayResults`. Of what remains,
`positionAgainstOpponent` is 1.54 MB decoded, and no filter reaches it: a
league read's filter knows four keys, which an unknown one draws out with `400`:

```json
{"messages":["Invalid parameter for 'LeagueFilterParams'."],"cause":"Unrecognized field \"notAFilter\" (class com.espn.fantasy.lm.filter.LeagueApiFilter$LeagueFilterParams), not marked as ignorable (4 known properties: \"players\", \"transactions\", \"communication\", \"schedule\"])\n at [Source: REDACTED (`StreamReadFeature.INCLUDE_SOURCE_IN_LOCATION` disabled); line: 1, column: 17] (through reference chain: com.espn.fantasy.lm.filter.LeagueApiFilter$LeagueFilterParams[\"notAFilter\"])"}
```

An unknown key inside `players` is ignored instead, so the player filter's own
keys cannot be drawn out the same way. The same rank filter on a league's player pool
reads halved what they decode: building a test league's reference on December 14,
2026, the whole pool with the last two weeks' results fell from 11.4 MB decoded
to 5.1 MB, the named players' figures from 812 KB to 367 KB, and each remaining
week's projections from 3.9 MB to 1.7 MB, and the reference rendered from them
was the same line for line. The template's whole season under way, every
player's results and projections for every week, fell from 5.24 MB on the wire
and 27.2 MB decoded to 4.76 MB and 21.1 MB. Nothing in the project reads a
player's `rankings`. A `communication` filter keeping one topic
took `allon` down by 6 KB more. `mStandings` carries each team's
`currentSimulationResults`, a division chance, a mode record, a playoff chance,
and a rank, but not the simulation runs `scheduleSimulations` holds.

### 11.21 The events service's reads, and one team's roster without its records

**Observed December 14, 2026**, a little after midnight EST, against a test
league in week 14 as the manager's team, each read sent twice two seconds apart,
the second with the first's `ETag` as `If-None-Match`:

| Read | Wire | Decoded | Second read |
|---|---|---|---|
| The feed's 25 latest transaction and settings topics, `kona_league_communication` | 3.4 KB | 27.4 KB | `304` |
| `mSettings` | 1.8 KB | 8.2 KB | `304` |
| `mTransactions2` for the period | 0.4 KB | 0.8 KB | `304` |
| `mPendingTransactions` | 0.4 KB | 0.7 KB | `304` |
| One team's `mRoster` | 85.4 KB | 464 KB | `304` |
| One team's `mMatchup` | 9.0 KB | 195 KB | `304` |

Every one of them answers `Cache-Control: must-revalidate`. Parsed as one
team's roster with no week named, the `mMatchup` answer gave the same 16 entries
as `mRoster` in every field but each player's `draftRanksByRankType` and
`ownership`, which its player records leave out, as §11.19 found for the league's.

### 11.22 Receptions in a projection and a result

**Observed December 21, 2026** on the PPR template, with this request and
the following fields of Tony Pollard's two week 14 `stats` maps:

```text
GET /apis/v3/games/ffl/seasons/2026/segments/0/leaguedefaults/3?view=kona_player_info&scoringPeriodId=14
X-Fantasy-Filter: {"players": {"filterStatsForTopScoringPeriodIds": {"value": 15, "additionalValue": ["11202614", "11202615", "11202616", "11202617", "102026", "002026"]}, "filterRanksForScoringPeriodIds": {"value": [99]}, "filterIds": {"value": [4429795, 3916148, 3128720, 4426386, 4241479, 4430807]}}}

actual      {"41": 5.0, "53": 5.0, "58": 5.0}
projection  {"53": 3.067869865, "58": 3.736671957}
```

The result carries both 41 (Receptions) and 53 (Each reception). The
projection omits 41. Reading 41 alone would report no catches projected,
while 53 gives the count on both lines. The two counts do not add.

### 11.23 The undroppable list changes in season

**Observed December 18, 2026**, from response bodies the project's own reads had already stored, without a new request: each player's `droppable` as three reads of the 2026 season gave it.

| Read | When (EST) | Players | `droppable: false` |
|---|---|---|---|
| `kona_player_info` and `mRoster`, AGM Draft Test 02 (league `2078126874`), preseason | September 26, 3:48 PM | 1,044 | 18 |
| `kona_player_info` on the PPR template (`leaguedefaults/3`), with no login | December 8, 2:08 AM | 1,067 | 12 |
| `kona_player_info` and `mRoster`, another test league in week 15 | December 17, 12:34 AM | 1,069 | 12 |

The two December lists are the same 12 players. Between September and December ESPN added one, Kenneth Walker III, and took seven off: De'Von Achane, Drake Maye, Jalen Hurts, Jonathan Taylor, Justin Jefferson, Lamar Jackson, and Puka Nacua. ESPN's help article says only that players are put on the list before the season begins, so the changes are not documented anywhere. How often it changes, and on what day, is not established by two dates.

The template carries the flag, so a read needing no login sees the list, and two test leagues and the template agree on it. Each past season's template read, taken the same night, carries a list of its own: 11 players for 2022 and 2023, 8 for 2024, and 19 for 2025. That is presumably each season's final list, since no read returns an earlier one.

Not observed: whether a league that has switched the list off (`isUsingUndroppableList: false`) still receives `droppable: false` on these players.
