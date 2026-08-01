# Ambient Fantasy Context Candidate Inventory

**Status:** Completed discussion inventory; non-authoritative  
**Purpose:** Review information that may be continuously available to the
fantasy agent outside conversation history  
**Authoritative retained set:** `docs/product-spec.md` §5.4.1  
**Rejected-candidate reference:**
`docs/reference/dynamic-context-rejected.md`

This file is the detailed review trail, not the product specification,
architecture contract, roadmap, or primary source of final decisions. The
projection/context decisions were promoted on July 25, 2026, and the
repository-versus-installation and no-runtime-web corrections were promoted on
July 26, 2026. ADR 0025 narrowed the retained external-data fields and selected
their initial sources on July 29, 2026; ADR 0026 then added complete current,
game-scoped official inactive rows, including defensive players for D/ST
awareness, without changing ESPN projection authority. The rows below reflect
those limits.

## Current decision frame

The inventory has been reassessed under the adopted projection-authority
direction:

> ESPN's current pregame, league-applied player projection is the sole
> numerical performance forecast. The agent must not numerically adjust it
> using matchup, weather, role, news, trend, efficiency, betting, or other
> football context. Hard eligibility, availability, roster, schedule, lock,
> and source-health facts may make a projection unusable. Missing projections
> are unknown, not zero, and must not be replaced with a homemade forecast.

This changes the purpose of ambient football data. A candidate now belongs
ambiently only when it materially helps with at least one of:

- correcting outdated model knowledge about current identity, team, role, or
  availability;
- enforcing eligibility, lock, roster, transaction, or schedule rules;
- determining whether a newer event may not be reflected in a projection;
- understanding the fantasy league, opponents, ownership, scarcity, and
  deadlines;
- supporting waivers, trades, keepers, contingencies, and long-horizon roster
  construction without manufacturing projected points;
- preserving a bounded, factual event trail needed to judge whether a current
  ESPN projection may predate material news.

Information that merely helps a human build a weekly projection from scratch
is no longer a reason for permanent inclusion. Nor is possible usefulness in
an unspecified investigation enough to create an on-demand product
integration. The deployed agent has no generic browsing capability;
exceptional research belongs in a separate human-directed maintainer session
without giving the datum a planned runtime schema, source, or workflow.

## Placement and release legend

- **Ambient:** Included in the replaceable live reference by default.
- **Conditional ambient:** Included only when applicable, current, or material.
- **Workflow:** Loaded automatically for a relevant workflow, but not always.
- **Notebook/policy:** Structured durable knowledge, separate from live facts.
- **Telemetry:** Retained for operations or testing, not normally shown to the
  agent.
- **Initial:** Needed for the initial release or its foundational contracts.
- **Planned:** Valuable future work after the first release.
- **Reject:** Intentionally out of scope under the current direction.

Candidate IDs remain stable. “Initial” does not mean that every source already
exists; it identifies the intended product behavior.

## Ambient-context mechanics retained

The intended placement remains:

```text
stable system instructions
completed conversation history
current fantasy reference
latest user, schedule, event, or callback input
```

The reference is replaceable, is not conversation history, and must not be
absorbed into memory or compaction summaries. Hard facts and deterministic
metrics belong here; only specifically approved typed observations belong in
the structured notebook.

### Cache-shaping plan

Preserve the largest reusable prefix by ordering injected context from least
volatile to most volatile:

```text
stable system and policy instructions
completed conversation history
slow-changing fantasy reference blocks
frequently changing fantasy-state blocks
source freshness and health ledger
latest user, schedule, event, or callback input
```

The renderer must emit meaningful prompt blocks or use an actual cache
boundary. Merely moving volatile text to the bottom of one indivisible text
block does not preserve caching for the earlier bytes.

Dataset-level freshness belongs in one final ledger keyed by dataset, because
one provider may update league state, projections, injury status, and other
data independently. Timestamps intrinsic to individual events remain beside
those events. Routine request times remain telemetry and do not appear in
agent context.

OpenClaw supplies the configured timezone but deliberately omits a live clock
from its stable system prompt. Each run must receive one normalized current
timestamp from runtime or trigger metadata in the volatile suffix. Do not
duplicate it inside the fantasy reference when the triggering input already
provides it.

Local projection persistence must be optional. A minimal record may retain the
last full-precision league-applied value and the nullable time at which a
different value was first observed. On a clean startup, the current projection
is still usable and the change time is simply absent. A last-observed change is
weak temporal evidence, not an ESPN-issued generation timestamp.

### Canonical-once rendering rule

Each raw fact must have one canonical record and source path. Sections in this
inventory describe decision needs, not permission to repeat the same values in
several prompt blocks. Roster, player, game, availability, and event views
should reference canonical identifiers or select the same record rather than
copying independently refreshed versions. A derived value is retained beside
its inputs only when it is a concrete, deterministic calculation that is
important and not reliably obvious to the model; its formula and sample size
must be visible.

