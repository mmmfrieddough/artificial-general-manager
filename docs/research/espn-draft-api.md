# ESPN Draft API Research

**Research date:** August 1 and 2, 2026; §3.6 October 17 and 18, 2026
**Method:** Playwright capture against a disposable ESPN account, private test
leagues (`AGM Draft Test 01` league `118441700`, `AGM Draft Test 02` league
`2078126874`, season 2026), and a mock draft (league `978930558`), plus direct
authenticated API calls. The August 2 results come from a purpose-built socket
harness (`tools/espn-draft-harness/`) that drove two complete 64-pick drafts end
to end while running a 30-experiment battery (§11).
**Status:** Observed evidence. Not a specification, and it authorizes no feature.
Every league-settings write recorded below was made as the test league's
commissioner, and `FR-WRITE-016` excludes that whole class from the product
permanently. The draft `date` and `availableDate` are read on every draft run
and are never written.
**Related:** `docs/research/draft-strategy.md`, ADR 0011, ADR 0023, ADR 0033

## 1. How to read this document

Every claim carries an evidence state:

| State | Meaning |
|---|---|
| **Observed** | Directly captured from live traffic or a direct API call |
| **Derived** | Computed from observed data |
| **Inferred** | Consistent with observation but not directly tested |
| **Untested** | Named so it is not mistaken for established |

Three methodological findings govern everything below.

**The ESPN web UI is not a reliable oracle.** It displayed a live countdown for
a draft schedule that had already been reverted, rendered a 1026-row list while
storage held 10, and reported scheduling failures for writes that had actually
succeeded. Every claim here comes from the API.

**Payloads are recorded verbatim.** Where a request or response body appears
below it is transcribed, not paraphrased, because these become the fixture spec
under `FR-READ-009` and the capability matrix.

**Silence is not a finding.** Twice now this document has recorded "the server
does not respond to X" when the real cause was that our frames were never
parsed at all (§6.0). A negative claim about this protocol is only admissible
when the write path was independently proved healthy on *both* sides of the
write. Everything below that says "no response" now carries that proof; claims
that could not be re-established under it have been withdrawn.

**A probe that cannot distinguish the hypotheses is not evidence.** Several
wrong conclusions here survived because their confirming observations shared an
irrelevant property with each other rather than testing the claim:

- "overnight scheduling is rejected" survived eight rejections spanning
  afternoon, evening and overnight, because every probe used `now + N minutes`
  and so never landed on the 15-minute boundary that was actually required
  (§OQ-DRAFT-10)
- "exclusions are honoured" was recorded from a run where no excluded player was
  ever the pick autopick would have made (§5.4.1)
- "roundStrategy is overridden by draftList" was drawn from a single conflict,
  which can only show which wins, not whether the loser does anything (§5.4)
- `SELECTED`'s third field was "corrected" to `lineupSlotId` on six samples,
  three of which agreed only because the two encodings share the values 2, 4
  and 6 (§6.7)

The common repair is the same in each case: before recording a result, state
what the observation would have looked like had the opposite been true. If there
is no difference, nothing was measured.

## 2. Hosts, authentication, and errors

**Observed.** Three distinct hosts:

```
reads    https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/...
writes   https://lm-api-writes.fantasy.espn.com/apis/v3/games/ffl/...
draft    https://fantasydraft.espn.com/game-1/league-{leagueId}/{VERB}
         wss://fantasydraft.espn.com/game-1/league-{leagueId}/JOIN
```

### 2.1 REST authentication

**Observed.** Request headers on a write:

```
cookie: <SWID and espn_s2 present in the jar>
content-type: application/json
x-fantasy-platform: kona-PROD
x-fantasy-source: kona
origin / referer / sec-* / user-agent   (ordinary browser headers)
```

No bearer token and no API key were observed. The session jar contains `SWID`
and `espn_s2`, matching the product's existing assumption.

**Untested:** the jar also holds `espnAuth`, `dtcAuth`, and
`ESPN-ONESITE.WEB-PROD.token`. Whether `SWID` + `espn_s2` alone authorize
**writes** is unproven — community clients establish this for reads only.

### 2.2 Draft-transport authentication

**Observed.**

```
GET  https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/2026
     /segments/0/leagues/978930558/teams/1/draftSecurity
→ 200, body: 35070110          (a bare integer, no JSON wrapper)

token = 1:{leagueId}:{teamId}:{SWID}:{draftSecurity}
      = 1:978930558:1:{5F761F2F-...}:35070110
```

That token authorizes both the WebSocket and the HTTP draft verbs. The server
echoes it back as a `TOKEN` frame after join.

**Observed properties of `draftSecurity`:**

- It is **stable**, not single-use — three consecutive reads returned the same
  value, and repeated joins with it succeeded.
- It **may be negative** (`-726118791` observed alongside `35070110` elsewhere),
  so it must be parsed as a signed integer rather than assumed positive.

**Observed, and it is the difference between working and not:** the SWID braces
must be sent **unencoded** in the query string. Percent-encoding `{` and `}` as
`%7B`/`%7D` causes the server to answer the upgrade request with a plain
`HTTP/1.1 200` instead of a `101`, and the socket closes with code `1006`. This
cost several failed attempts before it was identified.

**Observed.** An **independent client can join** — no browser session or page
context is required beyond supplying cookies and a matching `Origin`. The
connection receives `INIT`, `TOKEN`, `AUTOSUGGEST`, `JOINED`, and then live
`CLOCK`/`SELECTING`/`SELECTED` frames like any other client.

### 2.3 Error taxonomy

**Observed.** ESPN returns typed, machine-readable errors:

```json
{"messages":["You are not authorized to view this League."],
 "details":[{"message":"You are not authorized to view this League.",
             "shortMessage":"You are not authorized to view this League.",
             "type":"AUTH_LEAGUE_NOT_VISIBLE",
             "resolution":null,"metaData":null}]}
```

| Status | `type` | Trigger |
|---|---|---|
| 401 | `AUTH_LEAGUE_NOT_VISIBLE` | Reading a private league without access |
| 403 | *(none — handshake refused)* | Joining the draft socket after the draft has completed |
| 409 | `SETTINGS_DRAFTSCHEDULE_INVALID_TIME` | Draft time **not on a 15-minute boundary** — `:00`, `:15`, `:30`, `:45` (§OQ-DRAFT-10) |
| 409 | *(message only)* `Settings change cannot be made after draft.` | A `draftSettings` write once a draft has completed; cleared by §3.5. Not all settings: `acquisitionSettings` and `tradeSettings` were written to a drafted league on August 18, 2026 (`espn-read-capability-matrix.md` §7.1) |
| 409 | *(message only)* `Inputted league size is smaller than current league size` | Shrinking an existing league |
| 409 | `INVALID_TEAM_COUNT` | Creating a league with fewer than 4 teams |
| 409 | `DRAFT_ALREADY_INPROGRESS` | Writing `draftStrategy` after the draft has **started** (§5.3) |
| 409 | `DRAFT_ALREADY_COMPLETE` | Writing `draftStrategy` once the draft has **completed**, with `inProgress` already back to `false` (`espn-draft-strategy-writes.md` §4) |
| 401 | `AUTH_UNAUTHORIZED_FOR_TEAM` | Writing a team you do not own. Distinct from `AUTH_NOT_LEAGUE_MANAGER`, and evaluated before draft state (`espn-draft-strategy-writes.md` §5) |
| 409 | `SETTINGS_INVALID_DRAFT_INPROGRESS` | Changing the draft **schedule** after the room opens at `availableDate` (§5.3) |

Directly relevant to `NFR-REL-007`: the status code alone is not the signal, the
`type` field is. Note that not every error carries a `type` — the league-shrink
rejection returned only `message`/`shortMessage`, so a consumer must tolerate
its absence.

### 2.4 The draft socket has its own error family

**Observed.** The draft transport does **not** use the JSON error envelope. It
returns a plain-text `ERROR` frame whose message is **URL-encoded**:

```
ERROR 1 Invalid+selection+team+%281%29%3B+team+4+is+currently+on+the+clock.
ERROR 1 Invalid+Selection.
ERROR 1 This+command+cannot+be+executed+while+the+draft+is+in+the+current+state.
ERROR 1 Invalid+arguments+for+command.
```

| Message (decoded) | Trigger |
|---|---|
| `Invalid selection team (N); team M is currently on the clock.` | `SELECT` out of turn — names both teams |
| `Invalid Selection.` | `SELECT` of an already-drafted player |
| `This command cannot be executed while the draft is in the current state.` | `ASSIGN` or `UNDO` issued while the draft is running rather than paused |
| `Invalid arguments for command.` | malformed verb arguments |

The second field is `1` in every observation; its meaning is **untested**.

**This reverses an earlier conclusion.** Previous versions of this document
recorded that illegal writes produce silence, and reasoned from that to a
worst-case `FR-WRITE-010` position. That was wrong: the silence was our own
client's frames never being parsed (§6.0). **Draft-socket rejections are
explicit, typed by message, and often name the specific conflict** — a far
better position for `FR-WRITE-010` than the one previously assumed.

## 3. Draft scheduling

### 3.1 Write

**Observed.**

```
POST https://lm-api-writes.fantasy.espn.com/apis/v3/games/ffl/seasons/2026
     /segments/0/leagues/118441700/settings?scoringPeriodId=0

{"draftSettings":{"date":1785728700000}}
```

Mode is set through the same object:

```
{"draftSettings":{"orderType":"MANUAL","type":"AUTOPICK","date":1785726000000}}
```

Response is the complete settings object. Full `draftSettings` shape:

```json
{"auctionBudget":200,"availableDate":1785726000000,"date":1785726000000,
 "isTradingEnabled":false,"keeperCount":0,"keeperCountFuture":0,
 "keeperOrderType":"TRADITIONAL","leagueSubType":"NONE","orderType":"MANUAL",
 "pickOrder":[1,2,3,4],"timePerSelection":90,"type":"AUTOPICK"}
```

`type` carries format **and** mode: `SNAKE`, `AUTOPICK` (others unobserved).
`orderType` observed as `DRAFT_START` and `MANUAL`.

**Observed August 29, 2026.** The shape above is the write echo, and the
`mSettings` read returns the same object: a `view=mSettings&view=mDraftDetail`
read of league `2078126874` carried `timePerSelection` at `90` alongside `type`,
`orderType`, and the two timestamps. The reset of §3.3 takes only `date` and
`availableDate`, so the pick clock answers whether or not a schedule survives.
It is the only published quantity bounding how long a draft runs: nothing in
`draftSettings` or `draftDetail` states an end time.

### 3.2 `availableDate` semantics

**Derived.** `availableDate` is the draft-room open time.

- For `type: SNAKE` it is exactly `date − 3600000` (one hour), verified across
  three separate writes.
- For `type: AUTOPICK` it equals `date` — there is no room to open.

### 3.3 The fullness reset

**Derived.** A single rule explains every scheduling observation:

> ESPN resets the draft schedule if the league is not full 60 minutes before the
> scheduled draft time.

| Schedule set | T-60 falls | Result |
|---|---|---|
| 13 min out | already past | reverted **immediately** |
| 25 min out | already past | reverted immediately |
| 95 min out (23:15) | 22:15 | survived until 22:15, then reset |
| 24 hours out | 23 h away | persisted for hours |

