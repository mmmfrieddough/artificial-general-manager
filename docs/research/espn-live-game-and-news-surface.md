# ESPN Live Game Push, NFL Game Feeds, and Player News

**Research date:** September 19, 2026
**Status:** Dated observation. Not a specification, and it authorizes no
feature. Nothing here is a decision to build a push consumer, a news reader, or
an NFL game ingest.
**Method:** Chromium driven through the DevTools protocol on a logged-in
persistent profile, recording every request, response body, WebSocket frame and
EventSource message across nine `fantasy.espn.com` pages, against
`AGM Draft Test 02` (league `2078126874`, season 2026, four teams, `scoringPeriodId` 2).
The client bundles the capture stored were then read directly, and the transport
they describe was exercised from a standalone Node client with no browser and no
cookies. Live push was observed against college football and MLB topics, which
had games in progress on the capture date; the NFL had none.

**Scope:** The surface outside `lm-api-reads.fantasy.espn.com`, and one content
surface that straddles both: §5 is on the Fantasy read host because news and
outlooks are only legible beside each other. Every field-level and filter-level
fact stays in `docs/research/espn-read-capability-matrix.md`, which owns that
host, and is referenced rather than restated here. The `User-Agent` rule that governs every
`site.api.espn.com` read below is owned by
`docs/research/nfl-com-source-review.md` §4.7 and §4.7.1.

## 1. FastCast, the real-time transport

**Observed.** ESPN pushes live updates over a WebSocket pub/sub service the
client calls FastCast. It is site-wide rather than a Fantasy feature: the same
bus carries the general scoreboard topics that `www.espn.com` uses, and Fantasy
subscribes to its own topic on it.

### 1.1 Connecting

A traffic manager hands out a host and a token per session:

```
GET https://fastcast.semfs.engsvc.go.com/public/websockethost
→ 200 {"ip":"pe9cee0d08-…-3-82-153-…fastcast.semfs.engsvc.go.com",
       "token":"MTc4OTg0NTcyMzA5OQ==:TsWilu1u5lvVhaIbmqlzclcv6sY=",
       "port":9571,"securePort":9573}
```

The socket URI is assembled from that answer, with `BUSINESS_ID` fixed at
`12000` in the bundle:

```
wss://{ip}:{securePort}/FastcastService/pubsub/profiles/12000?TrafficManager-Token={token}
```

**Observed.** No ESPN credential is involved. Every subscription below was made
from a standalone Node process carrying no cookies, no `SWID`, and no
`espn_s2`, and was served. The traffic manager answers an unauthenticated `GET`.

### 1.2 The message protocol

The bundle names seven operation codes:

| Code | Meaning |
|---|---|
| `C` | connect |
| `S` | subscribe |
| `U` | unsubscribe |
| `H` | checkpoint |
| `P` | publish |
| `R` | received |
| `M` | maintenance |

**Observed, and the table above is not closed.** Two further codes arrived that
the bundle's own map does not name: `B` roughly every ten seconds, carrying
nothing, which behaves as a heartbeat, and `I` carrying
`{"op":"I","pl":"0","tc":"…","mid":3334944}`, which behaves as a message-index
marker. Neither is documented anywhere the client reads.

A whole exchange, verbatim, against `scoreboard-ffl-fantasycast`:

```
->  {"op":"C"}
<-  {"op":"C","rc":200,"sid":"865c245e5c5842c898…"}
->  {"op":"S","sid":"865c245e5c5842c898…","tc":"scoreboard-ffl-fantasycast"}
<-  {"op":"S","rc":200,"tc":"scoreboard-ffl-fantasycast"}
<-  {"op":"H","tc":"scoreboard-ffl-fantasycast",
     "pl":"https://fcast.espncdn.com/FastcastService/pubsub/profiles/12000/topic/scoreboard-ffl-fantasycast/message/2156369/checkpoint"}
<-  {"op":"B"}        (repeating, about every 10 s)
```

**The checkpoint is a URL rather than a payload.** Fetching it returns the full
current document for the topic, which is how a subscriber gets its base state.

### 1.3 Pushes are JSON Patch against that document

A publish frame wraps a compressed payload:

```json
{"ts":1789846903276,"~c":1,"pl":"eJzFllFvmzAQx78K4jkbhgBNeF33MGnSMjXTNE19uODbYs3YyD7o0LR89hnWDhKllVocjODi6…"}
```

`~c: 1` marks the payload compressed. It is base64 of a zlib stream, and the
decoded body is a JSON Patch array (RFC 6902). From the Fantasy baseball topic
during a live MLB game:

```json
[{"op":"replace","path":"/events/0/lastPlay/text",
  "value":"Greene scored on Burke wild pitch. Chicago White Sox challenged…"},
 {"op":"replace","path":"/events/0/scoringPlays/3/text","value":"…"},
 {"op":"replace","path":"/events/0/gameLog/46/shortText","value":"…"}]
```

**Derived, and it is the load-bearing consequence.** The paths are positions
inside the checkpoint document, so a patch cannot be applied by a client that
does not already hold it. The snapshot is a prerequisite rather than a
convenience, and a consumer that subscribes without fetching one has nothing to
write into.

**Observed.** The two topic families address their patches differently. A
general scoreboard topic keys by event uid, and a Fantasy topic keys by array
index:

```
scoreboard   replace  s:20~l:23~e:401858450~c:401858450/clock   = "12:46"
fantasy      replace  /events/0/lastPlay/text                   = "…"
```

### 1.4 Topic names

The bundle builds a Fantasy topic as
`` `scoreboard-${gameAbbrev.toLowerCase()}-fantasycast` ``, giving
`scoreboard-ffl-fantasycast` for football and `scoreboard-flb-fantasycast` for
baseball. General scoreboard topics are `event-{sport}-{league}`, with
`event-topevents` and `event-topsoccer` as special cases. A helper appends
`-{region}-{lang}` when the site is not `espn` or the locale is not `en`/`us`.

| Topic | Subscribed | Pushes seen | Source live at the time |
|---|---|---|---|
| `event-football-college-football` | `rc: 200` | 4 in 40 s | 4 games in progress |
| `scoreboard-flb-fantasycast` | `rc: 200` | 1 in 50 s | 1 MLB game in progress |
| `scoreboard-ffl-fantasycast` | `rc: 200` | **none** | no NFL game in progress |

### 1.4.1 The Fantasy topic carries every player's live stat line

Recorded September 24, 2026, at 11:35 PM EDT, minutes after the Thursday game
(Green Bay at Atlanta) went final. No other NFL game was in progress.

**Observed.** The football checkpoint's `statistics`, in the shape §2
records, held 71 entries, every one from the game just played, beside the
week's sixteen `events`. Both clubs' D/ST entries were present under their
negative ids, and so were individual defensive positions no standard lineup
starts.

**Observed.** Those stat ids are the Fantasy API's own. The league read returned
26 of the 71, and for 25 of them the checkpoint's `stats` matched the player's
weekly actual line (`statSourceId` 0, `statSplitTypeId` 1, scoring period 3) id
for id and value for value. The 26th carried one stat id, `39`, that the league
read's line lacked. Applying the test league's `scoringItems` to the
checkpoint's stats reproduced ESPN's `appliedTotal` exactly for all 26.

**Observed.** The same night, during live MLB games, the Fantasy baseball topic
pushed 15 patches in 90 seconds. Most touched `/events/…`, and 32 operations
were `replace /statistics/{playerId}/stats/{statId}`, a stat changing in play.

**Derived.** A consumer holding the football checkpoint and the league's
scoring settings can keep every player's league-scored points current from this
topic alone, with no call to the league API.

**Observed**, September 27, 2026, across the 1:00 PM and 4:05 PM EDT games.
In five minutes of the first, the football topic pushed 63 patches, 1,191 operations, and 246 of them
touched `/statistics/{playerId}/stats/{statId}`: 221 `replace`, 23 `copy`, one
`move` and one `remove`. A player's first statistic of the game arrived as an
`add` of his whole `/statistics/{playerId}` entry, five times. A consumer needs
all of RFC 6902 rather than `replace` alone. A play's statistics arrived in the
same push as its `lastPlay/text` or up to about ten seconds after it, in steps
of the roughly three seconds between pushes: over 665 plays in the 4:05 PM
games, 205 in the same push, 227 one push later, 134 two later and 40 three
later. The kickoff itself arrives as a patch: `/events/{n}/status` to `"in"`
with `fullStatus/type/name` `STATUS_IN_PROGRESS`, at 4:05:33 PM for a game
scheduled for 4:05.

**Observed**, the same day. **The topic reorders `events` without sending a
patch for it.** An index whose `percentComplete` had reached 100 as its game
ended at 3:57 PM received 7.72 at 4:12:45, a value only a 4:05 PM game could
hold. A second client held the whole document from its 6:29 PM checkpoint and
named each game by its `id`, and that was not enough: at 7:28:00 the game it
held at index 0, already final, received `percentComplete` 97.13 and a
fourth-quarter clock of 1:43, which belonged to another game, and at 7:28:03 a
patch failed to apply to its document. The fresh checkpoint taken at 7:28:17
had moved that game and its neighbour from indexes 0 and 1 to 11 and 12.
Neither capture holds any `move`, `add` or `remove` on `/events` itself, so a
held document assigns values to the wrong game from the reorder until
something forces a new checkpoint. The frame that announces a reorder, observed
since, is below.

**Observed.** Each player's `statistics` entry carries an `injury` object with
ESPN's note (`shortComment`: "The Dolphins ruled Achane (knee) out for the
remainder of Sunday's game against the Chiefs."), but it changed after the
league read's `injuryStatus` in every case seen: by at least 2 minutes for
Achane's ruling, 6 for Travis Etienne Jr.'s, 11 for Hall's and 16 for Jefferson
moving back to `QUESTIONABLE` (`espn-read-capability-matrix.md` §11.8).

**Derived, from the page bundle read September 25, 2026.** This is how the
FantasyCast page keeps its matchups live. It reads the league once on load, in
one request carrying `mMatchup`, `mMatchupScore`, `mRoster`, `mScoreboard`,
`mSettings`, `mStandings`, `mStatus` and `mTeam`, reads the week's games and
their `statistics` from the §2 feed, and subscribes to the topic. Its
`fastcastCB` handler takes each patched document and recomputes every matchup
in the browser. None of the bundle's timers re-read the league: they drive
socket reconnection, a check for the machine having slept, and animation.
**Untested:** watching the page do this during an NFL game.