## A. Temporal and source context

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| A01 | Current date, time, season, NFL week, and fantasy scoring period | **Runtime plus ambient · Initial.** Provide one normalized run timestamp in the volatile trigger/suffix; do not duplicate an OpenClaw envelope timestamp. Season, NFL week, and fantasy scoring period remain fantasy reference facts. |
| A02 | Season phase | **Retired · Reject.** Exact week, schedule mapping, playoffs, and deadlines already express what matters. A renderer may use an objective phase internally to choose sections, but the agent does not need the label. |
| A03 | Relevant deadlines | **Ambient · Initial.** Include actionable waiver, lineup, trade, keeper, and playoff deadlines. |
| A04 | Completed, active, postponed, and upcoming NFL games | **Ambient orientation rendered from canonical I game records · Initial.** Required for locks, availability, and live-game interpretation; not a second game dataset. |
| A05 | Data timestamps by source | **Conditional ambient · Initial.** Put dataset-level freshness in the final volatile ledger; keep event times beside their events. Include any genuine source update time and a nullable last-observed projection-value-change time. Routine request times stay telemetry. |
| A06 | Source health and coverage | **Conditional ambient · Initial.** Surface partial, delayed, failed, or cached state; omit routine healthy diagnostics. |
| A07 | Hard-fact incompatibility alerts | **Conditional ambient · Initial.** Compute only narrow structured contradictions that directly affect projection usability or legality. General prose-source reconciliation is out of scope; static authority rules belong in policy. |
| A08 | Current-context revision identifier | **Retired · Reject agent context.** The model has no use for it. Run IDs, context hashes, and source-state fingerprints remain implementation telemetry or write-safety mechanisms, not fantasy data. |

### A07 narrow contradiction rules

Do not build a general conflict-detection or natural-language reconciliation
system. Emit a compact alert only when structured facts violate a small,
explicit rule, for example:

- official inactive status with a positive ESPN projection;
- official out, suspended, reserve-list, or released status with a projection
  for a game the player cannot play;
- a bye, canceled game, or no applicable scheduled game with positive
  projected points; or
- a material identity/team mismatch between the authoritative roster source
  and the projection record.

The alert states the attributed facts and their times. It does not assert why
ESPN differs or create a replacement forecast. If no deterministic
incompatibility exists, omit A07 entirely.

## B. Fantasy-league configuration

Configuration is split into three layers:

1. **Generic ESPN/platform semantics** belong in the curated mechanics
   handbook and stable adapter contracts. Do not repeat generic prose in the
   live fantasy reference.
2. **This league's selected configuration values** belong in a slow-changing,
   cacheable league-config block. They are factual data and must be refreshed
   if the commissioner changes them.
3. **Current consequences and counters** belong in live state: current player
   locks, next processing deadlines, remaining acquisitions, FAAB balances,
   pending trades, current seeds, and similar values.

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| B01 | Complete scoring rules | **Slow-changing league config · Initial.** Retain the exact active rules even though ESPN has already applied them to its projection; omit disabled zero-value categories. They explain league-specific totals, support scoring/stat-correction audits, and reveal configuration changes or unsupported categories. Static policy must prohibit applying the rules to ESPN's total a second time. |
| B02 | Roster and lineup slots | **Slow-changing league config · Initial.** Keep this league's exact slots and limits; generic slot semantics stay in stable platform documentation. |
| B03 | Position eligibility | **Split · Initial.** Stable ESPN eligibility semantics belong outside live context. Current player eligibility and this league's allowed positions/slots remain live or slow-changing facts. |
| B04 | Lock rules | **Split · Initial.** Generic ESPN player-, slot-, and postponed-game lock behavior belongs in a stable adapter contract. Include only league-configurable choices here; current per-player lock state remains live elsewhere. |
| B05 | Waiver and free-agency rules | **Slow-changing league config · Planned.** Include the selected acquisition system, waiver days, processing behavior, and priority mode. Generic explanations stay outside the live reference; next deadlines and each player's current waiver/free-agent state remain live. |
| B06 | FAAB rules | **Conditional slow-changing league config · Planned.** Include enabled state, starting budget, minimum/zero-bid behavior, and tie-breaking. Generic bidding strategy belongs in policy/workflows; current balances remain live. |
| B07 | Acquisition and roster-move limits | **Split · Planned.** Configured weekly/season limits stay in slow-changing league config. Current used/remaining counters stay live. Generic enforcement semantics belong in the adapter contract. |
| B08 | Trade rules | **Slow-changing league config · Planned.** Include enabled state, deadline, review/veto mechanism, review period, and configured limits. Generic ESPN trade semantics stay outside; pending trades remain live. |
| B09 | Playoff format and tiebreakers | **Slow-changing league config · Planned.** Include this league's teams, seeds, byes, weeks, round lengths, and tiebreakers. Generic bracket prose stays outside; current seeds and clinch/elimination state remain live. |
| B10 | Keeper or dynasty rules and costs | **Conditional league policy/config · Planned.** ESPN-configured values are slow-changing data. Commissioner or house rules not represented by ESPN belong in structured installation memory, not generic prose or Git. Omit in redraft leagues. |
| B11 | League schedule and matchup-period mapping | **Slow-changing league config plus live period · Initial.** Keep the mapping; expose only the current period separately in live orientation. |
| B12 | League-specific stat corrections | **Conditional live event · Planned.** Generic stat-correction behavior belongs outside the reference; include only an actual correction that affects current results or standings. |

