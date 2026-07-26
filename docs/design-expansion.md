# Design Expansion

**Status:** Completed exploration records; non-authoritative
**Living-document changes:** Sections 1–4 were approved and incorporated on
July 25, 2026; Section 5 was approved and incorporated on July 26, 2026
**Topics:** Ambient fantasy context, ESPN projection authority, and curated
ESPN/fantasy mechanics knowledge

This document preserves the research, discussion, sources, and rationale that
led to ADRs 0011–0015. It is not itself a product specification or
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

## 5. Curated ESPN and fantasy-football mechanics knowledge

### 5.1 User problem and expected behavior

The fantasy agent needs more than a list of configurable league values. It
must understand:

- basic fantasy-football concepts and lifecycle;
- how ESPN Fantasy Football specifically implements those concepts;
- which behaviors ESPN enforces mechanically;
- which behaviors are configurable league settings;
- how each configured value changes legality, timing, scoring, or processing;
- which controls belong to a league manager or commissioner;
- how documented conduct guidance differs from platform-enforced constraints;
- unusual games, corrections, failures, and other edge cases; and
- which behaviors are documented, empirically observed, contradictory, or
  unresolved.

The generic mechanics must remain separate from the active values for one
league. The handbook explains what a setting means; current ESPN state says
which value the league selected. House rules and other league-specific
conventions are installation memory and are outside the generic handbook.

The desired result is a stable, researched mechanics reference available to
the deployed agent without requiring live web research. It must be maintainable
through a repeatable, human-reviewed repository workflow.

### 5.2 Research conclusion: ESPN does not publish one complete rulebook

ESPN publishes useful official material, but its effective mechanics are
distributed among:

- Fan Support articles;
- introductory and editorial fantasy guides;
- league settings and current state;
- platform-maintained classifications and processing behavior;
- league-manager controls;
- conduct guidance; and
- behavior that may need to be verified empirically through sanitized league
  captures.

No one current ESPN document was found that coherently specifies the complete
fantasy lifecycle, every setting's semantics, enforcement boundaries, and
edge-case behavior. Consequently, a copied “raw rulebook” cannot be the
runtime authority. A curated handbook must synthesize attributed evidence
while preserving uncertainty and disagreement.

Official support research covered, among other subjects:

- scoring formats;
- lineups and roster lock times;
- position eligibility;
- waivers, waiver order, and free-agent budget tiebreakers;
- injured-reserve behavior and its interaction with waiver claims;
- trades and deadlines;
- scoring/stat corrections;
- league-manager powers; and
- ESPN fair-play and conduct guidance.

Particular commissioner-selected values remain out of scope for this generic
artifact. The handbook must nevertheless define the effect of those values so
the agent can correctly apply live league configuration.

### 5.3 Release classification

#### Initial release

- A canonical, modular mechanics handbook.
- Machine-checkable metadata and evidence records.
- Deterministic generation of a full handbook and an always-present core.
- A maintainer-side update skill supporting comprehensive and focused modes.
- A dedicated, independently researched first-generation session.
- Runtime use of either the full handbook or the generated core, selected
  through complete-context measurement and behavioral evaluation.
- A repository-wide context plan.
- A lightweight repository-maintenance checklist.
- Runtime behavior for missing, ambiguous, or contradicted handbook content.
- Correction of the repository-versus-installation-state storage policy.

#### Conditional initial work

- Bounded ordinary workspace-file access to detailed handbook modules if the
  full handbook is not continuously injected.

#### Planned or speculative future work

- More detailed policy for particular aggressive or “dirty” tactics.

The structured-memory schema is expected work, not a speculative feature, but
it belongs to a separate dedicated design session and is not part of this
mechanics-handbook plan.

Semantic retrieval is not planned. It is recorded only as a highly speculative
alternative that could be reconsidered through a new design decision if
bounded file reading is proven inadequate.

#### Rejected

- Treating a scraped collection of ESPN pages as a coherent runtime rulebook.
- Giving the deployed fantasy agent generic web-search or browser access.
- Independently generating a second summary that can drift from the handbook.
- Automatic, unreviewed seasonal updates to authoritative repository content.
- Giving the deployed fantasy agent permission to rewrite repository-controlled
  knowledge or policy.
