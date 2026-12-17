# ESPN Position Limits, Probed

**Research date:** December 15 and 16, 2026
**Status:** Dated observation. Not a specification, and it authorizes no feature.
**Related:** #723, which this answers; the `…positionLimits` row of `docs/research/espn-read-capability-matrix.md`; `ROST-C02`, `ROST-C08`, `ROST-C09`, `ROST-C13`, `WAIV-C16`, `WAIV-C17`, `WAIV-C23`, `TRAD-C17`, `TRAD-C18`, `LSET-C03`, `LSET-C05` and `DRFT-C05` in `knowledge/espn-mechanics/`.
**Method:** Settings, roster moves, claims, adds, and trade writes POSTed to the ESPN Fantasy write host from the three test accounts by short scripts run by hand, each request and answer kept with its time to the second; their printed output is the record. Everything ran in `AGM Test League 3` (league `1218995542`: four teams, drafted, scoring period 15, `INDIVIDUAL_GAME` locks, one IR slot, a trade deadline in 2027), except §1's partial write, in `AGM Test League 5` (league `1861307530`). Team 1 is the commissioner's, team 2 the manager's, and teams 3 and 4 the third account's. All times are Eastern.

**Scope:** what `rosterSettings.positionLimits` holds and how a write changes it; what a limit counts; what ESPN checks, and when, for a lineup move, a drop, an add, a waiver claim, and a trade; and what a team left over a lowered limit can still do. §8 names what this leaves open.

**Why these leagues:** ESPN refused to create a league for the purpose. On December 15 the commissioner's `POST …/seasons/2026/segments/0/leagues` answered `409 SEASON_LEAGUE_CREATION_NOT_ALLOWED`, "League creation is not allowed at this time". So nothing here ran in a league configured before its draft, and autopick against a limit (`DRFT-C05`) was not tried.

## 1. The map is keyed by position, `-1` is no limit, and a write replaces it whole

**Observed, League 3 at 21:13:43**, `settings.rosterSettings.positionLimits` from `?view=mSettings`:

```json
{"0": 0, "1": 4, "2": 8, "3": 8, "4": 3, "5": 3, "6": -1, "7": -1, "8": -1, "9": -1, "10": -1, "11": -1, "12": -1, "13": -1, "14": -1, "15": -1, "16": 3, "17": -1}
```

The keys are `defaultPositionId`s rather than slot ids: `1` QB, `2` RB, `3` WR, `4` TE, `5` K, and `16` D/ST, the ids the players carry. Every refusal below names "default position" and the position, and each limit set in §2 to §6 bound the players carrying that id. No player in the league's pool carried id `0`.

**Observed, League 5 at 21:03:20.** The commissioner's write

```json
POST …/leagues/1861307530/settings
{"rosterSettings": {"positionLimits": {"5": 2, "16": 2}}}
```

answered `200`, and the map read back as `{"5": 2, "16": 2}`: every other key was gone. The whole map, written at 21:03:30 with the same two values, answered `200` and read back whole. A write replaces the map rather than merging into it. What ESPN enforces for a position whose key is missing was not tried; the map stood that way for ten seconds.

**Observed, §4: `-1` is no limit.** At a kicker limit of `1` a team was refused a second kicker, and at `-1` the same offer was taken.

## 2. ESPN checks the whole roster a move would leave, at every position

The RB limit was lowered from 8 to 5 at 21:13:55, answered `200`, and read back, while teams 1 and 4 each held six running backs, none in IR. Nothing moved on either roster. Then, from team 1:

| Time | Write | Result |
|---|---|---|
| 21:14:14 | Offer WR Tee Higgins for team 2's WR George Pickens | `409`, below |
| 21:14:15 | Swap WR Nico Collins from the bench into a WR slot and Justin Jefferson out | `409`, the same |
| 21:14:15 | Offer RB D'Andre Swift for team 2's RB Kyren Williams | `409`, the same |
| 21:14:16 | Offer Swift for Pickens, leaving team 1 five running backs and team 2 six | `200`, pending; withdrawn |
| 21:14:32 | Drop Higgins | `409`, the same |
| 21:14:33 | Drop Swift | `200 EXECUTED` |