## C. Fantasy-league current state

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| C01 | Standings | **Ambient · Planned.** Core league context for risk, urgency, playoffs, and trades. |
| C02 | Current fantasy matchups | **Ambient · Initial.** Include scores, remaining-player references, and deterministic matchup projection totals. Lineup slots and per-player ESPN values come from the canonical roster/player records rather than being repeated. |
| C03 | Upcoming fantasy matchups | **Merged into C12.** The remaining fantasy schedule already contains the next matchup; do not create a second bounded schedule. |
| C04 | Complete fantasy rosters | **Ambient canonical league assignment · Initial.** Store each player's fantasy team and lineup/bench slot once. This supplies ownership and starting status throughout the reference. |
| C05 | Weekly actual scores for every fantasy team | **Ambient current-season sequence · Planned.** Include every completed weekly score for the current season; the sequence is small, directly useful, and supports transparent derived team-strength and schedule-strength metrics. |
| C06 | Historical weekly projected team scores | **Retired · Reject agent context.** They add little beyond current team projections and actual history, while encouraging the false inference that prior projection overperformance should change the current authoritative forecast. Historical player projections are likewise rejected under H. |
| C07 | Team scoring summaries | **Ambient deterministic summary · Planned.** Compute season mean, season median, and last-three mean in code rather than asking the model to calculate them. Do not add high, low, variance, or further summaries without a separately approved use. This limited duplication is intentional because the three retained values are important but not reliably or effortlessly computed by the model. |
| C08 | All-play record | **Conditional ambient · Planned.** Useful league-strength signal unrelated to player re-projection. |
| C09 | Past and remaining fantasy-league strength of schedule | **Ambient deterministic summary · Planned.** Show the quality and rank of opponents already faced and opponents still scheduled, based primarily on opponents' season-to-date average fantasy points. Weight repeated opponents by matchup and exclude incomplete weeks. Keep the formula visible and show the underlying opponent schedule through C12. This is league schedule strength, not NFL player matchup strength, and should not be labeled “luck.” |
| C10 | Optimal legal lineup score and points left on bench | **Workflow · Planned.** Manager-performance analysis, not a default live fact. |
| C11 | Positional scoring by fantasy team | **Workflow · Planned.** Useful for trade targeting and roster weaknesses. |
| C12 | Remaining fantasy schedule | **Ambient · Planned.** Include the actual future opponents underlying C09; it is small and strategically important. |
| C13 | Playoff seed, clinch, and elimination status | **Conditional ambient · Planned.** Include only when relevant. |
| C14 | Playoff probabilities | **Workflow · Planned.** Derived model with visible assumptions; never present as fact. |
| C15 | Waiver priority and FAAB balances | **Ambient · Planned.** Required for realistic acquisition decisions. |
| C16 | Pending waiver claims | **Conditional ambient · Planned.** Include when available and authorized. |
| C17 | Recent adds, drops, and waiver results | **Ambient bounded events · Planned.** Strong discovery and manager-behavior signal. |
| C18 | Pending, incoming, and outgoing trades | **Conditional ambient · Planned.** Always include while actionable. |
| C19 | Completed trade history | **Workflow · Planned.** Load for trade and manager-pattern analysis. |
| C20 | Draft results and original acquisition costs | **Workflow · Planned.** Relevant to keepers and manager anchoring, not weekly lineup quality. |
| C21 | Player acquisition history | **Workflow · Planned.** Useful for negotiation and roster context. |
| C22 | Available-player pool | **Ambient filtered set · Planned.** Include fantasy-relevant options, not the entire player universe. |
| C23 | League-specific ownership and starting status | **Merged into C04 · Initial.** Essential, but represented once by the canonical fantasy-team and lineup-slot assignment. |
| C24 | League-wide positional availability and scarcity | **Conditional ambient · Planned.** Deterministic and useful for waivers/trades; keep compact. |
| C25 | Roster availability and bye-week exposure | **Conditional ambient deterministic summary · Planned.** Flag simultaneous current absences, uncertain starters, and bye clustering from canonical player facts. Do not copy all underlying statuses into a second block. Age is not part of this summary. |
| C26 | Future draft picks and keeper costs | **Conditional ambient · Planned.** Only for formats that use them. |

### C09 initial calculation

There is no single universal fantasy strength-of-schedule formula. Use a
simple, visible points-based method initially:

```text
team strength = season-to-date mean fantasy points in completed weeks
past SOS = mean team strength of completed opponents
remaining SOS = mean team strength of scheduled remaining opponents
```

Repeated opponents count once per matchup. Exclude incomplete current weeks
and show the number of completed weeks behind the estimate. Present each
team's raw SOS value and league rank. Record and all-play performance remain
separate context; do not collapse them into a subjective “luck” score.

## D. NFL teams and organizations