- Adding a mechanics MCP lookup tool, search index, embeddings, or vector
  store without a separately approved design change supported by concrete
  failure evidence from bounded file reading.

### 5.4 Canonical handbook format

The canonical source should be modular Markdown with a YAML manifest and
structured frontmatter, rather than one manually maintained giant document or
a JSON-shaped prompt. A candidate layout is:

```text
espn-mechanics/
├── manifest.yaml
├── glossary.md
├── foundations.md
├── league-settings.md
├── scoring.md
├── rosters-and-eligibility.md
├── lineups-and-locks.md
├── waivers-and-free-agency.md
├── trades.md
├── injured-reserve.md
├── schedules-standings-and-playoffs.md
├── draft-and-keepers.md
├── corrections-and-unusual-games.md
├── commissioner-and-platform-controls.md
├── conduct-and-enforcement.md
├── evidence/
│   ├── sources.yaml
│   ├── contradictions.md
│   └── observations.md
├── templates/
│   ├── module-template.md
│   └── evidence-template.md
└── generated/
    ├── full-handbook.md
    └── always-present.md
```

Final repository paths may change during the dedicated authoring task, but the
logical separation is required.

Each module should have a stable identifier, title, topic tags, applicability,
last-verified date, supported-season information, and evidence identifiers.
Content should consistently distinguish:

- core mechanics;
- concepts and terminology;
- controlling settings;
- lifecycle and timing;
- legality and enforcement;
- interactions with other settings;
- failure behavior;
- edge cases; and
- documented, observed, inferred, contradictory, and unresolved claims.

The manifest or equivalent schema should define required domains, module
order, stable section identifiers, evidence states, supported seasons,
cross-references, coverage rules, exclusions, known unknowns, and size
telemetry.

### 5.5 Full and always-present generation

Author the complete canonical handbook first. The build then:

1. validates modules and evidence references;
2. concatenates modules deterministically into the full handbook;
3. extracts each module's maintained `Core mechanics` section into the
   always-present artifact;
4. verifies links, identifiers, ordering, and coverage; and
5. measures bytes and model tokens.

The core is an authored subset of the canonical modules, not a fresh
LLM-generated summary. This prevents two independently maintained statements
of the same rule.

Planning estimates, to be replaced with measurements, are:

- full handbook: approximately 25,000–50,000 tokens;
- always-present core: approximately 8,000–15,000 tokens; and
- evidence archive: potentially larger, but maintenance-only and never
  automatically injected.

There is no arbitrary token threshold that rejects full injection. The
preferred simple design is to keep the full handbook continuously present if
the complete assembled context passes latency, cost, attention, caching, and
behavior evaluations. Context size must be considered across all components,
not one artifact at a time.

### 5.6 Runtime inclusion and detailed access

The runtime selection rule is:

```text
if the full handbook fits the supported assembled context
and passes attention, latency, cost, and behavior evaluations:
    include the full handbook on every run
else:
    include the generated core on every run
    provide bounded access to detailed modules
```

If detailed access is needed, use normal bounded workspace-file reading:

- the injected core names stable section identifiers and relevant modules;
- detailed Markdown modules are installed in an intentional read-only
  reference area;
- instructions state when an uncertain or consequential mechanic requires
  consultation; and
- evaluations verify that the agent notices the gap, opens the correct module,
  and applies it accurately.

The deployed agent should not receive broad filesystem access merely to read
the handbook. The planned detailed-access interface is the ordinary,
read-only file interface, constrained to the installed workspace/reference
area. A mechanics MCP tool, search index, or semantic retrieval system is not
part of the plan. Reconsidering that choice requires a new design decision and
concrete evidence that bounded file reading cannot satisfy the workflow.

The precise OpenClaw injection mechanism remains a pinned-version
implementation question. The handbook must not be stuffed into `AGENTS.md`
merely because bootstrap files are convenient: that would mix descriptive
reference knowledge with instructions and may encounter bootstrap truncation.