The reset **removes `date` and `availableDate` entirely** rather than restoring
any previous value, so a sub-hour write destroys a previously valid schedule and
then erases itself.

An earlier reading of this evidence — that there was a separate "must be
scheduled more than an hour out" rule — was wrong. There is one check firing at
different times. The only genuinely separate constraint is the time-of-day 409.

**Product relevance is the reading rule, not this write.** The product never
sets `date`, here or anywhere: it is a commissioner action the owner does in
ESPN's interface, and `FR-WRITE-016` excludes the class. What generalizes is the
shape of the failure. A write can return `200`, echo the value, survive an
immediate read-back, and be reverted later by a background process, so
verification for any write with a delayed server-side reversion must be delayed
rather than immediate. That is the `FR-WRITE-010` case, and it reaches writes
the product does make.

**Consequence for testing:** a live draft cannot run in a league with unowned
teams. `isFull: false` with `teamsJoined: 1` kills any scheduled live draft at
T-60. An autopick draft is exempt from the T-60 reset and loses its schedule at
its start time instead (`docs/research/espn-rule-probes.md` §4).

### 3.4 League size constraints

**Observed.** League creation:

```
POST https://lm-api-writes.fantasy.espn.com/apis/v3/games/ffl/seasons/2026
     /segments/0/leagues

{"members":[{"id":"{SWID}","isLeagueCreator":true}],
 "settings":{"isCustomizable":true,"name":"AGM Draft Test 02","size":"4"}}
```

`size` is a **string** here, and a number on the settings-update endpoint.

**The call above is incomplete: it needs a `createAsTypeId` query parameter.**
Replayed as written on August 18, 2026 it returned `409 INVALID_DEFAULT_LEAGUE`,
and so did six body variations. The first-party bundle shows why: the client
validates a `leagueFormatId` before sending and passes it as a query parameter,
the body being only `{members, settings}`. The "default league" in the error is
the format template a new league is copied from.

```
POST https://lm-api-writes.fantasy.espn.com/apis/v3/games/ffl/seasons/2026
     /segments/0/leagues?createAsTypeId=1

{"members":[{"id":"{SWID}","isLeagueCreator":true}],
 "settings":{"isCustomizable":true,"name":"AGM Capability Test 03","size":"4"}}
→ 200, a complete league document
```

Confirmed by creating league `1612301858` that way. Readable format ids and what
each one defaults to are in `espn-read-capability-matrix.md` §4.6.

Two constraints, both server-enforced:

- **Minimum 4 teams at creation.** `size` of `"3"`, `"2"`, and `"1"` all return
  `409 INVALID_TEAM_COUNT`. The UI's minimum reflects a real API rule, not a
  client-side guard.
- **Size can only increase.** Shrinking an existing league returns `409
  Inputted league size is smaller than current league size`.

Together these mean a full league requires four genuine owners, and a league
that has been grown cannot be shrunk back to match its membership. Relevant to
`ESPN`'s fair-play rule, which prohibits one person managing multiple teams in a
single league — filling a 4-team test league is a people problem, not a
technical one.

**Retracted, October 17, 2026:** a full league does not need four owners. ESPN
lets one member join for several teams, and the joins are API calls (§3.6).

### 3.5 Resetting a completed draft

**Observed.** Once a draft has completed, the draft settings are frozen under a
third distinct 409. The freeze is narrower than it first appeared: it covers
`draftSettings`, and `acquisitionSettings` and `tradeSettings` writes still
succeed on a drafted league (`espn-read-capability-matrix.md` §7.1).

```
POST .../leagues/{id}/settings   {"draftSettings":{"date": <valid boundary>}}
→ 409 "Settings change cannot be made after draft."
```

Clearing it is a single call, captured from the UI and since reproduced
directly:

```
POST https://lm-api-writes.fantasy.espn.com/apis/v3/games/ffl/seasons/2026
     /segments/0/leagues/{id}/draftDetail
{"drafted":false,"inProgress":false}
→ 200, empty body
```

**This one call is also the "cancel" operation**, and it does considerably more
than set the two fields it names. Measured against a league with a draft
scheduled and its room open:

```
before   drafted=false  inProgress=true   schedule=15:15   room reachable
after    drafted=false  inProgress=false  schedule=NONE    room → 403
```

So it unschedules the draft, tears down the draft room, clears `inProgress`,
and — when a draft has completed — empties the pick record and every roster.

**This resolves the cancel-before-reschedule workflow.** A scheduled draft
cannot be moved once its room is open (`SETTINGS_INVALID_DRAFT_INPROGRESS`,
§5.3), and cancelling was observed to clear `inProgress` as a side effect. Those
are not two behaviours: cancel *is* this call, and the schedule teardown and the
flag clear are both part of it. The complete programmatic cycle is therefore:

```
1. POST /draftDetail  {"drafted":false,"inProgress":false}   cancel + reset
2. POST /teams/{id}   {"draftStrategy":{…}}                  stage strategy
3. POST /settings     {"draftSettings":{"date": <boundary>}} schedule
```

**This resolves `inProgress`.** Earlier sections of this document proposed three
different rules for when that flag flips, and all three were contradicted by
later observation. The reason is that **it is not derived from anything** — it is
a plain stored field, written directly through this endpoint. There is no
formula to find.

**The password prompt is a UI control, not an API one.** **Observed:** the web
UI required the account password to be re-entered before resetting a completed
draft. The same call issued directly, with nothing but session cookies, against
a league holding **60 picks across four full rosters**:

```
before   drafted=true   filled=60/64   rosters T1:15 T2:15 T3:15 T4:15
POST /draftDetail {"drafted":false,"inProgress":false}   → 200, empty body
after    drafted=false  filled=0/64
```

No challenge, no additional header, no re-authentication. The destructive path
and the benign one are the same endpoint with the same requirements — an earlier
test against an empty league proved only that the endpoint accepts cookies, and
was deliberately not generalised until this ran.

**Scope: this was tested as the commissioner.** The account used owns the test
league, so what is established is that **a commissioner holding only cookies can
wipe a completed draft without any step-up challenge**. Whether a
non-commissioner is refused is **untested** — almost certainly yes, since
resetting a draft is a league-management action, but that is an expectation and
not an observation, and the endpoint was never called from a non-owning account.

An earlier version of this note claimed the capability "requires no
commissioner-only verb beyond league ownership", which read the result as far
broader than the test supported.

**Consequence, correctly scoped.** For a deployment where the agent's owner *is*
the commissioner, a credential compromise is **league-destroying**, not merely
read-exposing — the UI's password prompt is cosmetic from the API's side and
offers no protection against a programmatic client. For a deployment where the
owner is an ordinary manager, this endpoint is presumed unavailable and the
exposure is correspondingly smaller.

Relevant to ADR 0022 and ADR 0023: the agent's capability surface should exclude
this endpoint explicitly rather than relying on never having a reason to call
it — the cost of an accidental call is total and irreversible, and the guard is
free.

### 3.6 Filling, scheduling, renaming, and removing a league

**Observed**, October 17 and 18, 2026, season 2026, NFL week 6, from the three
test accounts. Creation as §3.4 records it succeeded in week 6: ESPN still
creates leagues mid-season.

**A new league carries its invitations.** The creation response's `invited`
holds one per channel, each usable by anyone with its id:

```json
"invited": [
  {"id": "2b7d69d2-…", "inviteType": "LEAGUE_CREATION", "isDeleted": true, "teamId": 1},
  {"id": "688c3aed-…", "inviteType": "EMAIL_NONTARGETED", "isDeleted": false, "teamId": -1},
  {"id": "f1664e99-f97b-43c4-b028-68b0d5552007", "inviteType": "COPY_TO_CLIPBOARD", "isDeleted": false, "teamId": -1}
]
```

`FACEBOOK`, `TWITTER`, and `TEXT_MESSAGE` invitations were present too.

**Joining is one call by the joining member**, the first-party client's
`joinLeague` (Kona bundle `449ae61ae2f5-1.520`):

```
POST https://lm-api-writes.fantasy.espn.com/apis/v3/games/ffl/seasons/2026
     /segments/0/leagues/284568511/invites/f1664e99-f97b-43c4-b028-68b0d5552007
     ?memberId=%7B{SWID}%7D&join=true
{"id": "f1664e99-f97b-43c4-b028-68b0d5552007", "teamId": 2}
→ 201 {"id": "f1664e99-f97b-43c4-b028-68b0d5552007", "isDeleted": false, "teamId": 4}
```

- `memberId` with its braces unencoded returns an empty Tomcat `400`.
- The `teamId` asked for is not the one given: asking for 2 and then 3 gave 4
  and then 2. The client's own default is `-1`, which `create` in
  `tools/test-league-pool/` sends.
- The client has a second form with no invitation id, `POST
  …/invites?memberId=…&join=true` with `[{"teamId": n}]`. It was not tried.

**One member can hold several teams.** The third account joined the same
4-team league twice through the same invitation, both `201`, and held teams 2
and 3. The commissioner's join after that returned `409 JOIN_LEAGUE_IS_FULL`,
and the league read `isFull: true`, `teamsJoined: 4`. A 12-team league filled
the same way, the third account holding ten teams, read `isFull: true` and
`teamsJoined: 12`. Such a member:

- can write every team it holds: a `WAIVER` claim filed for each of its two
  teams returned `200 PENDING` for both;
- appears in its fan profile once per team, each entry carrying the same
  league and its own `entryId`.

**An autopick draft in a full league runs on schedule.** Scheduled at 22:48
Eastern for 23:00, the league read `inProgress: true` at 23:01 and
`drafted: true` at 23:04, with 64 picks and 16 players on each of the four
rosters. `currentMatchupPeriod` and `scoringPeriodId` then read 6, the
schedule ran periods 1 to 14, and periods 1 to 5 read `UNDECIDED` with 0.0
points on both sides: a league created mid-season starts in the current week.

**A schedule write can return `200` and change nothing.** In each case below
the write named a quarter hour, echoed success, and the league kept the date it
already held:

| League state | Asked at | For | Kept |
|---|---|---|---|
| No `date` | 22:48 | 23:00 | **23:00, the write took** |
| `date` 00:00 | 23:43:58 | 23:45 | 00:00 |
| `date` 00:00 | 23:44 | 00:30, then 00:45 | 00:00 |
| `date` 01:00, created 00:24 | 00:24 | 00:45 | 01:00 |

The third row's league is the one the placement probe below had also set to
`OFFLINE` and given keepers. **Inferred:** a schedule already within the hour
is not moved. Where the held `date` came from is **untested**: the first league
read none before the write, and the others were first read after it, holding a
date on the hour. Read the schedule back after writing it.

**Rosters cannot be filled without a draft.** Before the draft, a commissioner
transaction placing a player was refused in a league without keepers:

```
POST …/leagues/1264837643/transactions/
{"isLeagueManager": true, "isActingAsTeamOwner": true, "teamId": 2,
 "type": "FREEAGENT", "executionType": "EXECUTE", "scoringPeriodId": 6,
 "items": [{"playerId": 4426515, "type": "ADD", "fromTeamId": 0, "toTeamId": 2,
            "fromLineupSlotId": -1, "toLineupSlotId": 20}]}
→ 409 TRAN_INVALID_PRE_DRAFT "Transaction type not allowed in non-keeper
      leagues prior to the draft."
```

