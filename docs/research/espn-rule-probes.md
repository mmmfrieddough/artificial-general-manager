# ESPN Rules the Help Center Contradicts, Probed

**Research date:** October 15 and 16, 2026, extended to November 1, 23 and
24, 2026 (§6 to §8), November 24 to December 2, 2026 (§9) and December 15 and
16, 2026 (§10, and the end of §5)
**Status:** Dated observation. Not a specification, and it authorizes no
feature.
**Related:** #485, which this answers for C-02, C-03, C-08, C-10 and C-12 of
`knowledge/espn-mechanics/evidence/contradictions.md`;
`docs/research/espn-read-capability-matrix.md` §4.7 and §7.7, whose
acquisition type changes in an undrafted league and in preseason §1 carries
into week 6; `docs/research/espn-draft-api.md` §5.3,
whose draft list measurement §4 builds on, and OQ-DRAFT-05, which §4 answers;
#525, the IR write that §6 to §8 inform; #577, which §9 answers.
**Method:** Settings, roster moves and transactions POSTed to the ESPN Fantasy
write host from the three test accounts, then read back through `mSettings`,
`mRoster`, `mDraftDetail` and `kona_player_info`. Most of it ran against
`AGM Draft Test 02` (league `2078126874`, four teams, drafted, week 6 of season
2026, `WAIVERS_TRADITIONAL`, `waiverHours: 24`), whose commissioner is the
commissioner account; §4 ran against `AGM Capability Test 03` (league
`1612301858`, four teams with one joined, undrafted). Teams 1, 3 and 4 of the
first league are the commissioner, third and manager accounts. Every setting
changed was set back and read back. §6 to §8 ran against `AGM Test League 6`
(league `2074324012`) and `AGM Test League 5` (league `1861307530`, four teams,
drafted, one IR slot, a 16-player limit, `INDIVIDUAL_GAME` locks,
`allowHealthyIRPlayer: false`, a 24-hour trade review), whose teams 1, 2, 3 and
4 are the commissioner, manager, third and third accounts. §9 ran in
`AGM Test League 4` (league `490040603`, 12 teams, its IR slots raised to three
for it), where `tools/ir-claim-probe` kept a claim standing on every team. §10
ran in `AGM Test League 6` again, whose ten teams it describes, and so did the
end of §5.

**Scope:** whether the settings ESPN locks at the draft can change in season,
which designations the IR slot admits, when a draft list stops being editable,
and when a player dropped soon after his add returns to waivers, and whether
how he arrived changes it; then what a
lock and a full IR slot do to a move into it, what a player left in the slot
after his designation clears stops his team doing, whether a swap repairs it,
and whether a claim outlasts its team's IR player turning healthy; then whether
an add or a claim can put a player straight into the IR slot. §11 names what
this leaves open.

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
`WAIVERS_CONTINUOUS` with a budget. The capability matrix §7.7 had made the
last of these in this league after its draft, in preseason on August 21.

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

So the endpoint enforces the draft lock, and the acquisition system is not
under it. What ESPN's own interface offers after a draft was not checked.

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
`200 EXECUTED`, and the reverse swap restored the lineup.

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
coming an hour late. The players were
Deven Thompkins (twice), Roman Wilson and Dillon Bell, each an ordinary `ROSTER`
drop returning `200 EXECUTED`. Only the 24-hour reading predicts all four.

The other half of the rule is already observed: players rostered for days and
dropped by hand went to waivers in `docs/research/espn-waiver-processing.md`
§3. A drop at about 24 hours was not tried, so where exactly the boundary falls
is **untested**.

**Observed on Wednesday December 16, 2026: players received in a trade go to
waivers.** The four players above were all free agent adds. In the league §10
describes, from 20:42 to 20:48 Eastern with no game of week 15 started, players
who had arrived other ways were dropped with the same `ROSTER` drop and their
status read through `kona_player_info` two or three seconds later, and again
two minutes later for Willis and the trade's two players. Each roster entry
records the way: `acquisitionType` read `DRAFT`, `ADD` or `TRADE`, and a claimed
player read `ADD`, with `acquisitionDate` at the moment the run processed his
claim, 03:28:01 that morning.

| Player | How he arrived | Dropped | Then read |
|---|---|---|---|
| Zach Charbonnet | the October 18 draft | 20:44:44 | `WAIVERS`, clearing Friday 03:00 |
| Sean Tucker | a free agent add, seconds before | 20:44:44 | `FREEAGENT` |
| Kaelon Black | the commissioner's add as league manager, seconds before | 20:44:44 | `FREEAGENT` |
| Malik Willis | a claim filed Tuesday at 20:48, processed at 03:28 | 20:42:02 | `FREEAGENT` |
| George Holani | a claim filed Tuesday at 20:32, processed at 03:28 | 20:45:37 | `FREEAGENT` |
| Khalil Shakir | a trade upheld by the commissioner as league manager at 20:46:17 | 20:46:28 | `WAIVERS`, clearing Friday 03:00 |
| Josh Downs | the other side of the same trade | 20:46:28 | `WAIVERS`, clearing Friday 03:00 |

