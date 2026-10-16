# ESPN Rules the Help Center Contradicts, Probed

**Research date:** October 15 and 16, 2026
**Status:** Dated observation. Not a specification, and it authorizes no
feature.
**Related:** #485, which this answers for C-02, C-03, C-08, C-10 and C-12 of
`knowledge/espn-mechanics/evidence/contradictions.md`;
`docs/research/espn-read-capability-matrix.md` §4.7, whose acquisition type
table §1 extends to a drafted league; `docs/research/espn-draft-api.md` §5.3,
whose draft list measurement §4 builds on, and OQ-DRAFT-05, which §4 answers.
**Method:** Settings, roster moves and transactions POSTed to the ESPN Fantasy
write host from the three test accounts, then read back through `mSettings`,
`mRoster`, `mDraftDetail` and `kona_player_info`. Most of it ran against
`AGM Draft Test 02` (league `2078126874`, four teams, drafted, week 6 of season
2026, `WAIVERS_TRADITIONAL`, `waiverHours: 24`), whose commissioner is the
commissioner account; §4 ran against `AGM Capability Test 03` (league
`1612301858`, four teams with one joined, undrafted). Teams 1, 3 and 4 of the
first league are the commissioner, third and manager accounts. Every setting
changed was set back and read back.

**Scope:** whether the settings ESPN locks at the draft can change in season,
which designations the IR slot admits, when a draft list stops being editable,
and when a player dropped soon after his add returns to waivers. The tiebreaker
order after the first criterion (C-06), how late a stat correction arrives
(C-09) and the sizes a Standard league is offered at (C-11) are not covered.

## 1. The acquisition system changes in season, and so does the waiver period

**Observed**, from the commissioner at 00:09 Eastern on October 15, with the
league in week 6 and five dropped players waiting to clear at that night's run
and one at Friday's:

```
POST …/leagues/2078126874/settings?scoringPeriodId=0
     {"acquisitionSettings": {"acquisitionType": "FREEAGENCY"}}
→ 200, echo carrying "acquisitionType": "FREEAGENCY"
```

The read straight after showed `acquisitionType: FREEAGENCY` and no player at
all with status `WAIVERS`; each of the six waiting players read `FREEAGENT` with
no `waiverProcessDate`. The third account then added Javonte Williams, who had
been due to clear at Friday's run, as an ordinary free agent add:

```
POST …/transactions/  {"type": "FREEAGENT", "teamId": 3, "items": [{"playerId": 4361579, "type": "ADD", …}]}
→ 200, {"type": "FREEAGENT", "status": "EXECUTED", "processDate": null, …}
```

and dropped him again at once, after which he read `FREEAGENT`. Writing
`WAIVERS_TRADITIONAL` back put the five others on `WAIVERS` with the Thursday
03:00 clearing time each had before; Williams, dropped while the league had no
waivers, stayed a free agent. Under `FREEAGENCY` the waiver fields kept their
values, as §4.7 of the capability matrix found in an undrafted league. Five
waiver claims another experiment had pending for the Thursday run were still
pending afterwards, and every team's `waiverRank` was unchanged.

The other two systems took as well, each read back and then reverted:
`WAIVERS_TRADITIONAL` with `isUsingAcquisitionBudget: true`, and
`WAIVERS_CONTINUOUS` with a budget.

**Observed: the waiver period is a separate setting.** `waiverHours: 0`, which
reads as the "No Waivers" Waiver Period, was accepted at 00:18. The five
waiting players stayed on `WAIVERS`, with `waiverProcessDate` recomputed to the
Wednesday 03:00 run that had already happened; `waiverHours: 24` restored the
Thursday time. That `0` is the Help Center's "No Waivers" period is
**inferred** from the offered values, 0, 1 and 2 days.

**Observed: the draft lock is real for other settings.** In the same league and
minute, a change of `scoringSettings.scoringType` and one of the WR starter count
were each refused, and nothing changed:

```json
{"messages": ["Settings change cannot be made after draft."],
 "details": [{"type": "SETTINGS_INVALID_DRAFTED", …}]}
```

So the acceptances above are not the endpoint ignoring the draft. Had the
acquisition system been locked, the write would have drawn this refusal. What
ESPN's own interface offers after a draft was not checked.

## 2. The lock time changes in season

**Client bundle.** The fantasy web client's table `locktimeTypes` names four
values: `INDIVIDUAL_GAME` (0), `FIRSTGAME_SCORINGPERIOD` (1),
`INDIVIDUAL_FIRSTGAME_WEEKLY` (2) and `FIRSTGAME_WEEKLY` (4).

**Observed**, in the drafted league at 00:14 on October 15. Writing either of
`rosterSettings.lineupLocktimeType` and `rosterLocktimeType` alone to
`FIRSTGAME_SCORINGPERIOD` was refused with `409
SETTINGS_ROSTER_INVALID_LOCKTYPES`, "Invalid lineup lock type and roster lock
type combination". Writing both to it together was accepted and read back, and
writing both to `INDIVIDUAL_GAME` restored them. Both weekly values were refused
with the same type, alone, together and beside `INDIVIDUAL_GAME`; values not in
the table drew a bare `400 Invalid Input`.

The same pair of writes was accepted in the undrafted league 44 minutes and 2
minutes before its draft (§4), each read back and reverted, so the lock time is
editable through the final hour and after the draft alike.

**Observed: the change governs the current week at once.** At 21:01 on October
15, with Thursday night's game under way, the commissioner set both lock types
to `FIRSTGAME_SCORINGPERIOD`, and team 3 tried to swap Amon-Ra St. Brown,
starting at WR, for Davante Adams on the bench. Neither player's game had
started; St. Brown's team was on a bye:

```json
{"messages": ["Lineup transaction could not be completed, Amon-Ra St. Brown is locked"],
 "details": [{"type": "TRAN_LINEUP_LOCKED", …}]}
```

With both set back to `INDIVIDUAL_GAME` a second later, the same swap returned
`200 EXECUTED`, and the reverse swap restored the lineup. So the setting written
in week 6 locked the week's moves at its first kickoff straight away, and its
removal unlocked them.

## 3. An `O` player may occupy the IR slot

**Observed**, from the third account (team 3) and the commissioner (team 1) at
00:11 to 00:19 on October 15 and 00:41 on October 16, in a league with one IR
slot (`21`) and `allowHealthyIRPlayer: false`:

| Player | `injuryStatus` | Move | Result |
|---|---|---|---|
| Travis Etienne Jr. | `INJURY_RESERVE` | bench to IR | `200 EXECUTED` |
| Roman Wilson, added for this | `OUT` | bench to IR | `200 EXECUTED` |
| Derrick Henry | `ACTIVE` | bench to IR | `409 TRAN_ROSTER_INELIGIBLE_IR_NOT_INJURED` |
| Breece Hall | `DOUBTFUL` | starting RB to IR | `409 TRAN_ROSTER_INELIGIBLE_IR_NOT_INJURED` |
| DeVonta Smith | `QUESTIONABLE` | bench to IR | `409 TRAN_ROSTER_INELIGIBLE_IR_NOT_INJURED` |

Each refusal read "*Player* is not eligible for the IL/IR slot, player is not
injured." The `OUT` and `INJURY_RESERVE` players carried `injured: true` and the
refused ones `injured: false`, which fits the refusal's wording; that the flag is
what decides is **inferred**. Breece Hall's first attempt, at 00:11 on October
15, named slot 20 as his origin though he sat in slot 2; the row is the retry
at 00:41 on October 16 from slot 2, refused the same way. Every player's
`eligibleSlots` listed `21`, so that list does not decide it either.

## 4. A draft list can be edited until the draft starts