Team 4 dropped RB Javonte Williams at 21:14:34, `200 EXECUTED`. Every refusal was this one, with team 1 in `metaData`:

```json
{"messages": ["Too many players with default position RB (maximum 5)."],
 "details": [{"message": "Too many players with default position RB (maximum 5).",
              "shortMessage": "Too many players with default position RB (maximum 5).",
              "resolution": "You must drop a player with default position RB to clear your roster for the incoming players.",
              "type": "TRAN_ROSTER_POSITION_LIMIT_EXCEEDED",
              "metaData": {"teamid": "1"}}]}
```

The lineup swap that drew it:

```json
{"isLeagueManager": false, "teamId": 1, "memberId": "{SWID}", "executionType": "EXECUTE", "type": "ROSTER", "scoringPeriodId": 15,
 "items": [{"playerId": 4258173, "type": "LINEUP", "fromLineupSlotId": 20, "toLineupSlotId": 4},
           {"playerId": 4262921, "type": "LINEUP", "fromLineupSlotId": 4, "toLineupSlotId": 20}]}
```

**Observed: a team two over must drop two in one move.** At 21:56, with the RB limit lowered to 3 and team 1 holding five running backs:

| Write | Result |
|---|---|
| Drop RB Bucky Irving | `409`, "Too many players with default position RB (maximum 3).", team 1 |
| Drop Irving and RB Travis Etienne Jr. in one transaction | `200 EXECUTED` |

The limit went back to 5 straight after.

**Derived.**

- Lowering a limit below what a team holds is accepted and moves nobody.
- A move is judged on the roster it would leave, at every position, and not on the positions it moves. A WR-for-WR trade, a lineup swap, and a drop of a receiver were all refused for a running back count none of them changed, and an RB-for-RB trade was refused though it left the count where it was.
- So a team over a limit can make no move but one that brings the position back within it, all at once: a drop that only narrows the excess is refused, and the drops it needs go in one transaction. §3 has the other way back, a move into the IR slot.
- An offer is judged on the proposer's roster: Swift for Pickens left team 2 over the limit and was still taken. §6 has the other side of a trade.

## 3. A player in the IR slot does not count

Team 3 held four running backs outside IR and Tyjae Spears, designated `INJURY_RESERVE`, in its IR slot.

| Time | RB limit | Write | Result |
|---|---|---|---|
| 21:14:51 | 5 | Team 3 offers WR Zay Flowers for team 2's RB Kyren Williams | `200`, pending; withdrawn |
| 21:14:56 | 6 | The same | `200`, pending; withdrawn |
| 21:15:00 | 4 | Team 3 swaps RB Cam Skattebo from the bench into an RB slot and Jeremiyah Love out | `200 EXECUTED` |

**Derived.** Counting Spears, the offer at a limit of 5 would have left team 3 six running backs, and §2 shows a proposer refused for that; at 4, team 3 would have been over and its lineup swap refused as team 1's was. Both went through, so the player in the IR slot is not counted. Had he been, each would have drawn the refusal in §2. §5 has the same question at a waiver run.

**Observed: the IR slot is a way back within a limit, and leaving it is checked.** At 22:00, with the RB limit lowered to 2 and team 1 holding three running backs, none in IR:

| Write | Result |
|---|---|
| Move RB De'Von Achane, designated `INJURY_RESERVE`, from an RB slot into the empty IR slot | `200 EXECUTED` |
| Move Achane from IR to the bench, which would leave three outside IR | `409`, "Too many players with default position RB (maximum 2).", team 1 |
| The same move, with the limit back at 5 | `200 EXECUTED` |

**Derived.** A team over a limit can come back within it by moving an eligible player at that position into an IR slot, a move the team over its limit in §2 could not make with any other player. Activating a player from IR counts him again, and is refused where that would leave his position over.

