# Football-status source experiment

> **Subsequent decision:** ADR 0026 selected NFL.com's current game-day
> inactive publication after separating the required current-game contract
> from the historical inactive coverage this experiment did not prove. See
> `docs/research/nfl-injury-information.md`.
>
> **Corrected in part:** `docs/research/nfl-com-source-review.md` measured the
> NFL.com weekly page over a full season and revises two claims in §4 below.
> The page is 376 KB to 424 KB, not about 75 KB. The player slug is unique per
> player and self-disambiguating, so it is a sound provider-native key; what it
> is not is an ESPN or GSIS identifier. That record also places the
> "non-injury/rest" and "personal" values in the Injuries column rather than
> among the practice or game-status designations.

**Status:** Focused source-selection evidence

**Experiment date:** July 29, 2026

**Decision:** [ADR 0025](../adr/0025-zero-cost-football-status-sources.md)

**Scope:** Free non-ESPN-Fantasy sources needed by Fantasy Data MCP, Fantasy
Events, and the current fantasy reference

## 1. Question and method

The experiment asked which smallest free source set can support the retained
availability, practice, roster/depth, transaction, and game-status use cases
without creating a broad scraping system.

It inspected live public responses and cache behavior from:

- ESPN Fantasy public league/player views;
- ESPN Site API NFL injury, transaction, roster, depth-chart, scoreboard, and
  schedule surfaces;
- ESPN Core API team/athlete injury and note surfaces;
- NFL.com weekly injury-report, inactive, transaction, and roster pages;
- Sleeper's documented NFL player endpoint; and
- nflverse documentation and published data status.

The probe was performed in the NFL offseason against 2025 historical/currently
available data. It can prove field presence, shapes, identity compatibility,
payload size, and HTTP behavior. It cannot establish in-season update latency,
private-league-only fields, or every rare schedule/status case.

## 2. ESPN Fantasy findings

Observed player and league records expose:

- ESPN player ID, full/display names, jersey, NFL team, default position,
  fantasy eligibility slots, active/injured flags, injury status, ownership,
  ratings, and statistics;
- fantasy-team membership, acquisition/waiver processing dates, and lineup,
  roster, and trade lock state;
- actual statistics (`statSourceId=0`) and ESPN projections
  (`statSourceId=1`); and
- opponent, game ID, kickoff, bye/scoring period, locking validity, progress,
  percent complete, official-stat state, and observed postponed/suspended/TBD
  fields.

Responses used CloudFront, a short cache lifetime, ETags, and `304 Not
Modified`, supporting the shared conditional-cache design.

The tested views did not demonstrate structured DNP/limited/full practice
reports, injury body part/reason, practice dates, a typed return timetable,
fact authority, or a reliable injury-change timestamp. Some community examples
from other seasons/views mention outlook text, but the experiment did not
observe it and the product must not depend on it.

A sampled player—Marvin Harrison Jr.—used ESPN athlete ID `4432708` in both
ESPN Fantasy and ESPN general NFL data. This supports ESPN-ID-first joins but
does not eliminate fixture tests for exceptions.

ESPN's support material says Fantasy Football injury/inactive status is based
on the NFL's official injury and inactive lists. That makes Fantasy suitable as
the initial operational availability source, while the product still labels
the provider and avoids claiming a more specific official fact than the
response contains.

### Remaining owner-league evidence

Sanitized current-season captures from the owner's private league are still
required for projections under its scoring, eligibility, locks, transaction
views, and league-specific reads. Those are tracked separately by
`OQ-ESPN-03`; this public experiment does not close that question.

## 3. ESPN general NFL findings

Useful unauthenticated JSON surfaces included:

```text
https://site.api.espn.com/apis/site/v2/sports/football/nfl/injuries
https://site.api.espn.com/apis/site/v2/sports/football/nfl/transactions
https://site.api.espn.com/apis/site/v2/sports/football/nfl/teams/{team}/roster
https://site.api.espn.com/apis/site/v2/sports/football/nfl/teams/{team}/depthcharts
https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard
https://site.api.espn.com/apis/site/v2/sports/football/nfl/teams/{team}/schedule
```

The ESPN Core API also exposed narrow team injury references, individual injury
objects, and athlete notes. Together these surfaces can add:

- ESPN-ID-compatible roster and injury records;
- injury date/status/comments/source and concise RotoWire-attributed notes;
- listed depth ranks and formations;
- dated prose NFL transaction descriptions; and
- rich general game/schedule state.

Important constraints:

- The league-wide injury response was roughly 9 MB and must not be polled.
  Reads should be scoped to relevant teams or players. (The recorder has
  polled it since ADR 0148; §3.3 has what it costs.)
- Filtering the transaction surface to one team reduced an observed response
  from roughly 102 KB to 4.5 KB.
- Site API responses showed very short cache lifetimes and no validators in the
  sample. Core API responses showed `max-age=900` and
  `stale-while-revalidate=7200`, without ETag/Last-Modified.
- The surfaces did not demonstrate a complete structured official daily
  practice report.
- Completeness across IR, PUP, NFI, practice squad, suspension, and all other
  roster-list states remains unproven.
- A depth chart is a descriptive listed order, not a workload forecast.

### 3.1 Depth charts and transactions, read again

**Observed October 14, 2026**, under `httpx`'s default client, which the host
serves (`docs/research/nfl-com-source-review.md` §4.7.1).

`teams/{team}/depthcharts` answered `200` for all 32 clubs by lowercase
abbreviation, and for PHI identically by its numeric id. Every club carried a
base defense chart, a `Special Teams` chart and one `3WR 1TE` offense chart,
keyed by slot: `qb`, `rb`, `wr1` to `wr3`, `te`, the linemen, and `fb` at 13
clubs; special teams carries `pk`. Each slot lists athletes starter first, with
the ESPN player id the fantasy league uses and an `injuries` array carrying
ESPN's designation and note text. A body runs to about 220 KB. An unknown
abbreviation answers `500` with
`{"code":500,"message":"An unexpected error occurred"}`; the numeric id `99`
answers `200` for a placeholder club named "Southern Cali Sun".

`transactions` returns newest first, one entry per club per day: `date` stamped
`07:00Z`, a `team` object with id and abbreviation, and a prose `description`
that names each player after his position word (`Signed RB Audric Estime`, with
dual roles written `FB/DL`). No athlete id is carried. `limit` is honoured up to
1000; above that the server silently falls back to its default page of 25.
`dates=YYYYMMDD-YYYYMMDD` scopes the range, and October 7 to 14 held 95 entries
in about 390 KB, most of it club logos. `team={abbreviation}` filters to one
club and drops the `team` object from each entry.

### 3.2 The scoreboard's venues and weather

**Observed December 11, 2026**, unauthenticated, on
`scoreboard?dates=2026&seasontype=2&week={week}`. Each event's
`competitions[0].venue` carries an `id`, `fullName`, `address` (`city`,
`state` in the US, `country`) and `indoor`, and each upcoming event a
`weather` object, for Lambeau Field on December 20:

```json
{"displayValue": "Cloudy", "temperature": 39, "highTemperature": 39, "conditionId": "7",
 "link": {"href": "http://www.accuweather.com/en/us/lambeau-field-wi/54303/hourly-weather-forecast/29742_poi?day=11&hbhhour=12&lang=en-us",
  "text": "Weather", "isExternal": true, "isPremium": false}}
```

The link is AccuWeather's hourly forecast for the stadium, at the kickoff's
hour. `conditionId` and `displayValue` pair as AccuWeather's icon codes do (1
Sunny, 7 Cloudy, 18 Rain, 36 Intermittent clouds). There is no wind and no
precipitation. A game eleven days out, and the week 14 game played on December
10, carried no `weather` at all, so the object reaches about ten days ahead
and is gone once a game is final.

Across every 2025 and 2026 regular-season game (**Derived**), `indoor` was true
for the eight US venues with a dome or a retractable roof and for the Santiago
Bernabéu, whose roof retracts, and false for 21 US venues and 10 abroad.
Among the false is SoFi Stadium, whose fixed translucent roof covers the field
with the sides open. A replaced stadium takes a new id: the Bills' 2026
Highmark Stadium is 11938, and their old one, 3883, is now named "Highmark
Stadium (Old)". `docs/research/weather-forecast-sources.md` holds what this
supplies evidence for.

