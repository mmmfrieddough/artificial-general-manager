# ESPN `draftStrategy` Write Semantics

**Research date:** August 20, 2026
**Method:** Direct authenticated API calls against two private test leagues in
season 2026, using a raw prober sharing the project transport adapter's request
profile. `AGM Draft Test 02` (league `2078126874`) is four teams, drafted, and
preseason; three accounts hold teams in it — the league creator on team 1, an
ordinary manager on team 4, and a second ordinary manager on team 3.
`AGM Capability Test 03` (league `1612301858`) is four teams and undrafted, with
no draft scheduled; only the league creator holds a team there, as is also true
of the other undrafted league available, `AGM Draft Test 01` (league
`118441700`). A 14-write battery ran against the drafted league and a 20-write
battery against `1612301858`.
**Status:** Observed evidence. Not a specification, and it authorizes no feature.
**Related:** `docs/research/README.md`, `docs/research/espn-draft-api.md`,
`docs/research/espn-read-capability-matrix.md`,
`docs/research/espn-api-traffic-policy.md`, ADR 0036, ADR 0045,
`OQ-ESPN-02`, `AS-ESPN-04`

## 1. How to read this

Evidence states are the ones in `docs/research/README.md`. Credential material
is the only redaction: account identifiers appear as `{SWID-COMMISSIONER}`,
`{SWID-MANAGER}` and `{SWID-THIRD}`, preserving the braces, and league, team and
player identifiers are recorded as observed.

Both leagues were needed and neither alone is sufficient, which is the first
finding rather than a note on method. The board is closed in a league whose
draft has completed, so the drafted league answers who may write and what closes
the board while refusing every legal write. The undrafted league answers what a
legal write does, and cannot answer the role question because no ordinary
manager holds a team in it. §5 is where that seam falls, and it is why one
clause of `AS-ESPN-04` is inferred rather than observed.

No write in the drafted league was accepted at all. In the undrafted league the
board was returned to the empty list the battery found, with one residue that
§3 explains and did not undo: `positionStrategy` and `roundStrategy` were absent
from that team's record beforehand and are empty arrays now.

## 2. The surface

**Observed.** One address, POST only:

```
POST https://lm-api-writes.fantasy.espn.com/apis/v3/games/ffl/seasons/2026
     /segments/0/leagues/{leagueId}/teams/{teamId}
```

A `GET` to the writes host returns `405 HTTP_METHOD_NOT_SUPPORTED`, so a
verification read is a separate request to the reads host and cannot reuse the
write's address.

**Observed, and it corrects `tools/espn-draft-harness/`.** `draftStrategy` is
carried on the **team endpoint** as well as on the league `mTeam` view:

```
GET {READS}/…/leagues/1612301858/teams/1?view=mTeam
→ 200 {"abbrev":"PPT", …, "draftStrategy":{"draftList":[{"auctionValue":0,"playerId":16800}, …]}, …}
```

Every verification read in both batteries used that endpoint and it reported the
stored list in an undrafted and a drafted league alike. The claim that the team
endpoint does not carry the field was the harness's alone — its simulator, its
fidelity assertion and its research runner each stated it, and
`espn-draft-api.md` never did; §5 there records the team endpoint as the write
address and says nothing about reading. The likely origin is a read made as an
account that did not own the team, where the field is present but empty and `{}`
is easy to read as absent. All four harness sites were corrected alongside this
record.

## 3. What a legal write does

**Observed.** The request carries `playerId` only; the response adds
`auctionValue: 0` and returns the **whole team object**, not the strategy alone:

```json
request : {"draftStrategy":{"draftList":[{"playerId":4429202},{"playerId":2576336},
                                         {"playerId":4429160},{"playerId":16800},
                                         {"playerId":4429205}]}}
response: {"abbrev":"PPT","divisionId":0,
           "draftStrategy":{"draftList":[{"auctionValue":0,"playerId":4429202},
                                         {"auctionValue":0,"playerId":2576336},
                                         {"auctionValue":0,"playerId":4429160},
                                         {"auctionValue":0,"playerId":16800},
                                         {"auctionValue":0,"playerId":4429205}]},
           "id":1,"isActive":false,"owners":["{SWID-COMMISSIONER}"],
           "playoffSeed":0,"points":0.0, …}
```