This category was intentionally pruned after adopting ESPN projection
authority. “The agent might occasionally answer a question about it” is not
enough to justify a planned source, schema, refresh process, tests, or dedicated
tool. The absence of a product integration means the deployed agent does not
research the question through generic browsing; a human-directed maintainer
session may investigate whether a durable integration is justified.

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| D01 | Current NFL roster and fantasy-relevant depth chart | **Supporting source input · Planned, source-limited.** ESPN Fantasy supplies current team; optional ESPN general NFL data may add available source-reported roster/list state and descriptive listed depth. Completeness and an independent backup authority are not guaranteed. |
| D02 | Team record and division position | **Retired · Reject product integration.** No identified fantasy workflow needs it once current projections and explicit late-season availability events exist. |
| D03 | Home and away record | **Retired · Reject.** Weak value and easy to overinterpret. |
| D04 | Points scored, allowed, and differential | **Retired · Reject product integration.** General football context, not a required fantasy decision input. |
| D05 | Basic offensive and defensive efficiency | **Retired · Reject product integration.** Primarily projection-building data already represented by ESPN. |
| D06 | Recent team performance | **Retired · Reject product integration.** “Momentum” is not an independent decision input. |
| D07 | Head coach, coordinators, and active play caller | **Retired as directory data.** Current names alone have no identified use; a material change can arrive through the bounded event/news feed. |
| D08 | Coaching and play-caller changes | **Retired · Reject product integration.** Without an independent projection workflow, the change does not produce a separate agent action. |
| D09 | Offensive identity | **Retired · Reject product integration.** Would mainly invite independent re-projection. |
| D10 | Play-action, motion, and no-huddle rates | **Retired · Reject.** Specialized projection-building detail. |
| D11 | Red-zone and goal-line tendencies | **Retired · Reject product integration.** ESPN already incorporates opportunity and team tendencies. |
| D12 | Fourth-down aggressiveness | **Retired · Reject.** No independent use case. |
| D13 | Backfield and receiver rotation | **Narrowed and merged into E05/E15.** Retain only optional source-listed depth relationships needed for contingencies; do not claim workload, an authoritative direct backup, or a rotation dataset. |
| D14 | Offensive-line starters, injuries, continuity, and performance | **Retired · Reject product integration.** These facts and metrics would be used only to challenge ESPN's forecast. |
| D15 | Defensive-front, linebacker, and secondary injuries | **Retired as a maintained injury dataset, with a narrow inactive exception.** Current official defensive inactive rows may appear for D/ST awareness, but they do not support an independent rating or numerical projection adjustment. |
| D16 | Blitz, pressure, sack, man, and zone rates | **Retired · Reject.** Projection-building detail. |
| D17 | Run and pass defense performance | **Retired · Reject product integration.** Already synthesized by ESPN. |
| D18 | Fantasy points allowed by position | **Retired · Reject product integration.** Commonly overinterpreted and already synthesized by ESPN. |
| D19 | Turnover differential and rates | **Retired · Reject.** No independent use case. |
| D20 | Team bye week and full schedule | **Merged into E07 and the canonical future-game records under I · Initial.** Keep the facts once, then reference them from player views rather than emitting duplicate team schedules. |
| D21 | NFL playoff, elimination, and starter-rest incentives | **Narrowed and merged into availability/news · Planned.** Include an official rest announcement or confirmed lineup consequence. Do not preload standings or ask the agent to infer rest and then override ESPN. |
| D22 | Named-source power rankings | **Retired · Reject.** Opinion adds no required decision value. |

The retained D commitment is ESPN's current team plus optional available
source-reported roster/list and listed-depth facts. Unknown coverage remains
unknown. An explicitly sourced starter-rest decision is represented as current
availability plus a bounded event under F/K. Everything else in D is removed
from the planned product.

## E. Player identity and current role

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| E01 | Current name, NFL team, position, and fantasy eligibility | **Ambient · Initial.** Primary correction for stale model weights. |
| E02 | Age, career year, and draft year | **Conditional keeper/dynasty workflow · Planned.** Omit in ordinary redraft and weekly workflows. These fields describe roster horizon; they must not be used to manufacture injury or weekly-performance forecasts. |
| E03 | Draft capital | **Conditional draft/dynasty workflow · Planned.** No identified redraft or weekly use. |
| E04 | Current NFL roster status | **Ambient · Initial ESPN team; optional enrichment.** Preserve any source-reported roster/list state, but do not infer active roster, practice squad, reserve list, suspension, or release from an absent field. |
| E05 | Current depth-chart position | **Conditional ambient · Planned enrichment.** ESPN general listed order may help interpret availability; label it advisory and do not translate it into workload. |
| E06 | Current fantasy owner and lineup slot | **Merged into C04 · Initial.** Essential fact, but include it once in the canonical fantasy-team and lineup-slot assignment. |
| E07 | Bye week, next opponent, kickoff, and lock state | **Ambient · Initial.** High-value and small. |
| E08 | Recent team changes and former team | **Merged into E01 and K01.** Current team remains canonical; a trade/signing/release is a bounded event. Former team is not retained after it stops being relevant. |
| E09 | Player archetype and role description | **Retired · Reject product integration.** Current identity, eligibility, and optional listed-depth facts are sufficient. Subjective labels invite independent forecasting. |
| E10 | Return-game role | **Retired · Reject product integration.** ESPN already applies any active return-scoring categories to its league projection; the role has no separate use. |
| E11 | Contract year, holdout, or major contract dispute | **Merged into K08/F13.** Only an active availability-relevant dispute survives as a bounded event. Contract year alone has no identified use. |
| E12 | Career workload | **Retired · Reject product integration.** No approved decision uses it independently of ESPN's forecast, and treating it as injury evidence would require a separate validated risk model. |
| E13 | Prior-season and career baseline | **Retired · Reject ambient integration.** Recent actuals and the current ESPN projection under H provide the relevant context; long career baselines would primarily invite re-projection. |
| E14 | Rookie college production and athletic profile | **Retired for the in-season product · Reject integration.** Reconsider only if a future rookie-draft product is separately approved. |
| E15 | Handcuff and direct-backup relationships | **Conditional ambient · Planned, advisory.** Derive only a source-supported listed-depth relationship for contingencies and expose uncertainty; do not claim an independent authoritative backup graph. |
| E16 | Teammate competition relationships | **Merged into E05/E15.** Do not maintain a separate broad relationship or usage graph. |

### Future availability versus performance

ESPN projection authority covers the numerical performance forecast for a
defined week. It does not eliminate future availability risk from trade,
keeper, waiver, or roster-horizon decisions.

The product must not construct a numerical injury probability from age,
position, archetype, or workload. Longer-horizon workflows may use current
injuries, official status, and optional attributed availability narrative as
nullable facts. Exact return eligibility and a guaranteed return window are not
available from the selected source set. If ESPN supplies a usable future or rest-of-season
projection, use it rather than extrapolating performance from identity or
medical history.