**Observed.** The league read serves the same figures the page computes;
`docs/research/espn-read-capability-matrix.md` §11.8 records which. The page's
own arithmetic exists so it can move on every push without asking the server.

**The page's calculation**, from the bundle, per starter and then per team:

| Figure | How it is computed |
|---|---|
| Live points | The player's actual stat line scored with the league's rules. A D/ST's is scaled by the fraction of its game played, because its points-allowed scoring starts high at kickoff. |
| Remaining points | Fraction of the player's game left, from `percentComplete`, times ESPN's pregame projection. Nothing for a player marked `OUT`. |
| Team projected | Sum over starters of live plus remaining. |
| Team ceiling | Sum over starters of live plus fraction left times the player's `appliedTotalCeiling`, a figure ESPN serves on each projected stat line. |
| Win probability | The margin is treated as normal, with mean equal to the difference in team projections and standard deviation `sqrt(((ceilingA - projectedA)^2 + (ceilingB - projectedB)^2) / 2)`, read from a two-decimal z-table and held between 1% and 99% while any starter has a game left. |

**Observed.** Reimplemented from that description and run against the test
league's two matchups the same night, the team projections matched ESPN's
`totalProjectedPointsLive` to the cent on all four sides. ESPN's own function,
main bundle module 276, loaded through the bundle's module graph and called on
the same inputs, returned the same two win probabilities to four places, 0.7580
and 0.4562. The server's `winProbability` for the same sides was 0.75 and 0.46,
so the page and the league read disagree by up to a point, and the server's
calculation is not visible.

**Observed.** The page scores a stat line itself. `updatePlayerStats` sums, over
the league's `scoringItems`, each stat times the item's `pointsOverrides` entry
for the player's default position or else its `points`. That plain weighted sum
is complete for a points league because ESPN delivers bonuses and D/ST
points-allowed tiers as stat ids of their own in the raw line.

How the formula's probabilities compare with results, and a calibrated
alternative, are in `docs/research/espn-projection-accuracy.md` §8.

**Observed.** Missed patches cannot be fetched afterwards. The checkpoint URL
names a message id, and requesting `…/message/{id}` without `/checkpoint` answers
`404` for that id and for earlier ones. A consumer that drops the socket
re-subscribes and starts again from a fresh checkpoint.

**Observed December 24, 2026**, before that day's game, from Python's
`websockets`, with and without an `Origin`.

- Frames carry a message id, `mid`, and the checkpoint frame carries the one its
  document was saved at. On `event-football-nfl` a new subscriber was then sent
  the messages after it as `R` frames, in the same envelope as a `P`, with
  `lt: true` on the last, before any `P`. Ids ran without a gap across `R`, `P`,
  and `I` on that topic.
- An `I` frame with id 4411721 was followed, on the next connection, by a
  checkpoint saved at 4411721. Seen once, so whether an `I` announces a new
  checkpoint is **untested**.
- `B` heartbeats came up to about 20 seconds after the subscription.
- On finished game `401873138`, the §2 feed held 11 plays, its last drive's and
  the scoring ones. Every one was in the game's play list (§3.1) under the same
  id, its `playId`, with the same text, clock, period, score, net yards, start,
  end, and players, apart from a `teamQuarterback` entry with a negative id
  beside each passer. They lack the list's `isPenalty`, `isTurnover`, `team`,
  `scoreValue`, and `drive`, and the last entry its `wallclock` and
  `sequenceNumber`.
- The §2 feed's last drives for that week's 16 finished games held 11 timeouts,
  each an entry of `playType` "Timeout" with a text such as "Timeout #2 by CLV
  at 01:33." No field gives how many a club has left.
- `situation` on the core API was an empty body before the game, with
  `max-age=600`.

**Observed December 24 and 25, 2026**, on one connection to the §2 topic held
from before `401873140` to the second quarter of the next day's game, with one
game live at a time.

- **An `I` announces a saved checkpoint.** All 639 came after three `P` frames or
  fewer, with the next message id, and the checkpoint URL with that id answered
  `200` each time. A document held from the first checkpoint and only patched
  since matched every one.
- After a touchdown the extra point first came as a play of its own, with a
  negative `playId` such as `-558283`, a text such as "(Ka'imi Fairbairn Kick)",
  and the score after it. Within about 35 seconds the kick was part of the
  touchdown's own play and the entry was gone.
- A clock was corrected back by one second, which took `percentComplete` down
  with it.
- Finished `401873140` moved down `events` in a patch that said so, with `move`
  operations and the fields that differ, `id` among them. The unannounced
  reorder above did not recur.
- `401873141` became final at 4:11:18 PM EST, and 3 seconds later a patch gave
  its `drive` an `end` and an "End of Game" play. With no other game live, the
  next `I` came over six minutes after that patch.
- **A reorder is announced by a `P` that holds no patch.** Its `pl` is
  `{"useCDN":true,"eventId":"2345266","edgeUrl":"…/message/2345266/checkpoint"}`,
  the address of the checkpoint the `I` just before it saved. It came at 7:56:45
  and 8:26:45 PM EST on December 25, twice in 3,079 `P` frames. Each time the
  checkpoint held the same 16 games in another order and nothing else had
  changed, and the patches after it apply to that checkpoint. A second client that
  could not read it and connected again met it each time until the next `I`.

