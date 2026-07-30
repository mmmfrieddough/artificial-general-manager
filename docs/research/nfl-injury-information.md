# NFL injury-information timing and source research

**Date:** July 29, 2026

**Decision owner:** ADR 0026

## 1. Questions investigated

This research considered:

- how quickly an in-game injury becomes knowable and whether it is actionable;
- whether official weekly reports and game-day inactives arrive early enough;
- whether national reporters or team beat reporters could provide an edge;
- the cost and operational shape of reading X/Twitter programmatically;
- how an agent can safely use unofficial reports;
- whether defensive inactives matter for D/ST decisions; and
- how the source fits the existing Fantasy Data, Events, and current-reference
  architecture.

## 2. Information stages and fantasy value

Injury information progresses through different fact types:

1. **Observed incident:** a player leaves a game or practice, enters a medical
   tent, works separately, or is not seen during the media-access period.
2. **Attributed report:** a reporter relays an observation, sourced expectation,
   diagnosis, travel status, or direct quote.
3. **Official weekly fact:** the club/NFL publishes practice participation,
   injury reason, and a game designation.
4. **Official game-day fact:** the club submits the inactive list for a
   particular game.

These are not interchangeable. An observation can be fast but incomplete.
`Questionable` and `doubtful` forecast participation. An official inactive is a
hard fact scoped to one game.

An in-game injury is usually less immediately actionable than a pregame
inactive because ESPN locks roster moves involving a player at that player's
kickoff. The injured player and his same-team replacement have already locked.
The information can still matter for later-game acquisitions allowed by league
rules, next-week waivers/FAB, trades, IR planning, role changes, and future
notifications. The correct initial treatment is interesting/provisional
awareness, not an autonomous transaction trigger.

By contrast, official inactives normally arrive while there is still time to
replace an unlocked starter or choose/acquire a later defense under applicable
league rules. They are the higher-priority missing source.

## 3. Official timing

NFL Football Operations describes a 90-minute pregame meeting at which club PR
representatives deliver Game Day Administration Reports containing each
club's inactive list. This produces a reliable kickoff-relative scheduling
anchor even though public-page publication may lag by several minutes.

Weekly practice-report timing is less exact. The NFL calendar generally
requires filing by 4:00 p.m. Eastern or as soon as possible after practice,
with report days determined by the game's day. Encoding every combination is
unnecessary for the compact league-wide page. A few fixed afternoon checks
during active game weeks are simpler and still conservative.

The existing NFL.com weekly page remains useful for official practice
participation, injury reason, and game designation. NFL.com's current inactive
publication supplies a different, current-game contract; selecting it does not
claim historical inactive retrieval.

## 4. Reporter and social-source findings

National reporters such as Adam Schefter, Ian Rapoport, Tom Pelissero, and Mike
Garafolo concentrate major diagnoses, expected absences, IR moves, and
Saturday/Sunday expected-to-play reports. Team beat reporters provide broader
local practice observations, coach quotes, warmup results, travel status,
activation news, and role changes. A complete team-beat deployment would
require at least a few maintained accounts per team and would produce much more
non-injury traffic.

Potential deterministic candidate terms include injury, hurt, absent, DNP,
limited, working off to the side, left early, questionable, doubtful, out,
inactive, warmups, expected to play, travel, boot, MRI, and concussion
protocol. Keyword filtering still misses indirect phrases and produces false
positives. If a feed is ever approved, the safe shape is:

```text
allowlisted sources
  -> broad deterministic candidate filter
  -> player/team entity matching
  -> attributed provisional claim
  -> event/recheck
```

The model may summarize and reason about a claim, but deterministic authority
rules control whether it can affect feasibility or action. A practice
observation is authoritative only for what was observed, not an official
participation category. Multiple credible reports may corroborate a claim but
do not make it official. A later official contradiction supersedes it.

The official X API currently uses prepaid, pay-per-use credits. Post reads cost
$0.005 per returned resource, while filtered-stream rules can restrict delivery
by source account and keywords. A small national feed is cheaper than a full
team-beat feed, but neither is zero-cost. Web scraping would be fragile and add
policy and bot-detection concerns. No sufficiently complete free social
delivery source was demonstrated, so social feeds are not selected runtime
inputs.