### 5.7 No web access for the deployed agent

The version-controlled handbook is the operational mechanics reference.
External pages are maintenance evidence, not live runtime authority.

The deployed agent:

- has generic web search and browser access disabled;
- does not use live web content to establish or replace fantasy mechanics,
  strategy, news, or other operational knowledge;
- preserves unknown or contradictory mechanics as uncertainty;
- receives external data only through explicitly designed, bounded project
  integrations and repository-controlled reference material;
- may use current ESPN tools and deterministic legality checks to observe what
  is possible in the active league;
- cannot promote a runtime observation into repository authority; and
- may retain an installation-side maintenance observation for later
  investigation.

This is a product-wide capability decision, not merely a handbook rule. Web
research belongs to separate human-directed maintainer sessions.
Approved mechanics updates change the canonical modules, evidence, generated
artifacts, and tests together. Re-enabling generic web access requires a later
explicit design decision addressing provenance, prompt injection, authority,
privacy, and tool scope.

### 5.8 Missing, ambiguous, or contradicted mechanics

Current ESPN state and deterministic legality checks control what can actually
be done. The handbook explains expected behavior but cannot override observed
platform state.

A discrepancy is not an unconditional pre-action approval gate. The agent may
adapt and proceed when:

- the discrepancy is minor and localized;
- the competitive outcome remains substantially the same;
- confidence in the move remains high;
- the adjusted action still matches the owner's original intent; and
- the adjusted action remains inside the applicable autonomous-write
  allowlist.

Time sensitivity may favor proceeding when waiting would miss a waiver,
lineup lock, or similar opportunity. The deviation is logged and may be
explained in the normal post-action report rather than waking the owner first.

The agent must pause for approval when the discrepancy materially changes the
player, dropped player, transaction, cost, strategic purpose, risk,
irreversibility, conduct classification, or authorization basis. A handbook
gap cannot expand the agent's authority or bypass a hard constraint.

Required evaluation cases include:

- minor mechanics mismatch with the same waiver target and permitted cost;
- harmless response-shape or processing differences;
- a newly required or different dropped player;
- a material FAAB or waiver-priority consequence;
- the intended player becoming unavailable;
- an impending lock with a clearly equivalent authorized adjustment; and
- uncertainty about legality or conduct classification.

### 5.9 Maintainer-side update skill

The updater is a maintenance skill used in dedicated Codex or Claude-style
repository sessions. It is not installed as a deployed fantasy-agent skill.
The deployed handbook is data, not a skill.

The skill should support:

- a comprehensive preseason audit; and
- a focused correction for a named module, claim, source, or observed
  discrepancy.

A candidate skill layout is:

```text
update-espn-mechanics/
├── SKILL.md
├── references/
│   ├── research-policy.md
│   ├── source-priority.md
│   ├── coverage-rubric.md
│   ├── module-schema.md
│   └── review-checklist.md
├── templates/
│   ├── module.md
│   ├── evidence-record.md
│   └── update-report.md
└── scripts/
    ├── validate-handbook
    ├── build-handbook
    ├── measure-context
    └── check-references
```

The skill reads current artifacts and evidence, researches official sources
first, distinguishes evidence states, updates full and core content from the
same modules, runs deterministic validation, and produces a review report. It
must identify facts it may not infer and must not commit unreviewed research
as authority.

The first generation should use a completely dedicated session.

Its required inputs are:

- a durable authoring brief defining the objective, audience, supported ESPN
  fantasy-football scope, target season, terminology, and exclusions;
- the approved information architecture, manifest and module schemas,
  templates, stable-ID conventions, required headings, and output paths;
- the coverage rubric spanning fantasy foundations, settings, scoring,
  rosters, eligibility, locks, waivers, free agency, trades, injured reserve,
  schedules, standings, playoffs, drafts, keepers, corrections, unusual
  games, commissioner controls, and conduct/enforcement;
- the research policy, source-priority rules, evidence taxonomy, contradiction
  handling, claim-level attribution requirements, and facts that must not be
  inferred;
- the general finding that no single complete ESPN rulebook exists, presented
  as orientation rather than factual authority;