With `draftSettings.keeperCount` set to 16 the same body at
`scoringPeriodId: 0` returned `200 EXECUTED` and the player was on team 2. At
period 6 it was `409 TRAN_INVALID_SCORINGPERIOD_NOT_CURRENT`. `FREEAGENT`
takes one `ADD` item per transaction, and `ROSTER` takes none
(`TRAN_INVALID_MOVETYPE`). Marking the draft done then failed:

```
POST …/leagues/1264837643/draftDetail  {"drafted": true, "inProgress": false}
→ 409 "League is in an incorrect scoring period to complete the draft"
```

So placement does not stand in for the draft, and the scheduled draft is the
quickest way to rosters.

**A league can be renamed after its draft, and deleted.**

```
POST …/leagues/284568511/settings  {"name": "AGM Test League 2"}
→ 200, and settings.name read back "AGM Test League 2"

DELETE …/leagues/1264837643
→ 204, then a read of it 404
```

## 4. Draft state reads

**Observed.** `?view=mDraftDetail` on the league endpoint:

```json
{"draftDetail":{"drafted":false,"inProgress":false,"picks":[ ... 64 entries ... ]}}
```

`picks` is **pre-populated with every slot before the draft begins** — 64 entries
for a 4-team, 16-round league — with the snake order already computed. A pick
record:

```json
{"autoDraftTypeId":0,"bidAmount":0,"id":1,"keeper":false,"lineupSlotId":0,
 "nominatingTeamId":0,"overallPickNumber":1,"playerId":-1,
 "reservedForKeeper":false,"roundId":1,"roundPickNumber":1,
 "teamId":1,"tradeLocked":false}
```

`playerId: -1` marks an unfilled pick. **Array length is constant and useless as
a progress signal** — count entries with `playerId > 0` instead.

`?view=draftInit` returns the draft room's snapshot (118 KB observed) with keys
`draftDetail, gameId, id, members, players, scoringPeriodId, seasonId,
segmentId, settings, status, teams`.

**Observed, and important:** after a mock draft ran to completion, both
`mDraftDetail` and `draftInit` still reported `0/64` filled. **Mock draft picks
never persist to REST.** Mocks are excellent for protocol discovery and useless
for testing the REST read path.

### 4.1 REST is a post-draft record, not a live feed

**Observed** in a real 4-owner league (`2078126874`) drafted end to end:

```
during the draft:   268 polls at 3s intervals, max filled = 0/64
                    (socket concurrently showing real SELECTED frames)
after completion:   inProgress=false  drafted=true  filled=60/64
```

`mDraftDetail` reports **nothing** while a draft is in progress and the complete
result **all at once** when it finishes. Two consequences:

- **Polling cannot drive in-draft decisions.** The socket is the only live
  state source. This is the finding that makes the socket load-bearing rather
  than optional.
- **REST is sufficient for post-draft reconciliation**, which is what
  `FR-READ-007` actually needs.

An intermediate reading of this evidence — that a real league behaves like the
mock and never records picks — was wrong, and was corrected only by reading
after the draft ended.

### 4.2 Completed pick records

**Observed.** Post-draft records are fully populated:

```json
{"overall":4,"round":1,"rp":4,"team":1,"player":3929630,
 "slot":2,"auto":0,"keeper":false,"bid":0}
```

**`autoDraftTypeId` distinguishes how each pick was made.** Observed
distribution across 60 picks, cross-checked against known actions:

| value | count | meaning |
|---|---|---|
| `0` | 2 | manual pick by the team's owner |
| `2` | 1 | **autopick consumed from the in-draft queue** |
| `3` | 51 | autopick from rankings |
| `6` | 6 | commissioner `ASSIGN` on another team's behalf |

The single `2` corresponds to the one pick where a player was queued and the
clock was allowed to expire — **independent post-hoc confirmation that
`DRAFT_LIST` is consumed by autopick**, and a durable way to audit which
mechanism produced any pick.

`lineupSlotId` is populated with the final roster assignment. Observed
distribution: `{0:QB×4, 2:RB×8, 4:WR×8, 6:TE×4, 17:K×4, 23:FLEX×4, 20:Bench×28}`.

### 4.3 D/ST ids are negative — and the "REST omits D/ST" finding was our own bug

**RETRACTED. `mDraftDetail` omits nothing.** Four earlier runs each reported
"60 of 64 picks, the four missing ones all defences." That was not ESPN. Our
analysis code filtered pick records with `playerId > 0`, and **D/ST player ids
are negative**, so the filter deleted every defence before anything was counted.

Measured directly against a completed draft on August 2:

```
total pick records                 64
playerId !== -1  (genuinely filled) 64
playerId  >  0                      60      ← the filter that produced the bug
playerId  <  0                       4      -16007  -16034  -16023  -16026
```

The four "missing" ids were printed as negative in this very section and the
gap was still read as an omission.

**The methodology failure is the more valuable finding.** Four runs agreeing
exactly was treated as replication when it was one instrument reproducing one
defect. A measurement repeated through the same code is a single observation, and
identical results across runs are evidence of a deterministic pipeline rather
than of a real effect. §1's rule — that a probe unable to distinguish hypotheses
is not evidence — needed this corollary.

**Consequences.**

- `-1` is the unfilled-slot sentinel. The correct filled-pick test is
  `playerId !== -1`, never `playerId > 0`.
- The simulator had the phantom behaviour *implemented* in `src/rest.js`, so
  agent code developed against it would have inherited the bug. Corrected, and
  the fidelity suite now asserts defences are present under a negative id.
- No qualification of `FR-READ-007` is needed on these grounds. Post-draft
  reconciliation from REST alone is complete.

**Still true and worth keeping:** D/ST are addressed by negative ids throughout —
socket `SELECTED` frames carry them too (`SELECTED 1 -16007 8`). Any id handling
that assumes positive integers will silently drop defences somewhere.

## 5. Pre-draft strategy (`draftStrategy`)

**Observed.** All persistent pre-draft strategy lives on the team endpoint:

```
POST https://lm-api-writes.fantasy.espn.com/apis/v3/games/ffl/seasons/2026
     /segments/0/leagues/118441700/teams/1
```

Four fields:

| Field | Meaning |
|---|---|
| `draftList` | Ordered `[{playerId}]` — the persistent pre-draft ranking |
| `excludedPlayerIds` | The "do not draft" list |
| `positionStrategy` | `[{positionId, minimum, maximum}]` |
| `roundStrategy` | `[{roundId, positionIds, statId}]`, `roundId` **0-indexed**, `positionIds: [-1]` = best available |

Position IDs: `1`=QB, `2`=RB, `3`=WR, `4`=TE, `5`=K, `16`=D/ST.

Verbatim `positionStrategy` / `roundStrategy` write:

```json
{"draftStrategy":{
  "positionStrategy":[{"maximum":2,"minimum":1,"positionId":1},
                      {"maximum":3,"minimum":1,"positionId":2},
                      {"maximum":2,"minimum":1,"positionId":3},
                      {"maximum":1,"minimum":1,"positionId":4},
                      {"maximum":1,"minimum":1,"positionId":5},
                      {"maximum":1,"minimum":1,"positionId":16}],
  "roundStrategy":[{"roundId":0,"positionIds":[1],"statId":-1},
                   {"roundId":1,"positionIds":[3],"statId":-1},
                   {"roundId":2,"positionIds":[16],"statId":-1},
                   {"roundId":3,"positionIds":[-1],"statId":-1}, ... ]}}
```

`draftList` write and its response (response adds `auctionValue`):

```json
request : {"draftStrategy":{"draftList":[{"playerId":4430807},{"playerId":4426515}, ...]}}
response: {"abbrev":"PPT","divisionId":0,
           "draftStrategy":{"draftList":[{"auctionValue":0,"playerId":4430807}, ...]}}
```

Reset payload: `{"draftStrategy":{"draftList":[],"excludedPlayerIds":[]}}`

### 5.1 Write semantics

**Observed:**

- **Whole-list replacement.** No move, insert, or delete primitive exists — every
  reorder POSTs the complete intended list. Writes are therefore atomic with no
  partial-application hazard.
- **A partial list truncates.** Writing 10 players stored exactly 10; the other
  1016 were dropped, not appended.
- Excluding a player **moves** him from `draftList` into `excludedPlayerIds`.
  The sets are disjoint and their union is the full pool (1026 in this league).
- A `draftList`-only write **leaves `excludedPlayerIds` untouched.**

### 5.2 Short-list semantics

**Observed.** With 10 players stored, the UI renders the full ~1026-player
universe, places the stored 10 at positions 1–10, fills the remainder in ESPN's
default rank order, and on save persists all 1026 — with the stored 10 preserved
exactly at the top.

**Inferred:** a short `draftList` means "these are my overrides, default order
below." **Untested:** whether *autopick* honors the same fall-through. The UI
expanding a short list is not proof about the autopick code path.

### 5.3 What locks when — two different deadlines

**Observed, and this corrects an earlier reading.** The draft *schedule* and the
*draft strategy* lock at different moments, under different error types.

| Object | Locks at | Error |
|---|---|---|
| `draftSettings.date` — the schedule | **`availableDate`**, when the room opens | `409 SETTINGS_INVALID_DRAFT_INPROGRESS` |
| `draftStrategy` — list, exclusions, round rules | while `draftDetail.inProgress` is set | `409 DRAFT_ALREADY_INPROGRESS` |
| `draftStrategy` — same fields, second condition | once the draft has **completed**, `inProgress` notwithstanding | `409 DRAFT_ALREADY_COMPLETE` |
| most league settings | once a draft has **completed** | `409 "Settings change cannot be made after draft."`; the acquisition, trade and lock-time settings stay writable (§2.3, `docs/research/espn-rule-probes.md` §1 and §2) |

The second `draftStrategy` row was added on August 20, 2026 by
`espn-draft-strategy-writes.md` §4, which observed the refusal in a league with
`drafted: true` and `inProgress: false`. Reading this table as giving the board
one closing condition is the stale rule it corrects.

The third is cleared only by the reset call in §3.5, and so is the new second
row. Note also that
`inProgress` is a **stored, directly writable field** rather than something
derived from the schedule (§3.5), so the second row is a statement about a flag,
not about a moment in time — three separate attempts to express it as a function
of `availableDate` or draft start were each contradicted.

Measured directly. With a draft scheduled for 02:15 and the room open since
01:15, at 01:32:

```
POST .../teams/1  {"draftStrategy":{"draftList":[...]}}      → 200   (accepted)
POST .../settings {"draftSettings":{"date": now + 20min}}    → 409 SETTINGS_INVALID_DRAFT_INPROGRESS
POST .../settings {"draftSettings":{"date": now + 35min}}    → 409 SETTINGS_INVALID_DRAFT_INPROGRESS
POST .../settings {"draftSettings":{"date": now + 3h}}       → 409 SETTINGS_INVALID_DRAFT_INPROGRESS
```

