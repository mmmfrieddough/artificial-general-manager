# ESPN Scheduling Inputs

**Research date:** September 1, 2026
**Status:** Dated observation. Not a specification, and it authorizes no
feature. Every league-settings write below was made as the test league's
commissioner, and `FR-WRITE-016` excludes that whole class from the product
permanently.
**Related:** `OQ-SCHED-01`, which this record answers and which is retired from
[docs/open-questions.md](https://github.com/mmmfrieddough/artificial-general-manager/blob/5cce37ea3886821e264c7babafd9f9f3e0551f34/docs/open-questions.md) in the same change.
**Method:** Direct authenticated reads through the project's own transport
adapter against two test leagues in season 2026, `AGM Draft Test 02` (league
`2078126874`, four teams, drafted, preseason at `scoringPeriodId` 1) and
`AGM Capability Test 03` (league `1612301858`, one team, undrafted), plus the
canonical `leaguedefaults` read over every format `docs/research/espn-read-capability-matrix.md`
§4.6 lists, in seasons 2025 and 2026. Two write batteries ran against
`1612301858` as commissioner, one varying the waiver schedule and one probing
lock granularity. **Both restored what they changed**, confirmed by a read back
at the end of each.

**Scope:** Which of the times the baseline schedule purposes in
`docs/strategy-spec.md` §8 need are readable from ESPN, which are computed, and
what is left over. It does not revisit the league configuration surface, which
`docs/research/espn-read-capability-matrix.md` §4.1 owns, or the draft schedule,
which `docs/research/espn-draft-api.md` §3 owns.

## 1. Where each scheduled purpose gets its time

| Purpose | Time it needs | Source | Evidence |
| --- | --- | --- | --- |
| `weekly_plan` | when the period's decisions start binding | the period's kickoffs, from `proTeamSchedules_wl` joined to `mRoster`, skipping games `startTimeTBD` or `validForLocking` excludes. A waiver run or the trade deadline can fall earlier in a period, and which counts as first is `docs/strategy-spec.md` §8's to say | Derived, §6 |
| `lineup-initial-audit`, `lineup-decision-recheck` | when a started player locks | that player's kickoff, same two reads and same two guards, with granularity from `rosterSettings.lineupLocktimeType`. Which of a period's locks earn a job is `STR-WF-LINEUP`'s | Derived, §6 |
| `acquisition-primary-review`, `acquisition-secondary-review` | the next waiver run | Under Standard waivers, the nightly task at 03:00 Eastern that a claim's own `processDate` and a waiver player's `waiverProcessDate` name. Under continuous waivers, `acquisitionSettings.waiverProcessDays` and `…waiverProcessHour`, read in Eastern per §2 | Observed, §4 |
| `acquisition-result-verification` | completion of the nightly run | `status.waiverLastExecutionDate`, which advances every night, and `…waiverProcessStatus`, which holds the latest run that processed a claim. Both are in the expanded status `mSettings` already returns | Observed, §3 and §4 |
| `trade-status-verification` | when an accepted trade resolves | the transaction's own `processDate`, truncated to the minute. It equals `acceptedDate` plus `tradeSettings.revisionHours` before the season; in season the matrix's §7.9.4 finds it deferred to the period's end when the sum outlasts a traded player's kickoff | Derived, §5 |
| | when an unanswered offer lapses | the transaction's own `expirationDate` | Observed, §5 |
| | the trade deadline | `tradeSettings.deadlineDate`, epoch ms | Observed, §2 |
| `draft-board-rehearsal`, `…-primary`, `…-final`, `draft-recap` | draft open and start | `settings.draftSettings.availableDate` and `…date`, epoch ms | Observed, `espn-draft-api.md` §3 |
| `phase-discovery`, `phase-transition` | season bounds and playoff structure | `status.firstScoringPeriod`, `…finalScoringPeriod`, `…latestScoringPeriod`, `status.isActive`, `scheduleSettings.matchupPeriods` | Observed, `espn-read-capability-matrix.md` §4.1 and §4.8; the period fields lead play rather than report it, Derived below |
| `post-transaction-impact` | none; it follows an event | | |

`waiverProcessHour` and the day names beside it are the exception to the epoch
values above: an hour and a set of weekday names mean nothing until a zone is
supplied, and no view supplies one.

**Observed, September 6, 2026**, and it bears on the phase row above.
`view=mSettings` on each league:

```json
{"league": 2078126874, "scoringPeriodId": 1,
 "status": {"currentMatchupPeriod": 1, "latestScoringPeriod": 1,
            "firstScoringPeriod": 1, "finalScoringPeriod": 17,
            "isActive": true, "isFull": true, "isExpired": false,
            "teamsJoined": 4},
 "draftSettings": {"date": 1788656400000, "availableDate": 1788652800000},
 "draftDetail": {"drafted": true, "inProgress": false}}

{"league": 1612301858, "scoringPeriodId": 0,
 "status": {"currentMatchupPeriod": 1, "latestScoringPeriod": 0,
            "firstScoringPeriod": 1, "finalScoringPeriod": 17,
            "isActive": true, "isFull": false, "isExpired": false,
            "teamsJoined": 1},
 "draftSettings": {"date": null, "availableDate": null},
 "draftDetail": {"drafted": false, "inProgress": false}}
```

**Derived: `scoringPeriodId` names a period before any game in it is played.**
The Method line above records `2078126874` at `scoringPeriodId` 1 on September
1 and it still reads 1 here, while the earliest period-1 kickoff §6 derives for
that league is Thursday September 10, so the field led the first game of the
period it names by at least nine days. `latestScoringPeriod` tracks
`scoringPeriodId` in each league rather than adding anything, and
`currentMatchupPeriod` reads 1 even in the league whose `scoringPeriodId` is 0.
So no period field distinguishes a season under way from one about to start,
and a purpose needing that takes the period's kickoffs from §6 instead.

**Untested: what moves the field off zero.** These two leagues differ in
fullness as well as in their drafts, `isFull` and `teamsJoined` above, so the
pair separates the two in neither direction.

## 2. The platform clock runs on Eastern wall time

**Observed.** `mSettings`, the no-view baseline, `mStatus` and `allon` carry no
timezone, offset or locale field on the league. Three independent readings put
the clock on Eastern wall time:

| Reading | Value | Eastern |
| --- | --- | --- |
| the nightly task's due time, on all 45 rows §3 reads | `1788246000000` and 44 others | 03:00:00.000, **EDT** |
| the waiver run scheduled at `waiverProcessHour: 11`, §4 | `1787324400000`, `1787151600000` | 11:00:00.000, **EDT** |
| the trade deadline in every readable format default, 2025 and 2026 | `1796230800000`, `1764176400000` | December 2, 2026 and November 26, 2025, both 12:00:00, **EST** |

A fixed UTC-5 renders the August rows at 02:00 and 10:00, so it is excluded.
**UTC-4 is not**: it renders the two deadlines at 13:00, a round wall clock
too. `espn-read-capability-matrix.md` §7.7 reached Eastern from one of these
readings and named the same limit.

**Inferred**, then, on the daylight saving half: noon reads as chosen and 13:00
as arithmetic, but no time derived from `waiverProcessHour` has been read for a
date in standard time, so such a time is an hour uncertain until one is.

**Observed, and the defaults are uniform.** Formats `1`, `3`, `5`, `6`, `7` and
`8` all read `waiverProcessHour: 11`, the same six `waiverProcessDays` with
Tuesday absent, `waiverHours: 24`, `revisionHours: 24`,
`lineupLocktimeType: INDIVIDUAL_GAME` and the same deadline instant, in both
seasons, `8` being absent in 2025. Both test leagues have been written to,
`espn-read-capability-matrix.md` §4.1 and §4.7 saying where, so what matters is
what was in force here: both carried `waiverProcessHour: 11`, those same six
days, `waiverHours: 24`, `revisionHours: 24` and
`acquisitionType: WAIVERS_TRADITIONAL` apart from the switch to continuous
waivers `espn-read-capability-matrix.md` §7.7 made in `2078126874` on August 21.

## 3. The league publishes its own scheduled work

**Observed, and it is the field this question turns on.**
`allon` carries `processorTasks`, a list of the league's scheduled jobs with the
instant each was due and the instant it finished. It appears in no other view.

```json
{"bucket": 6582, "complete": true, "id": "178824600000065828", "typeId": 8,
 "dateScheduled": 1788246354184, "dateToProcess": 1788246000000,
 "dateCompleted": 1788246354184}
{"bucket": 45, "complete": true, "id": "1787324400000451", "typeId": 1,
 "dateScheduled": 1787292983101, "dateToProcess": 1787324400000,
 "dateCompleted": 1787324417525}
{"bucket": 1, "complete": true, "id": "1787185200000114", "typeId": 14,
 "dateScheduled": 1787098819843, "dateToProcess": 1787185200000,
 "dateCompleted": 1787185200305}
```

Three of the type ids carry scheduling, and every one of them was matched
against a fact recorded elsewhere in the league:

| `typeId` | What its `dateToProcess` is | Rows |
| --- | --- | --- |
| `8` | 03:00:00.000 Eastern, every day | 31 in `2078126874` from August 2, 14 in `1612301858` from August 19, both to September 1, no missing day and no row off that wall clock |
| `1` | the waiver run at `waiverProcessHour` on a `waiverProcessDays` day. In `2078126874` it was created while the league was set to continuous waivers; what was in force for `1612301858`'s is not recorded | 1 per league, §4 |
| `14` | a trade deadline or an offer expiry, truncated to the minute | 6 in `2078126874`, §5 |

**Derived: `waiverLastExecutionDate` is the nightly task finishing.** The latest
`typeId: 8` `dateCompleted` differs from it by 1 ms in `2078126874` and by
nothing at all in `1612301858`. The nightly runs late by 12.9 s to 1531.7 s in the
first league and 6.9 s to 640.6 s in the second, which is the band a poller has
to cover rather than the 03:00 the schedule names.

**Derived: a task row exists before its work runs.** On every `typeId: 1` and
`typeId: 14` row, `dateScheduled` precedes `dateToProcess`, by 8.7 and 13.8
hours for the waiver runs and by 23.98 or 47.99 hours for the trade tasks. The
nightly rows are the other way round: `dateScheduled` equals
`dateCompleted` on all 45 of them and follows `dateToProcess`, so those are
stamped when the work finishes and say nothing in advance.

**It is expensive to reach.** `processorTasks` appears only under `allon`,
which `espn-read-capability-matrix.md` §3 prices as the widest single read.
`waiverLastExecutionDate` carries the same completion stamp and a pending
claim's own `processDate` the same scheduled instant, both in reads a caller is
making anyway.

**Untested.** No pending task was observed in that state, because every dated
row in both leagues has completed. Six rows carry `dateToProcess: 0` and never
complete, one each under type ids `8`, `41`, `44`, `46`, `47` and `59`; what
those are, and what the type ids absent here mean, is undecoded.

## 4. The waiver times, and why the next one looks stale

**Observed.** `status.waiverNextExecutionDate` is the `dateToProcess` of the
league's `typeId: 1` task, to the millisecond, in both leagues:

| League | `waiverNextExecutionDate` | The task | Configured day? |
| --- | --- | --- | --- |
| `2078126874` | Friday August 21, 11:00:00.000 EDT | scheduled 02:16:23.1 the same morning, completed 11:00:17.5 | yes |
| `1612301858` | Wednesday August 19, 11:00:00.000 EDT | scheduled 21:12:39.2 the evening before, completed 11:00:05.8 | yes |

What the field does not do is stay ahead of the clock: both tasks are one-shots
that have completed, and nothing rewrote the status field afterwards, so both
leagues report a `waiverNextExecutionDate` in the past.
`espn-read-capability-matrix.md` §7.7 records the third place the same instant
appeared, on the pending claim's own `processDate`.

**Untested: what schedules a `typeId: 1` task.** Four settings writes moved
nothing, each accepted and read back changed against `1612301858`:

```
POST {WRITES}/…/leagues/1612301858/settings?scoringPeriodId=0
{"acquisitionSettings":{"waiverProcessHour":4}}                   → hour 4,  next unchanged
{"acquisitionSettings":{"waiverProcessDays":["TUESDAY"]}}         → days [TUESDAY], next unchanged
{"acquisitionSettings":{"waiverProcessHour":23}}                  → hour 23, next unchanged
{"acquisitionSettings":{"waiverProcessDays":[…six days…],
                        "waiverProcessHour":11}}                  → restored, next unchanged
```

That is consistent with two readings and separates neither. Under a standing
schedule the field is simply not recomputed on a settings write; under
claim-triggered scheduling there was nothing to schedule, no claim being
pending in that league. The `dateScheduled` stamps favour the second: the task
in `2078126874` was created at 02:16:23.101, seconds either side of the claim
filed at 02:16:36.379, and `espn-read-capability-matrix.md` §7.7 records that
claim carrying the task's instant as its own `processDate`.

**Derived, from a canonical read: a standing waiver run is reported live.**
Among the format defaults of §2, only `6`, `FFL Knockout`, carries
`waiverNextExecutionDate` at all, and it reads `1788361200000`, Wednesday
September 2 at 11:00:00 EDT, the coming occurrence of the configured hour rather
than a past one. Format `6` is the only one of the six set to
`WAIVERS_CONTINUOUS`; the five `WAIVERS_TRADITIONAL` formats omit the key
entirely. So the field is live where waivers run continuously and is a pointer
to the last scheduled one-shot where they do not. It does **not** test the day
filter: the next calendar day was a Wednesday, which the day list contains, so
a day-filtered and an unfiltered rule give the same answer.

**Observed: the one claim that processed was resolved by the nightly task.**
It was filed Tuesday August 18 at 03:13:37.5 Eastern and resolved by a
`WAIVER` / `EXECUTED` mirror stamped Wednesday August 19 at 03:00:49.760, which
is that day's `typeId: 8` completion and the only entry in
`status.waiverProcessStatus`. `espn-read-capability-matrix.md` §7 records the
mirror carrying `NightlyLeagueUpdateTaskProcessor` where a member's `SWID` goes.

**Observed: under Standard waivers the nightly task is the run.** Nothing has
been seen processing at the configured hour, and the one 11:00 task ran for a
claim staged under continuous waivers (`espn-read-capability-matrix.md` §7.7
and §11.9). Read the outcome from the mirror rather than from the claim: an original
keeps reading `PENDING` whatever happens to it, which is `espn-read-capability-matrix.md`
§7.5, and taking that at face value here produced a claim that appeared to
survive eleven nightly runs and had in fact been cancelled on the first
morning.

## 5. The trade times are published before they arrive

`espn-read-capability-matrix.md` §7.5 and §7.6 own the two deadlines
themselves: `processDate` on a trade under review is `acceptedDate` plus
`revisionHours` (in season, deferred as that record's §7.9.4 finds), written at
acceptance rather than when anything processes, and
`expirationDate` on an offer is `proposedDate` plus 48 hours, inherited by every
record that mirrors or resolves it. Both are published before they arrive, and
no settings field carries the 48.

**Derived, and this is what the deadlines had not been measured against:
resolution happens at each of them truncated to the minute.** Every one of the
six `typeId: 14` rows sits at one of those instants with the seconds dropped,
and each completed 0.2 s to 1.7 s afterwards. For the executed trade the two
records join: the task due 20:34:00.000 completed at 20:34:00.312, and the
mirror ESPN wrote carries exactly that as its own `proposedDate`, signed
`TradeTaskProcessor` rather than the nightly processor of §4. So a trade
resolves within seconds of its own minute and never waits for the sweep, and a
consumer wanting the moment truncates `processDate` rather than scheduling on
it directly.

A trade can also end early: §7.6 records a veto threshold met inside the review
window, which ends the trade there. Read the mirror for the outcome, since §7.5
leaves the original reading `PENDING` either way, and use
`relatedTransactionId` rather than `type` to tell an originating offer from a
record that inherited its dates.

## 6. Checkpoints come from the season schedule, one per game

**Observed.** A checkpoint set takes two reads: the season schedule,
`GET {READS}/seasons/2026?view=proTeamSchedules_wl`, and the team's own
`mRoster` for who is started, with the slot ids
`espn-read-capability-matrix.md` §4.10 decodes. `lineupLocktimeType` and
`rosterLocktimeType` both read `INDIVIDUAL_GAME` in both leagues and in every
format default, so a lock is a kickoff and the checkpoints for a period are the
distinct kickoffs among the started players.

Derived from library reads alone, for the drafted league's team 4 in scoring
period 1:

```
5 distinct checkpoints for 8 started players
  Thu 2026-09-10 20:35 EDT  Rams D/ST (D/ST)
  Sun 2026-09-13 13:00 EDT  Colston Loveland (TE), Jahmyr Gibbs (RB), Jonathan Taylor (RB)
  Sun 2026-09-13 16:25 EDT  Drew Stevens (K), Jeremiyah Love (FLEX)
  Sun 2026-09-13 20:20 EDT  CeeDee Lamb (WR)
  Mon 2026-09-14 20:15 EDT  Rashee Rice (WR)
```

Eight starters against the nine starting slots the league fields, because this
team drafted no quarterback at all: 16 roster entries, none in slot `0` and
none on the bench either.

**Two guards belong to that derivation**, and
`espn-read-capability-matrix.md` §4.5 owns both: `validForLocking` is the lock
signal, and a game ESPN has not scheduled carries `startTimeTBD: true` beside a
placeholder `date` in the small hours of that week's Sunday. Reading `date`
without them yields a kickoff no game has.

**So how far ahead checkpoints exist is bounded by the NFL rather than by the
read**, and §4.5's undated counts, unchanged when re-read here, say where:
every checkpoint in periods 1 through 15 is available now, periods 16 and 17
are short four games each, and period 18 has none at all. The drafted league's
`finalScoringPeriod` is `17`, which keeps period 18 outside it; a league
running to 18 has no checkpoint anywhere in its final week yet.

## 7. The residue is empty

`OQ-SCHED-01` asked whether any scheduling input is neither readable nor
computable, reserving owner input for one that is not. There is none, and the
ADR 0028 setup coverage list is unchanged by this record.

Two of these are readable only after the fact: when the nightly run resolved a
given claim, read from the mirror it writes, §4, and whether a trade survived to
its deadline, §5.
Neither is owner input, because the owner does not know them either. Both are
answered by observing completion, and `docs/architecture.md` §3.6 already reads
them that way.

The policy around these times is a repository decision rather than an ESPN
fact, and each half has an owner already: how early a weekly plan runs before
the first lock is `docs/strategy-spec.md` §8 Cadence, and how a processing
window is polled is `docs/architecture.md` §3.6.

## 8. What was not observed, and when to look again

| Not observed | Why |
| --- | --- |
| Any lock actually taking effect | Preseason: no 2026 game has started, and `espn-read-capability-matrix.md` §9 records the same gap in the lock flags |
| A `processorTasks` row before it ran | Every dated row in both leagues has completed, though `dateScheduled` precedes `dateToProcess` on the waiver and trade rows, so those existed while pending |
| What schedules a waiver task under continuous waivers | §4 |
| What moves `scoringPeriodId` off zero | §1, and the opener does not answer it: it had already moved in preseason |
| Any alternative to `INDIVIDUAL_GAME` | `FIRST_GAME_OF_DAY`, `FIRST_GAME_OF_WEEK`, `NONE` and `GAMEDAY` were each written and refused `400 Invalid Input.`, identically to a value invented as the control, so the refusal names nothing |
| Whether the day list filters the derived next run | §4 |
| Any time derived from `waiverProcessHour` for a date in standard time | §2, which is where the remaining hour of uncertainty lives |

Revisit this record when the season starts and the rows above become reachable,
when the NFL publishes the times §6 lists as missing, or when a league reports
a lock granularity `INDIVIDUAL_GAME` does not cover.

## 9. The week turns over at the Tuesday nightly run

**Observed**, reading `2078126874` as team 3 on September 29 and 30, 2026,
through the project's own reads.

At 01:00 Eastern on Tuesday September 29, after the week 3 Monday game, the
league read scoring period 3 and `kona_player_info` filtered to `WAIVERS`
returned 6 players, every one carrying `waiverProcessDate` Wednesday September
30 03:00 Eastern. At 00:41 on Wednesday September 30 the same league read period
4, the same filter returned 986 players, all carrying that same instant, and the
filter for `FREEAGENT` returned none. The only league task between the two reads
was the Tuesday nightly run, due 03:00 and completed 03:14:21, so it is inferred
to be what advanced the period and put the whole unrostered pool on waivers
until the Wednesday run.

**Derived, October 2, 2026: three turnovers, each at about 03:00.** The owner's
league, polled every five minutes by the deployed host, which keeps a row only
when a read changes, read period 1 at 23:39 Eastern on Monday September 14 and
period 2 at 03:04:40 on Tuesday September 15, and period 3 at 03:00:08 on
Tuesday September 22, where the deployed agent's own league read had returned
period 2 at 22:42 the evening before. ESPN's game endpoint,
polled by the projection recorder, moved from week 3 to week 4 between 02:58:28
and 03:03:33 on Tuesday September 29. The nightly runs completed later each
time, between 03:04 and 03:18, so the period moves when the run is due rather
than when it completes, if no poll near 03:00 was missed.

**Observed: a drop right after one weekly run waits for the next.** Kenneth
Walker III, dropped Wednesday September 23 at 03:27 Eastern, as that morning's
run completed, still read `WAIVERS` at 01:00 on September 29 with the September
30 instant, where §4's one-day waiver period would have cleared him by the 24th.
So in season every claim this league takes processes at the Wednesday run, which
matches the Saturday claim `espn-read-capability-matrix.md` §11.9 records coming
back with that run's `processDate`.

**Retracted, October 14, 2026:** that every claim processes at the Wednesday run.
Players dropped on Wednesday October 14 carried Thursday and Friday clearing
dates, a player clears at the first run a full waiver period after his drop, and
Walker did not because his game started first:
`docs/research/espn-waiver-processing.md` §3 and §6.

**Observed: the nightly run finishes later than §3's band.** The `typeId: 8`
completions from September 18 to 29 fell between 03:08:22 and 03:47:25 Eastern,
against §3's 6.9 s to 1531.7 s. A check timed for after a run needs close to an
hour's margin.