**The response body of an accepted write matched stored state.** A verification
read taken immediately after each of the fourteen accepted writes agreed with
that write's response every time, on membership and on order. That is a fact
about `200` responses only, and it is not an argument for skipping the
verification read: §8 is the case where no response arrives at all, and a
failure response is separately governed by `FR-WRITE-013`, which this battery
gives no reason to revisit.

**Whole-list replacement, confirmed against the failure it would look like.**
Writing five entries and then two left two stored:

```
POST {"draftStrategy":{"draftList":[{"playerId":16800},{"playerId":4429202}]}}
→ 200, stored [16800, 4429202]
```

Had the shorter write appended, the read would have shown seven entries, or six
with a dedup. It showed two. This is the property ADR 0045 rests `FR-WRITE-008`
on, and it holds.

**Order is preserved exactly.** Stored order matched sent order on every
accepted write, including one whose first entry was a lower-ranked player than
its second.

**D/ST negative ids survive the round trip, in position.**

```
POST {"draftStrategy":{"draftList":[{"playerId":16800},{"playerId":-16007},{"playerId":4429205}]}}
→ 200, stored [16800, -16007, 4429205]
```

**An empty `draftList` clears the board.** `{"draftStrategy":{"draftList":[]}}`
returned `200` and a subsequent read reported an empty list.

**An empty `draftStrategy` object is a no-op, not a clear.** This is the pair
that matters, because the two payloads look alike and do opposite things:

| Payload | Result |
|---|---|
| `{"draftStrategy":{"draftList":[]}}` | board cleared |
| `{"draftStrategy":{}}` | `200`, board **unchanged** |

Had `{}` cleared, the read would have shown an empty list. It showed the single
entry stored before it.

**Absent and empty are distinguishable in the stored record.** Before any write
naming them, responses carried `draftStrategy` with `draftList` alone.
After a write sending `"positionStrategy":[]` and `"roundStrategy":[]`, both keys
persisted as empty arrays and appeared in every later response. ADR 0036 clears
those fields explicitly, so the product's own reset is what converts absent into
empty, and a consumer must not read a missing key as a set-and-empty one.

## 4. What closes the board

**Observed, and it adds a state `espn-draft-api.md` §5.3 does not have.** That
table gives `draftStrategy` one closing condition, `draftDetail.inProgress`,
under `409 DRAFT_ALREADY_INPROGRESS`, and attributes the post-draft freeze to
league settings rather than to the board. In league `2078126874`, with
`drafted: true` and **`inProgress: false`**, every board write was refused:

```
POST .../leagues/2078126874/teams/4  {"draftStrategy":{"draftList":[…]}}
→ 409 {"messages":["Draft is already in complete."],
       "details":[{"message":"Draft is already in complete.",
                   "shortMessage":"Draft is already in complete.",
                   "resolution":null,"type":"DRAFT_ALREADY_COMPLETE",
                   "metaData":null}]}
```

So the board has **two** closing conditions under two distinct types, and the
second is terminal in a way the first is not: `inProgress` is a stored, directly
writable flag, while a completed draft is cleared only by the commissioner reset
in `espn-draft-api.md` §3.5. Fourteen writes spanning legal payloads, malformed
payloads and both roles all returned it in that league.

This closes a gap that would otherwise have surfaced at the worst moment. Rerun
of the board build after a draft completes does not silently write a list nobody
will use; it fails, typed, and the write path can say why.

## 5. Who may write — `AS-ESPN-04`

**Observed: the gate is ownership, and it is not the league-role gate.** Three
requests, identical but for the account, sent within one battery:

| Account | Target | Result |
|---|---|---|
| ordinary manager (team 4) | team 3, not theirs | `401 AUTH_UNAUTHORIZED_FOR_TEAM` |
| commissioner (team 1) | team 3, not theirs | `409 DRAFT_ALREADY_COMPLETE` |
| ordinary manager (team 4) | team 4, their own | `409 DRAFT_ALREADY_COMPLETE` |