```
POST {WRITES}/…/leagues/2074324012/transactions/
{"isLeagueManager":false,"teamId":7,"memberId":"{SWID}","type":"ROSTER",
 "executionType":"EXECUTE","scoringPeriodId":15,"items":[
  {"playerId":4373678,"type":"DROP","fromTeamId":7,"toTeamId":0,
   "fromLineupSlotId":20,"toLineupSlotId":-1}]}
→ 200, {"type": "ROSTER", "status": "EXECUTED", …}

GET {READS}/…/leagues/2074324012?view=kona_player_info, Shakir's entry, later that evening
{"status": "WAIVERS", "waiverProcessDate": 1797580800000, "onTeamId": 0}
```

Shakir had been on team 2 since the October 18 draft, and Downs on team 7 since
at least the evening before. The trade needed the deadline moved:
`{"tradeSettings": {"deadlineDate": …}}` from December 2 to December 18 at noon
drew `200`. Writing December 2 back afterwards was refused `409
SETTINGS_TRADE_DEADLINE_INVALID`, "The requested trade deadline is invalid", so
the deadline was left at December 18.

**Observed: the exemption lets a full roster cycle a player through the IR
slot in seconds.** On two teams with 16 outside the slot and the slot empty, the
owner dropped a player who had arrived within the day, added a free agent
designated `INJURY_RESERVE`, moved him into the slot, and added the first player
back:

| Team | Dropped and added back | Moved into the slot | First write to last |
|---|---|---|---|
| 4 | Holani, claimed above | Deshaun Watson | 20:45:37 to 20:45:40 |
| 9 | Justice Hill, a free agent added at 20:45:44 | Drew Lock | 20:45:46 to 20:45:49 |

```
POST {WRITES}/…/transactions/  {…,"teamId":4,"type":"ROSTER","items":[
  {"playerId":4429835,"type":"DROP","fromTeamId":4,"toTeamId":0,"fromLineupSlotId":20,"toLineupSlotId":-1}]}
→ 200, EXECUTED
POST {WRITES}/…/transactions/  {…,"teamId":4,"type":"FREEAGENT","items":[
  {"playerId":3122840,"type":"ADD","fromTeamId":0,"toTeamId":4,"fromLineupSlotId":-1,"toLineupSlotId":20}]}
→ 200, EXECUTED
POST {WRITES}/…/transactions/  {…,"teamId":4,"type":"ROSTER","items":[
  {"playerId":3122840,"type":"LINEUP","fromLineupSlotId":20,"toLineupSlotId":21}]}
→ 200, EXECUTED
POST {WRITES}/…/transactions/  {…,"teamId":4,"type":"FREEAGENT","items":[
  {"playerId":4429835,"type":"ADD","fromTeamId":0,"toTeamId":4,"fromLineupSlotId":-1,"toLineupSlotId":20}]}
→ 200, EXECUTED
```

Both rosters read back 16 outside the slot, the new player in it and the first
one on the bench. Adding back Charbonnet, drafted and dropped a minute earlier,
was refused `409 TRAN_PLAYER_NOT_FREEAGENT`, "Zach Charbonnet is not a free
agent".

**Derived.** Every player who came from the unrostered pool, by a free agent
add, a claim or a league manager's add, went to free agency when dropped within
a day of arriving, and both players received in the trade went to waivers
though they had arrived seconds before. The claimed players were dropped about
17 hours after the run that processed their claims, Holani 24 hours and 13
minutes after his claim was filed, which fits a clock from the run under ESPN's
stated 24 hours. Since where the boundary falls is untested, a clock from the
filing with a later boundary is not ruled out.

**Untested:** whether the trade result follows the roster entry's
`acquisitionType` or how long the player had been rostered by anyone, since both
trade players had been on rosters for more than a day; a player traded within a
day of leaving the pool would separate the two. Also where the 24 hours end for
a claimed player, and the cycle with a claim, or under continuous waivers, in
place of the free agent add.

## 6. A locked player cannot enter the IR slot, and a full slot takes a swap

**Observed: a lock stops a move into the slot.** At 11:42 Eastern on Sunday
November 1, in week 8, with Thursday's Carolina at Green Bay game over and
Sunday's games not yet started, the third account moved two of its bench players
designated `INJURY_RESERVE` into an empty IR slot in league `2074324012`, one
from each team in Thursday's game, and a third player designated the same way
whose game had not started:

| Team | Player | `rosterLocked` | Move | Result |
|---|---|---|---|---|
| 5 | Jayden Reed (Green Bay) | `true` | bench to IR | `409 TRAN_ROSTER_LOCKED` |
| 10 | Jonathon Brooks (Carolina) | `true` | bench to IR | `409 TRAN_ROSTER_LOCKED` |
| 5 | Romeo Doubs (New England) | `false` | bench to IR | `200 EXECUTED` |

```json
{"messages": ["Roster transaction could not be completed, Jayden Reed is locked"],
 "details": [{"type": "TRAN_ROSTER_LOCKED", "resolution": null, …}]}
```