## F. Injury and availability

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| F01 | Current injury report and first-reported time | **Conditional canonical availability fact · Planned, narrowed.** Keep ESPN's current designation and NFL.com's latest weekly injury reason with provider and observed time. Do not claim a source publication/first-report time or infer prognosis. |
| F02 | Daily practice participation | **Narrowed to latest weekly report · Planned.** NFL.com supplies the latest published weekly status; no Wednesday-to-Friday sequence or row timestamp is promised. |
| F03 | Official game designation | **Ambient · Initial ESPN status; planned NFL.com confirmation.** Preserve exact provider and applicable week/game; observation time is not source publication time. |
| F04 | Game-day active or inactive status | **Ambient when explicitly sourced · Planned direct source.** ESPN remains operational; NFL.com's current publication supplies complete provider-native inactive rows and hard canonical status only on a confident game/player join. Scope the fact to one game; active does not guarantee workload. |
| F05 | IR/PUP and earliest possible return | **Narrowed · Optional source-reported list status only.** Do not promise exact earliest return eligibility until a source proves it. |
| F06 | Reported return timetable | **Speculative nullable enrichment.** A concise attributed note may be retained for a concrete workflow, but no initial source guarantees a return date/window. |
| F07 | Surgery and rehabilitation milestones | **Merged into K12 material events.** Preserve only a recent attributed milestone that changes the current return expectation; do not build a separate rehabilitation history. |
| F08 | Recurring or reinjured condition | **Retired · Reject product integration.** A dependable recurrence assessment would require medical-history sourcing and an injury-risk model that is not planned. A newly reported injury remains an ordinary current injury event. |
| F09 | Post-return workload and performance | **Retired · Reject product integration.** This would be a second role/performance forecasting layer. Current ESPN projection and recent actual fantasy points remain sufficient. |
| F10 | Coach or player statements about availability | **Merged into K12 material events.** Keep only a short, attributed, timestamped statement that materially changes current availability understanding. |
| F11 | Replacement and backup chain | **Merged into E15.** Emit one advisory source-listed depth relationship when available; an availability workflow must preserve ambiguity. |
| F12 | Usage with and without absent teammate | **Retired · Reject product integration.** It exists chiefly to construct a competing opportunity forecast. |
| F13 | Non-injury unavailability | **Ambient · Initial.** Suspensions, personal absence, holdout, and discipline can override a projection. |

### Availability semantics to define explicitly

The system must not flatten all health data into one status:

- practice participation describes practice, not game eligibility;
- questionable and doubtful are forecasts, not hard exclusions or fixed
  probabilities;
- out and official inactive must be tied to the correct game and source;
- official inactive prevents participation in that game;
- active means eligible, not guaranteed snaps or normal workload;
- reserve-list, suspension, and roster statuses have distinct eligibility
  effects; and
- newer information does not automatically outrank a more authoritative
  official source.

## G. Player opportunity and usage

This category is retired under projection authority. It previously remained
as a collection of possible workflow or on-demand inputs, but no approved
behavior needs a second opportunity model. Optional source-listed depth
relationships remain under E; recent actual fantasy points remain under H.
If a future product proposal identifies a concrete use for usage data, it must
reopen the source, licensing, schema, and double-counting questions rather
than relying on this inventory.

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| G01 | Offensive snaps and snap percentage | **Retired · Reject product integration.** |
| G02 | Routes and route participation | **Retired · Reject product integration.** |
| G03 | Carries and team carry share | **Retired · Reject product integration.** |
| G04 | Targets and target share | **Retired · Reject product integration.** |
| G05 | First-read targets | **Retired · Reject product integration.** |
| G06 | Air yards, share, and depth of target | **Retired · Reject product integration.** |
| G07 | Designed touches | **Retired · Reject product integration.** |
| G08 | Red-zone and goal-line opportunities | **Retired · Reject product integration.** |
| G09 | End-zone targets | **Retired · Reject product integration.** |
| G10 | Third-down and two-minute role | **Retired · Reject product integration.** |
| G11 | Pass-blocking usage | **Retired · Reject product integration.** |
| G12 | Slot, outside, and backfield alignment | **Retired · Reject product integration.** |
| G13 | Committee and rotation data | **Retired · Reject product integration.** |
| G14 | Usage by game script | **Retired · Reject product integration.** |
| G15 | Usage with and without specific teammates | **Retired · Reject product integration.** |
| G16 | Weekly usage sequences and rolling windows | **Retired · Reject product integration.** |

## H. Player production and projections

This category is intentionally minimal. Current ESPN points are authoritative;
recent actual fantasy results provide ordinary factual history. Historical
projection analysis, efficiency statistics, and projection-error narratives
are not product features merely because they could be fetched.

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| H01 | Weekly fantasy points under actual league scoring | **Ambient recent sequence · Initial.** Include the previous three or four relevant weeks. |
| H02 | Current ESPN projection | **Ambient · Initial.** Sole numerical performance forecast; retain full precision internally. |
| H03 | Historical weekly ESPN projections | **Retired · Reject agent context.** The narrow event-incorporation clue does not outweigh the risk that prior projection error or apparent player/team bias will influence the current authoritative forecast. |
| H04 | Projection-versus-actual history | **Retired · Reject product integration.** Directly encourages calibration or bias narratives that the product has decided not to use. Temporary research instrumentation is separate from agent context. |
| H05 | Season mean, median, variance, high, and low | **Retired · Reject product integration.** Recent actual fantasy points under H01 are enough, and further summaries risk inviting an independent performance trend. |
| H06 | Last-three and last-five production | **Retired as duplicate.** H01 already provides the recent sequence. |
| H07 | Basic passing, rushing, and receiving game logs | **Retired · Reject product integration.** No approved workflow requires a second performance-analysis layer. |
| H08 | Receiving efficiency | **Retired · Reject product integration.** Projection-building detail already synthesized by ESPN. |
| H09 | Rushing efficiency | **Retired · Reject product integration.** Same. |
| H10 | Quarterback efficiency and rushing | **Retired · Reject product integration.** Same. |
| H11 | Expected touchdowns or regression measures | **Retired · Reject.** Directly creates a competing forecast. |
| H12 | Home/away, surface, and dome/outdoor splits | **Retired · Reject.** Sample-size and double-counting problems. |
| H13 | Opponent-adjusted production | **Retired · Reject.** ESPN already incorporates opponent quality. |
| H14 | Multiple sourced projections | **Retired · Conditional future only under the documented reopening criteria.** No qualifying free, authorized, exact-scoring-compatible source exists. |
| H15 | Rest-of-season projections | **Workflow · Planned if ESPN supplies them.** Must identify horizon and scoring; no external ensemble is planned. |
| H16 | Weekly top fantasy scorers | **Retired · Reject product integration.** Recent actuals and ordinary league/player views are sufficient. |
| H17 | Largest projection overperformers and underperformers | **Retired · Reject.** This is precisely the unsupported bias signal the authority contract is intended to prevent. |
| H18 | Official weekly awards | **Retired · Reject.** No identified decision value. |