**Derived December 31, 2026**, from one installation's record of the 16 games `401873140` through `401873155`. Of 2,961 plays, six first came with `homeScore` and `awayScore` both 0 when neither the game's own score nor the plays before them were: five ordinary plays and a touchdown. Each was the game's last play, still at 0-0, for 10 to 62 seconds. None came with only one side's score missing. An earlier play can also hold points since taken back: a Chicago field goal nullified by a penalty in `401873141` still said 10-10 almost half an hour after it, while the game and the plays after it said 7-10.

### 1.4.2 Injury reports can disappear before a return is announced

**Observed December 24 and 25, 2026.** Three operations from messages 2341970, 2342231, and 2342323 on the public `scoreboard-ffl-fantasycast` connection described above, one per message in receipt order.

```jsonl
{"op":"add","path":"/statistics/4432777/injury","value":{"id":"655090","shortComment":"Trotter won't return to Thursday's contest against the Texans due to a knee injury.","status":"Questionable","date":"2026-12-25T02:09Z","type":{"id":"2","name":"INJURY_STATUS_QUESTIONABLE","description":"questionable","abbreviation":"Q"}}}
{"op":"add","path":"/statistics/4429059/injury","value":{"id":"655091","shortComment":"Marks sustained an ankle injury during Thursday's game at Philadelphia.","status":"Questionable","date":"2026-12-25T02:58Z","type":{"id":"2","name":"INJURY_STATUS_QUESTIONABLE","description":"questionable","abbreviation":"Q"}}}
{"op":"remove","path":"/statistics/4429059/injury"}
```

**Observed.** The note ruling Jeremiah Trotter out carried a Questionable designation. This is the designation in the push, independent of the player pool's `injuryStatus`. Woody Marks had carries at 2342259 and 2342265. The push removed his report at 2342323. The play text first announced his return at 2342410, about 13 minutes after removal.

**Observed.** Two copies of Chicago play 4018731413281 changed in opposite orders. Neither named an injured player at 2343768. The text at `/events/0/drive/plays/9/text` named Luther Burden at 2343771, followed by `/events/0/lastPlay/text` at 2343772 three seconds later. The latter changed the injured player to Kyle Monangai at 2343774. The drive copy followed at 2343775, 12 seconds later.

**Derived December 28, 2026.** In a replay of FantasyCast from checkpoint 2341239 through 2356528, count each combination of play id, player label, and "was injured" or "has returned" once during play. Of 84 such mentions, 10 appeared 3.0 to 12.8 seconds earlier in a copy that would be overwritten if merged in order of scoring plays, recent plays, drive, then last play. All 84 eventually appeared in the merged text. A first mention can itself be wrong, as on the Chicago play above.

**Observed December 28, 2026.** The final core play lists for the same 15 games (401873140 through 401873154) held 81 mentions by that count, all present in the push. Two extra live mentions were Burden and Monangai on 4018731413281. The drive removed the wording there and added it on the earlier 4018731413206. Monangai returned on 4018731413859 and was injured again on 4018731413881. The third extra mention was R.Jenkins on 4018731493289. A final list cannot establish the first time its wording was visible.

**Derived January 1, 2027**, from the same connection, for `401873140` through `401873156`: 17 games and 36 players of any position whose line gained an injury report during play.

- **Most notes trail the play text.** For the 22 players also announced hurt in a play's text, the first report came a median of about 20 minutes later (8 to 46). The other 14 had no such announcement before it, and for most the report was the only sign.
- **Reports change about every 15 minutes.** A game's reports came at the same few minutes past each quarter hour, such as 2:12, 2:27, 2:42, and 2:57 PM EST.
- **A bare designation often comes first**, with a negative `id` and a `shortComment` of `questionable` or `out`. About 15 minutes later a written note replaces it under another `id`. It is the same injury.
- **A note can be older than the return.** Five players had a first written note, "questionable to return", 5 to 44 minutes after a play's text said they were back. For two of them it replaced a bare designation from before the return.
- **Concussion checks have their own wording**: "is being evaluated for a possible concussion and is questionable to return to Sunday's game", or "is being evaluated for a concussion Sunday night against the Cowboys". Nine players had one.
- **A status of `Active` on a "questionable to return" note means he is back.** Both players it happened to had been announced back 3 and 20 minutes earlier. Each report was gone 5 minutes later.
- **Rulings held.** None of the 21 players ruled out was announced back.
- **A note can go back to an earlier one.** B. Cook's went from ruled out to "questionable to return" 45 minutes later, still with a status of `Out`.
- **The push can miss an announcement the play list has.** The list's `4018731552010` ends "NYG-J.McCarthy was injured during the play.", on the last play of a half. Every pushed copy during the game stopped at the sentence before it, which named another player.

**Observed January 1, 2027.** In `401873156`, with the play list read every 20 seconds, Cook's injury was in the push at 8:54:26 PM EST and in the list read at 8:54:36, and N. Wiggins's at 11:23:51 and 11:23:56. The fantasy player pool lists neither, since both are defenders. No quarterback, back, receiver, or tight end was announced hurt.

**Observed.** An announcement names a player as the play text does, which is not always his first initial. Teammates who share one can get longer initials (`Br.Robinson`, `Bri.Thomas`), a last name keeps its space (`A.St. Brown`), and the initial can come from another first name (`A.Ogletree` for Drew Ogletree). nflverse's 2023 to 2025 plays announce `DET-A.St. Brown` nine times.