Reed and Doubs were on the same team, moving into the same empty slot, so the
lock is the one difference between a refusal and an execution. Both locked
players were still locked three days after their game ended, a game neither
played in. The record is the same `ROSTER` transaction with `LINEUP` items
that §3 used, `fromLineupSlotId: 20`, `toLineupSlotId: 21`.

**Observed: with the bench full and the slot occupied, only a swap gets
through.** Five minutes later in league `1861307530`, team 1 put DeVonta Smith,
designated `OUT`, into its empty IR slot, then added a free agent, Will
Reichard, which left 16 players outside the slot and Smith in it. The add went
through at 16 because the slot is outside the limit: the same add before Smith
moved, with 16 players and the slot empty, was refused `409
TRAN_ROSTER_LIMIT_EXCEEDED_ONE`, "Too many players on roster (maximum 16)."
Then, with Breece Hall, designated `OUT`, on the bench:

| Items in one transaction | Result |
|---|---|
| Smith, IR to bench | `409 TRAN_ROSTER_LIMIT_EXCEEDED_ONE`, "Too many players on roster (maximum 16)." |
| Hall, bench to IR | `409 TRAN_ROSTER_SLOT_LIMIT_EXCEEDED`, "Too many players in the IR slot (maximum 1)" |
| Hall, bench to IR, and Smith, IR to bench | `200 EXECUTED` |

```
POST {WRITES}/…/leagues/1861307530/transactions/
{"isLeagueManager":false,"teamId":1,"memberId":"{SWID}","type":"ROSTER",
 "executionType":"EXECUTE","scoringPeriodId":8,"items":[
  {"playerId":4427366,"type":"LINEUP","fromLineupSlotId":20,"toLineupSlotId":21},
  {"playerId":4241478,"type":"LINEUP","fromLineupSlotId":21,"toLineupSlotId":20}]}
→ 200, {"status": "EXECUTED", "type": "ROSTER", …}
```

So each half is judged against the roster the other half leaves. ESPN's help
article on moving players on and off the slot puts this case on its IR/IL
screen, where a full slot means activating a player to make the change. The
player leaving the slot here was `OUT`, still eligible; §8 swaps out a healthy
one.

**Observed: the healthy-player setting is accepted and not stored.** At
11:46, in league `1861307530` before Smith went in, the commissioner wrote
`{"rosterSettings": {"allowHealthyIRPlayer": true}}` to the league's settings
and drew `200`, and a move of Javonte Williams, `ACTIVE`, from team 1's bench
into its empty slot straight after was refused `409
TRAN_ROSTER_INELIGIBLE_IR_NOT_INJURED`, as in §3. The setting was written back
to `false`. It was not read back then. At 10:47 p.m. on November 24, in the
same league, `allon`, the only view carrying it, read `false`; a move of Justin
Jefferson, `ACTIVE`, into team 2's empty slot was refused the same way; the same
write drew `200`; `allon` still read `false`; the move was refused again.

## 7. A healthy player left in the IR slot

**Observed: nobody repairs it.** Hall stayed in team 1's IR slot after §6.
On Monday November 23, in week 11, he read `injuryStatus: ACTIVE`,
`injured: false`, still in slot 21, with 16 players outside it. When his
designation cleared was not recorded, but he scored 16.0 points in week 11's
Sunday game, so he was playing while he sat there, and nothing had moved him
out of the slot. Nothing in `mTeam` flags the roster either: team 1 read the
same fields as the others, `isTransactionLocked: false` among them. Sunday's
games were over and Monday's not started, so Hall, whose game was Sunday's, read
`rosterLocked: true`, as did most players; every player whose lock mattered
below is named as locked or not.

**Observed, from 13:39 to 13:58 Eastern.** Every write is team 1's own unless
it says otherwise, and every refusal marked "IR" is this one:

```json
{"messages": ["No adds allowed until ineligible player in IL/IR slot is moved."],
 "details": [{"type": "TRAN_ROSTER_ADD_IR_VIOLATION", "resolution": null, …}]}
```