## 4. A drop at the same position, in the same move, clears the limit

With the kicker limit at 1 and every team holding one kicker:

| Time | Write | Result |
|---|---|---|
| 21:15:23 | Team 2 offers WR Chris Olave for team 1's K Harrison Mevis | `409`, "Too many players with default position K (maximum 1).", team 2 |
| 21:15:32 | The same, with team 2's K Brandon Aubrey dropped in the same proposal | `200`, pending; withdrawn |
| 21:16:43 | Team 2 claims K Cam Little, no drop | `409`, the same, team 2 |
| 21:16:43 | Team 1 claims K Tyler Bass, dropping Mevis | `200`, pending; §5 |
| 21:16:44 | Team 4 claims K Ka'imi Fairbairn, dropping WR DJ Moore | `409`, the same, team 4 |

With the limit at `-1`, at 21:15:27, team 2's first offer answered `200`, pending, and was withdrawn.

The proposal carrying the drop, and the items ESPN kept on it:

```json
{"isLeagueManager": false, "teamId": 2, "memberId": "{SWID}", "executionType": "EXECUTE", "type": "TRADE_PROPOSAL", "scoringPeriodId": 15,
 "items": [{"playerId": 4574716, "type": "TRADE", "fromTeamId": 1, "toTeamId": 2, "fromLineupSlotId": 17, "toLineupSlotId": 20},
           {"playerId": 4361370, "type": "TRADE", "fromTeamId": 2, "toTeamId": 1, "fromLineupSlotId": 20, "toLineupSlotId": 20},
           {"playerId": 3953687, "type": "DROP", "fromTeamId": 2, "toTeamId": -1, "fromLineupSlotId": 17, "toLineupSlotId": -1}]}
```

```json
{"id": "9bfcb0f8-89ba-47b0-b482-8a1f2030fbae", "isPending": true, "status": "PENDING", "type": "TRADE_PROPOSAL",
 "items": [{"playerId": 4574716, "type": "TRADE", "fromTeamId": 1, "toTeamId": 2, …},
           {"playerId": 4361370, "type": "TRADE", "fromTeamId": 2, "toTeamId": 1, …},
           {"playerId": 3953687, "type": "DROP", "fromTeamId": 2, "toTeamId": -1, "fromLineupSlotId": 17, "toLineupSlotId": -1, …}], …}
```

**Derived.** A drop counts toward the limit when it rides in the same transaction at the same position. One at another position does not: team 4's drop of a receiver would have made room on a full roster and the claim was still refused. A trade proposal takes a `DROP` item for the proposing side, and ESPN keeps it on the offer.

## 5. A claim is checked when it is filed, and again at the run

Team 2's claim with no drop and team 4's claim dropping a receiver, in §4, were refused when filed, with the same refusal an add or a trade draws. ESPN's article has a claim over a limit "not process" and show as a blank entry in recent activity (`WAIV-C16`, `WAIV-C17`); a claim already over the limit when it is filed never stands at all.

**Observed, at the run of Wednesday December 16**, each claim's outcome read from the `WAIVER` record naming it in `relatedTransactionId`:

| Claim, filed December 15 | At filing | At the run, 03:35:49 |
|---|---|---|
| Team 1: K Tyler Bass, dropping its own K Harrison Mevis, kicker limit 1 | `200`, pending | `EXECUTED` |
| Team 3: RB Chuba Hubbard, no drop, running back limit 5, four running backs outside IR and Tyjae Spears in it | `200`, pending | `EXECUTED` |
| Team 2: TE George Kittle, no drop, filed at 21:17:02 with one tight end against a limit of 3; the limit lowered to 1 at 21:17:02, straight after | `200`, pending | `FAILED_POSITIONLIMIT` |

**Derived.** The run checks each claim again against the limits and the roster as they stand then: a claim legal when filed failed once the limit under it had been lowered, and its record names the reason. The IR occupant is left out at the run as at filing, since team 3 ended with five running backs outside IR and one in it under a limit of 5, and a same-position drop clears a limit at the run as it does when the claim is filed.