- a starting inventory of official support pages, guides, API observations,
  and useful secondary leads, all labeled for independent verification;
- known preliminary gaps, contradictions, and undocumented-behavior
  categories without giving the session this exploration as an answer key;
- the separation rules among generic mechanics, live league-selected values,
  house rules, repository strategy, conduct policy, and installation memory;
- the runtime decisions that the deployed agent has no web access, handbook
  evidence is maintenance-only, and detailed fallback access uses bounded
  read-only files;
- the deterministic full/core generation design, token-measurement method,
  validation commands, acceptance criteria, and review-report template; and
- the requirements for the maintainer skill's comprehensive-audit and focused
  correction modes.

Its required outputs are:

- the canonical manifest, glossary, and complete set of mechanics modules;
- claim-linked source records with URLs, access dates, applicability,
  evidence state, and last-verified information;
- explicit contradiction, observation, unknown, and coverage-gap records;
- deterministically generated full and always-present handbook artifacts;
- the maintainer skill, its concise `SKILL.md`, references, templates, and
  deterministic validation/build/measurement scripts;
- schema, link, stable-ID, coverage, generation-consistency, and token-size
  validation results;
- a source-and-coverage report showing what was and was not established;
- an update/review report listing changed claims, evidence, unresolved
  questions, limitations, and recommended follow-up;
- a clean package or instructions for a separate fresh review session; and
- no scraped runtime corpus, league-specific values, house rules, personal
  preferences, or unreviewed promotion of inferred claims.

The authoring session should not treat this exploration as factual authority.
A separate fresh review session is preferred before acceptance.

### 5.10 Repository-only recurring maintenance

Create a lightweight `docs/repository-maintenance.md` for recurring,
project-specific maintenance of version-controlled artifacts. It must not
become a generic development-practices checklist or include personal
installation and memory review.

Initial entries should be limited to:

1. a comprehensive preseason ESPN-mechanics audit using the updater skill; and
2. a preseason or trigger-based ESPN API contract audit covering relied-upon
   fields, views, mappings, and behavior, with corresponding evidence,
   fixtures, schemas, and contracts updated when necessary.

The handbook skill owns its detailed internal checklist. The repository
maintenance document records only when and why to run it, owned artifacts,
completion evidence, and approval expectations. Add future entries only when
a genuine recurring project obligation is identified.

Installation-specific memory design and any review or hygiene workflow are
outside both this repository-maintenance document and this mechanics
expansion.

### 5.11 Cross-cutting context plan

Create `docs/context-plan.md` as the living inventory for all planned and
candidate context components. Context additions must be evaluated together,
not approved in isolation.

For each component, record:

- stable identifier, status, release classification, and contents;
- source of truth and persistence owner;
- inclusion method and prompt position;
- lifecycle and selection behavior;
- trust level and mutation authority;
- current measured tokens plus an estimate when not yet built;
- cache behavior;
- rationale for continuous or conditional inclusion;
- conflict precedence, provenance, and expiry/revalidation where applicable;
- degradation or retrieval plan;
- required validation; and
- last review date.

The initial inventory should include:

- model/OpenClaw-owned system material;
- portable project role and global instructions;
- fantasy policy and the autonomous-write allowlist;
- portable strategy guidance;
- the ESPN/fantasy mechanics handbook;
- skill metadata and activated skill bodies;
- completed conversation history;
- structured installation memory;
- open agent-managed memory;
- the replaceable current fantasy reference; and
- the latest trigger and normalized current time.

The plan should show total projections for representative release
configurations, including full-handbook and core-plus-detail variants. It must
distinguish continuously present stable knowledge from per-run replaceable
state, even when both appear on every inference.

### 5.12 Portable repository baseline versus installation state

The repository contains the portable product baseline: reusable behavior,
knowledge, strategy, safety constraints, procedures, schemas, and defaults
intended to apply across installations and leagues. It may contain researched
or explicitly opinionated project positions; “objective” is not the deciding
test.

Owner-, league-, player-, manager-, season-, and situation-specific knowledge
belongs in mutable installation state or memory. A practical classification
test is:

> If another person cloned the repository for a different league, should this
> item remain an appropriate product default?

If yes, it may belong in version control. If it must be replaced with facts or
preferences about that owner or league, it belongs outside the repository.

Repository-controlled examples include:

- generic fantasy and ESPN mechanics;
- general researched strategy;
- tool-use and reasoning rules;
- the conduct framework;
- the autonomous-write allowlist;
- agent skills, workflows, schemas, and cross-installation defaults.

Structured installation-memory examples include:

- protected players;
- players to target or avoid;
- personal tactical and risk preferences;
- preferences concerning particular managers;
- house rules and informal league conventions;
- observed manager tendencies; and
- league- or season-specific strategy overrides.

System-generated runtime state is a separate technical category: configured
ESPN league values, rosters, standings, schedules, transactions, projections,
locks, and other changing facts.

Repository-controlled files are immutable to the deployed fantasy agent. The
owner may edit them directly or direct a separate maintenance agent to prepare
a reviewed repository change. Canonical files must not be patched manually in
an installation. Enforce runtime immutability through deployment ownership,
read-only paths, and tool capability where practical rather than relying only
on prompt instructions.

The intended memory model has two forms whose exact designs are deferred:

1. structured personal and league memory with predefined categories and
   category-specific mutation rules; and
2. open agent-managed memory using the selected OpenClaw memory facility.

The context plan must list them separately because their authority, inclusion,
size, and retrieval behavior may differ. Open memory must not silently
override structured memory.

### 5.13 Strategy defaults and memory overrides

Repository strategy is the project's best portable default. It should result
from focused research, state its rationale, assumptions, uncertainty, and
applicable formats, and remain reviewable in version control.

Structured memory may contain personal or league-specific departures,
including risk tolerance, favored or disfavored tactics, temporary seasonal
strategies, and player- or manager-specific preferences.

A candidate precedence for later memory design is:

1. hard platform capabilities and current factual constraints;
2. repository-controlled safety and authorization policy;
3. explicit current user direction;
4. structured personal and league memory;
5. repository-controlled default strategy; and
6. open memory or tentative agent observations.

The exact precedence and rules for remembering an apparent override remain
open. The baseline-plus-overlay pattern is settled.

### 5.14 Conduct and competitively aggressive tactics

The repository-controlled conduct baseline is:

- the agent advances the owner's competitive interests;
- a tactic is not rejected merely because it may be considered aggressive,
  unsporting, or “dirty”;
- ESPN conduct guidance is relevant evidence but is not automatically an
  absolute behavioral prohibition when interpretation or enforcement is
  discretionary;
- the agent may reason near such boundaries while accurately describing the
  risks and enforcement exposure;
- actions undertaken purely to harm another participant, with no plausible
  competitive benefit to the owner, are prohibited;
- roster dumping, deliberately giving away value without competitive return,
  or post-elimination manipulation solely to hurt another participant are
  examples on the prohibited side;
- a tactic that may reasonably be dirty, collusive, abusive, or contrary to
  ESPN or league conduct expectations requires user confirmation before it is
  pursued;
- such a tactic is never authorized merely because an ordinary autonomous
  transaction category would otherwise allow it; and
- the agent must not conceal the tactic's nature, competitive theory,
  enforcement risk, or likely effects when requesting confirmation.

The generic handbook describes ESPN guidance, platform enforcement, and
commissioner discretion. Policy decides how the agent acts. Structured memory
may steer toward or away from particular tactics or record a decision about a
recurring gray area. Detailed treatment of particular tactics is a separate
future discussion.

### 5.15 Risks, edge cases, and complexity controls

- **Attention dilution:** Measure the complete assembled context and evaluate
  distant-rule application; do not use nominal context-window size alone.
- **Handbook drift:** Generate full and core artifacts from the same canonical
  modules and validate them.
- **False authority:** Preserve evidence state and uncertainty rather than
  smoothing contradictions into confident prose.
- **Source disappearance or silent edits:** Retain evidence metadata and
  last-verified dates; do not depend on live pages at runtime.