**Observed January 1, 2027.** The form can change from game to game. In the Falcons' finished play lists for Weeks 1 to 15, Bijan Robinson is `Bi.Robinson` in nine games and `B.Robinson` in the five of Weeks 9 to 14, when his teammate Brian Robinson Jr. had no play. Brian is `Br.Robinson` in every game he had one, including Week 16, which Bijan missed.

**Derived January 1, 2027**, from the fantasy player pool's `injuryStatus` as one installation recorded it every five minutes, and ESPN's finished play lists, Weeks 4 to 13 of 2026. Of 60 backs, receivers, and tight ends tagged Questionable or Doubtful during a game with no injury announced for them in a play before it, 15 (25%) had another carry or target. The live model's chances, fitted on announced injuries, expected 46%. Of 36 whose tag followed an announcement and who were not yet back, 12 (33%) had one, against 39% expected, which is within chance. `tools/espn-projection-model/README.md` has the method.

### 1.4.3 What the push gets wrong about where a game stands

**Derived December 31, 2026**, from the recorded pushes of `401873140` through `401873155`, 45 hours of play without halftime. Each of 13,934 updates was read as the live odds read it, for who has the ball or kicks off, the down, distance, spot, score, clock, timeouts, and stat lines. What it gave was set beside the finished play list and nflverse's next snap. ESPN's own record was wrong in these ways, the ones that change the odds most first.

| What ESPN gave | How often | For how long |
| --- | --- | --- |
| The wrong ball, down, or score, mostly until a ruling was overturned | 22 plays | up to 137 s each, 24 minutes in all |
| A field goal taken back by a penalty, still 10-10 in the kick's own entry while the game said 7-10 | once | almost half an hour |
| A game clock reading 0:59 while plays were snapped at 2:59, 2:44, and 2:38 | once | 6 minutes |
| A missed or blocked field goal's `end` at the line of scrimmage, not where the ball was kicked | 11 of 11 | never corrected |
| A spot or distance a yard or two off, rarely more | 190 plays | 39 s on average, 2 hours in all |
| A play under review left out of the stat lines past two minutes | 19 plays | up to 79 s past them |
| A sack or an incomplete pass after a fumble the passer recovered, listed as the recovery with a `passer` and no `sackedBy`, or with a `receiver` | 2 plays | until corrected, or never |
| A timeout missing from the push, and given only by the play list (§3.1) | 2 timeouts | 1 and 5 minutes |

- Over 60 finished games of the season, all 32 missed and blocked field goals ended at the line of scrimmage. nflverse's plays for 2021 to 2025 show where the next snap was: for 621 of 624 misses, within a yard of 110 yards less the kick's length, or the new offense's 20 after a kick from inside it. For 84 of 85 blocks it was there too, or where the text says the ball was recovered or run to.
- In the same games the clock never ran more than 67 seconds between two snaps of a quarter.
- After an incomplete pass on fourth down, the next snap was a yard from `end` 12 times in 39, in the finished lists too.
- The second half's kickoff, halftime, and the final score were right at every update.
- The 138 updates of overtime in `401873149`, over 1,315 seconds, were wrong only in the spot, on 21 of them.

### 1.5 When the client connects

From the page bundle, with `Y` at `9e5` and `Q` at `864e5`:

```js
const {gamesLive, timeToNextGame} = analyse({games});
const timeUntilConnect = Math.min(gamesLive ? 0 : Math.max(m, timeToNextGame - Y), Q);
```

**Derived.** The client connects immediately while a game is live, otherwise
fifteen minutes before the next kickoff, capped at twenty four hours. The
subscribe is additionally guarded by the games list being non-empty.

**Untested:** whether an empty games list suppresses the subscribe in practice.
The guard is visible in minified source and was never watched executing, because
on the capture date the next NFL game was about nineteen hours away and the
client was not due to connect under the rule above regardless.

There is a long-poll fallback at
`/FastcastService/pubsub/profiles/12000/poll`, a `POST` carrying the topic list
with a 31 second timeout. It was not exercised.

## 2. The NFL game feed the Fantasy pages read

```
GET site.api.espn.com/apis/fantasy/v2/games/ffl/games
    ?lang=en&region=us&useMap=true&dates={YYYYMMDD-YYYYMMDD}&pbpOnly=true
→ 200, cache-control: max-age=1, no Polling-Interval
```

**Observed.** The date range is a whole week, derived in the bundle from the
scoring period's start and end. One request returns every game in it, sixteen on
the capture date, each carrying its own state. There is no per-game poll.

The body is `{statistics, events}`, the same shape the FastCast checkpoint
returns for the Fantasy topic, and the bundle feeds both through one parser:

```js
({config, responseData}) => {
  let games = responseData.events.map(transform);
  return { games, playerStatistics: responseData.statistics };
}
```

| Key | Carries |
|---|---|
| `statistics` | keyed by player id: `{id, gameId, proTeamId, positionId, stats:{statId: value}}` |
| `events[]` | `period`, `clock`, `status` (a string), `fullStatus`, `percentComplete`, `lastPlay`, `drive`, `recentPlays`, `scoringPlays`, `gameLog`, `weather`, `odds`, `pickcenter`, `againstTheSpread`, `competitors`, `broadcasts`, `venue`, `fantasySource` |