## 6. A trade is judged against each side's roster as it stands, and nothing pending counts

With the kicker limit at 2 and team 2 holding one kicker:

| Time | Write | Result |
|---|---|---|
| 21:15:50 | P1: team 2 offers Olave for Mevis, which would leave it two kickers | `200`, pending |
| 21:15:51 | P2, with P1 pending: team 2 offers Pickens for team 3's K Jason Myers | `200`, pending; withdrawn |
| 21:15:52 | With P1 pending, team 3 offers Myers for team 2's WR Jaylen Waddle, and team 2 accepts | `200`, then `200 TRADE_ACCEPT`; vetoed by the league manager |
| 21:16:08 | Team 3 offers Myers for Waddle, and team 2 accepts: a trade under review | `200`, then `200 TRADE_ACCEPT` |
| 21:16:09 | With that trade under review, team 2 offers Olave for Mevis | `200`, pending; withdrawn; the trade under review vetoed |

**Derived.** Neither an offer standing nor a trade accepted and under review holds anything against a limit: each write was judged against the rosters as they stood, though any two of them landing would have left team 2 three kickers. With §2, an offer is judged on the proposer's roster when it is made, and `docs/research/espn-read-capability-matrix.md` §7.3 has an acceptance refused when the accepting roster would go over. A pending trade holds roster places (`TRAD-C18`); it holds no position count.

## 7. Free-agent adds follow the same rules, and only the primary position counts

The run of December 16 held every unrostered player on waivers until it executed; at 20:03 that evening the pool read 1005 free agents. Then:

| Time | Write | Result |
|---|---|---|
| 20:03:49 | Kicker limit 1: team 1, holding one kicker and with open places, adds a free-agent kicker | `409 TRAN_ROSTER_POSITION_LIMIT_EXCEEDED`, "Too many players with default position K (maximum 1).", team 1 |
| 20:03:49 | The same add, dropping a receiver | `409`, the same |
| 20:03:50 | The same add, dropping its own kicker | `200 EXECUTED` |
| 20:03:58 | Every position id but `1` to `5` and `16` capped at `0`: team 4, with an open place, adds Travis Hunter | `200 EXECUTED` |
| 20:04:15 | Running back limit 6: team 3, five running backs outside IR and Spears in it, adds a free-agent running back dropping WR A.J. Brown | `200 EXECUTED` |

The running back add was first sent at 20:03:54 dropping Amon-Ra St. Brown, and refused `409 TRAN_ROSTER_PLAYER_NOT_DROPPABLE` for him; the running back limit had nothing to do with it. Hunter's `defaultPositionId` is `3`, a receiver, and his `eligibleSlots` carry the cornerback, defensive back, and defensive player slots (`12`, `14`, `15`) beside the receiver and flex ones.

**Derived.** An add is held to a limit as a claim and a trade are, cleared only by a drop at the position in the same move, and the IR occupant is left out. A limit counts a player at his primary position only: capping every position id but the six a non-IDP league fields at zero, wherever his defensive eligibility is keyed, did not stop a receiver who carries it.

A settings write in the same second as another account's add answered `409 SETTINGS_UPDATE_CONFLICT`, "The League was updated by another member, invalidating settings changes. Please try again.", at 20:03:58; the same write seventeen seconds later answered `200`.

## 8. What this did not settle

- **Autopick against a limit** (`DRFT-C05`): no league could be created to draft under one.
- **A missing key.** A partial write leaves the map without the positions it omits, and what ESPN enforces for them was not tried.
- **A cap of zero on a position with players.** A fielded position cannot be capped below its starting slots (`docs/research/espn-league-settings-probes.md` §5), and the unfielded ones capped at zero in §7 held no players.
- **A trade that passes both checks and would land over a limit.** With nothing pending counted, two trades can each pass and together go over; what happens when the second executes was not tried.
- **Position id `0`**, which every league read holds at `0` and no player carries.
