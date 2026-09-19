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

**Untested:** whether the football topic emits a patch touching
`/statistics/{playerId}/…`, which is what would move a fantasy score live.
Every patch observed here touched `/events/…`. The football topic was subscribed
successfully and its checkpoint fetched, so the path was proved healthy in both
directions before this was recorded as absent.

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

One league, one account, one capture date, and no endpoint probed for a rate
limit or a blocking threshold. The football topic was never observed carrying a
push, because no NFL game was in progress; college football and baseball stood in
for it, and of those two only the baseball topic shares the Fantasy topic naming
and payload shape. Individual gaps are marked **Untested** where they arise
rather than listed again here.