### Minimal projection presentation

The initial ambient player record should contain:

```text
current league-applied ESPN projection
previous 3–4 actual fantasy-point results
nullable last-observed numerical-value-change time
current or latest-cached indicator when a refresh fails
```

No local history is required to start. The nullable change time is omitted
until the system actually observes a different value. It must not be labeled
as ESPN's update time or treated as proof that a particular event was
incorporated.

## I. NFL games, schedules, and environment

Maintain one canonical game record. Player views may reference it, but must not
repeat venue, kickoff, opponent, or state as separately sourced facts.
Environmental and matchup variables are not planned integrations because the
agent is not building or adjusting the ESPN forecast.

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| I01 | Kickoff, home/away, venue, and surface | **Narrowed canonical game fact · Initial.** Keep teams, kickoff, home/away, and official game state. Include venue only when needed to distinguish or communicate a relocation. Surface has no approved use. |
| I02 | Dome, roof, and outdoor status | **Retired · Reject product integration.** It would be used only to reinterpret a projection. |
| I03 | Weather forecast and observation time | **Retired · Reject product integration.** Routine or severe forecasts must not become an unofficial projection adjustment. An official postponement, cancellation, or relocation is handled by I08. |
| I04 | Travel, time-zone shift, altitude, and international games | **Retired · Reject product integration.** ESPN is authoritative for their performance effect. |
| I05 | Rest days and short-week or post-bye status | **Retired · Reject product integration.** Same. |
| I06 | Point spread, game total, and implied team totals | **Retired · Reject product integration.** These would form a competing forecast. |
| I07 | Line and total movement | **Retired · Reject product integration.** Same, with additional sourcing and double-counting risk. |
| I08 | Postponement, cancellation, relocation, or rescheduling | **Ambient canonical state plus bounded event · Initial.** Hard schedule changes can invalidate a projection or lock assumption. Store the current state once; retain the recent event to communicate when it changed. |
| I09 | Completed game results | **Merged into canonical game state, C02, and H01 · Initial.** Do not emit a separate results dataset. Current fantasy matchup state and recent player actuals select what their workflows need. |
| I10 | Remaining NFL schedule | **Supporting canonical game data · Initial.** Keep future games needed for next opponent, kickoff, bye, and lock facts. Do not preload a separate full schedule or past-game history. |
| I11 | Past NFL strength of schedule | **Retired · Reject product integration.** Do not confuse this with retained fantasy-league SOS under C09. |
| I12 | Remaining NFL strength of schedule | **Retired · Reject product integration.** It is a player-performance input already synthesized by ESPN. |
| I13 | Fantasy-playoff NFL strength of schedule | **Retired · Reject product integration.** Same. |
| I14 | Position-specific matchup difficulty | **Retired · Reject product integration.** Same. |
| I15 | Home/away and dome/outdoor distribution | **Retired · Reject product integration.** No independent use. |
| I16 | Referee tendencies | **Retired · Reject product integration.** No demonstrated independent use. |

## J. Fantasy market information

This category is retired. Public ownership, start rates, rankings, advice,
props, and market movement do not produce a legal action the agent cannot
derive from this league's actual availability and authoritative ESPN
projection. Adding them would also introduce scoring mismatches, popularity
bias, licensing work, and competing forecasts. This league's own transactions
remain under C17 and are not public-market data.

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| J01 | ESPN ownership percentage | **Retired · Reject product integration.** |
| J02 | ESPN start percentage | **Retired · Reject product integration.** |
| J03 | Public adds and drops over time | **Retired · Reject product integration.** |
| J04 | ADP and preseason ranking | **Retired · Reject product integration.** |
| J05 | Current weekly expert consensus ranking | **Retired · Reject product integration.** |
| J06 | Rest-of-season expert ranking | **Retired · Reject product integration.** |
| J07 | Dynasty or keeper rankings | **Retired · Reject product integration.** A future dynasty product would require a separate source and scoring review. |
| J08 | Named-source trade-value charts | **Retired · Reject product integration.** |
| J09 | Sportsbook player props | **Retired · Reject product integration.** |
| J10 | Projection, ranking, ownership, and prop movement | **Retired · Reject product integration.** |
| J11 | Public market versus this league's availability | **Retired · Reject product integration.** Use actual league availability and ESPN values directly. |
| J12 | Public waiver or FAAB recommendations | **Retired · Reject product integration.** |

## K. News and event tape