A read-back confirmed the schedule was untouched by the failures and that the
strategy write had persisted in full.

**The earlier conclusion — that `draftStrategy` locks at `availableDate` — was
wrong.** It came from a single `DRAFT_ALREADY_INPROGRESS` observed during a
draft that was already *running*, combined with noticing `inProgress: true`
before the scheduled start. Both facts were real; the causal link between them
was invented.

**Consequences, and they are practical:**

- A draft need **not** be scheduled an hour ahead to allow strategy setup.
  Schedule it minutes out and write the strategy afterwards, any time before it
  starts.
- What *is* frozen an hour ahead is the schedule itself. Once the room opens the
  draft cannot be moved or cancelled through this endpoint, so the time must be
  right before `availableDate` passes.
- There remains no mid-draft REST path for changing the persistent list; §7
  covers what stays available once the draft is running.

**A trap worth naming.** The 409 response body does not echo `draftSettings`. A
consumer that reads the response as state will conclude the schedule was
cleared. It was not — only a fresh `GET` shows the truth, which is a plain
`FR-WRITE-010` case in the opposite direction to the usual one: **a failed write
that appears destructive but is not.**

### 5.4 What autopick consumes, in order

**Observed**, across a complete 64-pick draft with a deliberately staged
pre-draft strategy: a three-entry `draftList` of low-ranked WRs, `roundStrategy`
naming QB for `roundId` 0 and TE for `roundId` 1, three top players excluded,
and a QB cap of 1.

```
in-draft DRAFT_LIST      consumed first
pre-draft draftList      consumed when the live queue is empty
a genuine fallback       consumed when both are exhausted — and it is filtered
```

**All three layers are now observed.** A dedicated run staged a three-entry
stored list, cleared the live queue, and drove autopick for five consecutive
picks:

```
overall  4   stored list    Ricky Pearsall (WR r291)
overall  7   stored list    Darnell Mooney  (WR r293)    ← list now exhausted
overall 12   FALLBACK       James Cook III  (RB r12)
overall 15   FALLBACK       Jeremiyah Love  (RB r18)
overall 20   FALLBACK       Saquon Barkley  (RB r15)
```

Autopick walked the list to its end and then **kept picking**. A short list is
therefore not a hard limit, which settles `OQ-DRAFT-04`.

### 5.4.1 The fallback honours `excludedPlayerIds`

**Observed, and this is the first evidence the exclusion list does anything.**
At every one of the three fallback picks, two excluded players — `Jahmyr Gibbs`
(rank 1) and `Bijan Robinson` (rank 2) — were **still undrafted and were the
highest-ranked players available**. Autopick declined them three consecutive
times.

```
overall 12   best available by rank: Gibbs (r1, EXCLUDED)   → took Cook (r12)
overall 15   best available by rank: Gibbs (r1, EXCLUDED)   → took Love (r18)
overall 20   best available by rank: Gibbs (r1, EXCLUDED)   → took Barkley (r15)
```

This is a genuine contest with a clear result, unlike an earlier run where no
excluded player was ever in contention and the absence of one from the results
was wrongly recorded as exclusions being honoured.

**But it is not a hard veto, and it is not the right place for one.** Three
later observations narrow its scope sharply:

- **The live queue overrides it.** A queued player who was also excluded was
  suggested and taken (§7). Exclusion loses to the queue.
- **It cannot conflict with the stored `draftList` at all.** The two sets are
  enforced disjoint server-side — a payload carrying a player in both is
  rejected outright:

  ```
  POST .../teams/1  {"draftStrategy":{"draftList":[…4429795…],
                                      "excludedPlayerIds":[4429795,…]}}
  → 400 {"messages":["Draft list contains an excluded player id: 4429795"]}
  ```

  So "does the stored list beat an exclusion" is not an open question; it is
  inexpressible. This also explains §5.1's observation that excluding a player
  *moves* him out of `draftList` — the UI is maintaining the server's invariant.
- **It is invisible in the draft room.** Observed August 2: four excluded
  players rendered in the live player list in their ordinary positions, with no
  greying, flag, or removal. It does not protect a human drafter at all.

**Product consequence.** `excludedPlayerIds` is a filter on **one** layer — the
autopick fallback — that is silently overridden by the layer above it and never
shown to the user. A do-not-draft intent should be expressed by **ranking the
player low in the board**, which is both visible and honoured by the surface the
owner actually drafts from. Exclusion is at best a redundant backstop.

**Untested:** whether exclusions also block a deliberate manual `SELECT`, and
what the fallback's own ordering actually is. The three picks came out r12, r18,
r15 — not a clean rank walk, though intervening picks by other teams and
possible roster-need shaping both plausibly explain that.

**The live queue outranks the stored list.** With both populated and different,
an expired clock took the live entry. This is the finding the agent design
depends on: a full board can be staged before the draft and refined by a short
live queue on top of it, without keeping the two in sync.

**The stored list is consumed when the live queue is empty.** Clearing the live
queue with an argument-less `DRAFT_LIST` moved `AUTOSUGGEST` to the pre-draft
list's next entry, and an expired clock took it.

#### 5.4.2 The two stores are ordered differently — and this is the design fact

**Observed across two dedicated drafts.** The queue and the stored list are both
whole-list replace and both feed autopick, but they are **not** consumed the same
way.

**The live queue is a true global ranking.** An eight-entry queue was written in
an order hostile to any roster-shaping heuristic — three WRs against two WR
slots, a kicker fourth, a second QB, a second TE — and came off exactly in order:

```
 1  WR Michael Wilson      → slot 4  (WR)
 2  WR Jakobi Meyers       → slot 5  (WR)
 3  WR Jordan Addison      → slot 7  (FLEX)
 4  K  Brandon Aubrey      → slot 9  (K)      ← a kicker taken 4th overall
 5  QB Bo Nix              → slot 1  (QB)
 6  QB Brock Purdy         → slot 10 (BENCH)  ← 2nd QB, benched, not skipped
 7  TE George Kittle       → slot 6  (TE)
 8  TE Tucker Kraft        → slot 11 (BENCH)
```

The roster slot follows the player. Nothing was reordered, deferred, or skipped
for legality — a surplus player is simply benched.

**The stored `draftList` is a per-position ranking, not a global one.** ESPN
chooses which position to fill; the list only chooses which player at that
position. Consumption order by list index:

```
draft 1 (3K/3QB/3RB/3WR/1TE/1DST):  13, 1, 4, 14, 16, 20, 2, 3, 5, 6
draft 2 (uniform 2 per position):    3, 4, 1,  2,  5, 11, 6, 7
```

Neither is ascending. But **within every position group both are strictly in list
order**, in both drafts:

```
draft 1   K 1,2,3   QB 4,5,6   TE 13   DST 14   RB 16   WR 20
draft 2   QB 1,2    RB 3,4     WR 5,6  TE 7     DST 11
```

Draft 1 is decisive on the global-ordering question: our team held **overall pick
1** with every player available, the list head was a kicker, and autopick took
entry **13**. A linear walk, a best-rank rule, and best-available are all
refuted.

**Which position ESPN fills first is not derived here.** Two drafts do not
separate the candidate rules, and the two orders are not obviously reconcilable
(draft 1 filled D/ST fourth; draft 2 filled it only after three bench slots).
Deliberately left open — see the product note below for why it is not worth
another draft.

**Product consequence, and it is the sharpest result in this document.**

| | stored `draftList` | live queue |
|---|---|---|
| Transport | REST, pre-draft only | socket, during the draft |
| Controls **which player** at a position | yes | yes |
| Controls **positional allocation** | **no — ESPN decides** | **yes** |
| Needs an agent present | no | yes |

Allocation across positions is exactly where the draft-strategy research locates
the measurable edge — roster composition, not player choice. So the stored list
alone cannot execute a strategy; it can only express preferences within whatever
shape ESPN decides to build. **Controlling the shape requires the socket.**

This does not weaken the pre-draft board for its main purpose, because a human
drafting manually controls allocation themselves and the board is what they see
(§5.6). It weakens the **autopick backstop**: if the owner misses picks, the
resulting roster shape is ESPN's, not the agent's. That is the honest cost of
the no-socket design, and reverse-engineering ESPN's slot heuristic is the wrong
fix — it is undocumented, unstable, and can change without notice.

**`roundStrategy` has no demonstrated effect on any pick, at any layer.** Stated
flatly rather than as a precedence rule, because a precedence framing implies a
contest this field has never been shown to enter.

**The decisive test.** A dedicated run staged `roundStrategy` as
`positionIds: [4]` (TE) on **all sixteen rounds** — removing the `roundId`
indexing question entirely, since whichever round autopick lands in, the rule is
identical — with a one-entry `draftList` so the fallback is reached immediately:

```
pick 1   Zachariah Branch  (WR r281)   the single list entry
pick 2   Jonathan Taylor   (RB r7)     FALLBACK — rule says TE
pick 3   Amon-Ra St. Brown (WR r8)     FALLBACK — rule says TE
pick 4   Ashton Jeanty     (RB r19)    FALLBACK — rule says TE
```

Not one tight end, with **200 ranked TEs in the pool and only two taken all
session** — Loveland (r81), Warren (r82), Pitts (r105) and many others were
available at every pick. Availability cannot explain it.

That closes the last place the field could have applied. Previously it was only
known not to filter an explicit list entry, leaving open that it might shape the
fallback; it does not.

**The contrast is what makes this conclusive.** `excludedPlayerIds`, written in
the same payload on the same team, **demonstrably works** (§5.4.1) — it declined
the rank-1 available player at every opportunity across two independent drafts.
The server is not ignoring `draftStrategy` wholesale. It honours exclusions and
ignores round rules.

Every layer has now been tested:

| Layer | Rule in force | Result |
|---|---|---|
| explicit `draftList` entry | QB / TE named, list head a WR | took the **WR** |
| the fallback past both lists | TE named on all 16 rounds | took **RB, WR, RB** |

The only effect ever demonstrated is that the server **stores and returns** what
we write.

Two readings remain open and are indistinguishable from here: the field may be
inert on the autopick path entirely, or it may be a UI-side construct for
ESPN's own autodraft configuration screen. Either way it is not a control
surface the agent can use, and not a hazard it must defend against.

**Product consequence.** A `roundStrategy` left behind in the UI cannot affect
anything the agent does. Neutralising it is not a required setup step, and
setting it is not a way to express intent — for that, use the list itself, or
`excludedPlayerIds` for hard vetoes.

**`positionStrategy` binds nothing.** **Observed twice.** With the cap set to
QB maximum 1, our team manually drafted **two** quarterbacks — Josh Allen in
round 10 and Drake Maye in round 12 — and both landed. A later draft put the
same cap against a list holding three QBs and let autopick run it: **all three
were taken**, Allen into the QB slot and Daniels and Jackson onto the bench. The
field therefore constrains neither a manual `SELECT` nor autopick, and now sits
in the same category as `roundStrategy` — stored, returned, and inert.

**What this settles, and it was the gating concern:** a stale `roundStrategy` or
`positionStrategy` left behind in the UI **cannot silently override the agent's
ordering**.

