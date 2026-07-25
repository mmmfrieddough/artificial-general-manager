# Design Expansion

**Status:** Completed exploration record; non-authoritative  
**Living-document changes:** Approved and incorporated July 25, 2026  
**Topic:** Ambient fantasy context and the authority of ESPN player projections

This document preserves the research, discussion, sources, and rationale that
led to ADR 0011 and ADR 0012. It is not itself a product specification or
architecture contract. The current retained field contract is in
`docs/product-spec.md` §5.4.1, delivery order is in `docs/roadmap.md`, and
rejected-candidate rationale is in
`docs/reference/dynamic-context-rejected.md`.

## 1. Ambient current fantasy context

### 1.1 User problem

A human fantasy-football manager carries broad current context without
deliberately looking up every potentially relevant fact. A language model does
not. On-demand tools alone cannot solve this discovery problem because the
model may not know which fact or player merits investigation.

The desired behavior is for a current, factual fantasy reference to be
available on every agent run, including user conversations, scheduled work,
event-triggered work, and callbacks.

### 1.2 Working design direction

The candidate reference:

- is replaced with the latest version outside conversation history;
- is not appended repeatedly to the transcript;
- is excluded from generic memory and compaction summaries;
- contains hard facts and deterministic metrics rather than LLM-generated
  prose summaries;
- uses compact English rather than a JSON-shaped prompt;
- includes source and freshness metadata;
- is lower-trust data, not a rules or policy layer; and
- appears after completed conversation history but before the latest triggering
  input.

Candidate prompt order:

```text
stable system instructions
completed conversation history
current fantasy reference
latest user, schedule, event, or callback input
```

The current reference cannot change during an inference already in progress.
It can be refreshed before the next agent run.

The detailed candidate inventory is maintained in
`docs/design-context-candidates.md`.

### 1.3 Model and context assumption

Claude Opus 4.8 is the current likely model. Anthropic advertises a one-million
token context window. Exact OpenClaw support, authentication, usable context
limit, caching behavior, and cost remain deployment questions. Context size
should not be the primary inclusion criterion for valuable information, but
duplication and irrelevant attention are still design concerns.

### 1.4 Separate structured knowledge

Subjective or interpretive information must not be mixed into the live factual
reference. A deliberately narrow future structured league notebook may hold
explicit user preferences/corrections, confirmed manager negotiation
tendencies, league conventions, negotiation history, and rejected recurring
ideas. Open-ended player hypotheses, scouting narratives, and generalized
agent lessons were rejected because of provenance, expiry, contradiction, and
self-reinforcement risk.

## 2. ESPN projection authority investigation

### 2.1 Why this matters

If ESPN's player projection is already a superior synthesis of matchup,
weather, injury, role, and performance information, presenting all of those
inputs to the agent may:

- consume context without improving decisions;
- encourage the model to believe it can outperform the projection without
  evidence;
- cause a factor to be counted twice; and
- create unsupported precision through narrative point adjustments.

The opposite extreme is also unsafe. ESPN may omit factors, lag breaking news,
use unclear injury assumptions, or expose only a central estimate when the
decision depends on risk, replacement value, timing, or league strategy.

The adopted direction is therefore a projection-authority contract rather than
either blind deference or unrestricted agent re-projection.

### 2.2 Projection surfaces are distinct

"The ESPN projection" is not one universal value. ESPN exposes or discusses:

- raw season and weekly projected player statistics;
- season-long projected fantasy points;
- pregame weekly player projected points;
- NFL team scores and win probabilities;
- fantasy matchup totals and win probabilities;
- analyst rankings;
- lineup suggestions; and
- live in-game projections.

The contract must identify the surface, horizon, scoring system, and game state.
Pregame and live projections must never be conflated.

### 2.3 Authorship and general process

Mike Clay states that he is the human who creates ESPN's fantasy-football
player projections. He describes a lengthy process combining statistical
calculations and subjective inputs. The preseason process begins with
historical league, team, coach, and player trends, then produces projected
dropback, carry, and target shares for each player.