The product needs a bounded factual event tape, not parallel news datasets.
An event updates the canonical player, roster, availability, or game record;
the recent event remains only when its timing helps assess projection lag or
explain the changed state. Store structured facts and attribution rather than
LLM-generated summaries.

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| K01 | NFL and team transactions | **Ambient bounded events · Planned, material only.** Optional ESPN general data may supply dated descriptions for trades, releases, signings, reserve-list moves, and promotions. This is not a complete typed official ledger. |
| K02 | Official weekly injury reports | **Ambient bounded events · Planned.** NFL.com's latest published weekly table supplies practice and game-designation changes; it is not a daily report history. |
| K03 | Starting-quarterback announcements | **Merged into K04.** A quarterback change is one kind of material depth/status change, not a separate feed. |
| K04 | Material listed-depth or starter-status changes | **Ambient bounded events · Planned enrichment.** Correct descriptive role knowledge and identify a possible mismatch or projection lag; do not treat ESPN depth order as independent authority or translate it into points. |
| K05 | Practice observations from identified beat reporters | **Retired · Reject dedicated integration.** NFL.com's latest official weekly report supplies the retained practice fact without adding a lower-authority observation feed or implying daily progression. |
| K06 | Coach and player press-conference statements | **Merged into K12.** Retain only a material, concise, attributed availability fact; do not create a press-conference corpus. |
| K07 | Suspensions and discipline | **Ambient bounded events · Initial.** Can make a projection unusable. |
| K08 | Contract disputes and holdouts | **Merged into F13/K12.** Keep a current unavailability state and its material attributed event, not a separate dispute dataset. |
| K09 | Trades, releases, signings, and practice-squad promotions | **Merged into K01.** These are official transactions, not a second event category. |
| K10 | Official game-status announcements | **Ambient bounded events · Initial.** Retain postponement, cancellation, relocation, and rescheduling facts; omit weather forecasts. |
| K11 | Stat corrections | **Conditional ambient · Planned.** Include only when league results or standings are affected. |
| K12 | Rolling material fact/headline events | **Conditional ambient bounded list · Planned.** Keep only events with a concrete current availability, roster, depth, or game-state use. Include exact headline or concise source-supplied fact, publisher, publication time, subjects, and link. |
| K13 | Source-supplied factual excerpt | **Merged into K12 when material.** No separate excerpt retrieval feature. |
| K14 | Full article bodies | **Retired · Reject product integration.** Noisy, duplicative, and licensing-sensitive. |
| K15 | Unverified social-media rumors | **Retired · Reject product integration.** Never treat as fact. |
| K16 | Credible attributed trade rumors | **Retired · Reject product integration.** A reported possibility is not a current roster or availability fact. |

## L. Roster construction and relationships

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| L01 | Bye-week clustering | **Merged into C25.** It is one output of the canonical roster availability/bye-exposure calculation, not a separate block. |
| L02 | Exposure to the same NFL offense | **Retired as a derived field.** The canonical team relationships make this obvious when a workflow truly needs it; no duplicate calculation is justified. |
| L03 | Quarterback-receiver stacks | **Retired as a derived field.** This is an obvious relationship, not a separate dataset or calculation. |
| L04 | Negative correlations | **Retired · Reject product integration.** A dependable calculation would require a distribution/correlation model that is not currently planned. |
| L05 | Running-back handcuff coverage | **Conditional ambient deterministic alert · Planned.** Calculate covered/uncovered contingency from roster ownership and E15; do not repeat the underlying backup graph. |
| L06 | Multiple questionable starters at one position | **Merged into C25.** It is another output of the same deterministic exposure calculation. |
| L07 | Late-swap flexibility | **Workflow automatic · Planned.** High value near locks; alternatives may be too large for permanent context. |
| L08 | Low-upside bench occupation | **Retired · Reject product integration.** “Upside” would require an unsupported independent forecast. |
| L09 | Playoff-schedule concentration | **Retired · Reject product integration.** Judging the quality of NFL matchups would recreate projection work. |
| L10 | Age and injury concentration | **Merged into C25 where applicable.** Retain only the deterministic current availability/bye exposure calculation. Age concentration has no approved use. |
| L11 | Replacement value available on waivers | **Workflow automatic · Planned.** Derive using ESPN forecasts and legal availability, not agent-created ratings. |
| L12 | Roster surplus and positional weakness | **Workflow automatic · Planned.** Useful for waivers/trades with a visible method. |
| L13 | Legal alternative lineups and contingency paths | **Workflow automatic · Initial foundation, planned automation.** The initial system must be able to enumerate legal alternatives for an audit; automatic late-availability contingency generation may follow later. |

## M. Kicker and defense context

ESPN remains the authoritative weekly forecast for kickers and D/ST. Detailed
kicker and defense inputs therefore have no planned integration. Relevant
official player availability or game-state events already use the canonical
E/F/I/K records.

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| M01 | Kicker accuracy by distance | **Retired · Reject product integration.** |
| M02 | Kicker attempts and team red-zone touchdown rate | **Retired · Reject product integration.** |
| M03 | Kicker weather, venue, implied total, and coach aggressiveness | **Retired · Reject product integration.** |
| M04 | Defense sacks, pressure, takeaways, touchdowns, and points allowed | **Retired · Reject product integration.** |
| M05 | Opposing quarterback and offensive-line injuries | **Retired as a dedicated D/ST input.** Canonical availability events remain available for their direct purposes but must not be duplicated or used to re-project D/ST. |
| M06 | Opponent turnover, sack, pace, pass volume, and implied total | **Retired · Reject product integration.** |

## N. Structured knowledge and memory