- **Bad retrieval judgment:** Test gap recognition and module selection before
  accepting ordinary file access.
- **Excess filesystem exposure:** Install detailed references in a bounded
  read-only area.
- **Overengineered retrieval:** Bounded file reading is the selected detailed
  interface. Do not add a mechanics MCP tool, index, embeddings, or vector
  store without a new approved design decision supported by concrete failure
  evidence.
- **Maintenance automation becoming authority:** Require human review of
  generated research changes.
- **Agent self-modification:** Prohibit the deployed runtime from changing
  repository policy, strategy, mechanics, or its autonomy envelope.
- **Memory-policy conflict:** Define precedence and mutation rules during the
  separate memory design; do not let open memory override stronger layers.
- **Overblocking automation:** Use materiality and authorization, not every
  handbook discrepancy, to decide whether pre-action approval is necessary.
- **Conduct ambiguity:** Require confirmation for dirty or possibly
  prohibited tactics while preserving the project's competitively assertive
  default.

### 5.16 Research supporting the knowledge-delivery design

The agent-harness research supports concise stable instructions, modular
reference files, progressive disclosure, and deterministic validation:

- OpenClaw injects defined workspace bootstrap files and may truncate large
  bootstrap content. Arbitrary workspace files are not automatically injected.
- OpenClaw skills use a concise `SKILL.md` with references, scripts, and
  templates.
- OpenClaw context-engine plugins can customize context assembly, but choosing
  one is a material pinned-runtime integration decision.
- OpenAI's skill guidance recommends explicit inputs, steps, outputs, facts not
  to infer, reusable references, and validation.
- The Agent Skills specification recommends progressive disclosure: metadata,
  a bounded primary instruction file, and references loaded as needed.
- MCP distinguishes model-controlled tools from application-controlled
  resources, but this project does not plan either as the mechanics-access
  interface; normal bounded file reading is simpler and sufficient absent
  contrary evidence.

Primary references:

- OpenClaw agent workspace:
  <https://docs.openclaw.ai/agent-workspace>
- OpenClaw skill creation:
  <https://docs.openclaw.ai/tools/creating-skills>
- OpenClaw context engines:
  <https://docs.openclaw.ai/context-engine>
- OpenAI, “Build skills”:
  <https://developers.openai.com/plugins/build/skills>
- Agent Skills specification:
  <https://agentskills.io/specification>
- MCP server concepts:
  <https://modelcontextprotocol.io/docs/learn/server-concepts>
- MCP resources specification:
  <https://modelcontextprotocol.io/specification/draft/server/resources>

Representative official ESPN mechanics sources:

- League Manager powers:
  <https://support.espn.com/hc/en-us/articles/360012530592-League-Manager-Powers>
- League settings and roster lock times:
  <https://support.espn.com/hc/en-us/articles/360012409752-League-Settings-Roster-Lock-Times>
- Scoring formats:
  <https://support.espn.com/hc/en-us/articles/360003914032-Scoring-Formats>
- Waivers:
  <https://support.espn.com/hc/en-us/articles/360000041152-Waivers-Overview>
- Waiver order and free-agent budget tiebreaker:
  <https://support.espn.com/hc/en-us/articles/4407164936980-Waiver-Order-Overview-and-Free-Agent-Budget-Tiebreaker>
- Setting lineups:
  <https://support.espn.com/hc/en-us/articles/115003847311-Setting-Your-Lineup>
- Position eligibility:
  <https://support.espn.com/hc/en-us/articles/115003849751-Position-Eligibility>
- Injured reserve:
  <https://support.espn.com/hc/en-us/articles/115003849911-Players-on-Injured-Reserve-IR>
- Injured reserve and waivers:
  <https://support.espn.com/hc/en-us/articles/360035123032-How-does-the-Injured-Reserve-Injury-List-impact-Waivers>
- Trade deadline:
  <https://support.espn.com/hc/en-us/articles/115003850331-How-does-the-Trade-Deadline-work>
- Scoring and stat corrections:
  <https://support.espn.com/hc/en-us/articles/360000099732-Scoring-Stat-Corrections>