| Outside IR | Attempt | Result |
|---|---|---|
| 16 | Puka Nacua, unlocked, from a WR slot to the bench, then back | `200 EXECUTED`, both |
| 16 | Add Christian Watson, an unlocked free agent | IR |
| 16 | Add Watson, dropping Quinshon Judkins, unlocked | IR |
| 16 | Claim George Kittle, locked, off waivers, dropping Judkins | IR |
| 16 | Claim Chuba Hubbard, locked, off waivers, no drop | IR |
| 16 | Drop Will Reichard, locked | `409 TRAN_ROSTER_LOCKED` |
| 16 | Offer Jayden Daniels for team 2's Jason Myers, both unlocked | IR |
| 16 | Offer Daniels for Myers and Bijan Robinson | IR |
| 16 | Offer Hall for Robinson | `409 TRAN_ROSTER_LIMIT_EXCEEDED_ONE` |
| 16 | Team 2 offers Myers for London | `409 TRAN_ROSTER_POSITION_LIMIT_EXCEEDED`, "Too many players with default position WR (maximum 8).", team 2 holding eight |
| 16 | Team 2 offers Myers for Daniels | `200`, pending |
| 16 → 15 | Drop Judkins | `200 EXECUTED` |
| 15 | Add Watson | IR |
| 15 | Claim Kittle, no drop | IR |
| 15 | Offer Daniels for Myers | IR |
| 15 | Offer Hall for Robinson | `200`, pending |
| 15 | Offer Hall and Daniels for Robinson and Myers, the offer above pending | `409 TRAN_ROSTER_LIMIT_EXCEEDED_TRADE_RESERVED_ONE` |
| 15 | Accept team 2's offer of Myers for Daniels | IR |
| 15 | The commissioner adds Watson as league manager, the Hall offer pending | `409 TRAN_ROSTER_LIMIT_EXCEEDED_TRADE_RESERVED_ONE` |
| 15 → 16 | The same, the Hall offer withdrawn | `200 EXECUTED` |

The league manager's add was `"isLeagueManager": true` from the commissioner's
own account, in the same body an owner's add takes. Watson was dropped again,
leaving 15. Then:

| Outside IR | Attempt | Result |
|---|---|---|
| 15 | Offer Hall for Robinson | `200`, pending |
| 15 | Team 2 accepts it | `200`, `TRADE_ACCEPT` |
| 15 | The commissioner upholds it as league manager | `409 TRAN_TRADE_UPHOLD_ROSTER_LOCKED`, "Breece Hall is locked" |
| 15 | Offer Hall and Daniels for A.J. Brown and Myers | `409 TRAN_ROSTER_PLAYER_TRADE_LOCKED`, "Breece Hall is trade locked." |
| 15 | Offer Hall and Daniels for Myers | the same |
| 15 → 14 | Drop Drake London, unlocked | `200 EXECUTED` |
| 14 | Offer Hall and Daniels for Brown and Myers | the same |
| 14 | Offer Daniels for Myers | IR |
| 14 | The commissioner vetoes the accepted trade as league manager | `200 EXECUTED`; its review record, due to process at 13:41 the next day, read `CANCELED`, and Hall `tradeLocked: false` |
| 14 | Offer Hall and Daniels for Brown and Myers | `200`, pending |
| 14 | Offer Hall and Daniels for Myers | `200`, pending |
| 14 | Team 2 accepts the first | `200`, `TRADE_ACCEPT` |

In the second of team 2's acceptance the league gained a `CANCEL` record against
each other pending offer sharing a player with the accepted one: team 1's offer
of Hall and Daniels for Myers, and team 2's earlier offer of Myers for Daniels.
The accepted trade was then vetoed by the commissioner the same way, at 13:57.

**Derived from the two tables.**

- **The refusal is the team's, and it follows the IR player.** Every add,
  claim, offer and acceptance by team 1 that would have left Hall in the slot
  was refused, whatever the roster count and whether or not a drop came with
  it. Had the rule been about roster room, the add with a drop at 16 and every
  attempt at 15 would have gone through. Every offer sending Hall away was
  accepted wherever the incoming players fit and no other trade held the place
  or Hall.
- **A trade sending him away is judged on the roster it leaves.** Hall for
  Robinson at 16 was refused on the roster limit and accepted at 15: Hall's
  place is outside the limit, so his leaving frees nothing for the arrival.
- **The IR check comes before the roster limit.** At 16, the owner's first
  add of Watson, then a free agent, drew the IR refusal, not the limit.
- **Other teams can still deal with his team.** Team 2's offer to
  team 1 and team 2's acceptance of team 1's offer both went through; only
  team 1's acceptance was refused.
- **Lineup moves and drops are not acquisitions** and were untouched.
- **A league manager's add to his own team is not checked.** Whether that
  holds for an add the league manager makes for another team was not tried.
- **A pending offer holds the open place it would fill**, against the league
  manager's add and against a second offer alike.
- **Acceptance locked Hall, the proposer's player, against further offers**
  until the trade ended, and cancelled both other offers sharing players with
  it. Whether the other side's players are locked the same way was not tried.
  A league manager's veto ended the trade at once, and the lock with it.

**Untested here:** whether Hall's own lock played a part, which §8 settles; a
claim filed before the IR player turned healthy, which ESPN's waiver article
says goes through; and a trade sending him away executing.

## 8. The slot repaired, with its occupant unlocked

**Observed: the refusals do not depend on the occupant's lock.** Just before
9:18 Eastern on Tuesday November 24, with week 12 open, Hall read `rosterLocked`,
`lineupLocked` and `tradeLocked` all `false`, still `ACTIVE` in team 1's IR
slot, with 14 players outside it and no trade pending. Every unrostered player
sat on waivers until Wednesday's run, so the add below names a player on
waivers, beside the same add from a team whose roster is valid. "IR" is §7's
`TRAN_ROSTER_ADD_IR_VIOLATION`.

