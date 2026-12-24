# Yahoo Fantasy Football projection precision

**Status:** Dated evidence for #892 and #893. No product decision.

**Observed December 23, 2026**, during NFL Week 16, using public football reads without a login. These observations concern the default forecast. Other forecast providers, account-specific views, and the authorized developer API may differ.

## Do any of the reads expose more digits?

**Observed.** Request on `pub-api-ro.fantasysports.yahoo.com` and two fragments from the first player in the response, Jahmyr Gibbs:

```http
GET /fantasy/v2/league/470.l.public/players;player_keys=470.p.40059,470.p.30977/stats;type=week;week=16;show_projected_stats=1?format=json_f
```

```json
{"stat":{"stat_id":"11","value":"4.5"}}
{"coverage_type":"week","week":"16","total":"24.26"}
```

If the client rounded richer numbers for display, another serialization or the response before rendering might preserve them. The numeric strings were already short on the wire.

| Observed read | Projected components | Projected points |
| --- | --- | --- |
| Single week in the default league, `json_f`, `json`, and XML | 28 values for two players in each format, at most one decimal place | 24.26 and 22.48 in both JSON responses |
| The same two players under `game/470/players` or `players`, outside a league | 62 values, at most one decimal place | Absent |
| `stats_collection;types=week;week=all` in the default league | 504 values across 36 player-weeks, at most one decimal place | Present |
| Season projection | 28 values, at most one decimal place | 72.08 and 70.54 |
| A league's rosters for Week 16 | 2,128 values for 156 rostered players, at most one decimal place | Present |
| Android read host `pub-api-android-ro.fantasysports.yahoo.com` with the single-week request for Gibbs | The same 14 values | Present |

**Observed.** The [shared web client](https://sp.yimg.com/ua/assets/js/react_bundle/shared.chunk.SczcKcjwYTqLG.js) constructs a weekly collection with `extra_stat_ids`, `show_projected_stats`, and `show_live_projected_points`. The [player card](https://sp.yimg.com/ua/assets/js/react_bundle/react_fantasy_playernotes.p07d9HzbryWzH.js) separates the original projection, live points projection, and results. Adding `show_advanced_stats=1` and selected extra IDs gave 48 values in the two-player read. Adding `precision=6;decimal_places=6;round=0;show_raw_stats=1` together gave the original 28 values and totals. A successful response cannot distinguish an ignored parameter from one with no effect.

**Observed.** The football stat catalog at `game/470/stat_categories` contained IDs 0 through 107. Asking for these IDs with the weekly collection increased Gibbs' projected line from 14 to 31 categories and Atlanta's defense from 16 to 36. Their totals stayed 24.26 and 5.85. The additional categories include first downs and defensive yards allowed. Missing stats and an explicit zero remain distinct.

**Derived.** In a separate full default-pool observation for Weeks 16 through 18, 1,608 player-weeks had positive projected points. Applying the league's stat modifiers to the published components and rounding once to cents reproduced 36 totals. Mean absolute discrepancy was 0.154 points, maximum 0.89. All 108 passing, rushing, and receiving yardage projections of at least 100 in that sample were integers. Smaller yardage values included 99.8. The point discrepancy measures conversion error, not forecast accuracy against outcomes.

**Inferred.** A higher-precision calculation followed by separately rounded outputs is consistent with these results. The internal arithmetic remains unknown. When converting a linear scoring format, a useful baseline is the published total plus each changed coefficient times the corresponding published component. Whole-point scoring, threshold bonuses, and missing categories need separate tests. See #892 for a held-out test across scoring formats.

## What does the developer API establish?

**Observed.** The [developer documentation](https://sports.yahoo.com/developer/docs/) includes `team_projected_points` in matchup examples. Searches of the documentation for `show_projected_stats` and `player_projected_points` found no matches. With the request above on `fantasysports.yahooapis.com` and `format=json`, the response was HTTP 401 with `oauth_problem="unable_to_determine_oauth_type"`. The mobile StatCloud matchup score request described by [Lineupgrade](https://github.com/folkg/lineupgrade/blob/4cddadda352319379d125e8fe9e2a176f761c354/packages/yahoo-sdk/docs/mobile-api.md) also required authentication in the sample.

**Observed in other clients.** [YFPY's weekly player read](https://github.com/uberfastman/yfpy/blob/main/yfpy/query.py) uses the developer host without the projection switch. [Another OAuth client](https://github.com/burkben/microdose-consolation/blob/79642c7cbddf0d05fb297a85a2f41bfcb8a27c68/scripts/update.py) treats the player total as optional. [Stack Overflow](https://stackoverflow.com/questions/79092501/how-to-get-projected-stats-for-a-player-using-yahoo-fantasy-api) and a [football developer discussion](https://www.reddit.com/r/fantasyfootballcoding/comments/1x57lnx/yahoo_projected_points/) describe the web switch. None of these examples establishes the precision of a successful OAuth read with that switch.

**Untested.** With authorized Fantasy read access, compare the same player, week, and accessible league on both hosts at the same time. Read the single week and weekly collection, each with and without the projection switch. Inspect raw strings before parsing, including any live fields during play. Record access errors separately from a successful response omitting a field. The observed public views cannot resolve this question.

## Public league observations

**Observed.** A keeper league returned `"is_keeper":{"status":true,"cost":null,"kept":true}` for 16 players. A pool read with `out=ownership,roster_actions` included `"action":"disabled_add","reason":"not_in_league"`. The reason describes the anonymous viewer. The HTML settings table included a Lock Benched Players row absent from the JSON settings. A numeric list in `scoreboard;week=15,16` returned both weeks in one list, each matchup carrying its own week. The value `all` returned HTTP 200 with a scoreboard exception. Inspect the embedded errors before publishing a snapshot.

**Untested.** Anonymous reads cannot establish which pending claims a manager has, whether a particular lineup change would be accepted, or the exact time between polls when an action became unavailable. Record those as separate questions for a participating account.

## Intermittent player lookup failures

**Observed December 23, 2026.** During Week 16, the public league read with `out=settings,standings,transactions,draftresults` returned HTTP 400 with `{"description":"Player key 470.p.99001 does not exist."}` inside the error object. A second public read returned the same description for `470.p.99002`. Successful pool responses in an individual defensive player league included both keys for Travis Hunter, the first with primary position WR and the second DB. Other identical reads succeeded.

**Derived.** Of 779 polls across nine public feeds with one retry allowed per poll, 676 completed, 101 ended on HTTP 400, and two ended on HTTP 500. Of the 101, 61 failed twice on the same resource and 40 encountered another failure later in the poll. The original logs kept response codes without the error descriptions, so the fraction attributable to these two player keys is unknown.