`docs/research/espn-draft-api.md` §5.3 measured this for a live snake draft on
August 2: a list written at 01:32 for a draft at 02:15, after its room opened,
was accepted, and the list was refused with `DRAFT_ALREADY_INPROGRESS` once the
draft was running. The autopick article's deadline, midnight the day before,
is about a different draft type, so it was tested on one.

**Observed**, October 15, in league `1612301858`. The commissioner scheduled an
autopick draft for 01:30 at 00:15:

```
POST …/leagues/1612301858/settings  {"draftSettings": {"type": "AUTOPICK", "date": 1792042200000}}
→ 200, {"type": "AUTOPICK", "date": 1792040400000, "availableDate": 1792040400000}
```

ESPN stored 01:00 rather than the 01:30 sent, so the draft was already inside
its final hour, and after midnight the day before, when it was scheduled. Team
1's list, empty before, was then written and read back each time:

| Time | Before the draft | `draftList` sent | Result |
|---|---|---|---|
| 00:15:59 | 44 minutes | `[4027873]` | `200`, stored as sent |
| 00:58:00 | 2 minutes | `[4689334, 4372063]` | `200`, stored as sent |

Both published deadlines, midnight the day before and one hour before, had
passed for both writes, and neither was refused. Together with the snake
measurement, the list is editable until the draft starts. Salary-cap and offline
drafts were not tried, and the refusal once a draft is running was seen for
snake only.

**Observed: the unfilled league's autopick draft was cancelled at its start, not
an hour before.** The league held one joined team of four. A live draft in that
state loses its schedule 60 minutes out (§3.3 of the draft record); this one
kept `date` through every poll up to 00:59:47 and had none at 01:00:03, with no
pick made and `drafted: false`. So the T-60 reset does not reach an autopick
draft, which answers OQ-DRAFT-05, and something cancels it at the start
instead. That the unfilled league is the cause is **inferred**; a full league
was not available to compare. The list was set back to empty afterwards.

## 5. A player dropped soon after his add

ESPN states the rule two ways: added and released on the same day, or rostered
for less than 24 hours. A day could also mean the UTC date or the stretch
between nightly runs, so each probe below crossed exactly one of those
boundaries and no other, and each stayed under 24 hours. The four readings
predict different patterns:

| Probe | Added (Eastern) | Dropped (Eastern) | Crosses | Under 24 hours | Same Eastern date | Same UTC date | Same run day |
|---|---|---|---|---|---|---|---|
| Control | Oct 15 00:15:01 | 00:40:00 | nothing | free agent | free agent | free agent | free agent |
| Run | Oct 15 00:11:29 | 04:00:04 | the run, executed 03:56:46 | free agent | free agent | free agent | waivers |
| UTC | Oct 15 19:30:01 | 20:30:01 | 00:00 UTC | free agent | free agent | waivers | free agent |
| Eastern | Oct 15 23:30:03 | Oct 16 00:30:00 | midnight Eastern | free agent | waivers | free agent | free agent |

**Observed.** Every player read `FREEAGENT` with no `waiverProcessDate`
straight after the drop and again two minutes later, the run probe's recheck
coming an hour late because the recording machine slept. The players were
Deven Thompkins (twice), Roman Wilson and Dillon Bell, each an ordinary `ROSTER`
drop returning `200 EXECUTED`. Only the 24-hour reading predicts all four.

The other half of the rule is already observed: players rostered for days and
dropped by hand went to waivers in `docs/research/espn-waiver-processing.md`
§3. A drop at about 24 hours was not tried, so where exactly the boundary falls
is **untested**.

## 6. What this did not settle

- **The tiebreaker order after the first criterion (C-06).** It needs teams
  tied on record and on the first criterion, which a season produces.
- **How late a stat correction arrives (C-09).** It needs the scores of played
  weeks recorded over the days after them, which nothing here records.
- **The sizes a Standard league is offered at (C-11).** Joining a public league
  is a flow in ESPN's interface, not a settings read.