**But a stale `roundStrategy` is not cleared by resetting the draft.** Observed
August 2: the sixteen-round TE rule written for the decisive experiment was
still present on the team after several draft resets, reschedules, and
`draftStrategy` writes — because a partial write leaves untouched fields alone
(§5.1). Clearing it requires an explicit `{"roundStrategy":[]}`. Harmless given
the field is inert, but it means **no strategy field can be assumed absent just
because the draft was reset.**

### 5.5 Interference

**Observed.** Any UI interaction with the Pre-Draft Rankings page re-saves the
full 1026-entry list, overwriting an agent-written compact list — but benignly,
since expansion preserves ordering at the top. The agent must not assume its
list **length** survives, only its ordering.

### 5.6 The stored list is what the draft room displays

**Observed August 2, in the live draft room.** A 17-entry `draftList` was written
with players ESPN ranks 2400–2580 at the top. The room's player list rendered
them at ranks 1–17, **renumbered**, as the default view on load:

```
RK 1  Jude McAtamney  K    (ESPN's own rank: 2480)
RK 2  Caden Davis     K    (2516)
RK 3  Ben Sauls       K    (2580)
RK 4  Cardinals D/ST       (518)
…
RK 18 Jahmyr Gibbs    RB   (1)   ← fall-through begins
```

Four consequences, all of them load-bearing for a pre-draft-board feature:

- **"My Rankings" is a sort option and it is already selected on load.** The
  owner does not have to find it. The alternative in the same control is
  "Default Rankings", so ESPN's own board is one click away — an agent-written
  board is inspectable rather than opaque.
- **A short list falls through to ESPN's board**, in ESPN's order, starting at
  the entry after the last stored one. §5.2 established this for the strategy
  editor; it now holds in the live room too. The practical warning: the
  fall-through reverts to a board with known defects (§9), so a board should be
  written deep rather than as a short override.
- **The projection columns stay intact** — the room renders our ordering
  alongside ESPN's own BYE/FPTS data rather than replacing it.
- **`excludedPlayerIds` is invisible here.** Four excluded players rendered
  normally at ranks 18–21, unmarked. See §5.4.1.

**This is the finding that makes a no-socket draft feature viable at all:** the
agent can put its board in front of the owner through REST alone, with no session
held and no supervision surface, and the owner drafts manually against it.

## 6. The live draft transport

### 6.0 Frames are newline-terminated, and this is load-bearing

**Observed, and it invalidated a session's worth of conclusions.** Every frame
the server sends ends with `\n`. **Every frame the client sends must too.**

A client that omits the terminator connects normally, receives `INIT`, `TOKEN`,
`JOINED`, and the full live `CLOCK`/`SELECTING`/`SELECTED` stream — and has
every frame it sends silently discarded. There is no error, no close, no
degraded state. The socket is indistinguishable from a healthy one in every
direction except the one that matters.

Measured across a full live draft with unterminated frames:

```
PING sent                 23        PONG received              0
SELECT sent                8        SELECTED for our team      0
DRAFT_LIST / PAUSE / ASSIGN sent   several    effect          none
CLOCK received            continuous, every 5s throughout
```

With `\n` appended, on the same league the next day: **145 PING / 145 PONG**,
every verb acknowledged, a 64-pick draft driven end to end.

**Consequences for this document.** Every "the server does not respond to X"
recorded before this was measured against a deaf socket. Specifically
withdrawn: that illegal `SELECT`s produce silence (§2.4 — they produce `ERROR`),
that HTTP-fallback writes return empty bodies (§6.2 — they return errors), and
that `DRAFT_LIST` from an independent client goes unacknowledged
(`OQ-DRAFT-11` — it is acknowledged).

**Consequence for the design.** `PING`/`PONG` is the only frame pair that is
both harmless and answerable, which makes it the **only available proof that
the write path works**. Receiving `CLOCK` proves the server is broadcasting to
us and proves nothing about whether our writes are parsed. Any client must
treat an unanswered `PING` as a broken socket rather than as a quirk, because
"ESPN doesn't answer PING" is exactly the explanation that concealed this fault
for an entire draft.

### 6.1 Connection

**Observed.**

```
wss://fantasydraft.espn.com/game-1/league-978930558/JOIN
  ?1=1&2=978930558&3=1&4={SWID}
  &5=1:978930558:1:{SWID}:35070110
  &6=false&7=false&8=KONA&nocache=426900
```

Positional query parameters. `2`=leagueId, `3`=teamId, `4`=SWID, `5`=the
composite token, `8`=client name.

**Observed:** one handshake failed with `Unexpected response code: 500`; two
later joins on page reload succeeded. The failure was transient. When the socket
is unavailable the client falls back to plain HTTP on the same path shape.

### 6.2 HTTP fallback

**Observed.** Same verbs, plain `GET`, `token` as a query parameter:

```
GET /game-1/league-{id}/PING?1=PING%201785636769198&token=...  → "PONG PING%201785636769198"
GET /game-1/league-{id}/SELECT?1=3117251&token=...             → (empty body)
GET /game-1/league-{id}/AUTODRAFT?1=false&token=...            → (empty body)
GET /game-1/league-{id}/DRAFT_LIST?1=<malformed>&token=...     → 200, "ERROR 1 Invalid+arguments+for+command.\n"
```

**Withdrawn: "writes over HTTP return empty bodies — no acknowledgment of any
kind."** A malformed `DRAFT_LIST` returned `ERROR 1 Invalid+arguments+for+
command.` under **HTTP 200**, in the same URL-encoded form as the socket's error
frames (§2.4) and with the same trailing newline.

So the HTTP path does report failures, and reports them in-band under a success
status — which is its own `NFR-REL-007` case: **the status code carries no
information here at all, and the body must be parsed.**

**And the path is verifiable after all.** A `DRAFT_LIST` issued over HTTP with
**one argument per player id** (`?1=<id>&2=<id>&…`) was **echoed on a
concurrently held socket**, and moved `AUTOSUGGEST` exactly as a socket write
does. The earlier `Invalid arguments for command.` came from passing the whole
id list as a single argument — our encoding, not ESPN's behaviour.

```
GET /game-1/league-{id}/DRAFT_LIST?1=<id>&2=<id>&token=...
→ socket receives:  DRAFT_LIST <id> <id>
                    AUTOSUGGEST <id>