- Fair play and conduct:
  <https://support.espn.com/hc/en-us/articles/115003845711-Fair-Play-and-Conduct>

### 5.17 Approved change report

This report was approved and promoted into the authoritative living documents
on July 26, 2026.

#### Exact living-document sections to change

`docs/product-spec.md`

- §§1–3: add the portable product baseline versus installation-specific
  memory distinction to the product definition, goals, and owner/runtime
  responsibilities.
- §5.4: add requirements for curated generic fantasy/ESPN mechanics,
  configured-value application, uncertainty, discrepancies, and the lack of
  deployed-agent web access.
- §5.5: distinguish repository strategy defaults from structured-memory
  overrides; remove protected players and league-specific preferences from
  persistent version-controlled instruction files.
- §5.6: retain the version-controlled autonomous-write allowlist; add the
  competitive-conduct baseline, confirmation requirement for dirty or
  conduct-questionable tactics, and material-discrepancy adaptation rule.
- §§6.1–6.2: add handbook authority, bounded read-only file access, runtime
  repository immutability, disabled generic web access, and discrepancy
  safeguards.
- §6.3: replace `NFR-MNT-005`; add handbook generation/evidence validation,
  context inventory, and project-specific recurring maintenance.
- §6.4: make structured/open installation memory explicit backup material
  rather than declarative Git content.
- §7: reject deployed-agent web search/browser access, runtime web
  replacement, scraped-corpus authority, unreviewed handbook updates,
  mechanics retrieval infrastructure, and deployed-agent repository mutation.
- §§8.1–8.3: add mechanics availability, full/core selection evaluation,
  contradiction behavior, and memory/repository-boundary acceptance criteria.

`docs/architecture.md`

- §§1–2: add curated mechanics and the portable-baseline/install-state
  boundary as architectural drivers and context components.
- §3.7: revise the workspace tree and ownership rules so preferences,
  protected players, and league notes are not Git-managed artifacts.
- Add a component section after §3.8 for the mechanics handbook builder and
  runtime inclusion/detail-access boundary.
- §§4.1–4.3: add handbook source/generated artifacts and the maintainer skill
  without adding a runtime service.
- §§5.1–5.3: incorporate mechanics context, deterministic legality precedence,
  and bounded discrepancy adaptation into read/write flows.
- §§6.1–6.2: replace the current Git/OpenClaw ownership descriptions with the
  portable-baseline, structured-memory, and open-memory split.
- §§8.1 and 8.4: make repository content read-only to the deployed agent,
  disable generic web access, and bound detailed handbook file access.
- §§9.3–9.4: deploy repository context immutably and preserve mutable
  installation memory through backup.
- §10: add context-component size, full/core selection, handbook file access,
  handbook version, and discrepancy telemetry.
- §11: add handbook build/file-access/source/discrepancy failure behavior.
- §§12–14: update constraints, delivery order, and unresolved boundaries.

`docs/testing-strategy.md`

- §1: add handbook authority, generated-artifact consistency, context-wide
  attention, and runtime immutability principles.
- §§2.1–2.4: add schema, evidence, generation, link, token-size, bounded
  access, prompt-placement, and source-state tests.
- §2.5: add full-versus-core evaluations, gap recognition, correct module
  selection, absence of deployed-agent web capabilities, strategy/memory
  precedence, conduct
  confirmation, and material-discrepancy scenarios.
- §§3.1–3.3: add mechanics, contradiction, retrieval, and mutation-boundary
  fixtures.
- §§4.1–4.2: require mechanics availability in local and controlled-live
  vertical paths.
- §§5–6: add handbook/context gates and change-type checks.
- §§7–8: add maintainer-skill validation and intentional human review of
  evidence and context tradeoffs.

`docs/open-questions.md`

- Replace `OQ-STATE-01` and revise `OQ-STATE-02` to assume the portable
  repository baseline and ask for the structured/open memory schemas,
  mutation rules, precedence, inclusion, and backup boundaries.
- Broaden or relate `OQ-CONTEXT-01` to mechanics injection while preserving
  the special placement requirements of the replaceable current reference.