This remains separate from transcript memory, the repository baseline, and
the replaceable live reference. Its schema and relationship to open
agent-managed memory require a dedicated design session. A working name is
**directive or observational installation memory** under ADR 0027.

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| N01 | Owner's durable preferences and strategy | **Structured memory · Initial.** Explicit owner-specific preferences and strategy overrides remain outside Git. |
| N02 | Protected players and hard constraints | **Rejected.** A constraint of this kind restricts the search space at unbounded and unobservable cost, because the move it blocks is never surfaced for review. Removed from the plan entirely rather than deferred. |
| N03 | Manager negotiation tendencies | **Structured memory · Planned.** Structured, sourced observations for trade workflows. |
| N04 | Manager behavioral patterns backed by history | **Derived in the relevant workflow · Planned.** Compute measurable patterns from C17/C19 rather than storing a duplicate notebook assertion. Only a user-confirmed interpretation may become N03. |
| N05 | Manager fandom or known player preferences | **Conditional observational memory · Planned.** Retain only when explicitly supplied or confirmed and useful to negotiation; never infer it from a small transaction sample. Observations are weighed, not obeyed. |
| N06 | League norms | **Split without duplication · Planned.** Compute measurable norms from league history inside the relevant workflow. Store only explicit commissioner conventions or user-confirmed social norms, as directives where compliance is intended. Never restate a setting ESPN enforces. |
| N07 | Player scouting narratives | **Retired · Reject product integration.** They create an unstructured competing player assessment. |
| N08 | Agent-generated hypotheses | **Retired from the initial notebook design · Reject.** An open-ended hypothesis store adds provenance, contradiction, expiry, and self-reinforcement complexity without an approved consumer. |
| N09 | User corrections | **Structured memory · Initial.** High priority until superseded by authoritative current facts. |
| N10 | Negotiation history and prior conversations | **Structured memory · Planned.** Structured records rather than transcript dependence. |
| N11 | Decisions and lessons learned | **Retired · Reject.** Risks hindsight overfitting and self-reinforcing errors; retain auditable action history as operations data, not generalized model lessons. |
| N12 | Explicitly rejected recurring ideas | **Structured memory · Planned.** Prevents repeated unwanted proposals. |

Required separation:

- Hard current facts remain in the replaceable live reference.
- Deterministic metrics are regenerated when practical.
- Only approved, typed subjective observations such as negotiation tendencies
  live in structured memory.
- Generic memory and compaction do not absorb or rewrite live data.
- Structured-memory writes require the field-level provenance, contradiction,
  review, confirmation, and expiry rules selected in the dedicated memory
  design.

## O. Rejected and out-of-scope candidates

| ID | Candidate | Revised disposition and rationale |
|---|---|---|
| O01 | Revenge-game narratives | **Retired · Reject product integration.** Unsupported narrative and direct re-projection risk. |
| O02 | Generic television power rankings | **Retired · Reject product integration.** Little decision value. |
| O03 | Tiny-sample splits | **Retired · Reject product integration.** No approved workflow needs them. |
| O04 | Full defensive-player records | **Retired for the current non-IDP format, with a narrow inactive exception.** Do not maintain complete defensive player profiles. Retain and compactly render provider-native current official inactive rows for D/ST awareness; they do not authorize a numerical projection adjustment. An IDP league remains a product-scope change. |
| O05 | Completely inactive deep reserves | **Excluded as full player profiles, with a narrow inactive exception.** The current official publication may name them in its compact game/team block and source snapshot; this does not bring their complete player record into ambient context. |
| O06 | Old historical facts with no current relevance | **Retired · Reject product integration.** |
| O07 | Full articles and long-form commentary | **Retired · Reject product integration.** |
| O08 | Unsupported rumor aggregation | **Retired · Reject product integration.** |

## Resulting default inclusion shape

The projection-authority decision produces a much smaller and more disciplined
ambient reference.

### Always or broadly present

- current time, scoring period, games, deadlines, locks, and source problems;
- applicable league rules and configuration;
- canonical fantasy rosters, ownership/slot assignments, matchup state, and
  current ESPN projections;
- current player identity, NFL team, roster status, eligibility, opponent,
  kickoff, and bye;
- current official availability designations and material non-injury
  unavailability;
- previous three or four actual fantasy-point results;
- canonical future games needed for opponent, kickoff, bye, and lock state;
- current-season fantasy-team scores plus the agreed deterministic team and
  fantasy-schedule-strength summaries; and
- bounded material transactions, injuries, depth changes, and game-status
  events.

### Automatically added by workflow

- waiver pool, FAAB, scarcity, and replacement value;
- trade history, roster surpluses, positional weaknesses, manager tendencies,
  and keeper assets;
- late-swap alternatives and contingency paths;
- playoff probabilities or manager-performance calculations when their
  explicit workflows are invoked; and
- ESPN rest-of-season projections if ESPN exposes a usable league-applied
  value.

### Excluded under the current direction

- external projection ensembles without a qualifying free source;
- rankings as a substitute for exact-scoring projections;
- agent-created numerical player projections;
- usage, efficiency, matchup, weather, betting, public-market, kicker, and
  D/ST analysis feeds;
- historical player or team projections and projection-error analysis;
- open-ended agent hypotheses or player scouting narratives;
- long-form articles and rumor feeds;
- generic power rankings, awards, revenge narratives, unsupported rumors, and
  tiny-sample ambient splits; and
- any use of football context that silently adds to or subtracts from ESPN's
  projected points.

## Remaining discussion order

1. Define exact availability and roster-status semantics and source authority.
2. Review the retained canonical league/player/game record for exact fields,
   size, and sourcing feasibility.
3. Review waiver, trade, keeper, and deterministic calculation workflows.
4. Set event-tape materiality and bounded-retention rules.
5. Complete the dedicated structured/open installation-memory design.