```

**Withdrawn:** "the fallback remains unverifiable." A client holding the socket
can confirm its own HTTP writes by cross-observation, which makes the fallback
usable under `FR-WRITE-010` rather than merely present. Absence of a response
body on a *successful* write is still how success is expressed.

### 6.3 Socket protocol

**Observed.** Plain-text, space-delimited frames.

Client → server:

| Frame | Scope | Meaning |
|---|---|---|
| `PING PING%20<epoch_ms>` | any | heartbeat — **answered with `PONG`**; required (§6.5) |
| `SELECT <playerId>` | any | make a pick; **negative IDs are D/ST** |
| `DRAFT_LIST <id> <id> …` | any | set the in-draft queue (whole-list replace); no args clears it |
| `AUTODRAFT <true\|false>` | any | toggle autopick for **our own team only** — the verb carries no teamId |
| `PAUSE <1\|0>` | **commissioner** | pause / resume; see §6.6 |
| `UNDO <pickNumber>` | **commissioner** | undo a pick — **requires the draft paused** |
| `SET <key> <value…>` | **commissioner** | change a setting — `SET 3 <ms>` is the pick clock (§6.6) |
| `ASSIGN <teamId> <playerId>` | **commissioner** | pick on any team's behalf, **including our own** — requires the draft paused; produces `autoDraftTypeId: 6` |

**The scope column is the one that matters for the product.** Only the first
four verbs are available to an ordinary manager. Every capability that depends
on `PAUSE`, `SET`, `UNDO`, or `ASSIGN` is unavailable in a league the agent's
owner does not run, and must not be designed in as though it were general.

**This is the expected deployment, not the exception.** The intended user is an
ordinary manager in their league, not its commissioner — so the whole
commissioner set, plus the draft reset in §3.5, should be treated as **absent**
when reasoning about what the agent can do. All research in this document was
conducted from a commissioner account because the test leagues were created by
it; that is a property of the lab, not of the product, and findings that depend
on commissioner rights are marked as such.

Server → client:

| Frame | Meaning |
|---|---|
| `INIT <base64>` | full state blob at join (§6.8) |
| `JOINED <teamId> {SWID}` | join confirmation |
| `TOKEN 1:{league}:{team}:{SWID}:{sec}` | token echo |
| `PONG PING%20<epoch_ms>` | heartbeat reply — the only proof our writes are parsed (§6.0) |
| `STATE <n>` | `1`=running, `2`=complete, `3`=paused |
| `SELECTING <teamId> <ms>` | whose turn, with clock |
| `SELECTED <teamId> <playerId> <rosterSlotIndex> [{SWID}]` | a pick landed (§6.7) |
| `CLOCK <n> <msRemaining> <teamId>` | ticking clock, ~5 s cadence |
| `CLOCK <0> <msUntilStart>` | **pre-draft countdown** — two fields, no teamId |
| `ERROR 1 <url-encoded message>` | a rejected write (§2.4) |
| `AUTOSUGGEST <playerId>` | what autopick would take right now |
| `DRAFT_LIST …` | echo of a client queue write |
| `LEFT <teamId> {SWID} <n>` | this client has been evicted (see §6.4) |
| `UNDONE <pickNumber>` / `SET …` / `AUTODRAFT <teamId> <bool>` | echoes |

**Observed:** the trailing `{SWID}` on `SELECTED` marks a human-issued pick.
Every pick the harness issued — by `SELECT` *and* by `ASSIGN` on another team's
behalf — carried the operating account's SWID, so the field identifies **the
account that issued the write**, not the team that received the player.

### 6.4 One session per team

**Observed.** The draft transport permits **exactly one connection per team**, and
a new connection evicts the existing one in both directions. Connecting an
independent client produced a modal in the owner's browser:

> **Duplicate Connection** — You have been disconnected because you signed into
> this draft from another location.

and the reverse produced `LEFT 1 {SWID} 1` followed by `CLOSE 1006` on the
independent client. Eviction happened repeatedly while both were active.

**The limit is per team, not per client or device.** **Observed:** the ESPN
**mobile app** was opened on the same team while an independent socket client
held the session. The app took the seat and the client received
`LEFT 1 {SWID} 2`; on reconnect the client took it back and evicted the app.
A mobile session is therefore not a way for the owner to watch while an agent
drives.

The trailing field of `LEFT` is a **per-team session counter**, incrementing
with each eviction inside a draft (values 1, 2 and 3 observed). It is not a
client-type code — both 1 and 2 appear in sessions involving only one kind of
client.

**This is a product-shaping constraint, not a detail.** An agent driving the
draft socket *is* the owner being logged out of the ESPN draft room. The
previously assumed observability model — the owner watching the agent work in
ESPN's own UI and steering by dragging the queue — **is not possible**. Any
supervision surface has to be built, or the owner has to accept being outside
the room while the agent holds the session.

**Every client mutation is echoed back**, which makes the socket path verifiable
where the HTTP path is not.

### 6.5 The heartbeat is load-bearing

**Observed.** A client that stops sending `PING` is dropped by the server after
**roughly 66–68 seconds** of silence, measured twice in separate drafts. This is not a keep-alive nicety — a draft
client that fails to heartbeat loses its session, and with it its turn.

Combined with §6.0 this gives the one health check worth building on: `PING`
is required *and* answered, so a missing `PONG` means either the connection is
gone or our frames are not being parsed. Both demand the same response —
rebuild the socket — and neither is distinguishable from, or safe to confuse
with, a healthy connection.

### 6.6 Clock control exists but is commissioner-scoped

**Observed**, and immediately qualified: both findings below require
commissioner rights and are therefore **unavailable to the agent in a league it
does not run**. They are recorded because they bound what is possible, not
because the design may assume them.

**`SET 3 <ms>` is the per-pick clock.**

```
--> SET 3 45000
<-- SET 3 45000
next SELECTING carried 45000 where the previous carried 90000
```

**`PAUSE` resets the pick clock to full on resume — it does not bank the
remaining time.**

```
remaining before PAUSE 1   69,970 ms
after PAUSE 0, first CLOCK 90,000 ms      ← full clock, not 69,970
```

Confirmed twice, including once on our own team's turn (44,729 ms before,
45,000 ms after, against a clock `SET` to 45 s). A commissioner can therefore
extend deliberation indefinitely by pausing and resuming.

**Product relevance, stated carefully.** For a commissioner-run league this
would relax `FR-CONV-014`'s pressure on draft-time reasoning almost entirely.
For the target league it changes nothing: **the agent's reasoning window stays
bounded by the 90-second pick clock**, and any design that needs longer must
get there by pre-computation, not by clock manipulation. Whether using it would
be acceptable even where available is a fairness question this document does
not decide.

### 6.7 Semantics established by observation

**`SELECTED`'s third field is a roster slot index, 1–16.** **Derived**, over a
complete 64-pick draft in league `2078126874`.

The decisive evidence is the distribution. Across 64 picks in a 4-team,
16-round draft, the field took **each value 1–16 exactly four times** — once per
team. A `lineupSlotId` cannot distribute that way; a per-team roster ordinal
must.

It maps onto REST's `lineupSlotId` through the default lineup layout, and the
mapping is **exact — 48 of 48** on the picks where the two representations
differ:

```
index   1      2,3     4,5     6      7       8       9      10–16
slot    QB     RB      WR      TE     FLEX    D/ST    K      Bench
REST    0      2       4       6      23      16      17     20
```

Worked examples from the run:

```
socket                              REST lineupSlotId
SELECTED 1 4242335 3   Taylor  RB  →  2   (index 3  = 2nd RB slot)
SELECTED 2 3040151 7   Henry   RB  → 23   (index 7  = FLEX)
SELECTED 3 4430878 10  Monangai RB → 20   (index 10 = 1st bench slot)
```

**This reverses the previous entry, which itself reversed the original one.**
The first reading — "roster slot index 1–16", taken from the mock — was
**correct**. It was then "corrected" to `lineupSlotId` on the strength of six
picks, three of which agreed by coincidence because index and slot id share the
values `2`, `4`, and `6`. Six samples could not distinguish the hypotheses; the
full distribution settles it immediately.

The lesson is about sample size, not about the protocol: **a mapping claim
between two encodings needs the whole distribution, not the first handful of
agreements.**

The optional fourth field is the SWID of the account that issued the pick;
autopicked selections omit it.

**`AUTOSUGGEST` is the top of the queue.** **Observed:**

```
DRAFT_LIST 4696981 4567750 …   →  AUTOSUGGEST 4696981
DRAFT_LIST 4372016 4696981 …   →  AUTOSUGGEST 4372016
(autopick consumes 4372016)    →  AUTOSUGGEST 4696981
(autopick consumes 4696981)    →  AUTOSUGGEST 4239993
```

With an empty queue it held a single constant value across ~20 picks — ESPN's
best available. It is not a contextual recommendation engine.

**Autopick consumes `DRAFT_LIST` in order.** **Observed:**

```
--> AUTODRAFT true
<-- SELECTED 1 4372016 11     ← queue position 1
<-- SELECTED 1 4696981 12     ← queue position 2
```

**The server does not prune the queue, but it does skip.** **Observed**, by
writing a queue whose head was already drafted:

```
DRAFT_LIST 4429795 4608686 15847     ← 4429795 (Gibbs) already taken
echo:      4429795 4608686 15847     ← stored verbatim, not pruned
AUTOSUGGEST → Kyle Monangai          ← the next *available* entry, not the head
```

and then confirmed on consumption: with that same queue in place, an expired
clock produced **`Kyle Monangai`, not the stale head**.

So `OQ-DRAFT-07` is answered: **the stored queue is never pruned, and autopick
skips unavailable entries rather than failing or picking off-list.** Client-side
pruning is an optimisation, not a correctness requirement.

**The queue validates ids on write.** **Observed:** a queue containing
`999999999` echoed back **without** it, the valid entries retained. Invalid ids
are dropped rather than stored or rejected wholesale.

**Negative D/ST ids are valid queue entries** and echo back as written.

**No cap was found at 250 entries** — a 250-id write echoed in full.

**Our own pick does not disturb the queue** — after selecting a player
deliberately absent from the queue, the head was unchanged.

**The queue is server-side per-team state.** **Observed:** a queue was written,
the socket dropped deliberately, and the reconnecting client found `AUTOSUGGEST`
still pointing at the queue head. A *second* client joining as the same team
also **inherits** it. This is what makes reconnection survivable.

**`INIT` replays state on reconnect** — repeated joins produced near-identical
~11,240-character blobs. **But see §6.8: attempts to decode it produced
implausible player ids, so it cannot currently be used to rebuild the board.**

### 6.8 `INIT` binary format — decoded

**Derived, and validated against the authoritative record.** The blob is
base64; pick records are **45 bytes**, are **not** word-aligned, and each begins
with the league id acting as a marker:

```
+0   int32   leagueId            (record marker)
+4   int32   teamId
+8   int32   overall pick number
+12  int32   playerId
+16  int32   roster slot index, 1..16 (§6.7)
+24  int32   -1                  (sentinel; distinguishes pick records from
                                  other record types sharing the marker)
+32  int32   high byte 1 = picked by this account, 3 = autopick or assigned
```

**Validation.** A blob captured mid-draft decoded to 17 pick records. Compared
against `mDraftDetail` after that draft completed, **playerId and teamId agreed
on 17 of 17** — no mismatches and no false positives.

**The previous entry in this document was wrong**, and wrong in a way that
guaranteed failure: it recorded "big-endian `int32` words … fixed-width 25-word
(100-byte) pick records". The records are 45 bytes, and treating the blob as a
word-aligned array misses them entirely because they do not sit on 4-byte
boundaries. Two decoder attempts failed against that spec before the layout was
solved.

**Method worth reusing:** decode the blob, search **byte-by-byte** for player
ids already known from `SELECTED` frames, and read the stride off the hit
offsets. That located the record size immediately, after the documented layout
had produced nothing twice. The generalisable lesson is that a failed decode
against a written-down spec is evidence about the spec, not only about the data.

**Completeness is not established.** The sample decoded a contiguous window
(picks 6-19) rather than every pick in the draft; whether earlier picks live in
another region, or the snapshot genuinely carried only those, is untested. For
recovery this matters: the decode is *correct* where it reports, but a consumer
must not assume it reports everything.

## 7. The two list stores are distinct

**Observed, decisively.** After queueing players over the socket in the mock
league, its REST `draftStrategy.draftList` was **empty** and contained none of
the queued IDs.

| | Pre-draft `draftList` | In-draft `DRAFT_LIST` |
|---|---|---|
| Transport | REST `POST .../teams/{id}` | socket verb |
| Lifetime | persistent | **server-side per team**, survives reconnect and eviction |
| Size | up to full pool (~1026) | ≥250 accepted, no cap found |
| Consumed | when queue is empty | first |
| Needs the socket | no | yes |
| Pruning drafted players | untested | **not pruned; autopick skips them** |
| Invalid ids | untested | **dropped on write** |
| Settable pre-draft | yes | no |
| Settable during draft | **no** — `409 DRAFT_ALREADY_INPROGRESS` (§5.3) | yes, **including while on the clock** |
| Writable by an independent client | yes | **yes** (`OQ-DRAFT-11`) |

Both are whole-list replace, so one code shape drives either.

**Answered — the live queue wins** (`OQ-DRAFT-14`, see §5.4). With both stores
populated and different, an expired clock took the live entry. The natural agent
shape therefore works: stage a board pre-draft, refine a short queue live,
without keeping the two in sync.

A second, sharper demonstration on August 2: a player sitting in the live queue
was taken even though he was also on `excludedPlayerIds`, which the fallback
layer is known to honour. **The queue outranks the exclusion list**, so
exclusions are not a hard veto — see §5.4.1.

## 8. Player artifacts

**Observed.** Two reads populate the draft strategy page, both requiring an
`x-fantasy-filter` header:

```
642 KB  GET /seasons/2026/players?scoringPeriodId=0&view=players_wl
        x-fantasy-filter: {"filterActive":{"value":true}}

781 KB  GET /seasons/2026/segments/0/leagues/{id}?view=kona_player_info_edit_draft_strategy
        x-fantasy-filter: {"players":{
          "filterStatsForSplitTypeIds":{"value":[0]},
          "filterStatsForSourceIds":{"value":[1]},
          "filterStatsForExternalIds":{"value":[2026]},
          "sortDraftRanks":{"sortPriority":2,"sortAsc":true,"value":"STANDARD"},
          "sortPercOwned":{"sortPriority":3,"sortAsc":false},
          "filterRanksForSlotIds":{"value":[0,2,4,6,17,16,8,9,10,12,13,24,11,14,15]},
          "filterStatsForTopScoringPeriodIds":{"value":2,
            "additionalValue":["002026","102026","002025","022026"]}}}
```

The second returns 1026 rows:

```json
{"draftAuctionValue": 0,
 "player":{"id":4430807,"defaultPositionId":2,"proTeamId":8,
           "eligibleSlots":[2,3,23,7,20,21],
           "active":true,"injured":false,"injuryStatus":"ACTIVE","droppable":true,
           "draftRanksByRankType":{"STANDARD":{"rank":1},"PPR":{"rank":1},
                                   "ELIMINATION":{"rank":4},"SUPERFLEX":{"rank":8}},
           "stats":[{"id":"102026","statSourceId":1,"statSplitTypeId":0,
                     "seasonId":2026,"scoringPeriodId":null,
                     "appliedTotal":365.48770519,"externalId":"2026"}]}}
```

| Artifact | Location |
|---|---|
| **Season projection** | `stats[]` where `statSourceId == 1` → `appliedTotal` |
| **Draft rank** | `draftRanksByRankType.{STANDARD,PPR,ELIMINATION,SUPERFLEX}.rank` |
| **Auction value** | row-level `draftAuctionValue` |

Player names are absent from this view; they come from `players_wl`. **574 of
1026 rows carry both a rank and a projection.**

### 8.1 Projections are league-applied; ranks are not

**Observed, by direct experiment.** Setting the league's per-reception scoring
from 1 point to 5 and re-reading the same players:

```
Puka Nacua @ 1 PPR:   123 receptions →  356.6 appliedTotal
top WR    @ 5 PPR:    122.97 receptions →  848.43 appliedTotal

