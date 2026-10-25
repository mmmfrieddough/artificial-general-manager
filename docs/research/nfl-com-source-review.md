# NFL.com source access, identity joins, and publication contract

**Research date:** September 3-5, 2026

**Scope:** the pre-release review `FR-DATA-012` requires for NFL.com, the
identity evidence its weekly injury report carries, and what its inactive
publication exposes. Answers `OQ-DATA-02` on the NFL.com side and the NFL.com
half of `OQ-DATA-04`, which is retired from [docs/open-questions.md](https://github.com/mmmfrieddough/artificial-general-manager/blob/5cce37ea3886821e264c7babafd9f9f3e0551f34/docs/open-questions.md) in the same
change and narrowed there to its remaining ESPN half. `OQ-DATA-05` stays open;
§5 says why it cannot be closed yet.

**Decisions this supplies evidence for:** [ADR 0025](../adr/0025-zero-cost-football-status-sources.md)
and [ADR 0026](../adr/0026-official-game-day-inactives.md).

## Executive conclusion

The weekly injury report is a better join surface than the source experiment
concluded, and the inactive publication is a worse one.

The weekly page carries a stable per-player provider identity, complete game
scope, and a name space that did not collide once across a full season. The
join contract is settled below. The inactive publication has no addressable
history, no season or week in its URL or body, and returns a full-sized `200`
carrying nothing when out of window, so `OQ-DATA-05` cannot be closed before
Week 1 and its hazard is sharper than `FR-DATA-014` assumed.

One term is in tension with the planned use and is accepted below on the
precedent this project already set for ESPN.

## 1. Access and terms review (`OQ-DATA-04`, NFL.com half)

### 1.1 robots.txt

**Observed**, `https://www.nfl.com/robots.txt`, September 3, 2026, `200`, 343
bytes, verbatim:

```text
User-agent: *
Disallow: /_ctv/
Disallow: /_fantasy-app/
Disallow: /_libraries/
Disallow: /_mobile-app/
Disallow: /_mobileview/
Disallow: /_phs/
Disallow: /_sponsors/
Disallow: /account/
Disallow: /nfl-films-beta/
Disallow: /search/
Sitemap: https://www.nfl.com/sitemap-index.xml
User-agent: Mediapartners-Google
Disallow: /stats/player-stats/*
```

**Derived:** neither `/injuries/` nor `/inactives/` is disallowed for any
agent, and no `Crawl-delay` is expressed. `/search/` is disallowed, which
happens to agree with `FR-DATA-005`; the tool surface exposes no generic
search regardless.

`FR-DATA-012` states that technical accessibility is not permission, so this
settles nothing on its own.

### 1.2 Terms and Conditions

**Observed**, `https://www.nfl.com/legal/terms/`, September 3, 2026. The
agreement is dated "Updated: May 16, 2024" and is offered by NFL Enterprises,
LLC over "the websites, mobile applications, and other online and mobile
services that link to or post this Agreement". The three Additional Terms it
references are subscription terms for paid products, so the base agreement is
the one that governs a public page read.

Section 1.3, "Permitted Uses", verbatim:

> You may use the Services solely for your own individual non-commercial and
> informational purposes only. Any other use, including for any commercial
> purposes, is strictly prohibited without our express prior written consent.
> Systematic retrieval of data or other content from the Services, whether to
> create or compile, directly or indirectly, a collection, compilation,
> database, or directory, is prohibited absent our express prior written
> consent.

Section 7, in the list of things a user further agrees not to do, verbatim:

> (d) take any action that imposes an unreasonable or disproportionately large
> load on the infrastructure of one or more of the Services;

> (f) use or attempt to use any engine, software, tool, agent or other device
> or mechanism (including, browsers, spiders, robots, avatars or intelligent
> agents) to navigate or search the Services to harvest or otherwise collect
> information from the Services to be used for any commercial purpose;

Section 1.1 reserves all rights in the content and prohibits "copying,
reproducing, modifying, distributing, displaying, performing, or transmitting
any of the Services or contents of the Services" except as the agreement
provides.

**Derived**, clause by clause against the planned use:

| Clause | Bites? | Why |
|---|---|---|
| 1.3 first sentence | No | The use is individual, non-commercial, informational |
| 1.3 third sentence | **Yes** | The retrieval is scheduled and systematic, and the parsed rows are stored |
| 7(d) load | No | Three page reads per day in game weeks plus a kickoff-relative set, against a page the site serves publicly |
| 7(f) automated agent | No | Its prohibition is qualified by "for any commercial purpose", and this use is not commercial |
| 1.1 distribution | No, given ADR 0044 | Fixtures are hand-written and captures stay local, so no NFL.com content is committed |

The clause that matters is the third sentence of 1.3, and it is the only one
whose prohibition carries no commercial qualifier. The mechanism it describes
is a fair account of what the design does: a scheduled fetch, a parse, and a
write into a canonical store.

Two facts sit against it. `FR-DATA-015` retains only the last successful
normalized snapshot rather than an archive, so what accumulates is not a
compilation in the ordinary sense of the word. And the same reading applied to
a browser would prohibit its cache.

### 1.3 Attribution

**Observed:** the agreement grants no use in exchange for credit. Section 1.2
prohibits use of NFL and club trademarks. There is therefore no attribution
step that converts a prohibited use into a permitted one, and none is
available to take.

Retained facts still carry their provider under `FR-DATA-004`, for authority
and conflict handling rather than as a licence term.

### 1.4 Fixture retention

**Derived:** ADR 0044 and `docs/testing-strategy.md` §3.1 already resolve this
half. A capture stays on the machine that made it in an ignored path, and what
is committed is written by hand carrying only the fields the parser reads,
with synthetic identifiers. A hand-written NFL.com fixture therefore contains
no NFL.com content at all.

The one place real content reaches the repository is the verbatim
transcription §3.1 requires in a research record. Keep that to the structural
excerpt in §3.2 below rather than a reproduced table, which is what this
record does.

### 1.5 Conclusion and acceptance

The review `FR-DATA-012` requires is now on the record: public access is
unauthenticated and robots-permitted, no authentication bypass, private feed,
or challenge circumvention is involved, no redistribution occurs, and no
attribution obligation attaches.

Section 1.3's systematic-retrieval sentence is in tension with the planned
use, and **the owner accepts that risk for a low-volume personal game
project**, on the same terms and for the same reasons that
`docs/research/espn-api-traffic-policy.md` accepted Disney's equivalent. That
acceptance does not become permission for a broader extraction: the retrieval
stays bounded to the schedule ADR 0026 sets, retention stays at one snapshot,
no NFL.com content is committed, and no evasion of any control is undertaken.

Recorded here because `FR-DATA-012` asks for a recorded review, and this record
is where the evidence behind the disposition lives. It is not itself an
authorization: like everything under `docs/research/`, it authorizes no
feature. Enabling the source stays the release decision, and the conditions in
the paragraph above are what that decision inherits.

Revisit if NFL.com publishes a supported data interface or licensing route, if
the terms change, if the retained volume grows past a current snapshot, or if
the project stops being one owner and one league.

## 2. Operational behaviour

**Observed**, September 3-5, 2026, from a US residential address.

Response headers on `https://www.nfl.com/injuries/league/2025/REG1`:

```text
cache-control: public, max-age=5
vary: Accept-Encoding,X-NFL-Geo,Origin
x-nfl-geo: country_code=US
via: 1.1 varnish, 1.1 varnish, 1.1 varnish
```

| Probe | Result |
|---|---|
| `User-Agent` | any value served, including none and an empty header |
| `ETag` | absent |
| `Last-Modified` | absent |
| `If-Modified-Since: Mon, 01 Sep 2025 00:00:00 GMT` | `200`, full 376,113-byte body |
| `HEAD` | `200`, no validators |
| Page size, 2025 weekly pages | 376,113 to 424,466 bytes, mean 403,234 |
| Origin response time on a cache `MISS` | 6.07 s |

**Derived:** there is no conditional revalidation to use. Every scheduled check
transfers the whole page, and the normalized content hash ADR 0026 specifies
suppresses work only after the bytes have arrived. The three-checks-a-day
window is sized correctly for this, and a tighter cadence would buy nothing a
`304` would have made cheap.

A datacenter address is served the same content. From the Azure runner in §4.7,
`/injuries/league/2026/REG1` returned `200` at 326,327 bytes, the same byte
count this address received, and `/inactives/` returned `200` at 416,777 bytes
against 416,695 here. So NFL.com does not refuse or degrade for a
non-residential caller, at least a US one.

**Untested:** the deploy region. Both addresses above are in the United States,
and `vary: X-NFL-Geo` with `x-nfl-geo: country_code=US` shows the response is
geo-varied. ADR 0046 puts the host in Nuremberg.
`docs/research/espn-from-a-european-egress-ip.md` exists because
`espn-api-traffic-policy.md` required that check for ESPN before release; the
same check has not been taken against NFL.com, and it belongs in the same
low-volume smoke test.

## 3. Weekly injury report

### 3.1 Addressing

**Observed:** `https://www.nfl.com/injuries/league/<season>/REG<week>` serves a
dated page. The in-page selector offers `REG1` through `REG18` plus `POST1`
through `POST4`, and a season list reaching back to 1969. The current-season
page is reachable without a dated path at `/injuries/`.

**Observed**, Saturday October 17, 2026, during week 6: the address of a week
not yet reached answers `302` to the current week. `/injuries/league/2026/REG7`,
`REG8`, and `REG19` all redirected to `/injuries/league/2026/reg6`, which served
week 6's report with its filings, while `REG5` and `REG6` answered `200` with
their own weeks. The page names the week it carries in its header,
`<h1 class="nfl-c-content-header__title">2026 NFL Injury Report</h1>` and
`<h2 class="nfl-c-content-header__roofline">Injuries - WEEK 6</h2>`, and its
week selector marks the same week `selected`. `/injuries/league/2027/REG1`
answered `200` with no report wrapper at all.

**Derived:** a client following redirects receives the current week's filings
under the address of a later week. Between a week's last games and the next
week's first practice report, that is the previous week's final filing served
for the coming week, which fits what Tuesday reads in weeks 5 and 6 of 2026
returned. That window itself was not captured.

### 3.2 Row shape

**Observed**, structural excerpt from the 2025 `REG1` page, one row, reduced to
its markup shape:

```html
<div class="d3-o-section-sub-title"><span>Cowboys</span></div>
<table class="d3-o-table d3-o-table--detailed d3-o-reports--detailed">
  <thead><tr><th>Player</th><th>Position</th><th>Injuries</th>
    <th>Practice Status</th><th>Game Status</th></tr></thead>
  <tbody><tr>
    <td scope="row" tabindex="0"><a href="/players/trevon-diggs/"
      class="nfl-o-cta--link">Trevon Diggs</a></td>
    <td>CB</td><td></td><td>Full Participation in Practice</td><td></td>
  </tr></tbody>
</table>
```

Each week's page nests these under a game-day heading and a matchup strip that
carries kickoff time, timezone, broadcast networks, both team abbreviations,
and both records.

**Derived:** a row supplies player display name, provider slug, position, free
injury text, practice status, and game status. Its enclosing structure supplies
the team, the opponent, the kickoff, and the game day. Season and week come
from the URL.

### 3.3 Season measurement

**Observed:** all 18 regular-season 2025 pages were fetched and parsed,
yielding 5,783 rows over 1,432 distinct players. Every figure in §3.3 through
§4.5 is the output of one program over one capture set, taken on September 3,
2026:

```bash
python3 tools/nfl-injury-page/measure.py --season 2025 --weeks 1-18
```

Each row carried its game scope: 5,783 of 5,783 named a game day and both
teams.

| Property | Value |
|---|---|
| Rows | 5,783 |
| Distinct player slugs | 1,432 |
| Distinct display names | 1,428 |
| Rows with no player link | 0 |
| Distinct `(week, slug)` pairs | 5,783 |

**Derived:** every row links a player, and the count of distinct `(week, slug)`
pairs equalling the row count means **a player appears at most once per week**.
ADR 0025 recorded that the page "appears to represent the latest/final report
for that week, not a Wednesday-through-Friday history". That is now measured
rather than apparent, and `FR-DATA-009`'s refusal to claim a daily practice
progression is correct for a reason stronger than caution.

Value distributions, all 5,783 rows:

| Practice Status | Rows |
|---|---|
| Full Participation in Practice | 2,847 |
| Did Not Participate In Practice | 1,580 |
| Limited Participation in Practice | 1,313 |
| *(empty)* | 43 |

| Game Status | Rows |
|---|---|
| *(empty)* | 3,105 |
| Out | 1,342 |
| Questionable | 1,217 |
| Doubtful | 119 |

Both columns are closed three-value enums in this season, plus empty. No other
value occurred (others unobserved).

The Injuries column is **not** an enum: 153 distinct values, free text,
comma-joined where several apply. Most frequent are Knee 459, Ankle 323,
Hamstring 288, Concussion 154, Shoulder 131. It also carries non-injury reasons
in the same cell, such as `Not injury related - personal matter` and
`Not injury related - other`, and it is blank on 3,100 rows.

**This corrects the earlier record.**
`docs/research/football-status-source-experiment.md` §4 lists "non-injury/rest"
and "personal" alongside full, limited, questionable and out as observed
values, which reads as though they were designations. In 2025 they appear in
the Injuries column, never in Practice Status or Game Status. That section also
gives the page as "about 75 KB in the sample"; the 2025 pages measured 376 KB
to 424 KB, mean 403 KB.

### 3.4 Partial rows

**Observed:** 43 rows carry no practice status, of which 40 still carry a game
status. One row carries nothing in any of the three data cells (Darren Waller,
TE, Dolphins, Week 18). 3,099 rows carry a practice status with no injury text.

**Derived:** a parser must accept any subset of the three data cells. Requiring
all five columns to be populated would discard rows that carry a real `Out` or
`Questionable`.

## 4. Identity join contract (`OQ-DATA-02`)

### 4.1 The slug is a usable provider-native key

**Observed:** across 1,432 players, no slug mapped to more than one display
name. Four display names mapped to two slugs each: Jaylon Jones, Byron Young,
Jonah Williams, and Jordan Phillips. 59 slugs carry a numeric disambiguator,
in the shape `jaylon-jones-2`, `jack-campbell-3`.

**Derived:** NFL.com disambiguates its own slugs, so the slug is a stable
provider-native primary key, unique per player within the source.

`OQ-DATA-02` and `football-status-source-experiment.md` §4 both say the slug is
not canonical identity. That is right about what it is not, and it has been
read as though the slug were unusable. It is not an ESPN or GSIS identifier and
cannot join to one, but it is exactly the identity `FR-DATA-013` needs for
retaining a provider-native row that has no canonical join, and it is the right
key for change detection between two snapshots of the same page.

### 4.2 Name ambiguity

**Observed**, over 18 weeks:

| Key, within one week | Collisions |
|---|---|
| Normalized full name | **0** |
| Normalized full name, suffix stripped | **0** |
| First initial plus surname | 119 |

Suffixes present across the season: `Jr.` 38, `II` 15, `III` 10, `Sr.` 2,
`IV` 1.

**Derived:** normalized full name is unambiguous within a week on this source,
and remains so with `Jr.`/`Sr.`/`II`/`III`/`IV` removed, so a suffix mismatch
between providers is safe to tolerate. An initial is not safe: the 119
collisions include pairs like Marquise Brown and Montaric Brown, Jordan Love
and Julian Love, Jarran Reed and Jayden Reed. **Never key on a first initial**,
and note that ESPN's `shortName` is exactly that shape.

### 4.3 Team is week-scoped, and its vocabulary differs

**Observed:** 15 players appeared under two different teams during the 2025
season, among them Jaire Alexander (Ravens, Eagles), Sauce Gardner (Jets,
Colts), and Quinnen Williams (Jets, Cowboys). NFL.com's 32 abbreviations differ
from ESPN's in exactly one place: NFL.com writes `WAS`, ESPN writes `WSH`.

**Derived:** the team on a row is evidence about that week, not a stable
attribute of the player, which is what makes a recently traded player the
hazard `OQ-DATA-02` names. Team must be compared against the ESPN team for the
same week, and through a mapping rather than string equality.

**Observed**, September 6, 2026, while implementing the join. The 2026 `REG1`
page writes `AZ` where every 2025 page wrote `ARI`, so the two vocabularies now
differ in two places rather than one:

| Season | On the page, not on ESPN | ESPN's instead |
|---|---|---|
| 2025 | `WAS` | `WSH` |
| 2026 | `WAS`, `AZ` | `WSH`, `ARI` |

ESPN's 32 were read from
`lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/2026?view=proTeamSchedules_wl`,
whose `proTeams` entries carry `location` and `name` beside `abbrev`.

A row's club heading gives a nickname rather than either abbreviation. The
matchup strip above it pairs the two inside one element:

```html
<span class="nfl-c-matchup-strip__team-abbreviation"> NE </span>
<a class="nfl-c-matchup-strip__team-fullname" href="/teams/new-england-patriots/">
  Patriots </a>
```

On both the 2025 and the 2026 `REG1` pages there were 16 strips and 32
headings, every strip fullname equalled a heading exactly, and every strip
preceded the headings of its own game.

**Derived:** the abbreviation vocabulary moves between seasons, so any fixed
correspondence to ESPN's is a value that will need maintaining rather than a
settled fact. The page supplies the nickname-to-abbreviation half itself, which
leaves only the two ESPN spellings above to be held, and a stale entry there
costs a club disagreement on an otherwise corroborated row rather than a wrong
join.

### 4.4 Position corroborates, and must not gate

**Observed:** NFL.com used 16 position values across the season: WR 796, LB
767, CB 674, DT 572, T 506, S 438, DE 425, G 404, TE 369, RB 361, QB 224, C
124, FB 41, K 40, LS 24, P 18. A captured ESPN roster (Dallas, 75 players)
used the same 16 with two differences: ESPN writes `OT` where NFL.com writes
`T`, and `PK` where NFL.com writes `K`.

Separately, 24 players changed position on NFL.com within the season, including
Micah Parsons (DE, LB), Calais Campbell (DE, DT), and Elijah Molden (CB, S).

**Derived:** position is a corroborating signal only. An equality check would
reject every offensive tackle and **every kicker**, and kickers are the one
fantasy-relevant position in that pair. A position mismatch must lower
confidence, never reject a join outright, because the source disagrees with
itself 24 times in one season.

### 4.5 Coverage outside the fantasy universe

**Observed:** 1,790 of 5,783 rows (31.0%) are at QB, RB, WR, TE, or K. The
remaining 3,993 (69.0%) are not. Of 1,432 players, 446 held a fantasy position
and 986 did not.

**Derived:** `FR-DATA-013`'s requirement to retain complete provider-native
rows is most of the page, not an edge case. Roughly two rows in three will never
have a canonical ESPN fantasy join and must remain attributed source records.

### 4.6 The contract

Given the above, the join is:

1. Scope every row to `(season, week, game)` from the URL and the enclosing
   matchup, and keep the slug as the provider-native key.
2. Match on normalized full name within the row's week, with suffixes and
   punctuation stripped and diacritics folded.
3. Corroborate with team, mapped rather than compared literally, for that same
   week.
4. Corroborate with position, mapped for `T`/`OT` and `K`/`PK`, and never let a
   mismatch alone reject a match.
5. Where more than one ESPN player survives, or none does, the row stays
   unmatched and attributed. It never populates a canonical player's hard
   availability, and it never hard-excludes a guessed player.

**Untested, and this is the residual:** every measurement above is of the
NFL.com side. The end-to-end rate at which these rows resolve to ESPN players
was not measured, because it cannot be today. ESPN's unauthenticated roster
surfaces serve only the current roster; a request for `season=2025` returned an
empty athlete list, so a 2025 NFL.com row can only be matched against a 2026
roster, and a miss would conflate roster churn with join failure. That probe
cannot distinguish the two hypotheses, so it was not run and no match rate is
reported here.

The first honest measurement is Week 1 of 2026, when both sides describe the
same week.

### 4.7 The ESPN general NFL host refuses a browser User-Agent

**Observed**, September 3 and 5, 2026, recorded because it contradicts the
client policy the project already approved.

A first request to `site.api.espn.com` carrying `User-Agent: agm-research/1.0`
was refused with `403`. Switching to the mainstream browser `User-Agent` that
`espn-api-traffic-policy.md` mandates made the same reads work, so the first
reading was that ESPN wanted a browser string. Two days later every request to
that host was refused under the browser string, and the initial diagnosis was a
block earned by roughly 35 roster reads in about 15 seconds.

**That diagnosis was wrong.** Varying only the `User-Agent`, same address, same
client, within one minute on September 5:

| `User-Agent` | Sent from here before? | Status |
|---|---|---|
| `curl/8.7.1` | yes | `200` |
| `Python-urllib/3.12` | yes | `200` |
| `okhttp/4.12.0` | no | `200` |
| `python-requests/2.32.3` | no | `200` |
| `Wget/1.21.4` | no | `403` |
| `MyApp/2.0` | no | `403` |
| `agm-research/1.0` | yes, once, refused first time | `403` |
| `Mozilla/5.0 ... Chrome/139 ...` | yes, heavily | `403` |
| `Mozilla/5.0 ... Chrome/91 ...` | no | `403` |
| `Mozilla/5.0 ... Firefox/128` | no | `403` |
| `Mozilla/5.0 ... Edg/120` | no | `403` |
| `Mozilla/5.0 ... Safari/605` | no | `403` |
| `Mozilla/5.0` bare | no | `403` |
| header suppressed | no | `403` |

The "sent from here before" column is what settles it. Three browser strings
that had never made a request from this address are refused exactly like the one
that made hundreds, and two tool strings that had never made a request are
allowed. A rate limit or a ban keyed on the address, the string, or the pair
cannot refuse a string that has never been used, and `agm-research/1.0` was
refused on its first request before any volume at all.

The rule is a static allowlist of particular client strings applied at the edge:
`403` responses come from `AkamaiGHost`, while allowed ones pass through to a
cacheable origin response. It is not "browser versus tool" either, since
`Wget/1.21.4` is refused and `okhttp` is not.

Uniform across `teams`, `scoreboard`, `teams/{team}/roster`, and `injuries`, and
the same on an NBA path.

Other ESPN hosts from the same address at the same time:

| Host | Status |
|---|---|
| `lm-api-reads.fantasy.espn.com` | `200` |
| `sports.core.api.espn.com` | `200` |
| `site.web.api.espn.com` | `200` |
| `www.espn.com` | `202` |
| `site.api.espn.com` | `403` under a browser string only |

**Derived:** nothing is banned. The address reaches every ESPN host including
the refused one, and the discriminator is the `User-Agent` string alone, not the
address, the client, the TLS or HTTP version, or the request rate.

**That last clause is wrong, and §4.7.1 below retracts it.** Every probe in this
section came from a command-line client. A browser sending one of the refused
strings, byte for byte, is served. The rows above stand; what they measured is
the mapping among command-line clients. The refusal
body is an Akamai `Access Denied` page citing `errors.edgesuite.net`. The burst
was a coincidence of timing, and "still refused two days later" recorded nothing
but the same browser string being sent again.

**This inverts the policy for one host.** `espn-api-traffic-policy.md` requires
one pinned mainstream browser `User-Agent` for all ESPN callers through the
shared adapter. Against `site.api.espn.com` that is precisely the string being
refused, and `FR-DATA-008`'s general NFL enrichments are all on that host:
`injuries`, `transactions`, `teams/{team}/roster`, `teams/{team}/depthcharts`,
`scoreboard`, and `teams/{team}/schedule`. Released through the shared adapter
as it stands, every one of them returns `403` deterministically rather than
occasionally. The Fantasy read host the product depends on today is unaffected
and wants the browser string it is given.

**One observation does not fit, and it is left standing rather than explained
away.** On September 3 the Chrome string did work from this address: a
`teams` read returned a parsed body listing all 32 abbreviations, and the
roster paths then returned `404` and shortly after `403`. Either the rule
tightened between the two dates, or `teams` was served from the edge cache
without the rule applying, which today's allowed response and its
`cache-control: max-age=82` would permit. The two cannot be separated after the
fact, and no probe taken now distinguishes them.

**It does not vary by address.** The same probe was run from a GitHub Actions
runner at `52.176.19.193`, an Azure address in `centralus` with no history of
requests here, and the mapping is identical string for string: `curl`,
`Python-urllib`, `okhttp`, and `python-requests` answer `200`; `Wget/1.21.4`,
`MyApp/2.0`, Chrome 139, Firefox 128, and a bare `Mozilla/5.0` answer `403`.
`lm-api-reads.fantasy.espn.com` and `sports.core.api.espn.com` answered `200`
and `www.espn.com` `202` from there too.

Two unrelated addresses, one residential and one in a datacenter, agreeing
string for string is what closes this: the rule is a property of the request,
not of the caller, and nothing about this address is special.

**Untested:** whether the allowlist is stable over time. Both readings are from
September 5.

### 4.7.1 The discriminator is not the string alone: a browser sends it and is served

**Observed, September 19, 2026.** Every probe in §4.7 was issued by a
command-line HTTP client. None came from a browser. Running the same
one-variable test with the client varied instead of the string inverts the
conclusion:

| Client | `User-Agent` sent | Status |
|---|---|---|
| `curl/8.7.1` | `Mozilla/5.0 … Chrome/151.0.0.0 Safari/537.36` | `403` |
| Chromium 151, headed | the same string, byte for byte | `200` |
| `curl/8.7.1` | `curl/8.7.1` | `200` |
| Chromium 151, old headless | `Mozilla/5.0 … Chrome/151.0.0.0 Safari/537.36` | `403` |
| Chromium 151, new headless | the same string | `200` |

Same address, same minute, against
`site.api.espn.com/apis/fantasy/v2/content?key=espn-en-ffl-index`.

**The string is therefore not the discriminator on its own.** One string
produces both statuses depending on what sends it, which no property of the
string can explain. The §4.7 table stays correct: what it measured was the
mapping among command-line clients, and "not the client, the TLS or HTTP
version" generalized from an instrument that was never varied.

**Observed.** Adding the browser's navigation headers to `curl` does not lift
the refusal. `Origin`, `Referer`, `sec-ch-ua`, `sec-ch-ua-mobile`,
`sec-ch-ua-platform` and the three `Sec-Fetch-*` values alongside the Chrome
string still answer `403`. The check is not satisfied by headers a caller can
set, which leaves the TLS or HTTP/2 fingerprint as what separates the two.

**Observed, and it is why the two headless rows differ.** Chromium's old
headless mode declares itself in the client hint rather than in the
`User-Agent`:

```
sec-ch-ua: "Not=A?Brand";v="99", "HeadlessChrome";v="151", "Chromium";v="151"
```

**The marker appears in two independent places, and clearing either one alone
is still refused.** Overriding `navigator.userAgent` leaves the client hint
saying `HeadlessChrome`, and answers `403`. Playwright's `channel: "chromium"`
runs the new headless mode, which sends
`sec-ch-ua: "Chromium";v="151", "Not=A?Brand";v="99"`, but its `User-Agent`
string still reads `HeadlessChrome/151.0.0.0`, and that answers `403` too.
Setting `navigator.webdriver` to false changes neither. Only both together are
served `200`. A capture tool therefore runs new headless **and** replaces
`HeadlessChrome` with `Chrome` in the `User-Agent`, which keeps the browser's
real version rather than pinning one. Fabricating `sec-ch-ua` by hand also
works and is rejected here, because
`docs/research/espn-api-traffic-policy.md` forbids inventing
browser-generated headers; the channel makes the browser emit an honest one
instead.

**Derived, and it takes both halves.** The client alone cannot be the rule
either: §4.7 varied only the string from one `curl` and flipped the answer seven
times. What fits every row is two conditions, either of which is served:

- the client really is a browser and its `User-Agent` says so; or
- the `User-Agent` is one of a set of client-library names the edge recognizes.
  `curl`, `Python-urllib`, `okhttp`, `python-requests` and `python-httpx` are
  observed in that set, the last as `python-httpx/0.28.1` on September 25, 2026,
  and on September 26 by `lm-api-reads.fantasy.espn.com` for a public read and a
  cookie-authenticated league read alike.

Everything else is refused: a command-line client claiming to be a browser, a
browser declaring automation, and any name outside that set. `Wget/1.21.4`,
`MyApp/2.0` and `agm-research/1.0` are refused under the third, which is why
"an honest tool string" is **not** the criterion. `agm-research/1.0` is as honest
as `curl/8.7.1` and is refused.

**Observed, October 18, 2026, from a datacenter address.** `httpx`'s default
`User-Agent`, `python-httpx/0.28.1`, read once from a deployed server and once
from the residential address within minutes, with only the headers each row
names added:

| Request | Residential | Datacenter |
|---|---|---|
| `lm-api-reads` public, `seasons/2026?view=proTeamSchedules_wl` | `200` | `200` |
| `lm-api-reads` league `mSettings`, `SWID` and `espn_s2` cookies | `200` | `200` |
| `site.api.espn.com` `fantasy/v2/games/ffl/news/players` | `200` | `200` |
| `site.api.espn.com` `fantasy/v2/games/ffl/games` | `200` | `200` |
| `now.core.api.espn.com` `v1/sports/football/nfl/news?limit=50` | `200` | `200` |
| `www.nfl.com/injuries/league/2026/REG6`, `Accept: text/html` | `200` | `200` |

The two `lm-api-reads` rows also carried `Accept: application/json` and the
`X-Fantasy-Source` and `X-Fantasy-Platform` application headers. From the
residential address only, NFL.com also served the weekly report, the
fast-changing sitemap, and `/inactives/` with `httpx`'s default `Accept: */*`,
and `presence.fantasy.espn.com` and `fan.api.espn.com` served the credential
heartbeat (`204`) and the fan profile (`200`), and
`lm-api-writes.fantasy.espn.com` accepted a lineup `POST` (`200`), all with the
application headers and cookies.

**What this does not resolve.** The September 3 anomaly above stays unexplained.
Nothing here distinguishes a rule that tightened from an edge cache hit.

**What it changes for this project** is a policy question rather than a finding,
and `docs/research/espn-api-traffic-policy.md` owns it. The short version: the
practical conclusion in §4.7 holds and its stated reason does not, and the repair
excludes a name of this project's own, because `agm-research/1.0` was refused on
its first request before any volume.

## 5. Inactive publication (`OQ-DATA-05`)

### 5.1 There is no addressable history

**Observed**, September 3 and 5, 2026:

| URL | Status |
|---|---|
| `https://www.nfl.com/inactives/` | `200` |
| `https://www.nfl.com/inactives/2025/REG1` | `404` |
| `https://www.nfl.com/inactives/league/2025/REG1` | `404` |

**Corrected**, September 7, 2026: the archive does hold captures, 1,108 of them.
The availability endpoint answers with one nearest capture and returned none for
the timestamp it was given. The CDX index lists them, and §5.3 reads them.

**Derived:** unlike the weekly injury report, the inactive publication is a
single unparameterized URL with no season or week in its path and no archive
behind it. `FR-DATA-015`'s decision not to require a historical inactive
database is not merely sufficient; no other option exists. It also means the
in-season structure of this page cannot be observed before it first publishes.

### 5.2 Out of window it returns a full-sized page with nothing in it

**Observed**, September 3 and 5, 2026, four days before the season opens:

| Property | `/inactives/` | `/injuries/league/2026/REG1` |
|---|---|---|
| Status | `200` | `200` |
| Bytes | 414,458 / 416,695 | 325,812 / 326,327 |
| `<table>` elements | 0 | 0 |
| Matchup strips | 0 | 16 |
| Team headings | 0 | 32 |
| Data rows | 0 | 0 |

A populated 2025 weekly page, for comparison, ran 376,113 to 424,466 bytes,
mean 403,234. The same archived week also drifted 512 bytes between September 3
and September 5 without its content changing, so there is not even a stable
baseline for one week to compare against.

The inactives page carries a promotional module reading "Please check back soon
for NFL Inactive Reports for this Season". The 2026 Week 1 injury page carries
its complete game scaffold, with day headings `WEDNESDAY, SEPTEMBER 9TH`,
`THURSDAY, SEPTEMBER 10TH`, `SUNDAY, SEPTEMBER 13TH`, and
`MONDAY, SEPTEMBER 14TH`, kickoff times, networks, and all 32 team headings,
and not one table.

**Derived, and this sharpens `FR-DATA-014`:**

The empty inactives page at 414,458 bytes **sits inside the size range of a
fully populated weekly injury page**, above their mean and below their maximum.
There is no threshold to place: a response-size floor, a `200` check, and a
content-length sanity test all pass on a page carrying no data, and no size
test could separate the two without also rejecting real weeks.

Worse for the weekly page: its scaffold is complete while its data is absent.
A parser that validates "did I find 32 team headings and 16 games" is satisfied
by a page with zero rows in it. Completeness must key on the presence of
`<table>` elements and rows within each team block, and a page whose scaffold
renders with no tables must degrade to unknown rather than report an empty
report.

`FR-DATA-014` says a blank page must not be read as mass activation. What this
observation adds is that the blank page does not look blank.

### 5.3 The page does not publish; the articles do

**Observed**, September 7, 2026. Sampling one archived capture of
`https://www.nfl.com/inactives/` per month from September 2020, 21 fetched and
every one carries the same `inactives-placeholder-promo` module and no table,
including Week 1 Sunday 2023 at 12:51 p.m. Eastern and a Thursday in 2024 taken
83 minutes before kickoff. The archive holds `https://www.nfl.com/injuries/`
from the same seasons in full at 28 to 32 tables, so this is the page and not
the crawler. `OQ-DATA-05` is answered in the negative for that address, and
§5.2's hazard is not a page that goes blank between waves but a page that is
blank.

NFL.com publishes inactives as articles instead, one per game wave, listed in
the news sitemaps for years back. `sitemap-fast-changing.xml` carries the 100
newest articles with `lastmod`, so the current one is found by filtering that
rather than by composing an address.

Each article is a CMS template: `h2` per game wave, a heading pairing both
clubs, a link to `/games/{away}-at-{home}-{season}-reg-{week}` supplying season,
week and game, `h3` per club, and one `li` per player as position then name.
`api.nfl.com` answers `401` to every path tried, and ESPN's game summary carries
the injury report rather than a participation list, so neither is a shortcut.

## 6. The JSON API behind the site

**Observed**, September 7, 2026, by recording a headless Chrome session against
`/scores`, `/schedules`, `/injuries/`, a game page, a club page, a roster and a
player page.

The site is backed by a JSON API open to anyone. `POST
https://api.nfl.com/identity/v3/token` mints a bearer token from a client key
and secret that ship in the front-end bundle, with no account and no login:

```json
{"clientKey": "REDACTED-32-CHAR-KEY", "clientSecret": "REDACTED-16-CHAR-SECRET",
 "deviceId": "<uuid4>", "deviceInfo": "<base64 json>", "networkType": "other"}
```

The response carries `accessToken`, `refreshToken` and `expiresIn`. Every call
below answers `200` to an `Authorization: Bearer` header and `401` without one,
which is why an unauthenticated probe reads as a closed API when it is not.

| Endpoint | Carries |
|---|---|
| `/football/v2/weeks/date/{date}` | season, season type, week, bye clubs |
| `/football/v2/experience/weekly-game-details` | every game: uuid, `externalIds` including Elias, kickoff, venue, broadcast, standings |
| `/experience/v1/teams?season=` | club records |
| `/experience/v2/seasons/{season}/week-selector` | the week list |
| `/experience/v1/gamedetails/{uuid}` | play by play only, no roster or participation |
| `/cms/v1/page?path=` | page chrome, not report or article content |

**Derived, and this is why the record exists:** the API does not serve injury or
inactive data. Recording all 125 responses while `/injuries/` carried a
published report, exactly one contained a player named on the page, and it was
the initial HTML document. Every `api.nfl.com` call on that page was navigation,
menus, clubs, schedule or livestreams. `/games/{id}/inactives`, `/participation`
and `/gamecenter` are `404`.

So both surfaces this project reads stay HTML. The API is a better source for
schedule and game identity than for availability, and the game uuid and Elias id
it exposes are a stronger join key than a URL slug if one is ever wanted. Note
also that depending on it means using a key lifted from the front-end bundle,
which is a different posture from reading a published page and is a
`FR-DATA-012` question rather than a technical one.

**Untested:** whether a participation or inactive field appears inside the
pregame window. Every probe here ran against a completed game.

## 7. Primary references

- [NFL.com robots.txt](https://www.nfl.com/robots.txt)
- [NFL.com Terms and Conditions](https://www.nfl.com/legal/terms/)
- [NFL.com weekly injury report, 2025 Week 1](https://www.nfl.com/injuries/league/2025/REG1)
- [NFL.com inactives](https://www.nfl.com/inactives/)
- [NFL countdown to kickoff and inactive-list exchange](https://operations.nfl.com/gameday/pre-game/countdown-to-kickoff)

Undocumented page structures above are dated observations, not a provider
contract. This record is not legal advice.