## 5. Current inactive source behavior

The source client parses the complete current publication. It does not schedule
requests based on a manual watchlist, current questionable-player intersection,
model output, or workflow registration.

Initial refresh targets are approximately 95, 85, and 75 minutes before each
distinct kickoff already known from canonical ESPN schedule state. This
brackets the official 90-minute exchange and naturally handles Thursday,
Monday, international, holiday, flexed, and rescheduled games. Shared cache and
refresh leases coalesce identical requests.

The event detector retains only its last complete normalized snapshot. It
compares rows within the same season/week/game scope:

- first complete publication: emit the current applicable inactive rows;
- later complete publication: emit exact additions, removals, or corrections
  when source completeness makes that inference safe;
- missing baseline: emit current rows with change details unavailable;
- invalid current fetch: retain the last good state, mark health degraded, and
  do not infer mass activation; and
- new game/week: establish a new baseline without comparing it to the prior
  game's list.

A thin event includes the game and changed player rows when known. The next
outer turn receives the refreshed ambient reference and performs consequence
analysis. The event does not embed a complete workflow or recommendation.

## 6. Player coverage and model presentation

All source rows, including individual defensive and special-teams players, are
parsed and retained with provider identity. High-confidence canonical joins
populate player availability. Unmatched or ambiguous rows remain explicit and
cannot hard-exclude a guessed player.

The current reference already includes all fantasy rosters, a broad
fantasy-relevant available-player pool, and typed availability. It renders a
compact game/team-grouped block of current official inactives alongside
questionable, doubtful, out, suspension, reserve-list, and other non-normal
availability. No model-maintained watchlist or workflow-specific registration
is needed. Facts expire from current presentation after their game scope but
may remain historical facts about that game.

Defensive inactives may matter shortly before kickoff when choosing or
acquiring a D/ST, and opposing offensive inactives may also affect a defense.
The complete list therefore remains visible/retrievable. It does not authorize
the agent to invent a numerical D/ST adjustment. The system refreshes ESPN
Fantasy state after publication and continues to use ESPN's current
league-applied projection as the sole numerical forecast.

## 7. Authority and failure rules

For actual participation in a specific game:

1. direct official game-day inactive is definitive and a hard exclusion;
2. other applicable official hard ineligibility independently controls
   usability;
3. official questionable/doubtful designations remain forecasts;
4. ESPN Fantasy remains operational and controls ESPN-specific eligibility,
   locks, transactions, and IR-slot behavior; and
5. attributed reports and observations remain advisory.

The ranking is typed rather than global. Official inactive does not override
ESPN fantasy-position eligibility or transaction rules. An explicit active
status means eligible, not healthy or guaranteed normal usage. Absence from an
incomplete or unverified page is unknown, not active. A positive ESPN
projection for an officially inactive player produces a deterministic hard
conflict.

## 8. Primary references

- [NFL countdown to kickoff and inactive-list exchange](https://operations.nfl.com/gameday/pre-game/countdown-to-kickoff)
- [NFL 2026–27 report calendar](https://www.nfl.com/_amp/2026-27-national-football-league-important-dates)
- [NFL.com 2025 Week 1 inactive reports](https://www.nfl.com/news/inactive-reports-for-sunday-s-week-1-games-of-2025-nfl-season)
- [NFL injury-report policy](https://operations.nfl.com/media/2683/2017-nfl-injury-report-policy.pdf?fs=e&s=cl)
- [NFL media-access policy](https://www.profootballwriters.org/nfl-media-access-policy/)
- [ESPN lineup-lock behavior](https://support.espn.com/hc/en-us/articles/360000070892-Setting-Your-Lineup)
- [ESPN reporter breaking-news alerts](https://www.espn.com/espn/story/_/id/43511398/introducing-espn-reporter-breaking-news-alerts-faq-fans)
- [X API pricing](https://docs.x.com/x-api/getting-started/pricing)
- [X filtered stream](https://docs.x.com/x-api/posts/filtered-stream/introduction)
- [X filtered-stream operators](https://docs.x.com/x-api/posts/filtered-stream/integrate/operators)
- [32BeatWriters](https://32beatwriters.com/about-us/)