```
→ 401 {"messages":["You are not authorized to edit this team."],
       "details":[{"message":"You are not authorized to edit this team.",
                   "shortMessage":"You are not authorized to edit this team.",
                   "resolution":null,"type":"AUTH_UNAUTHORIZED_FOR_TEAM",
                   "metaData":null}]}
```

Two things follow, and the second is the one `AS-ESPN-04` asked for.

**Authorization is evaluated before draft state.** The first row proves it: the
same account, in the same league, at the same moment, is stopped at `401` for a
team it does not own and reaches `409` for one it does. A caller therefore
cannot read draft state out of an authorization failure.

**The ordinary manager passes authorization for its own team.** Given the
ordering above, a `409` is only reachable past the authorization layer, and the
ordinary manager's own-team write reached it. The type is also the wrong one for
a role gate: this same account's *settings* write was refused
`401 AUTH_NOT_LEAGUE_MANAGER` (`espn-read-capability-matrix.md` §7.1), so it
demonstrably trips the league-role gate where one exists, and tripped nothing
here.

A fourth request makes the role question symmetrical. Each of the three accounts
wrote its **own** team's board in that league:

| Account | Own team | Result |
|---|---|---|
| commissioner | 1 | `409 DRAFT_ALREADY_COMPLETE` |
| ordinary manager | 3 | `409 DRAFT_ALREADY_COMPLETE` |
| ordinary manager | 4 | `409 DRAFT_ALREADY_COMPLETE` |

Commissioner and ordinary manager are indistinguishable on the own-team board
write. Had a role gate applied, the two ordinary managers would have been
refused where the commissioner was not.

**Inferred, and named as such: an ordinary manager's own-team board write
succeeds.** No `200` from an ordinary manager was observed, because the only
league where one holds a team has a completed draft, and the only undrafted
leagues available have no ordinary manager in them. Every gate the write must
clear was cleared; what remains unobserved is the acceptance behind them, and
§10 records what closes it.

**Observed: the commissioner clears the ownership gate on a team it does not
own.** The second row above is a commissioner reaching the draft-state check on
another manager's team, where the ordinary manager was stopped at `401`. Whether
the write would then be accepted is **inferred** on exactly the same footing as
the clause above, and for the same reason: the only league where the question
arises has a completed draft. That is a wider authority than the product
needs — ADR 0036 writes only the owner's own board — and it is worth knowing
before any capability is given commissioner credentials.

## 6. The failure taxonomy

**Observed**, all against league `1612301858` with a known board stored before
each, and a verification read after each:

| Payload defect | Status | `details[0].type` | Message |
|---|---|---|---|
| `playerId` absent from the pool | `400` | `PLAYER_NOT_FOUND_PLAYERPOOL` | `Player 999999999 does not exist in the league's player pool` |
| the same `playerId` twice | `400` | `DRAFTSTRATEGY_PLAYERLIST_DUPLICATE` | `Draft list contains a duplicate playerId: 16800` |
| an entry carrying no `playerId` | `400` | `PLAYER_NOT_FOUND_PLAYERPOOL` | `Player 0 does not exist in the league's player pool` |
| `draftList` not a list | `400` | **absent** | `Invalid Input.` |
| team id not in the league | `404` | `GENERAL_NOT_FOUND` | `Not Found` |
| `playerId` as a string | `200` | — | accepted, stored as an integer |

Four of these are worth stating as properties rather than rows.

**A rejected write changes nothing.** After each `400`, the verification read
reported the board stored before it, unchanged and complete. The surface
replaces whole lists and validates before it stores, so there is no
partial-application hazard on rejection any more than on success.

**The error envelope is not uniform.** `Invalid Input.` carries `messages` and
no `details` array at all. A classifier reaching for `details[0].type` gets
nothing on exactly the malformed-payload case where it would most want a type,
and must fall back to the status.

**A missing `playerId` is reported as player 0**, not as a missing field. The
value defaults before validation, so a serializer bug that drops the key
produces a pool-membership error naming a player that was never sent, and a
reader chasing "player 0" finds nothing.

**A string `playerId` is coerced and accepted.** `{"playerId":"4429202"}`
returned `200` and stored the integer. Leniency here is not leniency
everywhere: it says nothing about other fields, and nothing about whether a
non-numeric string would be coerced or refused.