ESPN says weekly projections account for player, role, weather, opponent,
injuries, and specific matchups. Weekly Playbook material also connects Clay's
projections and advice with play-by-play analysis of defensive schemes,
receiver and cornerback alignment, shadow coverage, and raw plus
volume-adjusted fantasy points allowed by position.

Clay's documented analytical work includes snap and route data, average depth
of target, opportunity-adjusted touchdowns and fantasy points, personnel
packages, game-flow-adjusted playcalling, touchdown regression, yards after
contact, and box defenders. This establishes relevant expertise and likely
inputs to his judgment, but it does not prove that every named metric is a
formal input to every weekly point projection.

### 2.4 Season projections

The published 2025 and 2026 guides:

- project detailed team and player stat lines;
- contain weekly team score and win-probability forecasts;
- contain depth charts, coaching staffs, schedule, strength of schedule, and
  roster information; and
- are updated through the offseason.

The guide describes player totals as 17-game projections. It explicitly warns
that injury will reduce real player-prop outcomes and suggests removing about
two games for quarterbacks, wide receivers, and tight ends and three games for
running backs when comparing with player props.

Therefore the published season total is not an unconditional expected total
that fully prices each player's probability of missing games.

Some rookie projection articles instead publish 14- or 15-game totals. This
shows that ESPN can publish availability-adjusted variants in particular
editorial contexts. The surface and assumptions must be identified rather than
inferred from the word "projection."

### 2.5 Weekly projection freshness and injury behavior

ESPN says:

- next-week projections are updated several times per day;
- in-game projections are updated leading up to kickoff;
- a weekly `0.0` generally means ESPN does not expect participation; and
- a low value can signal a role reduction or difficult matchup.

ESPN nevertheless directs users to inspect injury designations and detailed
injury information separately. Public sources do not establish whether a
questionable player's nonzero projection is conditional on playing, weighted
by a probability of playing, or based on some other convention.

The hidden API records inspected during this research contain the projected
stat line and scoring-adjusted total but no projection-generation timestamp,
revision identifier, included-news cutoff, or change explanation. A successful
fetch timestamp must not be presented as the projection's generation time.

Historical revision history would require locally retained snapshots.

### 2.6 League-specific scoring: empirical verification

ESPN's undocumented fantasy API represents actual player stats with
`statSourceId=0` and projections with `statSourceId=1`. Projection records
contain raw `stats`, scoring contributions in `appliedStats`, and a
league-scoring-adjusted `appliedTotal`.

Two public 2025 leagues were compared for Jahmyr Gibbs in scoring period 5:

| League | Reception scoring | Projected receptions | Applied total |
|---|---:|---:|---:|
| Flying Sasquatch, `11117201` | 0.5 | 3.559438065 | 20.2881713 |
| C'MON MAN, `172248` | 1.0 | 3.559438065 | 22.06789034 |

The underlying projection was identical. The difference between the applied
totals equals one-half of the projected receptions, demonstrating
league-specific scoring conversion.

A second comparison used Josh Allen in the C'MON MAN league and Midnight Rush
(`98168`), which uses six-point passing touchdowns plus other custom rules. The
raw passing-touchdown projection was identical while the applied totals
differed.

Findings:

- ESPN does not merely return one universal PPR point value inside a league.
- It projects football statistics and applies league scoring to them.
- League size, roster construction, ownership, scarcity, and replacement value
  do not change the underlying player stat forecast.
- Exotic scoring still needs targeted contract tests. Public reports describe
  errors or surprises with some fractional quarterback and kicker settings.
- The API is undocumented and must be treated as a volatile external
  interface.

### 2.7 Mean versus median: sources conflict

The exact statistic is unresolved.

In an August 2025 ESPN Fantasy Focus AMA, an answer attributed indirectly to
Mike Clay says both season and weekly projections are means. The same answer
says variance is uploaded separately and used by backend features such as the
lineup-suggestion tool.

In a June 2025 interview, Mike Clay directly describes his season projections
as "essentially median projections."

These statements are not mathematically equivalent. The direct Mike Clay
statement has stronger attribution, but neither is a formal ESPN product
specification, and they may refer to slightly different surfaces or use the
terms informally.

Current conclusion:

> Treat the number as ESPN's central point estimate. Do not label it mean,
> median, mode, floor, or ceiling until ESPN provides a surface-specific formal
> definition.

### 2.8 Variance availability

The Fantasy Focus AMA is evidence that ESPN internally receives a variance
input. No variance, ceiling, floor, boom, bust, or comparable field was found
in the current player-information payload inspected during this research.
Public reverse-engineered API documentation also did not reveal it.

Therefore:

- internal existence does not imply external accessibility;
- the project must not depend on ESPN variance for the initial design; and
- rankings must not be combined with projected points or retained as a public
  market-value signal. They are ordinal, depend on scoring assumptions, and
  embed undocumented expert judgment.

### 2.9 Confirmed, inferred, and unknown coverage

#### Confirmed or directly stated

- player and expected role;
- carries, targets, dropbacks, and opportunity shares;
- weather;
- opponent;
- injury information;
- specific matchups;
- historical league, team, coach, and player trends;
- defensive scheme and WR/CB alignment;
- raw and volume-adjusted positional fantasy points allowed;
- supporting cast and coaching effects;
- schedule, opponent quality, home/away status, expected team scoring, and win
  probability in the season/team model;
- league scoring conversion; and
- repeated updates during the week.

#### Strongly suggested but not a formal surface contract

- current roster and depth chart;
- expected team play volume and pass/run allocation;
- player efficiency and touchdown regression;
- teammate availability and competition;
- game script;
- offensive line quality;
- defensive personnel quality;
- player age, experience, and draft pedigree; and
- recent performance and usage.

These may be visible in Clay's projection discussions without being documented
as a complete, mechanically consistent input list.

#### Not established by available public evidence

- whether questionable-player forecasts are conditional on participation;
- exact practice-report and news ingestion rules;
- exact weather provider, thresholds, and cutoff;
- explicit offensive-line and defensive-injury adjustments in every weekly
  projection;
- travel, time-zone, altitude, surface, roof, and rest adjustments;
- betting spreads, totals, player props, ADP, or market movement as inputs;
- referee effects;
- exact late-season starter-rest modeling;
- complete outcome distributions and player correlations;
- the externally accessible meaning of ESPN's internal variance;
- projection generation timestamp and revision history; and
- complete correctness for every exotic scoring setting.

### 2.10 What additional research can and cannot resolve

Further dedicated research could:

- search more interviews, podcasts, and archived social posts;
- inspect additional ESPN API views and application network traffic;
- test custom scoring categories against raw projected stats;
- observe how projections change after known injuries, inactives, weather
  changes, depth-chart changes, and trades; and
- seek a direct clarification from Mike Clay or ESPN.

It is unlikely to recover a complete feature list, formula, source cutoff,
probabilistic injury convention, or internal distribution model without direct
ESPN disclosure. The system should not rely on eventually discovering
proprietary details.

### 2.11 Working uncertainty policy

The agent does not need a complete list of projection inputs if it treats the
projection as an indivisible central estimate.

For decision purposes:

1. **Known included factor:** May explain or validate the projection but must
   not be independently added again.
2. **Known excluded factor:** Does not authorize a point adjustment under the
   adopted product contract. A separate non-performance behavior requires its
   own approved use case.
3. **Unknown inclusion:** Cannot by itself justify a numerical adjustment.
   Preserve it only if it has another retained use, identify the uncertainty,
   and do not create a numerical adjustment.
4. **Hard eligibility or legality fact:** Official inactive status, roster
   status, lock state, and league legality override any projection.
5. **New event with uncertain incorporation:** Refresh ESPN, retain event and
   source timestamps, and flag possible lag. Do not pretend the unchanged
   projection proves incorporation.
6. **Missing or degraded projection:** Treat the forecast as unavailable, not
   zero. Do not silently manufacture a replacement or turn contextual facts
   into an improvised point estimate. The exact degraded-mode behavior remains
   to be defined.

The safe default for an unknown factor is not "ESPN definitely includes it."
It is "do not re-project from this factor."

### 2.12 Implications for ambient context

Projection inputs remain only when they have a separate retained purpose:

- correcting stale model-weight knowledge about current identity, team,
  eligibility, roster status, depth, or direct backups;