**Observed.** A game not yet played returns the same structure with the live
fields zeroed: `period: 0`, `clock: "0:00"`, `percentComplete: 0`,
`status: "pre"`. A finished one carries `status: "post"` with `lastPlay`,
`drive` and `scoringPlays` fully populated. The feed is therefore not dormant
between games; the client is.

**Observed**, September 27, 2026, during play: **`pbpOnly=true` empties
`statistics`.** The request above returned `"statistics": {}` with nine games in
progress. The same request without `pbpOnly` returned 634 entries, 466 KB
against 346 KB. Dropping `useMap=true` as well returned `statistics` as a list
rather than an object keyed by player id; that body was not kept. Whether the
page's own request always carries `pbpOnly` is **untested**; the stat lines
§1.4.1 matched against the league read came from the FastCast checkpoint, not
this request.

**Observed**, the same afternoon, over 46 reads two minutes apart without
`pbpOnly`: **the feed runs about one read behind.** Where a player's points on
this feed differed from the league read made the same second, 150 of 152 times
the feed held a figure the league had already shown at an earlier read. No `Age`
header came back beside `max-age=1`.

**Observed, the same reads: `drive` is the latest drive, not necessarily the
current possession.**

| `drive` state | In-progress readings | What `teamId` and `isRedZone` mean |
|---|---|---|
| No `end` | 282 | `teamId` is the team with the ball and `isRedZone` agrees with `lastPlay.end.yardsToEndzone` of 20 or less, both at once on 278 of 282. The four exceptions each came at a change of possession: after a punt and a lost fumble `teamId` still named the team that gave up the ball while `lastPlay.end.team` named the next one; after a made field goal `isRedZone` read `false` at `yardsToEndzone` 0; and before the opening kickoff there was no drive at all |
| `end` set | 99, and 48 of 50 at halftime | The drive has finished and no new one has begun. Both fields describe the finished drive: 15 halftime readings carried `isRedZone: true` from a drive that had already ended |

`lastPlay.end` carries `team`, `yardsToEndzone`, `possessionText` (`NYJ 17`)
and `downDistanceText` (`2nd & 4 at NYJ 17`), so where they differ it is the
fresher statement of who has the ball and where.

`cache-control: max-age=1` says the origin expects this to be re-read often. It
is not a pacing signal, and no `Polling-Interval` accompanies it, so there is no
server-sanctioned cadence to honour on this endpoint.
`docs/research/espn-api-traffic-policy.md` is explicit that one is not to be
invented where the header is absent, and `max-age=1` is not a substitute for
one. What a caller should actually use is a budget question that record owns,
and nothing observed here settles it.

## 3. The NFL game summary endpoint

```
GET site.api.espn.com/apis/site/v2/sports/football/nfl/summary?event={eventId}
→ 200, 615 KB for one completed game
```

**Observed** against event `401872932`. Top-level keys: `againstTheSpread`,
`article`, `boxscore`, `broadcasts`, `drives`, `format`, `gameInfo`, `header`,
`injuries`, `leaders`, `meta`, `news`, `odds`, `pickcenter`, `scoringPlays`,
`standings`, `videos`, `wallclockAvailable`, `winprobability`.

| Want | Where |
|---|---|
| Scores, team records, score by quarter | `header.competitions[0].competitors[]`: `score`, `record[].summary`, `linescores[].displayValue` (`14,13,7,7`) |
| Full play by play | `drives.previous[]`, 18 drives holding **189 plays**; each play carries `text`, `clock`, `period`, `type`, `teamParticipants`, `isTurnover`, `isPenalty`, `scoringPlay`, and running `awayScore`/`homeScore` |
| Scoring plays only | `scoringPlays[]` (11), or the `scoringPlay` flag on a play |
| Win probability per play | `winprobability[]`, **190 entries** of `{homeWinPercentage, tiePercentage, playId}` |
| Box score | `boxscore.teams[].statistics` (25 team stats) and `boxscore.players[]` in ten groups: passing, rushing, receiving, fumbles, defensive, interceptions, kickReturns, puntReturns, kicking, punting |
| Venue, attendance, officials | `gameInfo`: `venue.fullName`, `attendance` (`60644`), `officials[]` with names and positions |
| Lines | `pickcenter`, `againstTheSpread`, `odds` |

`odds` read as an empty list on this completed game while `pickcenter` and
`againstTheSpread` were populated. Whether `odds` fills before kickoff is
**untested**.

**Observed December 20, 2026**, on the same endpoint for the 223 regular-season
games that had started by halftime of Detroit at Minnesota. All 222 completed
games had `header.competitions[0].status.type.completed` true and ended
`drives.previous[].plays[]` with a timestamped End of Game. For example,
event `401873137` returned these fields on its last play:

```json
{"type":{"id":"66","text":"End of Game","abbreviation":"EG"},"wallclock":"2026-12-21T00:26:13Z"}
```

Detroit at Minnesota (`401873138`) had `state` equal to `"in"` and `completed`
false. Its last listed play also had a wall clock, with type `65` at halftime.

### 3.1 Each game's play list on the core API

**Observed December 11, 2026**, unauthenticated, on the 194 regular-season
games of weeks 1 to 14 finished by then.

```
GET sports.core.api.espn.com/v2/sports/football/leagues/nfl/events/{id}/competitions/{id}/plays?limit=500
→ 200, about 40 KB gzipped and 840 KB as JSON for one finished game
```