**Observed December 11, 2026**, on the 2018 to 2024 regular-season
scoreboards: a stadium abroad renamed since took a new id. Munich's Allianz
Arena was 1775 in 2022 and 2024 and is 11930, "FC Bayern Munich Stadium", in
2026; Mexico City's Estadio Azteca was 1850 in 2019 and 2022 and is 8219,
"Estadio Banorte", in 2026. Tottenham Hotspur Stadium (5534) and Wembley
(2455) kept theirs throughout. Frankfurt Stadium, 1875 in 2023, carries
`indoor` false although its roof retracts: CBS Boston reported it closed for
the Chiefs and Dolphins on November 5, 2023 and open for the Colts and Patriots
on November 12 ([report](https://cbsnews.com/boston/news/watch-unique-retractable-roof-frankfurt-colts-patriots-deutsche-bank-park)), so ESPN's flag says nothing about the roof
there.

### 3.3 The injury listings, read again

**Observed December 18, 2026**, unauthenticated, under `curl` and `httpx`'s
default client, on
`site.api.espn.com/apis/site/v2/sports/football/nfl/injuries`. One answer
carries the whole league: a `season` object with its `year`, and `injuries`,
one object per club, each with its own `injuries` list. That day it held 800
entries in 8.8 MB, 359 KB compressed, served with `Cache-Control: max-age=7`
and no `ETag`, so a conditional read has nothing to send.

Each entry has an `id` of its own, a `status` in words (Active, Questionable,
Doubtful, Out, Injured Reserve, Suspension), a `date`, a `shortComment` and a
`longComment`, and an `athlete` with `displayName`, `position.abbreviation`,
`team.abbreviation`, and `links` whose addresses carry ESPN's athlete id
(`/id/4047365/`), the id the fantasy league uses; the athlete object has no id
field. No player appeared twice, though ESPN's injuries page listed one player
twice in 33 of 1,527 archived captures from 2016 to 2024, none after 2021.
Three quarters of the answer's size is each athlete's `team` object and
`links`: parsed whole it took 30 MB beyond the text, and under 7 MB with those
cut to a club's abbreviation and a link's address as it is parsed.

Every entry that is not Active also has `details`: `type` (the body part or
condition, such as Knee, Hamstring, Concussion, Illness, Coach's Decision),
`location`, `detail` (Sprain, Surgery, Fracture, Strain, Soreness), `side`,
`returnDate`, a day with no time, and a `fantasyStatus` whose `abbreviation`
is finer than the status: an Out entry was OUT, INACTIVE, PUP-R, or NFI-R, an
Injured Reserve one IR or IR-R, and a Suspension RESERVE-SUS. ESPN writes
`Not Specified` where it does not know a detail or a side. The 578 Active
entries are notes about players with no designation and carry no `details`.
All 55 Questionable, Doubtful, and Out entries on a QB, RB, WR, TE, or K had a
`type`, and where the short note names an injury in parentheses the two agree.
The `type` is not always the reason for a missed practice: one running back
typed Finger had a note saying he had missed a practice through illness.

## 4. NFL.com findings

Historical weekly injury pages follow a stable observed pattern such as:

```text
https://www.nfl.com/injuries/league/2025/reg17
```

They are server-rendered semantic HTML tables and did not require JavaScript,
login, a token, or a private endpoint. The rows expose:

- player name;
- position;
- injury reason/body part;
- latest published practice status; and
- game status.

Observed values included full, limited, did not participate, questionable,
doubtful, out, non-injury/rest, and personal designations.

The page is a compact league-wide artifact (about 75 KB in the sample), but
showed only a short cache lifetime and no ETag/Last-Modified. It appears to
represent the latest/final report for that week, not a Wednesday-through-Friday
history. Rows do not expose a report timestamp, player ID/GSIS ID, or stable
record ID. Player URL slugs are unsuitable as canonical identity, so
normalization must join team/name/position and expose ambiguity rather than
guessing.

`https://www.nfl.com/inactives/` was server-rendered during the experiment, but
no stable historical structured contract was verified. Official game-day
inactive retrieval was therefore not selected by this experiment. ADR 0026
later approved bounded **current**, game-scoped retrieval without claiming a
historical archive, subject to live-season completeness and latency
revalidation.

NFL.com transaction and roster HTML was also parseable, but ESPN's JSON is the
simpler bounded machine source for those optional enrichments. Older NFL feeds
and Data Exchange paths found in community code returned `403`, `404`, or
otherwise did not offer a current dependable unauthenticated contract; they are
not selected.

## 5. Sleeper findings

Sleeper's documented warning to retrieve data at most once per day applies
specifically to:

```text
https://api.sleeper.app/v1/players/nfl
```

and its filtered forms. It is a client polling constraint, not evidence that
every underlying field updates only daily. The same large player record
contains injury, practice, depth, team, and status metadata.

The live sample contained about 12,202 records and was approximately 14.6 MB
decompressed/2.54 MB compressed. It supported a strong ETag and `304` with
`s-maxage=600`, but offseason coverage was sparse: one non-null practice
participation value, about 541 injury statuses, 112 injury notes, and 1,856
depth-order values. Of roughly 3,096 records with active/team/fantasy-position
data, only 727 had ESPN IDs and 535 had GSIS IDs. A sampled Marvin Harrison Jr.
record also illustrated suffix/identity gaps.

Sleeper could be a convenient daily advisory mirror, but it does not add enough
proven value to justify another live adapter and identity surface.

## 6. nflverse findings

nflverse remains useful for historical fixtures, identity research, schedules,
rosters, and analysis datasets. It is not selected for live status:

- its published injury source stopped after the 2024 season, with no 2025
  injury data or delivery date;
- rosters and depth charts are daily rather than urgent;
- its depth-chart pipeline switched to ESPN after 2024, making it a delayed
  normalized copy rather than an independent authority.

## 7. Resulting field contract

### Retained

- ESPN current identity, team, fantasy position/eligibility, projection, recent
  actuals, opponent, kickoff, bye, game state, lock, and current injury
  designation;
- latest published official NFL.com weekly practice status, injury reason, and
  game designation when available;
- complete provider-native rows from NFL.com's current game-day inactive
  publication and high-confidence canonical official-inactive facts scoped to
  the applicable game, as subsequently approved by ADR 0026;
- optional ESPN general listed depth order, available source-reported
  roster/list status, material NFL transaction description, and concise
  attributed availability note;
- provider, observation time, effective/game scope when available,
  cache/freshness, missing, conflict, and degraded semantics.

### Explicitly not guaranteed

- full daily practice-report progression;
- exact reserve-list return eligibility;
- a complete typed NFL transaction ledger;
- automated historical official inactive retrieval beyond the current
  game-scoped snapshot;
- a complete independent depth/backup authority;
- an attributed or deterministic return date/window; or
- every rare postponement, relocation, suspension, and rescheduling category
  before it has appeared in a captured contract.

## 8. Revalidation

Before enabling each provider:

1. capture sanitized in-season fixtures for normal, missing, ambiguous, and
   changed states;
2. verify parser behavior and source cache headers from the deployed VPS;
3. compare a small relevant-player sample manually across ESPN Fantasy,
   NFL.com, and any enabled ESPN general enrichment;
4. tune freshness and expected report-window cadence without probing a blocking
   threshold; and
5. preserve unknown/degraded output whenever identity, completeness, or
   authority is uncertain.

For the subsequently approved current-inactive capability, additionally capture
first-publication, correction, successive kickoff-wave, partial, stale,
rollover, ambiguous-identity, and non-fantasy defensive-player fixtures. Verify
that a new game/week establishes a new scope and that missing content never
produces false activation.

No automated shadow-mode subsystem is planned. A material observed seasonal
gap can reopen the source decision.

## 9. Primary references

- [ESPN Fantasy Football API community client](https://github.com/cwendt94/espn-api)
- [ESPN Fantasy Football support: injury designations](https://support.espn.com/hc/en-us/articles/115003849911-Players-on-Injured-Reserve-IR)
- [NFL.com weekly injury reports](https://www.nfl.com/injuries/league/2025/reg17)
- [NFL countdown to kickoff and inactive-list exchange](https://operations.nfl.com/gameday/pre-game/countdown-to-kickoff)
- [NFL.com 2025 Week 1 inactive reports](https://www.nfl.com/news/inactive-reports-for-sunday-s-week-1-games-of-2025-nfl-season)
- [Sleeper API documentation](https://docs.sleeper.com/)
- [nflverse data update status](https://nflreadr.nflverse.com/articles/nflverse_data_schedule.html)
- [nflverse depth charts](https://nflreadr.nflverse.com/articles/dictionary_depth_charts.html)

Undocumented ESPN URLs above are experiment inputs, not provider guarantees.
Their retained schemas must be fixture-backed and allowed to degrade safely.