- establishing hard or uncertain availability;
- revealing a material current event that may postdate the last observed
  projection change; or
- supporting league legality, transactions, contingencies, and
  league-relative roster construction.

Information still needed regardless of projection quality includes:

- league rules and deadlines;
- fantasy rosters, ownership, and availability;
- standings and current matchup state;
- waivers, FAAB, trades, and transactions;
- lock state and contingency options;
- replacement value and positional scarcity;
- remaining fantasy-league schedule and playoff state;
- user policy and preferences; and
- source freshness and health.

### 2.13 Evaluation scope

A rigorous claim that a particular signal improves ESPN's forecasts would
require frozen pregame ESPN snapshots, contemporaneous signal snapshots,
out-of-sample testing, adequate sample size, and care around injuries,
selection effects, model changes, and the distinction between point error and
correct player ordering. That is a substantial forecasting research project
and is not required for the initial product.

Smaller, in-scope validation can answer narrower engineering questions:

- Does ESPN apply this league's scoring rules correctly?
- Does the projection react after an official inactive announcement?
- Does a projection change after a major official availability or depth event?
- Are the values and timestamps fetched reliably?

These are operational audits, not attempts to prove that the agent can
out-predict ESPN.

### 2.14 Alternative projection-source investigation

Sharp fantasy analysts commonly produce their own forecasts or combine
multiple complete projection systems. This establishes that an ensemble is a
legitimate forecasting technique; it does not establish that an LLM should
make ad hoc narrative adjustments to ESPN.

The project considered adopting a second forecast or projection ensemble. The
acceptance criteria were narrowed to require:

- free ongoing personal production use under sufficiently clear terms;
- stable automated retrieval rather than fragile page scraping;
- current weekly updates near lineup lock;
- credible projection quality;
- raw projected statistics sufficient to reproduce the league's exact ESPN
  scoring, or a verifiably correct native exact-scoring result;
- dependable player identity mapping;
- adequate player and position coverage; and
- source and freshness metadata.

No investigated source met the complete bar:

- **FantasyPros** publishes weekly projections with full stat lines and useful
  player metadata. Its free access is explicitly limited to building, testing,
  learning, and prototypes. Ongoing production access for a personal,
  noncommercial application requires a paid HOF subscription. Its API terms
  also prohibit using the data to develop a competing product or service,
  creating avoidable ambiguity for a private fantasy-management agent.
- **Fantasy Football Analytics** offers averaged weekly projections and
  multiple ensemble methods, but current-season weekly API access requires a
  paid subscription.
- **SportsDataIO** offers only scrambled or prior-season data for free. Current
  real fantasy projections require a paid tier and are delayed.
- **Sleeper** has an undocumented projection surface, but its current terms
  prohibit automated extraction without express written consent. It is not a
  dependable authorized projection feed.
- **RotoWire** and **Draft Sharks** advertise proprietary or consensus
  projection systems and business/partner feeds, but no suitable free
  production projection API was found.
- **Win With Odds** is the most interesting free candidate. It derives
  projections from sportsbook player props, publishes component statistics
  and timestamps, and claims exact league-scoring support. However, no
  documented API or automation permission was found; the public weekly table
  covers only QB, RB, WR, and TE and does not expose every statistic needed for
  arbitrary ESPN scoring; and the available accuracy claim is self-reported
  rather than independently established. It is a watch candidate, not an
  initial dependency.
- Smaller hobby APIs and public repositories generally expose only standard,
  half-PPR, or PPR totals; scrape another provider; omit important players,
  positions, or scoring categories; lack credible accuracy evidence; or offer
  no stable-use guarantees.

A free standard/PPR total is insufficient. Exact conversion would require the
system to:

1. read the complete ESPN league scoring configuration;
2. retrieve each source's raw projected stat line;
3. map source players reliably to ESPN players;
4. verify coverage for every active scoring category;
5. apply all league rules independently to each source;
6. reject incomplete conversions rather than treating missing categories as
   zero;
7. preserve source, coverage, and freshness; and
8. for an ensemble, score each source first and then combine point totals.