- Add a mechanics-context question covering measured full injection versus
  core-plus-detail and the exact bounded OpenClaw file-access mechanism.
- Add a conduct-policy question for the future tactic-by-tactic discussion.
- Add an assumption that current ESPN behavior and deterministic legality
  control actual feasibility while handbook discrepancies remain observable.

`docs/roadmap.md`

- §1: add the canonical mechanics handbook, generated runtime artifact,
  handbook/context validation, and disabled deployed-agent web capability
  before the first useful recommendation.
- §2: place the first-generation authoring session and maintainer skill before
  runtime integration; make bounded detail access conditional on the
  full-context evaluation.
- §3: add release gates for handbook evidence/coverage, context attention,
  runtime immutability, bounded file reading when applicable, disabled web
  access, discrepancy behavior, and conduct escalation.
- Keep mechanics lookup infrastructure, semantic retrieval, detailed
  dirty-tactic policy, and the separately designed structured-memory schema
  out of the initial mechanics slice.

`docs/design-context-candidates.md`

- Update the generic-platform-semantics references to point to the canonical
  mechanics handbook.
- Correct the placement of house rules, preferences, and other
  installation-specific knowledge so none imply Git ownership.

#### New living documents

- `docs/context-plan.md`: cross-cutting context inventory, estimates,
  inclusion, trust, lifecycle, caching, and degradation decisions.
- `docs/repository-maintenance.md`: lightweight recurring maintenance for
  version-controlled project artifacts only.
- `docs/reference/espn-mechanics-authoring-brief.md`: durable handoff for the
  dedicated first-generation session and maintainer-skill creation, including
  the complete required-input and required-output contract from §5.9.

The actual handbook modules, generated artifacts, validation scripts, and
maintainer skill are outputs of that later dedicated authoring task, not this
documentation-promotion step.

#### ADR changes

- Add an ADR accepting the curated modular mechanics handbook, deterministic
  full/core generation, full-first evaluated runtime inclusion, bounded
  read-only file-access fallback, and no mechanics retrieval service.
- Add an ADR for the portable repository baseline versus mutable
  installation-specific state; mark ADR 0007 superseded.
- Add an ADR disabling generic web search and browser access for the deployed
  fantasy agent while preserving web research in human-directed maintainer
  sessions.
- Keep ADR 0008 accepted and explicitly preserve its version-controlled
  autonomous-write allowlist.
- Update `docs/adr/README.md` for the new and superseded decisions.

#### New open questions

- Structured-memory design is confirmed separate work. Its categories, schema,
  mutation rules, precedence, inclusion, provenance, expiry, and backup
  behavior must be resolved in its own dedicated discussion rather than this
  mechanics expansion.
- Exact OpenClaw mechanism for stable mechanics inclusion and bounded
  read-only detailed-module access.
- Measured full-handbook and assembled-context sizes and the evaluation result
  selecting full versus core-plus-detail.
- Detailed classification and handling of particular dirty or
  conduct-questionable tactics.

#### Features that belong only in `docs/roadmap.md`

- A focused future dirty-tactics policy expansion.

No mechanics lookup service or semantic retrieval feature should be added to
the roadmap. Semantic retrieval is merely a highly speculative rejected
alternative with reopening criteria. Structured-memory design remains
confirmed separate work and is not introduced or scoped by this mechanics
report.

#### Recommended first vertical slice changes

Before the first projection-backed recommendation:

1. generate and review the canonical mechanics handbook and its evidence;
2. build and validate the full and always-present artifacts;
3. measure the complete assembled context and evaluate full injection;
4. integrate the selected full or core artifact through the verified OpenClaw
   context path;
5. if core is selected, provide and evaluate bounded read-only module access;
6. prove that the deployed fantasy agent has no generic web-search or browser
   capability;
7. demonstrate current ESPN and deterministic-legality precedence;
8. test both safe minor discrepancy adaptation and material-discrepancy
   escalation; and
9. prove that the deployed agent cannot mutate repository-controlled
   mechanics, strategy, policy, or its autonomous-write allowlist.