| Outside IR | Attempt | Result |
|---|---|---|
| 14 | Add Christian Watson, on waivers | IR |
| | Team 3 adds Watson | `409 TRAN_PLAYER_NOT_FREEAGENT`, "Christian Watson is not a free agent" |
| 14 | Claim George Kittle, no drop | IR |
| 14 | Offer Jayden Daniels for team 2's Jason Myers | IR |
| 14 | Team 2 offers Myers for Daniels | `200`, pending |
| 14 | Accept that offer | IR |

Each answer is the one §7 drew with Hall locked. Team 1's add also shows the IR
check coming before the check that the player is a free agent.

**Observed: a swap with a healthy player leaving repairs the roster.** The
commissioner, as league manager, then added Kittle and Chuba Hubbard to team 1,
both on waivers, and both executed at once, leaving 16 outside the slot. Then,
with Puka Nacua, designated `INJURY_RESERVE` and unlocked, in a WR slot:

| Items in one transaction | Result |
|---|---|
| Hall, IR to bench | `409 TRAN_ROSTER_LIMIT_EXCEEDED_ONE`, "Too many players on roster (maximum 16)." |
| Nacua, WR slot to IR | `409 TRAN_ROSTER_SLOT_LIMIT_EXCEEDED`, "Too many players in the IR slot (maximum 1)" |
| Hall, IR to bench, and Nacua, WR slot to IR | `200 EXECUTED` |

```
POST {WRITES}/…/leagues/1861307530/transactions/
{"isLeagueManager":false,"teamId":1,"memberId":"{SWID}","type":"ROSTER",
 "executionType":"EXECUTE","scoringPeriodId":12,"items":[
  {"playerId":4427366,"type":"LINEUP","fromLineupSlotId":21,"toLineupSlotId":20},
  {"playerId":4426515,"type":"LINEUP","fromLineupSlotId":4,"toLineupSlotId":21}]}
→ 200, {"status": "EXECUTED", "type": "ROSTER", …}
```

Read back, Nacua was in the slot and Hall on the bench.

**Observed: the repaired team acquires and trades at once.** Seconds after the
swap, with Nacua in the slot and 16 outside it:

| Outside IR | Attempt | Result |
|---|---|---|
| 16 | Add Watson, dropping Will Reichard | `409 TRAN_PLAYER_NOT_FREEAGENT`, team 3's answer above |
| 16 | Claim Watson, dropping Reichard | `200`, pending |
| 16 | Offer Daniels for Myers | `200`, pending |
| 16 | Accept team 2's offer of Myers for Daniels, made while the roster was invalid | `200`, `TRADE_ACCEPT` |

The acceptance put the trade under review, due to process at 9:18 the next
morning, gained a `CANCEL` record against team 1's own pending offer of Daniels
for Myers, and left both Daniels and Myers reading `tradeLocked: true`. The
commissioner vetoed the trade as league manager, and team 1 withdrew the claim
with a `WAIVER` transaction of `executionType: CANCEL` naming it in
`relatedTransactionId`, which left nothing pending.

**Derived.**

- **The block follows the occupant's designation, not his lock.** Unlocked, he
  drew §7's refusal for each kind of move tried: an add, a claim, an offer and
  an acceptance, at 14 outside the slot.
- **A swap is how a full roster is repaired.** Activation alone is refused at
  16, and moving a healthy occupant out and an eligible player in, in one
  transaction, executes, each half judged on the roster the other leaves, as in
  §6.
- **Repair restores the team at once.** The claim, the offer and the acceptance
  went through seconds later.
- **An offer made to the team while it was invalid survives the repair** and
  can be accepted after it.
- **Both sides' players read trade-locked once a trade is accepted.** Offering
  the accepting team's player again was not tried.
- **A league manager's add takes a player off waivers at once**, where an
  owner's add of a player on waivers is refused as not a free agent.

## 9. A claim outlasts its team's IR player turning healthy

ESPN's two waiver articles disagree on a claim filed while the IR player was
eligible, when he turns healthy before the run (C-13). The timing cannot be
arranged, so from November 24 `tools/ir-claim-probe` kept every team in a
12-team league holding three IR players designated `OUT` or `INJURY_RESERVE`,
one open roster spot, and one waiver claim with no drop, filing a new claim each
morning for every team with none pending and touching no team whose claim was
still waiting. It read the rosters every five minutes, so each change to an IR
player's designation is timed to that.

**Observed: 41 claims, all executed, at five runs:** 12 at 03:30:33 on Wednesday
November 25, 10 at 03:51:57 on Thursday, 6 at 03:11:37 on Friday, 1 at 03:56:05
on Saturday, and 12 at 03:48:47 on Wednesday December 2. Each outcome is the
`PROCESS` record ESPN's nightly task wrote naming the claim in
`relatedTransactionId`. The last 12 had been filed on Thursday, Friday and
Saturday for players whose games had started, who stay on waivers until the
Wednesday after the week turns.

**Observed: two of those 12 were decided with a healthy player in the team's IR
slot.** All times Eastern:

| Team | Claim filed | IR players then | What changed before the run | Outcome |
|---|---|---|---|---|
| 10 | Thu Nov 26, 06:02, for Tyler Higbee | Raheim Sanders, Andrei Iosivas and Jake Tonges, all `INJURY_RESERVE` | Sanders read `ACTIVE` from Sat Nov 28, 14:12. Iosivas read `QUESTIONABLE` from Sat 16:07 and `ACTIVE` from Sun Nov 29, 11:41 | `EXECUTED`, Wed Dec 2, 03:48:47 |
| 11 | Fri Nov 27, 06:04, for Dameon Pierce | Elijah Arroyo and Jeremy McNichols, `INJURY_RESERVE`, and Tyler Badie, `QUESTIONABLE` | Badie read `ACTIVE` from Fri Nov 27, 13:41 | `EXECUTED`, Wed Dec 2, 03:48:47 |

```json
{"type": "WAIVER", "status": "EXECUTED", "executionType": "PROCESS",
 "memberId": "NightlyLeagueUpdateTaskProcessor", "teamId": 10,
 "scoringPeriodId": 13, "relatedTransactionId": "7202dac6-…",
 "items": [{"playerId": 2573401, "type": "ADD", "toLineupSlotId": 20, …}]}
```

Sanders, Iosivas and Badie were still in their slots, still `ACTIVE`, at the
last read before the run and at the first after it, and stayed there until the
probe dropped them at 06:04 that morning. So the three had been healthy in an
IR slot for between two and five days when the run reached their teams' claims,
and both claims went through.

**Derived.** The IR slot is checked when a claim is filed (§7, where a claim
filed with a healthy player in the slot was refused at once) and not when it is
processed. Of ESPN's two articles, "the claim will go through as normal" is the
one that holds for a claim filed in time.

**Untested:** a claim with a drop, a budget bid, and a league whose IR slots
were not raised in season. Every claim here was a plain claim into an open
roster spot under traditional waivers.

## 10. An add or a claim aimed at the IR slot

Whether a team can take an injured player straight into its IR slot, so that a
full roster with the slot empty needs no drop.

**Observed** on Tuesday December 15 from 20:28 to 20:48 Eastern in
`AGM Test League 6` (league `2074324012`, ten teams, one IR slot, a 16-player
limit, `INDIVIDUAL_GAME` locks, `WAIVERS_TRADITIONAL` with `waiverHours: 24`),
whose team 1 is the commissioner's, team 7 the manager's and the rest the third
account's. Week 15 was open and none of its games had started, so no player was
locked. The run that opened the week had put every unrostered player on waivers
until Wednesday's, so the adds ran with the acquisition system switched to
`FREEAGENCY`, as §1 did, and the claims after it was switched back. That
returned the 906 waiting players to waivers with their Wednesday 03:00 clearing
time, and the three dropped in between stayed free agents, as in §1. Every
plain add and claim was the body the adapter sends with `toLineupSlotId`
varied, and every roster was read back through `mRoster` three seconds after
the write.
"Outside" counts the players outside the IR slot, whose limit is 16.

```
POST {WRITES}/…/leagues/2074324012/transactions/
{"isLeagueManager":false,"teamId":2,"memberId":"{SWID}","type":"FREEAGENT",
 "executionType":"EXECUTE","scoringPeriodId":15,"items":[
  {"playerId":4241474,"type":"ADD","fromTeamId":0,"toTeamId":2,
   "fromLineupSlotId":-1,"toLineupSlotId":21}]}
→ 200, {"type": "FREEAGENT", "status": "EXECUTED", …, "items": [
        {"playerId": 4241474, "type": "ADD", "fromTeamId": 0, "toTeamId": 2,
         "fromLineupSlotId": -1, "toLineupSlotId": 20, …}]}
```

**Observed: an add lands where ESPN puts it.**

| Team | Outside, before | Added | Slot asked | Result | Landed |
|---|---|---|---|---|---|
| 2 | 15, the slot empty | Brian Robinson Jr., `INJURY_RESERVE` | 21 | `200 EXECUTED` | bench |
| 4 | 15, the slot empty | Jonah Coleman, `ACTIVE` | 21 | `200 EXECUTED` | bench |
| 2 | 15, Robinson in the slot | Jaylin Noel, `INJURY_RESERVE` | 21 | `200 EXECUTED` | bench |
| 4 | 15, an RB slot open, the bench full | Emmett Johnson, `ACTIVE` | 20 | `200 EXECUTED` | the open RB slot |
| 4 | 14, an RB slot open, a bench place free | Braelon Allen, `ACTIVE` | 20 | `200 EXECUTED` | the open RB slot |

Each executed record names the slot its player landed in rather than the one
asked for. Coleman, `ACTIVE`, drew no refusal for naming the slot. Before him an
add of Jordyn Tyson, `ACTIVE`, to slot 21 for the same team, then holding eight
WRs, was refused `409 TRAN_ROSTER_POSITION_LIMIT_EXCEEDED`, "Too many players
with default position WR (maximum 8)."

**Observed: a full roster refuses the add, whatever slot it names.**