- One page held every game, 159 to 227 entries with `pageCount` 1, and every
  list ended with an entry of type `66`, "End of Game".
- Each entry carries `id`, `sequenceNumber`, `type` (`id`, `text`), `text`,
  the score after it in `awayScore` and `homeScore`, `period.number`,
  `clock.value`, `team` as a link, its net yards in `statYardage`, `start` and
  `end` (down, distance, yard line, yards to the end zone, team), `scoringPlay`,
  `scoreValue`, `isPenalty`, `isTurnover`, and `modified`. Of 35,917 entries,
  35,711 carry a `wallclock`, 35,723 a `drive` link, and 30,181
  `participants`; `penalty`, `scoringType`, `pointAfterAttempt`,
  `yardsAfterCatch`, and `review` appear where they apply.
- A participant is an athlete link, whose id is the fantasy player id, a role
  in `type`, an `order`, and two links: `statistics/1`, the player's totals for
  the game as of that play, and `statistics/0`, his line for the play alone,
  113 figures across categories, most at zero. 4,355 of 92,687 participant
  entries carry neither link. The roles: `receiver`, `tackler`, `passer`,
  `assistedBy`, `rusher`, `other`, `kicker`, `returner`, `penalized`,
  `passDefender`, `scorer`, `punter`, `sackedBy`, `patScorer`, `snapper`,
  `holder`, `fumbler`, `recoverer`, `forcedBy`, `patPasser`, `patRusher`, and
  `blocker`. Of three laterals after a catch, two named the player who caught
  the pass `receiver` and the one who took the lateral `other`, and the third,
  which went for a touchdown, the other way around.