## 7. Stale state: there is no concurrency control

**Observed.** The read returns a weak `ETag`, and the write ignores it:

```
GET  {READS}/…/teams/1?view=mTeam   → 200, ETag: W/"015cc9aaca0c04c7dbe1b7f2392f53aae"
POST {WRITES}/…/teams/1             If-Match: W/"015cc9aaca0c04c7dbe1b7f2392f53aae"
     {"draftStrategy":{"draftList":[{"playerId":4429160}]}}
→ 200, stored [4429160]
```

The `If-Match` was deliberately stale: a write had landed between the read that
produced the ETag and the request that carried it. It returned `200` and applied
the new list.

**That probe is weaker than it looks, and the limit is worth stating.** The ETag
was minted by the reads host and sent to the writes host, which §2 shows are
separate services. A `200` is therefore what both hypotheses predict — no
concurrency control, or a token meaningless at that address — so by the rule in
`docs/research/README.md` this measured nothing about `If-Match` itself. What
survives it is the sequencing, which needs no header: **the board is
last-write-wins**, observed directly in two back-to-back writes where the second
list replaced the first with no read between them, and in §8 where a write the
client had abandoned still overwrote the state before it. No conditional
mechanism has been found, and none has been ruled out.

Two consequences, both already load-bearing elsewhere:

- ADR 0045's reload-before-submit is the only protection against destroying
  state the caller did not intend to send, and this record confirms it is doing
  real work rather than guarding a case the server would have caught.
- No conflict was detectable at write time on any path exercised here, and none
  arrived as a typed result. A conflict was visible only by reading afterwards
  and noticing the board was not what was sent.

The ETag remains a valid conditional-**read** token, and the reads are what
`espn-api-traffic-policy.md` caches.

## 8. The unknown outcome

**Observed, and it is the finding with the most operational weight here.** A
legal write was sent with a 50 ms client read timeout and abandoned before any
status arrived. The client saw `ReadTimeout` and never learned an outcome. A
verification read afterwards showed the abandoned write **had landed**:

```
before  : stored [4429202, 2576336, 4429160]
POST    : {"draftStrategy":{"draftList":[{"playerId":-16007},{"playerId":4429205}]}}
          → client gave up; no status ever seen
after   : stored [-16007, 4429205]
```

Had abandoning the request aborted it, the read would have shown the prior
three-entry board. It showed the payload the client never got an answer for.

**A transport failure on this surface does not mean the write did not happen.**
The client giving up does not stop the server from committing. That is exactly
the condition `espn-api-traffic-policy.md` writes its "never blindly retry a
write whose outcome is unknown; reconcile current state first" rule for, and the
transport adapter's refusal to retry non-`GET` requests is correct rather than
merely cautious. It also means the verification read is **mandatory rather than
advisory**: it is the only thing that resolves the unknown class, and §3's
finding that the response body equals stored state does not help when there is
no response body.

One boundary this does not establish: the request here was fully sent before the
client stopped waiting. A failure *while sending* — a connection reset mid-body
— is a different case and was not exercised.

## 9. Read scoping

**Observed.** `draftStrategy` is populated only for the reading session's own
team. With a 122-entry list stored on team 1 of league `2078126874`:

| Read as | Reading | `draftStrategy` |
|---|---|---|
| commissioner, who owns team 1 | team 1 | 122 entries |
| ordinary manager on team 4 | team 1 | `{}` |
| ordinary manager on team 3 | team 1 | `{}` |
| commissioner | team 4, which it does not own | `{}` |
| ordinary manager on team 4 | team 4, its own | `{}`, and the team genuinely had none |

The field is present in every case; only its contents are scoped. Had the view
been unscoped, the two ordinary managers would have seen the same 122 entries.
The fourth row is the one that rules out role: the commissioner reading a team
it does not own gets `{}` like anyone else, so the scope is ownership on reads
even though §5 shows it is not on writes.

Two consequences. A verification read must be made **as the writing account**,
since another account's read cannot see the board at all and reports an empty
one rather than an error. And a board written for the owner is not visible to
opponents through this field, which is a privacy property of the surface worth
knowing before anything is built on it.