356.6 + (123 × 4) = 848.6 ≈ 848.43   ✓
```

`appliedTotal` reflects the league's **exact** scoring configuration, including
arbitrary per-stat point values. `scoringSettings.scoringItems` carries 46
entries of shape `{"statId":53,"points":1,"isReverseItem":false,
"pointsOverrides":{},"leagueRanking":0,"leagueTotal":0}`.

Each stat record also carries **raw component stats** under `stats.stats`, keyed
by statId — so applied totals are recomputable locally for any scoring
configuration, independent of ESPN.

**Ranks do not follow scoring.** `draftRanksByRankType` offers only coarse
archetypes, so a league using 0.5 PPR — or any custom value — receives a board
matching neither. See §9.

This is the sharpest practical difference between the two artifacts: **the
projection is exact for your league; the rank is exact for a notional one.**

## 9. Draft rank is not a projection sort

**Derived**, over the 574 players carrying both fields.

```
Spearman (rank vs projection, top 200):  0.7948
discordant pairs:                        3,493 of 19,900 (17.6%)

mean projection by position, within rank bands:
  ranks   1–24    RB 297.0 (n=14)   WR 309.0 (n=8)   TE 241.2 (n=2)   QB: none
  ranks  25–48    QB 369.2 (n=1)    RB 240.2 (n=7)   WR 232.5 (n=16)
  ranks  49–72    QB 320.2 (n=4)    RB 200.1 (n=6)   WR 200.4 (n=10)  TE 196.7 (n=4)
  ranks  73–120   QB 291.5 (n=10)   RB 177.6 (n=11)  WR 173.5 (n=15)  TE 167.5 (n=12)
```

**The top 24 ranks contain no quarterbacks**, while Josh Allen holds the highest
projection in the pool (369.2) at rank 36. QBs projected 130+ points above the
running backs ranked ahead of them appear 25–70 places lower.

### 9.1 A replacement-level model does not reproduce it

**Derived.** Value over replacement was computed for league sizes 8–16 using the
installation's actual starter counts, then correlated against ESPN's rank:

```
  8 teams   rho = 0.5608        14 teams  rho = 0.7504
 10 teams   rho = 0.6488        16 teams  rho = 0.7879
 12 teams   rho = 0.6617
 raw projection, no VOR at all:  rho = 0.7948
```

Correlation rises monotonically with league size — no interior optimum — and the
best VOR fit is **worse than raw projections**. A naive replacement-level model
therefore does not explain ESPN's rank, and an earlier claim in this project that
ESPN's rank is "calibrated for a different league size" is **unsupported** and
has been withdrawn.

Worked example at 8-team replacement levels:

```
                 proj    VOR    ESPN rank
Josh Allen   QB  369.2   76.0      36
Justin Jeff  WR  293.7   73.5      11
Derrick Hen  RB  274.5   49.2      10
```

Allen has the highest VOR of the three and is ranked 26 places below Henry.

**Hypothesis, untested:** streamability. With one QB slot, quarterbacks can be
churned from waivers weekly, so effective replacement is far higher than the
9th-best preseason QB and a static baseline overstates elite QB value.

### 9.2 The board is format-keyed, not league-computed

**Observed.** Changing the league's `size` from 10 to 12 changed **0 of 1026**
ranks. `draftRanksByRankType` is a canonical product served through a
league-scoped endpoint, not a per-league calculation.

**Observed.** The four rank types differ substantially from one another:

```
STANDARD vs PPR          324/1026 differ
STANDARD vs SUPERFLEX    199/200  differ
STANDARD vs ELIMINATION  1021/1026 differ

player                pos   STD  PPR  SFLX  ELIM
Jahmyr Gibbs          RB      1    1     8     4
Ja'Marr Chase         WR      4    4     1     5
Derrick Henry         RB     10   20    31    28
Christian McCaffrey   RB      6    6    15    11
```

Henry falls from 10 to 20 in PPR; quarterbacks and pass-catchers reshuffle
heavily in superflex. So ESPN ships a **fixed set of format-keyed boards**, and
the league selects which one to read rather than influencing its contents.

### 9.3 Solving for the implied offsets — it is not a VOR board

**Derived.** Fitting a per-position constant offset to minimize cross-position
rank discordance, over the 132 QB/RB/WR/TE players ranked in the top 180
(5,931 cross-position pairs):

```
raw projection, no offsets:     1203 discordant (20.3%)
fitted per-position offsets:     459 discordant  (7.7%)

fitted offsets (normalized):  QB +110   RB +7   WR 0   TE 0
fitted baselines (raw):       QB 95.0   RB -8   WR -15  TE -15
```

A four-parameter model reproduces ESPN's board to 7.7% discordance. The model
is: **rank RB/WR/TE by raw projected points with no positional adjustment, and
subtract roughly 110 points from quarterbacks.**

Mapping those baselines onto the full player pool shows they correspond to no
league configuration:

```
QB:  baseline  95.0  ≈ the #34 QB of 73
RB:  baseline  -8.0  below every projection — no baseline at all
WR:  baseline -15.0  below every projection
TE:  baseline -15.0  below every projection