- A play whose text records a penalty that stands (`isPenalty`, without "No
  Play"), a fumble, a lateral, or a muff came 6.3 times a game, up to 20. Across
  those, 10.5 players a game held a line link in an offensive role, a kicker's,
  a returner's, or `other`, up to 30.
- `modified` is one stamp on every play of a game in 190 of the 194: it marks a
  republish of the game, not a change to each play. ESPN's last stamp on a game
  came within 2.9 hours of its end-of-game entry's wall clock for half of them,
  64 to 75 hours after it, on the Wednesday after their week, for most of the
  rest, and more than nine days after it for 4. One of those 4, `401873054`,
  stamped again December 8, matched the game summary read December 4 in every
  play's text, net yards, and score.
- Varnish serves the list with `cache-control: max-age={n},
  stale-while-revalidate=7200`, where `n` counts down from 900 on a copy just
  fetched, so the copy served is `900 - n` seconds old.

**Observed December 13, 2026**, from one installation's history, which read
each game's list every five minutes through the 13 games of week 14's Sunday.

- The list fills in while the game is played: Bills at Packers listed 40
  entries at 9:05 PM EST and 71 at 9:40 PM.
- From a play's `wallclock` to the poll that first listed it took a median of
  2.7 to 3.4 minutes in each game, 4.9 to 5.2 minutes at the 90th percentile,
  and at most 9.1 minutes for every play but one. A five-minute poll alone
  accounts for 2.5 minutes on average, so the list carries a play within about
  a minute of it, and a game under way is not served the 15-minute copy a
  finished game is.
- The one exception was first listed about two hours after its `wallclock`,
  after its game had ended: a two-point try undone by an offensive holding
  penalty ("No Play"), Buccaneers at Ravens.
- ESPN took one entry out of a list during a game, a Giants timeout. Across
  the 27 games the history held, 986 plays were kept in more than one version,
  edited after ESPN first listed them.
- No copy read carried an older newest `modified` stamp than one read before it.

**Observed December 13, 2026, at 11:58 PM EST:** a finished game's whole list,
189 plays read with `limit=500`, weighed 39.7 KB on the wire and 824 KB decoded,
with `Cache-Control: max-age=600, stale-while-revalidate=7200` and no `ETag` or
`Last-Modified`, so a second read cannot be made conditional. Neither the game's
event nor its competition resource carries a stamp of its own beyond the
kickoff's `date`: the newest `modified` is in the list alone. Without a `limit`
the list answers 25 plays a page. The same night the site API's `/scoreboard`
for one week weighed 22 KB on the wire and 255 to 275 KB decoded, with no
`ETag` or `Last-Modified` and a `max-age` of 4 to 7 seconds.

**Derived December 28, 2026.** Replaying the FantasyCast changes in §1.4.2 for games 401873140 through 401873154, the recorder kept 1,869 runs, pass attempts, and sacks on the first copies of the plays. Every one had a positive `start.distance`, but only 357 carried a drive id. On the latest copies there were 1,865 such plays, 1,861 with a drive id. The drive copy supplies the id even when the last play arrives without it.

**Observed December 28, 2026.** In the core list for game 401873069, play 401873069688 has type `5` (`Rush`). It lists athlete 4360310 as `passer`, `rusher`, and `penalized`. Its text reads “T.Lawrence left end to JAX 21 for 1 yard. T.Lawrence pass incomplete short left to B.Strange.PENALTY on JAX-T.Lawrence, Illegal Forward Pass, 5 yards, enforced at JAX 21.”

## 4. Player news

```
GET site.api.espn.com/apis/fantasy/v2/games/ffl/news/players
    ?playerId={id}&playerId={id}…&limit={n}&mostRecent=true
```

This is the endpoint `/football/playernews` itself calls. The response is
`{timestamp, resultsOffset, resultsLimit, resultsCount, feed[]}`.

**Observed.** Several ids are passed as repeated parameters and the results
merge, newest first. Comma separating them is refused:

| Form | Result |
|---|---|
| `playerId=A&playerId=B&limit=6` | `200`, six items mixing both players |
| `playerId=A,B` | `400` |
| no `playerId` at all | `500` |
| `mostRecent=true` with 50 ids | `200`, exactly **50 items, one per player** |

The client's own call passes fifty repeated `playerId` values with
`mostRecent=true`, which is how the page renders one current headline per
rostered player in a single request.

### 4.1 Three content types share the feed

**Observed**, over twelve items for one player:

| Discriminator | Content |
|---|---|
| `type: "Rotowire"` | The short player note. `headline` and `description` hold the factual recap; `story` holds the analysis, which the web UI labels **"Spin:"** |
| `feedDisplayType: "Default"` | A full ESPN article, `story` being HTML of 23 KB to 55 KB |
| `story` of length 0 | A video highlight, headline only |

A note verbatim, trimmed:

```
type        : Rotowire
headline    : Allen completed 20 of 31 passes for 248 yards with three touchdowns
              and no interceptions while rushing 14 times for 69 yards…
story       : Allen extended his record of most games with two-plus passing
              touchdowns and two-plus rushing touchdowns…
published   : 2026-09-18T03:47:53Z
```

**Derived.** A reader wanting player notes filters on `type == "Rotowire"` and
treats `headline` as the event and `story` as the comment on it. Nothing in the
payload carries the literal string `Spin:`; that label belongs to the web UI.

### 4.2 The league read's `lastNewsDate` does not track this feed

**Observed.** Three players read within seconds of each other, each compared
against the newest item this endpoint returns for them:

| Player | `lastNewsDate` | Newest news item | Match |
|---|---|---|---|
| Trey McBride | `2026-09-14T01:46:40Z` | `2026-09-14T01:46:40Z` | yes |
| Jaxon Smith-Njigba | `2026-09-10T03:42:37Z` | `2026-09-10T19:53:32Z` | no, 16 h behind |
| Puka Nacua | `2026-09-18T22:21:17Z` | `2026-09-19T18:41:29Z` | no, 20 h behind |

**Derived.** `lastNewsDate` cannot be used as a change detector for player news.
Polling it and fetching only when it moves would have missed two of these three.
Detecting new news means reading the news endpoint.

## 5. Outlooks are a different thing from news

**Observed.** `player.seasonOutlook` and `player.outlooks.outlooksByWeek[{week}]`
arrive on the Fantasy read host, not on `site.api`, and carry forward-looking
analyst prose rather than reported events. This is what the web UI labels
"What they're saying". For Josh Allen in week 2 the field held, verbatim:

> Josh Allen appears to have the Bills' offense humming as they get set to host
> the Lions in Week 2. Facing a stout Texans defense last week, Allen accounted
> for 357 total yards and four touchdowns, against a unit he had previously
> struggled. No such fears should exist Thursday night, as the Lions' depleted
> secondary is coming off a game where they allowed 410 yards and three
> touchdowns.

**Observed.** These fields are properties of the player record and are not
scoped to the reading account's roster. Requested through
`view=kona_player_info` with `players.filterIds`, they returned for a rostered
player, a free agent, and a D/ST addressed by its negative id alike. A D/ST
carried `seasonOutlook` and no `outlooksByWeek`.

Coverage over the whole pool, one unbounded filtered read, 1042 players and
4.74 MB in 454 ms: `seasonOutlook` on 339, `outlooksByWeek` on 306,
`lastNewsDate` on 996.

**There is no server-side recency sort**, so ordering the pool by news recency is
a client-side sort over a full read.
`docs/research/espn-read-capability-matrix.md` §11.2 carries the evidence and the
refusal codes, because the filter grammar is that record's to own.

## 6. What the web client does not have

**Observed.** Across 124 unique JavaScript files from nine pages, the only
occurrences of `serviceWorker.register`, `pushManager.subscribe`,
`Notification.requestPermission` and `applicationServerKey` are inside
`braze.min.js`, a third-party marketing SDK. None of the ten Kona Fantasy
bundles contains any of them.

**Derived.** The Fantasy web client has no web-push path of its own. The fifteen
notification types the league document exposes
(`docs/research/espn-read-capability-matrix.md` records the list) drive mobile
application push, and nothing in the browser subscribes to them.

No EventSource message was recorded on any page. The only WebSocket a Fantasy
page opens on its own is
`wss://espn.connections.edge.bamgrid.com/{id}/connection`, which carries Disney
SDK telemetry: every frame the client sends is a
`urn:bamtech:dust:bamsdk:api:*` event and every frame the server returns is an
`urn:dss:transport:edge:event:received` acknowledgement or an `authenticated`
notice. It authenticated and stayed healthy throughout, so this is a measured
absence of Fantasy payload rather than an unread channel.

## 7. Limits

One league, one account, captures on September 19 and 24, 2026, and no endpoint probed for a rate
limit or a blocking threshold. The football topic was never observed carrying a
push, because no NFL game was in progress; college football and baseball stood in
for it, and of those two only the baseball topic shares the Fantasy topic naming
and payload shape. Individual gaps are marked **Untested** where they arise
rather than listed again here.