Scoring each source before combining it is necessary for nonlinear rules such
as thresholds and bonuses. Difficult coverage includes first downs, return
production, two-point conversions, fumbles versus fumbles lost, long-play and
yardage bonuses, kicker distance buckets, and DST scoring.

Rankings are excluded from weekly projection aggregation. They are ordinal and
cannot be converted algebraically to the league's exact scoring rules.

### 2.15 Adopted projection-authority decision

**Classification:** ESPN authority is required for the initial release.
Multiple projection sources and ensembles are excluded from the initial
release and may be reconsidered only as conditional future work. Improvised
agent re-projection is rejected.

The contract is:

> ESPN's current pregame, league-applied player projection is the sole
> numerical performance forecast. The agent must not adjust it using matchup,
> weather, role, news, trend, or other football context as though it can
> construct a better point prediction. Hard facts governing whether the
> forecast is usable—including inactivity, eligibility, roster membership,
> game lock, and source health—remain authoritative. Missing is unknown, not
> zero, and the agent must not invent a replacement projection.

This is a product policy, not a claim that ESPN is perfect or that every
possible factor is known to be included. It prevents unsupported
double-counting and substantially reduces the background player data needed
for ordinary weekly point prediction.

No ensemble weighting, external ranking conversion, or generalized
third-party projection normalization is required now. Existing provenance and
as-of concepts should remain sufficient to identify ESPN and permit a future
source to be evaluated without building that integration in advance.

The decision may be reopened only if at least one alternative offers:

- free, documented, ongoing automated use;
- current and dependable weekly forecasts;
- exact scoring compatibility with complete category coverage;
- stable identifiers and adequate player/position coverage;
- credible evidence that it adds value beyond ESPN; and
- explicit timestamps, licensing, and availability behavior.

Degraded behavior is intentionally narrow: retain and mark a safe cached value
when refresh fails; otherwise treat a missing projection as unknown. A material
new event may be flagged as possible projection lag, but it does not authorize
a replacement or numerical adjustment.

## 3. Final disposition

The owner approved the projection-authority and replaceable-reference direction
on July 25, 2026.

Promoted durable decisions:

- ADR 0011 makes ESPN's current league-applied pregame projection the sole
  numerical player-performance forecast.
- ADR 0012 requires one replaceable, lower-trust current fantasy reference on
  every agent run outside transcript memory and compaction.
- `docs/product-spec.md` §5.4.1 is the clean authoritative list of retained
  reference content.
- `docs/architecture.md` defines the logical renderer, canonical-once data
  boundary, minimal optional projection observation, cache shaping, trust
  boundary, and failure behavior.
- `docs/testing-strategy.md` defines renderer, prompt-placement,
  projection-authority, clean-start, cached-state, injection, and attention
  evaluations.
- `docs/roadmap.md` moves the reference and projection contracts into the first
  vertical slice before a projection-backed recommendation.
- `docs/open-questions.md` tracks the exact OpenClaw injection mechanism,
  current private-league ESPN fields, external official-status sources, and
  deterministic filtering/retention thresholds.

The detailed candidate inventory remains an exploration aid. Rejected
candidate families and reopening criteria are preserved separately in
`docs/reference/dynamic-context-rejected.md` so the main product contract stays
focused on what will actually be built.

## 4. Sources

### 4.1 ESPN and ESPN-affiliated primary sources

- Mike Clay, "Trust the process: 25 trends to know before your fantasy football
  draft" (2026):
  <https://www.espn.com/fantasy/football/story/_/id/48276085/2026-fantasy-football-projections-draft-rankings-trends-carry-target-shares>
- Mike Clay's 2026 NFL Projection Guide:
  <https://g.espncdn.com/s/ffldraftkit/26/NFLDK2026_CS_ClayProjections2026.pdf>
- Mike Clay's 2025 NFL Projection Guide:
  <https://g.espncdn.com/s/ffldraftkit/25/NFLDK2025_CS_ClayProjections2025.pdf>
- ESPN, "How to play fantasy football: Guide for the NFL season":
  <https://www.espn.com/fantasy/football/story/_/id/37707148/how-play-fantasy-football-draft-basics-rules>
