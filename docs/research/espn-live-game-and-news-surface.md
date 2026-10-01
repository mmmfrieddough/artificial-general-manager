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
something forces a new checkpoint. **Untested:** whether the server announces a
reorder in any frame the client can see.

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

**Observed, from last season's results.** ESPN's spread is about two and a half
times too wide, so its probabilities sit too close to 50%. The per-player
ceiling is not the fault: a real one-standard-deviation miss is 0.47 to 0.75
times the projection for QB, RB, WR, TE and K, close to the 0.7 the ceiling
adds. The fault is adding the ceilings up, which treats every starter on a team
as booming in the same week.

Method: ESPN's 2025 weekly projections and results for the 450 most-rostered
players, 5,370 player-weeks with a positive projection, through the read
`docs/research/espn-read-capability-matrix.md` §11.7 records. A player's
variance was modelled as a constant per position times his projection, fitted
on even weeks. On odd weeks, 20,000 matchups
between random lineups in the test league's slots, drawn from each week's
startable players, were scored both ways against the actual winner:

| Favourite's stated chance | ESPN's formula: games, favourite won | Variance-based: games, favourite won |
|---|---|---|
| 50 to 55% | 11,443, 55.3% | 4,984, 52.5% |
| 55 to 60% | 6,308, 64.7% | 4,542, 56.3% |
| 60 to 65% | 1,959, 76.7% | 3,858, 60.0% |
| 65 to 70% | 275, 84.0% | 2,819, 65.3% |
| 70 to 75% | 12, 91.7% | 1,959, 70.0% |
| 75 to 80% | none | 1,149, 77.5% |
| 80 to 85% | none | 488, 79.9% |
| 85 to 90% | none | 172, 84.3% |

The real margin wandered 30.2 points from the projected one. ESPN's spread for
the same games had a median of 77.6, the variance-based one 31.0. The
variance-based model runs two or three points overconfident in places. That was
first put down to the teammate correlation it ignores, an attribution the
September 30 correlation paragraph below retracts. For this week's matchups it
gives 93.3% and 38.8% where ESPN served 75% and 46%.

Limits: lineups drawn at random rather than as managers build them, and ESPN's
ceiling taken as 1.7 times the projection throughout, since past seasons' lines
carry none.

**Observed, across five seasons.** ESPN still serves weekly projections and
results for 2021 to 2024 through the same read. Rescored with the test league's
own `scoringItems`, a rescoring that reproduced ESPN's `appliedTotal` on 128 of
128 of the league's own lines, the five seasons give 26,848 player-weeks. Fitted
season by season, the constants stayed within about 10% of one another with no
trend, and ESPN's typical miss per player was between 6.74 and 6.88 points in
every season, so its projections have not become more accurate. Pooled: QB
3.37, RB 4.23, WR 4.73, TE 4.53, K 2.79, D/ST 6.81. Fitted on four seasons and
tested on the fifth, in turn, over 40,000 simulated matchups, the stated chance
and the favourite's actual win rate agreed within half a point up to 75%, and
the model ran about two points overconfident from 75% to 90%. Variance grew in
proportion to the projection for players projected at 5 or more, and ran higher
per point below that.

**Derived, September 30, 2026: the overconfidence is not correlation.** The
constants were refitted on 2018 to 2021, which the same read also serves, and
tested on 12,000 matchups from 2022 to 2025. Lineups were drawn at random each
week from the top 16 QB, TE, K and D/ST and the top 40 RB and WR by projection,
and an appearance with no statistic counted as zero; 2018 and weeks 1 to 14 of
2021 record almost no such appearance, and 2023's week 1 was left out, as
`docs/research/espn-read-capability-matrix.md` §11.10 explains. Where the model
stated 73.9% the favourite won 70.8%, three points short: closer to the 2025
test above than to the five-season one, which agreed within half a point there.
The pools differ, and which difference accounts for that is not established.
Adding a correlation for every pair of players in the same game, fitted by
position pair and by side, moved the stated chance by 0.2 points on average and
0.7 at the 95th percentile, and left that 70.8% at 70.9%. The largest
correlations were a quarterback against the defence facing him, -0.63, and a
quarterback with his own receiver, +0.38. The favourite falls short instead: in
the fifth of matchups with a projected margin above 15 points, the result ran
against the favourite by 0.09 of the model's spread, about 2.8 points.

**Derived, September 30, 2026: how often a starter misses by ten or more.** From
the same reads, scored the same way, taking each week's top 12 QB, TE, K and
D/ST and top 30 RB and WR by projection among players who appeared: 1,680
player-weeks at each of QB, TE, K and D/ST and 4,200 at RB and WR. The result
was ten or more points from the projection in QB 21.8%, RB 19.7%, WR 22.7%, TE
12.9%, K 2.2% and D/ST 13.0% of weeks. The mean absolute miss was QB 6.50, RB
6.40, WR 6.76, TE 5.62, K 3.53 and D/ST 5.13.

**Observed, under other scoring rules.** The test league scores standard PPR.
Rescored under standard, half PPR, a 6-point passing touchdown, a TE premium,
doubled yardage, and D/ST without points-allowed tiers, the constants moved
only where the change touched: QB 4.38 with the 6-point touchdown, TE 4.91 with
the premium, D/ST 3.40 without tiers, and every skill position up by a third or
more with doubled yardage. Applying the PPR constants unchanged under each rule
set, the stated chance stayed within about two points of the result for every
set except doubled yardage, which ran about four points overconfident at 80%.

**Observed, late in a week.** The same model was tested with only a few players
left to play and the rest of the score already settled, using leads chosen to
give the leader a stated chance. With players left on both sides it stayed
within two points of the result down to one player each, from 60% to 98%. With
players left on the opponent's side only, the normal curve underrated the
leader in close positions, by five to eight points at 30 to 60%, because one
player's score is lopsided: usually under his projection, occasionally far
over. Near-safe leads were right, 95.7% stated against 95.2% held, though a
stated 98% held 96.7% with one player left. Drawing the remaining players'
outcomes from last season's results instead of the normal curve removed most of
the close-position error. **Untested:** a player whose game is in progress,
where his remaining variance is scaled by the fraction of the game left.

**Observed.** Missed patches cannot be fetched afterwards. The checkpoint URL
names a message id, and requesting `…/message/{id}` without `/checkpoint` answers
`404` for that id and for earlier ones. A consumer that drops the socket
re-subscribes and starts again from a fresh checkpoint.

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