what replacement level would require, by depth:
pos      #8     #10     #12     #14     #16     #24
QB    295.1   292.5   287.4   282.7   268.2   238.0
RB    279.4   274.5   273.7   272.7   258.7   204.8
WR    269.6   248.5   244.9   239.1   238.8   212.8
TE    177.3   176.7   169.6   162.4   156.5   126.5
```

A QB baseline for an 8–16 team league falls in 268–295. The fit says 95 — the
34th quarterback, deeper than any league would roster. RB/WR/TE come out at zero
baseline, which is what no replacement reasoning produces.

**Conclusion: ESPN's draft rank is not a replacement-level board.** It behaves
like a consensus- or ADP-shaped ordering that a large flat QB discount
approximates well. An earlier claim in this project that the rank is "calibrated
for a different league size" is withdrawn — there is no size in it to recover,
and it is not merely insensitive to your league's size but not derived from any
league size.

The residual 7.7% is unexplained and is where any remaining sophistication
lives — injury risk, ADP, or editorial judgment are all candidates.

### 9.4 What the ranking does and does not account for

**Confirmed accounted for:**

- scoring archetype (STANDARD vs PPR)
- superflex lineups
- the `ELIMINATION` format, whatever it is
- a large systematic QB discount, roughly 110 points

**Confirmed not accounted for:**

- league size — 0/1026 changed across a 10→12 change
- exact per-stat scoring — only coarse archetypes exist, so a 0.5 PPR league
  matches neither STANDARD nor PPR
- replacement level for RB/WR/TE — fitted baseline is zero

**Still unknown:**

- roster and lineup slot configuration beyond superflex
- bench depth and per-position starter counts
- what drives the 7.7% residual
- what the `ELIMINATION` format represents

### 9.5 Consequence

Whether to feed the board from **projections plus a transformation we control**
or from **ESPN's rank** remains open, but the balance has shifted. Both are ESPN
artifacts and both are compliant with ADR 0011, which governs adjusting the
*projection* and says nothing about which artifact to consume.

An earlier objection to computing our own value-over-replacement board — that we
did not understand ESPN's well enough to claim ours would be better — is
substantially weakened by §9.3. The board is now largely understood and is
cruder than assumed. Combined with §8.1, where projections are league-exact and
ranks are archetype-only, the case for a league-aware board built from
`appliedTotal` is stronger than it was.

It is not yet a conclusion. The 7.7% residual is unexplained, and no comparison
of realized outcomes between the two approaches exists. Reverse-engineering the
remainder of ESPN's calculation is deliberate ongoing work, tracked as
`OQ-DRAFT-08`.

## 10. Open questions

Each carries what we believe, the evidence, what would falsify it, and the
experiment. **Listed in order of how much each gates the design.** Identifiers
are assigned in discovery order and are stable, so they do not run sequentially
down the page — that is intentional, not an error.

**These numeric `OQ-DRAFT-NN` identifiers are local to this document.** The
register in [docs/open-questions.md](https://github.com/mmmfrieddough/artificial-general-manager/blob/5cce37ea3886821e264c7babafd9f9f3e0551f34/docs/open-questions.md) carries the entries that outlive this
research under **lettered** ids — `OQ-DRAFT-B` and `-C` — which are different
questions, plus `AS-ESPN-04`. The two sets do not correspond.

**Eleven of fifteen are answered.** The four that remain divide cleanly: only
`OQ-DRAFT-15` needs a live draft, and it needs a specific *kind* of draft this
research has never run, one without commissioner rights. `OQ-DRAFT-06` needs
writes but no draft; `OQ-DRAFT-08` and `-09` are offline analysis of data
already captured.

### OQ-DRAFT-01 — Do a real league's picks persist to `mDraftDetail`? — **ANSWERED**

- **Answer:** not during the draft; the complete result lands at completion.
  268 polls at 3s saw `0/64` while the socket carried live picks; a read after
  the draft ended showed `60/64` with full `lineupSlotId` and
  `autoDraftTypeId` detail. See §4.1.
- **Consequence:** REST polling cannot drive in-draft decisions, which makes the
  socket load-bearing. REST remains sufficient for post-draft reconciliation.

### OQ-DRAFT-02 — Is the REST `draftList` writable *during* a live draft? — **ANSWERED**

- **Answer:** no — `409 DRAFT_ALREADY_INPROGRESS` once the draft is running.
  But the boundary is the draft *start*, not `availableDate`: a write at 01:32
  succeeded against a draft scheduled for 02:15 whose room had been open since
  01:15. See §5.3, which corrects the earlier reading.
- **Consequence:** there is no REST path for live refinement, but staging is far
  less constrained than recorded — the agent has until the draft starts, not
  until the room opens.

### OQ-DRAFT-03 — Do `positionStrategy` and `roundStrategy` constrain autopick? — **PARTLY ANSWERED**

- **Answered:** `roundStrategy` affects **nothing**, at any layer. It does not
  filter an explicit `draftList` entry, and it does not filter the fallback —
  tested with TE required on all sixteen rounds while ~198 ranked TEs were
  available, producing RB, WR, RB. See §5.4.
- **Consequence, and it was the gating concern:** a stale `roundStrategy` cannot
  silently override the agent's ordering, so neutralising it is not required.
- **Closed:** the fallback is **exclusion-filtered but not position-filtered**.
  It honours `excludedPlayerIds` (§5.4.1) and ignores `roundStrategy` (§5.4).
  The two fields travel in the same payload, so this is a real distinction in
  server behaviour rather than `draftStrategy` being ignored as a whole.
- **`positionStrategy` does not bind a manual `SELECT`** — with the cap at QB
  maximum 1, two quarterbacks were drafted manually and both landed. Whether it
  binds *autopick* is untested.
- **`excludedPlayerIds` is honoured by autopick** (§5.4.1) — proven against the
  best-available player three times. Whether it also blocks a manual `SELECT`
  remains untested.
- **Gates:** originally, whether neutralising `roundStrategy` was a required
  setup step. It is not — that much is settled. The remaining questions are
  about the fallback layer and are gated on `OQ-DRAFT-04` being answered first,
  since a fallback that does not exist cannot be strategy-filtered.

### OQ-DRAFT-04 — Does autopick fall through past a short `draftList`? — **ANSWERED**

- **Answer:** yes, through all three layers. A three-entry stored list was walked
  to exhaustion and autopick kept going, taking three further players from
  outside both stores. See §5.4.
- **And the fallback is filtered:** it declined the rank-1 and rank-2 players
  three consecutive times because they were on `excludedPlayerIds` (§5.4.1).
- **Consequence:** a short rolling queue is **safe**. The agent does not need to
  guarantee list depth, because exhaustion degrades to a sensible
  exclusion-respecting pick rather than to nothing.
- **Still open:** what the fallback's internal ordering is — the three picks came
  out r12, r18, r15 rather than a clean rank walk.

### OQ-DRAFT-05 — Is `type: AUTOPICK` exempt from the fullness reset?

- **Answer, October 15, 2026:** from the T-60 reset, yes. An autopick draft in
  an unfilled league kept its schedule through the final hour and lost it at
  its start time, without a pick. See `docs/research/espn-rule-probes.md` §4.
- **Consequence:** an unattended draft still cannot run in a league with
  unowned teams, so testing one needs a full league.

### OQ-DRAFT-06 — Do `SWID` + `espn_s2` alone authorize writes? — **PARTLY ANSWERED**

- **Answer:** yes for league settings and transaction writes, observed
  August 18, 2026. See `docs/research/espn-read-capability-matrix.md` §6.
- **Still open:** the draft-transport writes this question was framed around.
  Those REST reads ignore `SWID` entirely, so the draft socket, which builds it
  into the token, is a separate case.
- **Experiment:** replay a `draftList` write with a minimal cookie set.
- **Gates:** the credential model in ADR 0022 for every write capability, not
  just draft.

### OQ-DRAFT-07 — What does autopick do with a stale queue entry? — **ANSWERED**

- **Answer:** it skips it. The stored queue is never pruned server-side, but
  `AUTOSUGGEST` points past unavailable entries and an expired clock consumed
  the next *available* player rather than the drafted head. See §6.7.
- **Consequence:** client-side pruning is an optimisation, not a correctness
  requirement. A stale queue degrades gracefully.

### OQ-DRAFT-11 — Does `DRAFT_LIST` work from an independent socket client? — **ANSWERED**

- **Answer:** **yes.** With correctly framed writes (§6.0) the server echoes the
  queue and moves `AUTOSUGGEST` to its head, from a plain WebSocket client with
  no browser involved.
- **Note on the earlier non-result:** the previous session's inability to answer
  this was not caused by eviction as recorded, but by unterminated frames. The
  instinct to record it as unresolved rather than negative was correct and is
  the only reason a wrong answer was not published.
- **Consequence:** the live design stands. The agent can maintain its own queue.

### OQ-DRAFT-12 — Can the queue be written while the team is on the clock? — **ANSWERED**

- **Answer:** yes. A `DRAFT_LIST` issued while `SELECTING` named our team was
  echoed and moved `AUTOSUGGEST` exactly as an off-turn write does. The UI
  restriction is cosmetic.
- **Consequence:** queue writes need not be fenced before our turn begins; the
  "pick before ours" trigger is a convenience, not a requirement.

### OQ-DRAFT-13 — How does a cold client recover mid-draft? — **ANSWERED**

- **Answer:** by decoding the `INIT` blob. The layout is solved (§6.8) and
  validated **17 of 17** against the post-draft REST record — playerId and
  teamId matched on every decoded pick, with no false positives.
- **Consequence:** the agent can be restarted mid-draft. REST still reports
  nothing until completion (§4.1), so `INIT` is the only source, but it is a
  sufficient one.
- **Remaining caveat:** the sample decoded a contiguous window of picks rather
  than provably all of them, so **completeness is unverified even though
  correctness is not**. A consumer should treat the decode as a floor on what
  has been drafted, and reconcile forward from `SELECTED` frames.
- **Why it stayed open so long:** the layout recorded in earlier revisions of
  this document ("25-word, 100-byte records") was wrong on both the size and the
  unit, and two decoders written faithfully to that spec returned nonsense. The
  fix was to stop trusting the written spec and search the raw bytes for player
  ids already known from `SELECTED` frames — the stride fell out of the hit
  offsets immediately.

### OQ-DRAFT-14 — Which list wins when both stores are populated? — **ANSWERED**

- **Answer:** the **in-draft `DRAFT_LIST` takes precedence**. With a distinct
  pre-draft `draftList` stored and a different live queue set, an expired clock
  consumed the live entry. See §5.4.
- **Consequence:** the intended agent shape works. A full board can be staged
  before the draft as a safety net, and a short live queue layered on top
  expresses active intent without needing the two kept in sync.

### OQ-DRAFT-15 — Does the agent path work without commissioner rights?

**Never exercised.** Every draft in this research ran from the account that owns
the test leagues, so commissioner rights were always present.

- **Belief:** yes. `SELECT`, `DRAFT_LIST`, `AUTODRAFT` and `PING` are ordinary
  manager verbs — nothing observed suggests they are role-gated, and the target
  deployment needs only these four.
- **Evidence:** none directly. The belief rests on the absence of any
  role-related error on those verbs, which is weak: no run could have produced
  one, because the account always had the rights.
- **Falsified by:** any of the four verbs returning an `ERROR` frame, or being
  silently ignored, from a non-commissioner account.
- **Experiment:** run one complete draft from an ordinary manager account, with
  no commissioner verbs used at all — no `PAUSE`, no `ASSIGN`, no `SET`, no
  `UNDO`. The other seats must pick for themselves or expire.
- **Gates:** everything, quietly. The whole design assumes these four verbs work
  for the intended user, and that assumption has never met a test that could
  contradict it.

**Note on lab technique leaking into findings.** The harness used `ASSIGN` to
drive the other three teams in every live run, which is how off-turn windows
were kept open and how other teams were kept out of latched autopick. That is a
*research* technique and is unavailable in the target deployment. A
manager-only run will therefore also be the first observation of how a draft
paces when the agent can only act on its own seat.

### OQ-DRAFT-08 — What is ESPN's ranking actually computing?

**Active, ongoing work.** Partially answered; the remainder is deliberate
follow-up rather than a parked question.

- **Established:** the board is format-keyed and not league-computed (§9.2); a
  four-parameter model — raw projection for RB/WR/TE plus a ~110-point QB
  discount — reproduces it to 7.7% discordance (§9.3); it is not a
  replacement-level board, and no league size can be recovered from it.
- **Open:** what drives the residual 7.7%. Candidates are injury or age risk,
  ADP or consensus market data, positional tiering, and editorial adjustment.
- **Falsified by:** a model reproducing the board from published inputs to
  materially better than 7.7%, which would make it fully inspectable.
- **Experiments:**
  1. Regress the residual against candidate signals — age, injury designation,
     `percentOwned`, `draftAuctionValue`, prior-season actuals.
  2. Compare `draftAuctionValue` ordering against rank ordering; if auction
     values encode replacement level where ranks do not, that is a separate and
     possibly more useful artifact.
  3. Repeat the offset fit within each rank type to see whether the QB discount
     changes between STANDARD, PPR, and SUPERFLEX in the direction replacement
     math predicts.
  4. Refit K and D/ST, which were excluded from the current fit.
- **Gates:** whether a self-computed board can be justified over ESPN's, which
  is the core of any draft-board design.

### OQ-DRAFT-09 — Does `draftAuctionValue` encode what rank does not?

- **Belief:** unknown, and worth checking before building anything.
- **Evidence:** auction values are present on every row and were untouched by
  this session's analysis. Auction pricing is inherently a value-over-
  replacement construct in a way that a rank ordering is not.
- **Falsified by:** auction values proving to be a monotone transform of rank,
  which would make them redundant.
- **Experiment:** correlate `draftAuctionValue` against rank and against
  projection; fit the same per-position offset model to auction values.
- **Gates:** possibly supplies a ready-made replacement-aware artifact, which
  would change the §9.5 decision entirely.

### OQ-DRAFT-10 — What is the invalid time-of-day window for scheduling? — **ANSWERED**

- **Answer: there is no time-of-day window.** `SETTINGS_DRAFTSCHEDULE_INVALID_TIME`
  means the requested time is **not on a 15-minute boundary**. Drafts at 01:45,
  02:15, 02:45 and 03:00 were all accepted; the original 00:41 rejection was the
  increment rule, not the hour.
- **How the wrong belief survived:** every confirming probe used `now + N
  minutes`, which essentially never lands on a quarter hour. Eight consecutive
  rejections spanning afternoon, evening and overnight were read as supporting a
  time-of-day rule when they shared only the property of being off-boundary. A
  hypothesis tested exclusively with inputs that cannot distinguish it is not
  being tested.
- **Consequence:** schedule on `:00`, `:15`, `:30`, `:45` with seconds zeroed.

## 11. Capture environment

The harness lives in `tools/espn-draft-harness/`, alongside a protocol simulator
that reproduces everything in this document so agent code can be built without
scheduling a draft. Credentials come from a Playwright persistent profile, read
from a *copy* of the directory since Chromium locks the original.

Capture files redact `cookie` and `authorization` headers and `swid`/`espn_s2`
query parameters — the latter added after ESPN analytics beacons were observed
carrying `SWID` in the query string, which header-only redaction missed.

**Mock drafts are the venue for socket work; real leagues are the only venue for
REST work.** That split follows from §4 and covers most of what remains.

### 11.1 The draft harness

The August 2 results come from an autonomous harness rather than hand-issued
commands, because live-draft timing does not permit deliberation between frames.
Its structure is worth recording, since the same shape is what the product would
need:

- **A safety controller**, on a 250 ms tick, outranking everything else. It
  picks at a configurable margin before expiry, and — where commissioner rights
  exist — assigns for other teams well before theirs, because a missed pick
  latches that team into autopick and the `AUTODRAFT` verb carries no teamId, so
  another team's latch cannot be undone from our socket. **Driving other seats
  is a lab affordance**: it depends on `ASSIGN`, which the intended deployment
  does not have (`OQ-DRAFT-15`).
- **A write-path canary.** Every write experiment gates on a fresh `PING`/`PONG`
  round trip, and two unanswered heartbeats tear the socket down rather than
  letting it look healthy. This is the direct product of §6.0.
- **A negative-result guard.** Any experiment concluding "the server does not do
  X" re-proves write health *after* the write; if it cannot, the negative is
  downgraded to inconclusive rather than recorded. Four false negatives were
  caught this way before publication.
- **Retry on inconclusive**, so one transient fault does not permanently retire
  a question mid-draft.
- **A local protocol simulator** implementing §6.3, used to exercise the harness
  before spending a real draft on it. It enforces the newline terminator and can
  be told to go silently write-dead mid-session, which turns the failure that
  cost a live draft into a test case.

**A note on cost.** The first live attempt was lost entirely to unterminated
frames, and the fault was invisible because the socket kept receiving. The
harness now treats "connected and receiving" as saying nothing about write
health — which is the single most transferable lesson in this document.