## 10. What was not observed

Named so none of it is mistaken for established.

| Not observed | Why | What it blocks |
|---|---|---|
| A `200` from an ordinary manager's own-team board write | The only league where one holds a team has a completed draft; the undrafted leagues have no ordinary manager in them. Every gate ahead of acceptance was observed cleared (§5) | The last clause of `AS-ESPN-04`. Closing it needs an ordinary manager account holding a team in an undrafted league, which is a league-join in ESPN's own interface rather than an API step. **Retracted, October 17, 2026:** a join is an API call, `espn-draft-api.md` §3.6 |
| Any write while `draftDetail.inProgress` is `true` | No draft was scheduled or run for this battery | Nothing here. `espn-draft-api.md` §5.3 records that refusal and this record does not revisit it |
| Whether a board write is refused between `availableDate` and draft start | Same. ADR 0036 treats room-open as the wall by choice rather than by measurement, and that is unchanged | Nothing. The margin is deliberate |
| A concurrent write from two sessions to one team | Ownership scoping means only one ordinary account can write a given team, and the commissioner-plus-owner pair was not raced | Whether last-write-wins resolves a true simultaneous pair the way it resolves a sequential one |
| Whether any conditional header works on the writes host | The only ETag available is minted by the reads host, and §7 explains why sending it across cannot decide the question | Nothing the write path needs today, since it must reload regardless. It does mean \"no concurrency control exists\" is unproven rather than established |
| Whether `draftStrategy` appears without `view=mTeam` | Every read in both batteries carried the view parameter | Whether a verification read may omit it. The harness serves the field either way, so agent code developed against it would not discover a dependency |
| A connection failure while the request body was still being sent | The §8 probe abandoned the read, not the send | The other half of the unknown class. A partially sent write may or may not commit |
| Any `403`, `5xx`, `429`, or `Retry-After` on this surface | None occurred under a 34-write workload across two leagues | The upstream-failure half of write classification, and any pacing behaviour under resistance |
| Whether a non-numeric string `playerId` is coerced or refused | Only a numeric string was sent (§6) | The boundary of the coercion, and therefore whether input typing can be relied on to catch anything |
| `excludedPlayerIds`, `positionStrategy` and `roundStrategy` as anything but cleared fields | ADR 0036 sets none of them, so a battery exercising them would characterize a surface nothing uses | Nothing this project builds |
| Whether a very long list is bounded | The largest list sent was five entries; the largest observed at rest is 122 | Whether a full-pool board hits a size limit. `espn-draft-api.md` §5.2 records 1026 persisted through the web client |

## 11. The same surface through the product's own write path

**Observed, August 21, 2026.** Everything above came from a raw prober sharing
the transport adapter's request profile. This run used the shipped path
instead: the transport adapter, the semantic board write and read, and the
adapter layer that names the outcome.

In `1612301858` as the commissioner, on team 1: the board read empty, a write
in dry-run mode sent nothing, and `[4429202, 2576336, -16007]` was accepted and
echoed in that order, the D/ST id included. A read afterwards agreed with the
response, and the board was returned to the empty list found before it.

In `2078126874` as the ordinary manager, on team 4: refused, and classified
`DRAFT_ALREADY_COMPLETE` from the type rather than from the `409`.

**Observed, and it separates two answers §3 does not.** An accepted write names
`draftList` in its echo whether or not the list has anything in it: a write of
one entry came back with that entry, and a write of `[]` came back with
`"draftList": []` rather than with the key dropped. So a `200` whose
`draftStrategy` omits the list entirely is an answer that reports nothing about
the board, distinct from one reporting a board that was cleared. Both echoes
also carried `positionStrategy` and `roundStrategy` as the empty lists sent.

Nothing here departs from §3, §4 or §6, and no trigger below was reached.

## 12. Revalidation triggers

Revisit this record when a league this project holds is undrafted and an
ordinary manager holds a team in it, which closes §5; when the write path first
meets a `403` or `5xx` on this surface, which is the row §10 leaves widest; when
a board write is refused with a type not in §4 or §6; or when ESPN's response
stops carrying the whole team object, which §3 lets a caller rely on.