| Team | Outside, before | Attempt | Result |
|---|---|---|---|
| 3 | 16, the slot empty | Add Malik Washington, `INJURY_RESERVE`, to slot 21 | `409 TRAN_ROSTER_LIMIT_EXCEEDED_ONE`, "Too many players on roster (maximum 16)." |
| 8 | 16, the slot empty | Add Dontayvion Wicks, `INJURY_RESERVE`, to the bench | the same |
| 6 | 16, the slot empty | Add Keenan Allen, `ACTIVE`, to slot 21 | the same |
| 9 | 16, the slot empty | The commissioner adds Deshaun Watson, `INJURY_RESERVE`, to slot 21 as league manager | the same |
| 2 | 16, Robinson in the slot | Add Chimere Dike, `INJURY_RESERVE`, to slot 21, dropping Robinson from it | the same |

Every one of these refusals, the league manager's included, carried the
resolution "You must drop at least 1 player to clear your roster for the
incoming player."

**Observed: the move into the slot cannot travel with the acquisition.** Each
team was at 16 outside with the slot empty:

| Team | Type | Items | Result |
|---|---|---|---|
| 3 | `FREEAGENT` | Add Washington to the bench; move him from the bench to 21 | `409 TRAN_INVALID_MOVETYPE`, "MoveType LINEUP is not supported for TransactionType FREEAGENT." |
| 8 | `FREEAGENT` | Add Wicks to the bench; move De'Zhaun Stribling, `INJURY_RESERVE`, from the bench to 21 | the same |
| 6 | `FREEAGENT` | Add Keenan Allen to the bench; move Jadarian Price, `INJURY_RESERVE`, from the bench to 21 | the same |
| 3 | `ROSTER` | Add Washington to the bench; move him from the bench to 21 | `409 TRAN_INVALID_MOVETYPE`, "MoveType ADD is not supported for TransactionType ROSTER." |
| 3 | `ROSTER` | Add Washington to slot 21 | the same |
| 9 | `WAIVER` | Claim Drew Lock to the bench; move Davante Adams, `INJURY_RESERVE`, from a WR slot to 21 | `409 TRAN_INVALID_MOVETYPE`, "MoveType LINEUP is not supported for TransactionType WAIVER." |

**Observed: dropping a healthy occupant in the same add does not lift his
block.** Team 5 still held Romeo Doubs in its slot, moved there in §6 while
designated `INJURY_RESERVE` and now `ACTIVE`, with 15 outside. "IR" is §7's
`TRAN_ROSTER_ADD_IR_VIOLATION`:

| Attempt | Result |
|---|---|
| Add George Holani, `INJURY_RESERVE`, to the bench | IR |
| Add James Conner, `INJURY_RESERVE`, to slot 21, dropping Doubs from it | IR |
| Claim Conner to slot 21, dropping Doubs from it | IR |

**Observed: the claims filed.** Under traditional waivers again, each with
`bidAmount: 0`:

| Team | Outside, at filing | Claim | Result |
|---|---|---|---|
| 3 | 16, the slot empty | Washington to slot 21, no drop | `409 TRAN_ROSTER_LIMIT_EXCEEDED_ONE` |
| 6 | 16, the slot empty | Wicks to the bench, no drop | the same |
| 2 | 16, Robinson in the slot | Dike to slot 21, dropping Robinson from it | the same |
| 4 | 15, the slot empty, every starting slot filled | Holani to slot 21 | `200`, pending |
| 10 | 15, the slot empty | Tyler Allgeier, `ACTIVE`, to slot 21 | `200`, pending |
| 1 | 15, Terrance Ferguson, `INJURY_RESERVE`, in the slot | Michael Penix Jr., `INJURY_RESERVE`, to slot 21 | `200`, pending |
| 8 | 15, Stribling in the slot | Christian Kirk, `INJURY_RESERVE`, to slot 21 | `200`, pending |
| 6 | 15, Price in the slot | Kendrick Bourne, `INJURY_RESERVE`, to the bench | `200`, pending |
| 7 | 14, an RB slot open, a bench place free | Dylan Sampson, `ACTIVE`, to the bench | `200`, pending |
| 9 | 15, the slot empty | First Malik Willis, `INJURY_RESERVE`, to slot 21; then Justice Hill, `ACTIVE`, to the bench | `200`, pending, `subOrder` 1 and 2 |
| 3 | 15, the slot empty | First Alvin Kamara, `ACTIVE`, to the bench; then Drew Lock, `INJURY_RESERVE`, to slot 21 | `200`, pending, `subOrder` 1 and 2 |

The last two rows were filed at 20:48, each team's second claim accepted with
its first pending and one place open.

Straight after filing, teams 8 and 6 moved Stribling and Price from the slot to
the bench, which left each at 16 outside with the slot empty for the run. A
pending claim keeps the slot it named:

```
POST {WRITES}/…/leagues/2074324012/transactions/
{"isLeagueManager":false,"teamId":4,"memberId":"{SWID}","type":"WAIVER",
 "executionType":"EXECUTE","scoringPeriodId":15,"bidAmount":0,"items":[
  {"playerId":4429835,"type":"ADD","fromTeamId":0,"toTeamId":4,
   "fromLineupSlotId":-1,"toLineupSlotId":21}]}
→ 200, {"type": "WAIVER", "status": "PENDING", "isPending": true, …, "items": [
        {"playerId": 4429835, "type": "ADD", …, "toLineupSlotId": 21, …}]}
```

`mPendingTransactions` read each back the same way, its `processDate` at
Wednesday's 03:00 run.

**Observed: the claims decided.** The run of Wednesday December 16 processed
every claim at 03:28:01 Eastern, each outcome the `PROCESS` record ESPN's
nightly task wrote naming the claim in `relatedTransactionId`, and each roster
read back that evening:

| Team | Claim | Outcome | Landed |
|---|---|---|---|
| 4 | Holani to slot 21, a bench place free | `EXECUTED` | bench |
| 10 | Allgeier, `ACTIVE`, to slot 21, a bench place free | `EXECUTED` | bench |
| 1 | Penix to slot 21, Ferguson in the slot, a bench place free | `EXECUTED` | bench |
| 7 | Sampson to the bench, an RB slot and a bench place free | `EXECUTED` | the open RB slot |
| 8 | Kirk to slot 21, 16 outside, the slot empty | `FAILED_ROSTERLIMIT` | |
| 6 | Bourne to the bench, 16 outside, the slot empty | `FAILED_ROSTERLIMIT` | |
| 9 | Willis to slot 21, first of two, one place free | `EXECUTED` | bench |
| 9 | Hill to the bench, second | `FAILED_ROSTERLIMIT` | |
| 3 | Kamara to the bench, first of two, one place free | `EXECUTED` | bench |
| 3 | Lock to slot 21, second | `FAILED_ROSTERLIMIT` | |

```json
{"type": "WAIVER", "status": "FAILED_ROSTERLIMIT", "executionType": "PROCESS",
 "memberId": "NightlyLeagueUpdateTaskProcessor", "teamId": 8,
 "scoringPeriodId": 15, "relatedTransactionId": "c4896f25-…",
 "items": [{"playerId": 3895856, "type": "ADD", "toLineupSlotId": 21, …}]}
{"type": "WAIVER", "status": "EXECUTED", "executionType": "PROCESS",
 "memberId": "NightlyLeagueUpdateTaskProcessor", "teamId": 4,
 "scoringPeriodId": 15, "relatedTransactionId": "0ed4c4e3-…",
 "items": [{"playerId": 4429835, "type": "ADD", "toLineupSlotId": 20, …}]}
```

A failed record keeps the slot its claim asked for; an executed one names the
slot its player landed in, as an executed add does.

**Derived.**

- **Nothing is acquired straight into the IR slot.** Every add and claim
  naming slot 21 that executed landed on the bench, and one naming the empty
  slot from a full roster was refused or failed, the league manager's add
  included. Had the slot been honoured, team 4's, 10's and 1's players would
  have read slot 21 (or team 1's claim failed on a full slot), team 8's claim
  and team 3's second would have executed into the empty slot, and team 9's
  second would have taken the bench place its first left free; none did.
- **A player arriving with a starting slot open takes it.** All three such
  arrivals, two adds and a claim, each named the bench and took the open RB
  slot, one with a bench place free. A request naming slot 21 with a starting
  slot open was not tried.
- **An acquisition needs a place outside the slot, both when it is filed and
  when it runs.** A full roster refused the add and the claim at once, whatever
  slot either named, and a claim filed with a place open failed at the run
  once the place was gone, with the slot empty. Dropping the slot's own
  occupant frees nothing, since his place was never counted.
- **So one open place takes one player per run.** Two claims against one place
  are both accepted when filed, and once the first executes the second fails
  at the run, whichever of them names the slot. A first claim that fails, for
  a player another team took, was not tried; it would leave the place open. Filling the slot and the place in one run needs the
  slot filled from the roster first, which opens a second place.
- **The move into the slot is always its own transaction.** `FREEAGENT` and
  `WAIVER` refuse a `LINEUP` item and `ROSTER` refuses an `ADD`.
- **Clearing a healthy occupant is also its own transaction.** An add or a
  claim that drops him is refused on his account, so the check reads the
  roster before the transaction, not the one it would leave.
- **Activating the slot's occupant before the run kills a claim that needed
  his place**, as ESPN's waiver article says: team 6's claim, filed with a
  place open, failed once activation took it.

**Untested:** a budget bid, a league with more than one IR slot, and whether
ESPN's own claim screen offers a slot at all; every request here was made
through the API.

## 11. What this did not settle

- **The tiebreaker order after the first criterion (C-06).** It needs teams
  tied on record and on the first criterion, which a season produces.
- **How late a stat correction arrives (C-09).** It needs the scores of played
  weeks recorded over the days after them, which nothing here records.
- **The sizes a Standard league is offered at (C-11).** Joining a public league
  is a flow in ESPN's interface, not a settings read.