- ESPN, "How to play fantasy football in 15 minutes per week":
  <https://www.espn.com/fantasy/football/story/_/id/38300276/how-play-fantasy-football-beginners>
- Mike Clay, 2025 Week 2 Playbook:
  <https://www.espn.com/fantasy/football/story/_/id/46205300/nfl-fantasy-football-2025-ultimate-playbook-projections-win-probabilities-week-2-shadow-reports-mike-clay>
- Mike Clay, 2025 Week 13 Playbook:
  <https://www.espn.com/fantasy/football/story/_/id/47094512/nfl-fantasy-football-2025-ultimate-playbook-projections-win-probabilities-week-13-shadow-reports-mike-clay>
- ESPN, "New app features for 2025":
  <https://www.espn.com/fantasy/football/story/_/id/45844949/2025-fantasy-football-where-play-new-features-espn>
- ESPN, 2025 NFL draft fantasy projections:
  <https://www.espn.com/fantasy/football/story/_/id/44786360/2025-nfl-draft-fantasy-football-projections>
- ESPN Fantasy Football scoring formats:
  <https://support.espn.com/hc/en-us/articles/360003914032-Scoring-Formats>
- ESPN Fantasy Focus AMA, August 2025:
  <https://www.reddit.com/r/fantasyfootball/comments/1mj9o55/we_are_the_espn_fantasy_focus_team_ask_us_anything/>
- Purple Insider interview with Mike Clay, June 2025 transcript:
  <https://podscripts.co/podcasts/purple-insider-a-minnesota-vikings-and-nfl-podcast/espns-mike-clay-is-giving-big-projections-to-jj-mccarthy>
- ESPN Press Room biography for Mike Clay:
  <https://espnpressroom.com/us/bios/mike-clay/>

### 4.2 Empirical ESPN API sources

- Half-PPR public league roster, 2025 scoring period 5:
  <https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/2025/segments/0/leagues/11117201?view=mRoster&scoringPeriodId=5>
- Half-PPR public league settings:
  <https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/2025/segments/0/leagues/11117201?view=mSettings>
- Full-PPR public league roster, 2025 scoring period 5:
  <https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/2025/segments/0/leagues/172248?view=mRoster&scoringPeriodId=5>
- Full-PPR public league settings:
  <https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/2025/segments/0/leagues/172248?view=mSettings>
- Custom six-point-passing-touchdown public league settings:
  <https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/2025/segments/0/leagues/98168?view=mSettings>

### 4.3 Secondary technical and community sources

- Current reverse-engineered `espn-api` project:
  <https://github.com/cwendt94/espn-api>
- Steven Morse, "Checking ESPN Fantasy Football Projections with Python":
  <https://stmorse.github.io/journal/espn-fantasy-projections.html>
- Community report on league-specific API projections:
  <https://www.reddit.com/r/fantasyfootballcoding/comments/1n5xfs7/easy_ways_to_get_spreadsheets_of_seasonlong/>
- Community report on custom quarterback-scoring projection behavior:
  <https://www.reddit.com/r/FFCommish/comments/1exgl5l/espn_projections_bug_qb_scoring_is_not_adding_up/>
- Community report on fractional kicker projection behavior:
  <https://www.reddit.com/r/FFCommish/comments/152vrn8/espn_fractional_kicker_scoring/>

### 4.4 Alternative projection sources and access terms

- FantasyPros API product and pricing:
  <https://www.fantasypros.com/api-data/>
- FantasyPros API-access guidance:
  <https://support.fantasypros.com/hc/en-us/articles/49749297704475-How-do-I-request-access-to-the-FantasyPros-API>
- FantasyPros API and Data Terms of Use:
  <https://api.fantasypros.com/public/v2/terms-of-use>
- Fantasy Football Analytics API instructions:
  <https://fantasyfootballanalytics.net/2018/06/api-instructions.html>
- SportsDataIO developer access options:
  <https://sportsdata.io/developers>
- Sleeper General Terms of Use:
  <https://support.sleeper.com/en/articles/5486620-general-terms-of-use>
- Win With Odds methodology:
  <https://www.winwithodds.com/about>
- Win With Odds weekly component projections:
  <https://winwithodds.com/weekly_full_stats>
