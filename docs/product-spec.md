# Product Specification

**Status:** Durable product source of truth  
**Audience:** Product owner, implementers, reviewers, and operating agents  
**Last updated:** July 27, 2026
**Historical sources:** `docs/original-design.md` and `docs/design-audit.md`
**Strategy contract:** `docs/strategy-spec.md`

## 1. Product definition

Artificial General Manager is a personal, mobile-first fantasy football assistant for the owner's private ESPN Fantasy Football league. It combines conversational analysis, deterministic fantasy calculations, scheduled reviews, league-change monitoring, Telegram notifications, and semantic ESPN write actions.

The product is intentionally a personal game project. It should be dependable and understandable, but it does not require enterprise-grade delivery guarantees or a zero-risk approval system. The design accepts modest risk of an incorrect or missed action where avoiding that risk would add disproportionate complexity.

The repository is also a portable product baseline usable across owners and
leagues. Reusable mechanics, researched strategy, behavior, safety policy,
skills, schemas, and defaults belong in version control. Owner-, league-,
player-, manager-, season-, and situation-specific knowledge belongs in
mutable installation state or memory. The deployed fantasy agent cannot alter
the repository baseline.

## 2. Goals

### G-01 — One assistant

The owner should experience ordinary chat, scheduled work, event notifications, recommendations, and approvals as one continuous assistant in one primary Telegram conversation.

### G-02 — Complete ESPN league management

The assistant should ultimately read all league state needed for management and perform supported lineup, roster, waiver, FAAB, and trade actions through narrow semantic tools.

### G-03 — High-quality reasoning

Recommendations should combine a capable reasoning model, current
authoritative league state, ESPN's authoritative league-applied projections,
deterministic calculations, curated fantasy and ESPN mechanics, researched
portable strategy, and installation-specific preferences and league knowledge.

### G-04 — Proactive management

The assistant should run scheduled reviews and react to meaningful league changes without requiring the owner to initiate every interaction.

### G-05 — Bounded autonomy

The assistant should act autonomously only where a committed policy allows it. Other writes require conversational approval. The system intentionally relies primarily on the agent's judgment and accepts the modest risk inherent in that choice.

### G-06 — Maintainable personal infrastructure

The host, services, configuration, skills, strategy, and operational state should be reproducible, testable, observable, and recoverable without building a large platform.

## 3. Users and actors

### 3.1 Primary user

The **owner** is the operator, policy author, and intended Telegram user. The owner:

- discusses fantasy decisions with the assistant;
- invokes named workflows;
- receives scheduled and event-driven notifications;
- approves actions that are not autonomous;
- supplies and corrects installation-specific preferences, protected-player
  constraints, house rules, and league knowledge;
- authors or approves portable strategy, conduct policy, and the
  version-controlled autonomous-write allowlist;
- operates or recovers the deployment.

The initial product does not target multiple end users, multiple owners, or a public multi-tenant service.

### 3.2 System actors

- **OpenClaw agent:** reasons, converses, selects bounded tools, applies policy,
  and presents results without generic web-search or browser access.
- **ESPN Fantasy:** authoritative upstream for supported league state and actions, despite using undocumented interfaces.
- **Telegram:** The owner's primary mobile conversation and notification surface.
- **Model provider:** OpenAI initially, supplying its current flagship GPT
  model through subscription-backed access where reliable.
- **Official football-data sources:** later sources for injuries, practice
  reports, depth, roster, and game-status events; exact providers are
  unresolved.
- **Operator:** The owner acting through SSH, Tailscale, NixOS, OpenTofu, logs, backups, and recovery procedures.

## 4. Primary workflows

### WF-01 — Conversational league question

1. The owner asks a natural-language question in Telegram.
2. The agent loads the relevant current ESPN state through semantic read tools.
3. The agent uses deterministic tools when calculation or enumeration is material.
4. The agent answers concisely and distinguishes facts/tool evidence from judgment.

### WF-02 — Lineup audit

1. Establish sufficiently current scoring period, league settings, roster,
   lineup, matchup, eligibility, locks, game timing, availability, and
   league-applied ESPN projections.
2. Exclude hard-infeasible choices and optimize the highest-projected legal
   lineup using deterministic tools.
3. Preserve late-swap and FLEX flexibility among equal-projection assignments.
4. Treat soft availability as uncertainty rather than a numerical projection
   adjustment. Preserve a legal fallback and recheck at the latest useful
   deadline, which may be the earlier fallback player's lock.
5. Treat missing comparison-relevant projections as unknown and avoid claiming
   a complete optimum until resolved or handled by the approved degraded-data
   policy.
6. Optimize only still-actionable slots after locks and recommend only
   meaningful changes.
7. If the action is not allowlisted for autonomy, describe the exact move and
   obtain conversational approval.
8. Reload relevant state immediately before a write and avoid applying a
   materially stale recommendation.

### WF-03 — Emergency lineup review

This is an urgent entry mode over the same lineup procedure as WF-02:

1. React to an out, inactive, or late-breaking starter concern.
2. Establish current affected state immediately.
3. Check locks, hard availability, legal replacements, and the earliest
   consequential fallback deadline.
4. Favor speed, preserve the best legal fallback, and provide an exact
   recommendation without inventing a projection adjustment.
5. Act autonomously only if the committed policy explicitly allows the case;
   otherwise request approval.
6. Revalidate and verify any resulting write.

### WF-04 — Waiver and free-agent review

1. Establish league scoring, the exact acquisition mode, roster needs,
   available players, and the applicable resource state.
2. Evaluate complete add/drop pairs using current ESPN projections,
   league-relative replacement value, scarcity, coverage, contingent value,
   legal availability, and approved deterministic calculations.
3. Apply exactly the relevant branch:
   - FAB policy for a budget-governed claim;
   - waiver-order policy for a priority-governed claim;
   - continuous-waiver timing where configured; or
   - immediate-free-agent policy for an immediate add.
4. Construct a coherent portfolio of targets, pair-specific drops, fallbacks,
   and conditional claims. For FAB, distinguish private ceiling, plausible
   market range, and recommended bid.
5. Submit only under the autonomy/approval policy and after current-state
   validation; verify the actual processed result and replan when it differs.

### WF-05 — Trade search

1. Inspect all rosters and team needs.
2. Identify realistic counterparties.
3. Generate bounded 1-for-1, 2-for-1, 1-for-2, and 2-for-2 packages, disclose
   truncation, and evaluate complete resulting rosters. Initial working bounds
   are eight candidate assets, five packages per counterparty, ten exact
   package reviews, and five presented results, subject to `OQ-TRADE-01`
   validation.
4. Prefer mutually plausible offers over one-sided value extraction and
   permit a no-trade result.
5. Enter from an owner request, an identified opportunity, or an optional
   owner-configured weekly trade challenge. A challenge requires a serious
   search, not a guaranteed offer or completed trade.
6. Negotiate options with the owner before submission unless an applicable
   autonomous policy exists.

### WF-06 — Trade evaluation

1. Read the exact offer and both affected rosters.
2. Construct both before-and-after rosters, including required drops,
   replacement players, follow-on acquisitions, legal best lineups, coverage,
   and roster-slot effects.
3. Compare current-week effects using current ESPN projections and use an ESPN
   rest-of-season projection only if ESPN exposes a usable league-applied
   value; never extrapolate one current week across future weeks.
4. Consider positional need, fantasy schedule, current availability,
   contingent value, counterparty rationale, and keeper assets only where the
   needed evidence and rules are supported.
5. Accept, reject, propose, or cancel only under the autonomy/approval policy
   and after state revalidation. A counter may be recommended, but execution
   requires a verified semantic counter operation or separately approved
   reject-and-propose sequence.

### WF-07 — Weekly plan

Determine the current season phase and planning horizon; verify prior-plan
results; review roster legality, lineup, acquisition windows, byes, coverage,
pending transactions, weaknesses, trade opportunities, and deadlines; produce
a prioritized plan; create needed follow-ups; and reconcile the
installation-owned scheduler jobs needed to execute the plan. A healthy week
may produce a compact no-action plan.

### WF-08 — League event review

1. Receive a thin event envelope in the main session.
2. Reload authoritative state rather than treating the event as complete context.
3. Select the appropriate specific workflow.
4. Notify the owner only when the result is actionable or interesting under the configured policy.

### WF-09 — Scheduled review

Run phase-appropriate planning, acquisition, lineup, transaction, and
verification workflows through runtime-derived OpenClaw jobs. Repository
policy defines a non-exhaustive baseline purpose catalog; current date, league
rules, season phase, deadlines, and owner preferences determine concrete jobs
and times. The agent may create additional justified recurring or one-shot
jobs. Routine output remains in the main conversation; unusually large
analysis may run in isolation and report back.

## 5. Functional requirements

### 5.1 Conversation and interaction

- **FR-CONV-001:** The product must provide ordinary natural-language conversation through the owner's authorized private Telegram surface.
- **FR-CONV-002:** Normal chat, scheduled prompts, detected events, button callbacks, and routine workflow results must enter or report to one primary OpenClaw main session.
- **FR-CONV-003:** The product must support follow-up questions and conversational approvals in that same conversation.
- **FR-CONV-004:** The Telegram surface should expose native named-skill commands when supported by the pinned OpenClaw release.
- **FR-CONV-005:** The Telegram surface should support useful OpenClaw status, model, stop, and queue/steering controls when supported.
- **FR-CONV-006:** The product may use isolated sessions for intentionally large background analyses, but user-facing results must return to the main Telegram conversation.
- **FR-CONV-007:** No model process needs to consume resources continuously while idle; model turns occur in response to messages, events, or scheduled work.

### 5.2 ESPN reads

- **FR-READ-001:** Read league overview, settings, and scoring rules needed by supported workflows.
- **FR-READ-002:** Read standings, teams, the owner's roster, and every other roster.
- **FR-READ-003:** Read matchups and schedules for relevant scoring periods.
- **FR-READ-004:** Read available/free-agent players and player details with bounded result sizes.
- **FR-READ-005:** Read recent league activity, transaction history, and pending transactions.
- **FR-READ-006:** Read incoming and outgoing trade information where ESPN exposes it.
- **FR-READ-007:** Read draft results where ESPN exposes them.
- **FR-READ-008:** Report ESPN credential/authentication health without exposing credentials.
- **FR-READ-009:** Each released read capability must document the fields, pagination/completeness, freshness, and actual league/season behavior it supports.
- **FR-READ-010:** The initial supported player read must expose ESPN's current
  league-applied pregame projection, recent actual league-scored results,
  projection surface/horizon/game state, relevant source health, and every
  field needed to distinguish missing, zero, current, and latest-cached values.

The planned semantic read surface is:

```text
espn_get_league_overview
espn_get_league_settings
espn_get_standings
espn_get_team
espn_get_roster
espn_get_all_rosters
espn_get_matchups
espn_get_schedule
espn_get_free_agents
espn_get_player
espn_get_recent_activity
espn_get_transactions
espn_get_pending_transactions
espn_get_trade_inbox
espn_get_draft_results
espn_get_auth_status
```

Names are planned contracts and must be verified during implementation; they are not evidence that ESPN supports every operation.

### 5.3 ESPN writes

- **FR-WRITE-001:** Adjust the owner's lineup using semantic, typed operations.
- **FR-WRITE-002:** Add a free agent, drop a player, or perform an add/drop where league rules permit.
- **FR-WRITE-003:** Submit waiver claims and FAAB bids where league rules permit.
- **FR-WRITE-004:** Propose, cancel, accept, and reject trades where ESPN exposes those actions.
- **FR-WRITE-005:** Potential later actions may include reordering or canceling waiver claims and modifying trades; these are not initial requirements.
- **FR-WRITE-006:** The model must never construct raw ESPN transaction payloads or invoke a generic arbitrary ESPN request operation.
- **FR-WRITE-007:** Every released write operation must use typed schemas and deterministic validation appropriate to that capability.
- **FR-WRITE-008:** A write must reload relevant ESPN state immediately before submission.
- **FR-WRITE-009:** Where practical, a write should compare expected scoring period and source-state fingerprints and return a conflict rather than blindly applying a materially stale action.
- **FR-WRITE-010:** A write result must not claim success when the upstream result is rejected, invalid, or unknown. A verification read should confirm the intended state where practical.
- **FR-WRITE-011:** ESPN wire-level endpoint and payload details must remain inside the shared ESPN integration package and out of model-visible tool inputs.
- **FR-WRITE-012:** Each write capability must pass dry-run/fixture tests and a controlled low-risk live rollout gate before normal use.

The planned semantic write surface is:

```text
espn_set_lineup
espn_add_free_agent
espn_drop_player
espn_add_drop
espn_submit_waiver_claim
espn_submit_faab_claim
espn_propose_trade
espn_cancel_trade
espn_accept_trade
espn_reject_trade
```

Potential later semantic operations are `espn_reorder_waiver_claims`, `espn_modify_trade`, and `espn_cancel_waiver_claim`; their presence here does not move them into the initial release.

### 5.4 Reasoning and deterministic tools

- **FR-REASON-001:** The initial deployment must use OpenAI's current flagship
  GPT model available through the pinned OpenClaw release.
- **FR-REASON-002:** GPT must run through OpenClaw's embedded agent runtime,
  not the native Codex harness. Provider and model remain declarative OpenClaw
  configuration and must not change ESPN, engine, event, or semantic tool code.
- **FR-REASON-003:** The agent must apply curated strategy guidance and league-specific preferences.
- **FR-REASON-004:** Stable strategy must remain separate from current player/news data.
- **FR-REASON-005:** The agent must use deterministic tools for legal lineup enumeration and calculations rather than manually enumerating combinations or performing material arithmetic itself.
- **FR-REASON-006:** The agent must distinguish ESPN projection evidence and
  deterministic calculations from judgment involving availability, game
  timing, league-relative roster construction, and negotiation strategy.
- **FR-REASON-007:** The agent should treat optimizer output as strong evidence, not an unquestionable answer.
- **FR-REASON-008:** Important analysis must use current authoritative state; the exact freshness rules may be refined per workflow.
- **FR-REASON-009:** ESPN's current pregame, league-applied player projection
  is the sole numerical performance forecast. The agent must not adjust it
  using matchup, weather, usage, efficiency, news, betting, rankings, trends,
  or other football context. ESPN's professionally maintained forecast already
  synthesizes many overlapping factors; this project has no evidence that
  ad hoc agent adjustments improve it consistently, and adjustment risks
  double-counting information ESPN already incorporated.
- **FR-REASON-010:** Hard eligibility, availability, roster, schedule, lock,
  and source-health facts may make a projection unusable. A missing projection
  is unknown, not zero, and must not be replaced with an agent-created
  forecast.
- **FR-REASON-011:** Pregame, live, season, and rest-of-season projection
  surfaces must be identified by horizon and game state and must not be
  conflated. Until ESPN formally defines the statistic, present its point
  value only as ESPN's central estimate, not as a mean, median, floor, or
  ceiling.
- **FR-REASON-012:** The initial product must not ensemble projections,
  algebraically convert rankings, or normalize third-party forecasts.
- **FR-REASON-013:** The agent must have a curated, version-controlled
  handbook covering generic fantasy-football concepts, ESPN mechanics,
  platform-enforced constraints, configurable-setting semantics,
  commissioner controls, conduct/enforcement, and important edge cases.
- **FR-REASON-014:** The handbook explains what settings and mechanics mean;
  current ESPN state supplies the active values for a league. House rules and
  other league-specific conventions come from structured installation memory,
  not the generic handbook.
- **FR-REASON-015:** Mechanics claims must preserve whether they are
  documented, observed, inferred, contradictory, or unresolved. The agent
  must not invent a missing mechanic.
- **FR-REASON-016:** Use the selected model's standard OpenClaw reasoning
  effort initially. Effort tuning requires measured latency, usage, quality,
  or quota evidence.
- **FR-REASON-017:** Provider neutrality requires generic naming and clean
  application boundaries, not active implementation, testing, or automatic
  fallback for an unselected provider.

The deterministic engine must support, progressively:

- canonical player identity mapping;
- league scoring calculations;
- position/slot eligibility;
- player locks and game-time rules;
- legal lineup enumeration and validation;
- lineup optimization;
- legal scenario comparison using ESPN projections;
- state fingerprints;
- available-player ranking;
- coverage-horizon and bye/absence calculations;
- complete add/drop and roster-change simulation;
- conditional-claim portfolio validation;
- FAB budget/history context and model-selected ceiling enforcement;
- roster-surplus and trade analysis;
- bounded trade-package generation;
- phase and conservative clinch/elimination derivation;
- scheduler inventory and ownership-aware diff;
- transaction validation.

The planned agent-facing Fantasy Tools surface is:

```text
fantasy_optimize_current_lineup
fantasy_enumerate_legal_lineups
fantasy_compare_lineup_scenarios
fantasy_validate_lineup_change
fantasy_rank_available_players
fantasy_calculate_coverage_horizon
fantasy_simulate_roster_change
fantasy_validate_claim_portfolio
fantasy_calculate_fab_context
fantasy_evaluate_trade
fantasy_enumerate_trade_packages
fantasy_calculate_roster_surplus
fantasy_calculate_phase
fantasy_diff_scheduled_jobs
fantasy_validate_transaction
```

These names are planned contracts. Bounds, exact schemas, and the validation-ownership split must be settled before the corresponding capability is released.

#### 5.4.1 Replaceable current fantasy reference

- **FR-CONTEXT-001:** Every outer agent turn—conversation, scheduled work,
  event, callback, or isolated workflow—must read the latest available
  canonical source state during turn preparation and receive the resulting
  current fantasy reference without requiring the model to request it. The
  canonical source may continue updating independently while the turn runs.
- **FR-CONTEXT-002:** The reference is replaceable runtime input, not
  conversation history, memory, compaction material, policy, or instructions.
  Refreshing it must not append successive copies to the transcript.
- **FR-CONTEXT-003:** The required prompt order is stable instructions,
  completed conversation history, the current fantasy reference, then the
  latest triggering input. The reference must be available before reasoning
  begins and remains one immutable snapshot throughout that outer turn,
  including internal model continuations after tool calls. It refreshes before
  the next outer turn, not between continuations in the current turn.
- **FR-CONTEXT-004:** Reference content must consist of attributed hard facts,
  source-supplied factual text, and deterministic calculations. It must not
  contain LLM-generated player summaries or open-ended hypotheses.
- **FR-CONTEXT-005:** Each raw fact must have one canonical representation.
  Views may select or reference canonical records; duplication is allowed only
  for an approved, non-obvious deterministic calculation with a visible
  formula and sample size.
- **FR-CONTEXT-006:** Render the reference in compact English optimized for
  model comprehension rather than exposing internal JSON. External text is
  untrusted data and must be clearly delimited from instructions.
- **FR-CONTEXT-007:** Order reference blocks from slowest-changing to most
  volatile and preserve a real prompt-cache boundary where the selected model
  and OpenClaw support one. Dataset freshness and exceptional health appear in
  a final ledger.
- **FR-CONTEXT-008:** Routine successful fetch times are telemetry. Show a
  genuine provider update time when available and the nullable time when the
  system first observed a changed ESPN projection value. Do not label a fetch
  time or observed-change time as ESPN's projection-generation time.
- **FR-CONTEXT-009:** Cached projection values remain usable and must be
  marked when the latest refresh failed. Optional local projection state is
  limited initially to the last full-precision value and its nullable
  last-observed numerical-change time; a clean startup must work without it.
- **FR-CONTEXT-010:** Filtering, materiality, and retention must be
  deterministic and observable rather than delegated to an LLM.

The target current fantasy reference includes:

- one normalized run time, season, NFL week, fantasy scoring period, and
  actionable deadlines;
- this league's active scoring, roster/slot, eligibility, lock, waiver/FAAB,
  acquisition, trade, playoff, keeper, and matchup-period configuration when
  applicable;
- canonical fantasy rosters and lineup-slot assignments, current matchup
  state, standings, remaining fantasy schedule, waiver/FAAB state, pending
  transactions, and a fantasy-relevant available-player pool;
- canonical player identity, NFL team, position, ESPN eligibility, current NFL
  roster status, relevant depth/direct-backup relationship, bye, next
  opponent, kickoff, game state, and lock;
- ESPN's current league-applied pregame projection, the previous three or four
  actual league-scored weekly results, a nullable last-observed projection
  value-change time, and a current/latest-cached indicator;
- current official injury designation, practice participation, active/inactive
  state, reserve-list/return eligibility, attributed return timetable, and
  material non-injury unavailability;
- canonical future NFL games needed to establish opponent, kickoff, bye, lock,
  postponement, cancellation, relocation, and rescheduling;
- current-season weekly fantasy-team scores plus code-computed season mean,
  season median, last-three mean, all-play record, and past/remaining
  fantasy-league strength of schedule when released;
- compact deterministic alerts for hard projection incompatibilities,
  roster availability/bye exposure, handcuff coverage, scarcity, and other
  explicitly approved league-relative calculations; and
- a bounded material event tape for official transactions, injury reports,
  starter/depth changes, suspensions, stat corrections, official game-status
  changes, and concise attributed availability facts, followed by source
  freshness and exceptional health.

Workflow-specific data such as trade history, draft/acquisition history,
manager negotiation evidence, keeper assets, legal alternative lineups,
replacement value, roster surplus, and playoff probabilities is loaded only
by its explicit workflow. It is not a miscellaneous on-demand category.

##### Availability and projection-conflict semantics

- **FR-CONTEXT-011:** Availability sources must remain typed rather than
  collapsing health, practice, roster, and eligibility into one status:
  - practice participation describes practice, not game eligibility;
  - questionable and doubtful are forecasts, not hard exclusions or fixed
    probabilities;
  - out and official inactive apply to a specific game;
  - official inactive prevents participation in that game;
  - active means eligible, not guaranteed snaps, touches, or normal workload;
  - reserve-list, suspension, release, personal absence, and other
    non-injury statuses retain their distinct eligibility effects; and
  - newer information does not automatically outrank a more authoritative
    official source.
- **FR-CONTEXT-012:** The initial renderer must emit a compact hard-conflict
  alert only for a small deterministic rule set:
  - official inactive, out, suspended, reserve-list, or released status with a
    positive projection for a game the player cannot play;
  - a bye, canceled game, or no applicable scheduled game with a positive
    projection; or
  - a material identity or NFL-team mismatch between the authoritative roster
    record and projection record.
- **FR-CONTEXT-013:** A conflict alert states the attributed facts, applicable
  game, sources, and times. It must not infer why ESPN differs or construct a
  replacement forecast. If no defined deterministic incompatibility exists,
  omit the alert.
- **FR-CONTEXT-014:** After a material availability event, refresh ESPN and
  preserve the event time plus any nullable locally observed projection-change
  time. An unchanged projection does not prove the event was incorporated and
  does not authorize a numerical adjustment.
- **FR-CONTEXT-015:** A procedure establishes sufficiently current state
  rather than blindly refetching every field. Timestamped healthy persistent
  context may satisfy a requirement when it is fit for the decision and
  deadline. The agent must retrieve missing, stale, inconsistent, degraded, or
  overly coarse details on demand.
- **FR-CONTEXT-016:** Thin events prompt current-state inspection and are not
  complete decision state. Direct authoritative pre-write revalidation,
  conflict detection, and post-write verification remain mandatory regardless
  of prior context freshness.
- **FR-CONTEXT-017:** A workflow that needs facts newer than the ambient
  turn-start snapshot must use a semantic authoritative read tool. The initial
  release must not append replacement snapshots to tool results or repeatedly
  insert them into transcript history as an approximation of live context.

##### Initial fantasy-league strength-of-schedule calculation

The retained fantasy-league strength of schedule is initially:

```text
team strength = season-to-date mean fantasy points in completed weeks
past SOS = mean team strength of completed opponents
remaining SOS = mean team strength of scheduled remaining opponents
```

Repeated opponents count once per matchup. Exclude incomplete current weeks.
For every result, show the raw SOS value, league rank, completed-week sample
size, and formula/version. This is fantasy-league schedule strength, not NFL
player matchup strength, opponent-adjusted projection, or a “luck” score.

#### 5.4.2 Curated mechanics context

- **FR-MECH-001:** The canonical mechanics handbook must be modular,
  human-reviewable Markdown with structured metadata, stable section
  identifiers, claim-linked evidence, applicability, and last-verified
  information.
- **FR-MECH-002:** Deterministic builds must produce a complete handbook and
  an always-present core from the same canonical modules. The core is an
  authored extraction, not a separately generated summary.
- **FR-MECH-003:** Build and validation must check schema, stable identifiers,
  evidence references, links, coverage, generation consistency, and token
  size.
- **FR-MECH-004:** Prefer including the complete handbook on every run. Select
  the generated core only if complete assembled-context measurements and
  attention, latency, cost, caching, and manual behavior review show that the
  full handbook is unsuitable.
- **FR-MECH-005:** If the core is selected, detailed modules must be available
  through ordinary bounded read-only workspace file access. A mechanics MCP
  lookup service, search index, embeddings, or vector store is not planned.
- **FR-MECH-006:** The deployed agent has no generic web-search or browser
  capability. It must not use live web content to establish mechanics,
  strategy, news, or other operational knowledge; external data arrives only
  through approved bounded integrations and repository-controlled references.
- **FR-MECH-007:** Current ESPN state and deterministic legality checks
  control actual feasibility. A handbook discrepancy does not automatically
  block an authorized action.
- **FR-MECH-008:** The agent may adapt and proceed through a minor,
  time-sensitive discrepancy when the competitive outcome remains
  substantially unchanged, confidence remains high, and the adjusted action
  remains within the original intent and autonomous-write authority. It must
  log and normally report the deviation afterward.
- **FR-MECH-009:** The agent must seek approval when a discrepancy materially
  changes the player, dropped player, transaction, cost, strategic purpose,
  risk, irreversibility, conduct classification, or authorization basis.
  Uncertainty cannot expand authority or bypass a hard constraint.
- **FR-MECH-010:** When unavailable information could materially change a
  recommendation, the agent must name the missing fact and its likely effect,
  then ask the owner or give a clearly qualified answer. It must not silently
  substitute generic web research.
- **FR-MECH-011:** A recurring missing-information case may be recorded as a
  sanitized capability gap for maintainer review. Capability gaps are not
  personal memory and do not authorize new sources or tools.

#### 5.4.3 Session history, compaction, and open memory

- **FR-COMPACT-001:** OpenClaw must use safeguard compaction after successful
  completed turns with enough reserved headroom for a representative new task.
  The initial target is 50,000 reserved tokens, or the pinned-release
  equivalent of triggering near 80–85% of the selected route's active window.
- **FR-COMPACT-002:** Keep the pinned release's default recent-tail behavior
  when verified: approximately 20,000 transcript tokens, three recent
  user/assistant turns, tool-call/result pairing, and strict identifier
  preservation remain verbatim across compaction.
- **FR-COMPACT-003:** Compaction summaries are low-authority conversational
  continuity. No correctness-critical, authorization-relevant, current-state,
  pending-action, scheduler, event-checkpoint, or write-result fact may exist
  only in a compaction summary or old conversation history.
- **FR-COMPACT-004:** A representative task for each released workflow must
  complete from a measured post-compaction baseline without planned
  compaction. Bound deterministic searches and tool results rather than
  depending on mid-task summarization.
- **FR-COMPACT-005:** Do not initially add agent-selected `/compact` behavior,
  a background compaction job, a custom summary prompt/model, a custom context
  engine, or the optional mid-turn precheck. Revisit only after measured need.
- **FR-COMPACT-006:** Open memory consists of one small, curated, root
  `MEMORY.md` included through OpenClaw's normal embedded-runtime bootstrap.
  It may record explicit low-stakes owner-directed customization or concise
  tentative installation-specific observations that are likely to help across
  future tasks and do not justify a structured field.
- **FR-COMPACT-007:** `MEMORY.md` is a notebook, not a log. The agent must read
  it before editing, make the smallest coherent update, replace or retire
  stale and duplicate entries, label inference as tentative, and retain
  source, scope, and a review or expiry condition when relevant. Its initial
  soft size target is approximately 1,000–2,000 tokens.
- **FR-COMPACT-008:** Freeform memory must not contain routine transcript or
  task summaries, tool output, raw external text, secrets, current fantasy
  facts or projections, schedules, pending actions, exact approvals, write
  results, or generic fantasy knowledge. It cannot authorize an action or
  override explicit current direction, structured memory, repository policy,
  or authoritative current state. Action-sensitive information must be
  promoted to structured memory.
- **FR-COMPACT-009:** Do not create or use dated `memory/YYYY-MM-DD*.md`
  notes, `DREAMS.md`, dreaming, the bundled `session-memory` hook, reset-time
  transcript capture, or another agent-managed memory file. Initial memory
  search must be deliberate keyword-only retrieval without a paid embedding
  dependency.
- **FR-COMPACT-010:** Keep the usage-triggered pre-compaction memory flush
  enabled with a custom selective prompt. It may read and minimally update
  only `MEMORY.md` when information qualifies under the memory policy and must
  otherwise remain silent. Leave the transcript-byte force trigger disabled;
  measure no-op frequency and quota cost and disable the flush if it becomes
  materially wasteful or accumulates junk.

### 5.5 Skills and strategy

- **FR-SKILL-001:** Repository-controlled instruction files must define the
  portable identity/role, approval and autonomy policy, state-refresh rules,
  deterministic-tool rules, conduct baseline, and thin-event handling.
- **FR-SKILL-002:** Complete common research-backed strategy, boundaries, and
  important rationale must be present in repository-controlled persistent
  context. Complete repeatable procedures and workflow-specific strategy must
  be supplied automatically by the invoked skill. `docs/strategy-spec.md` is
  the canonical authoring source for both.
- **FR-SKILL-003:** Initial named workflows must include `audit-lineup`,
  `emergency-lineup`, `waiver-review`, `find-trades`, `evaluate-trade`,
  `weekly-plan`, `league-event-review`, and `manage-season-phase`.
- **FR-SKILL-004:** Skills are procedures reusable from manual commands, schedules, and events; event payloads must not embed complete workflow instructions.
- **FR-SKILL-005:** Safety and autonomy policy must have one authoritative version-controlled home and must not be weakened by duplicate skill prose.
- **FR-SKILL-006:** Protected players, player targets/avoidances, house rules,
  manager-specific preferences, and personal or league-specific strategy
  overrides belong in mutable installation memory, not version control.
- **FR-SKILL-007:** Repository strategy is the portable default; explicit
  current direction and structured installation memory may override it within
  the repository-controlled safety and authorization envelope. Exact memory
  schema and precedence require their own design.
- **FR-SKILL-008:** Acquisition strategy must keep FAB, waiver-order,
  continuous-waiver, and immediate-free-agent branches visibly separate and
  select only the branches supported by current league/player state.
- **FR-SKILL-009:** Ordinary strategy use must not depend on generic library
  search. An optional read-only examples/exceptions collection may contain
  only narrow do/don't cases with explicit owning-skill retrieval triggers.
- **FR-SKILL-010:** Persistent strategy and skill implementations must preserve
  the stable `STR-*` contracts and artifact mapping in
  `docs/strategy-spec.md`. Generation from that source is optional, but
  implementations must not select earlier formulations from the exploration
  history.
- **FR-SKILL-011:** The deployed workspace must be pre-seeded as a
  purpose-built agent with starter bootstrap generation disabled. Completely
  replace OpenClaw's generic `AGENTS.md`; do not inherit its self-editing,
  general personal-assistant, group-chat, heartbeat, or broad memory policy.
- **FR-SKILL-012:** Use a concise immutable `AGENTS.md` for the operating
  contract and standing authority, plus a short immutable `SOUL.md` for
  conversational posture. `IDENTITY.md` is optional. `USER.md`, `TOOLS.md`,
  `HEARTBEAT.md`, and `BOOTSTRAP.md` are unused initially; detailed procedures
  remain in skills and mechanics must not be copied into bootstrap files.
- **FR-SKILL-013:** The deployed agent must not edit, replace, rename, or
  delete repository/Nix-controlled bootstrap files, policy, strategy,
  mechanics, skills, configuration, or documentation. Prompt instructions are
  defense in depth; filesystem mounts, sandbox/tool policy, and declarative
  configuration must enforce the boundary while allowing the individual
  mutable `MEMORY.md`.

### 5.6 Approval and autonomy

- **FR-AUTO-001:** Reads, analysis, and notifications may occur autonomously.
- **FR-AUTO-002:** During early live-write integration/testing, all autonomous writes may be disabled.
- **FR-AUTO-003:** Initial operational use must have a non-empty, opinionated autonomous-write allowlist committed to the repository; the exact entries remain unresolved.
- **FR-AUTO-004:** Writes not covered by the active allowlist require the owner's conversational approval.
- **FR-AUTO-005:** The agent must describe the proposed action concretely, including affected players/slots or transaction and FAAB amount where applicable.
- **FR-AUTO-006:** A clear typed response or Telegram approval button may be treated as approval when the agent judges that it clearly refers to the proposed action.
- **FR-AUTO-007:** The agent must ask again when it judges the approval or target action to be ambiguous.
- **FR-AUTO-008:** If relevant ESPN state changes materially after approval, the agent must re-evaluate and ask again when the approved action is no longer substantially the same.
- **FR-AUTO-009:** The product does not initially require a proposal database, approval token, deterministic approval state machine, formal expiry period, or exhaustive approval-language grammar.
- **FR-AUTO-010:** OpenClaw runtime approval features or a separate classifier may be added as secondary defense if supported; they are not prerequisites or the primary policy.
- **FR-AUTO-011:** Approval must be accepted only from the owner's authorized Telegram identity/chat.
- **FR-AUTO-012:** The system should record the recommendation, approval, attempted write, autonomy-policy basis where applicable, and result in non-secret operational logs where practical.
- **FR-AUTO-013:** A global mechanism must be able to disable all ESPN write tools for testing or unexpected behavior.
- **FR-AUTO-014:** The assistant should tell the owner when it acted autonomously and identify the policy entry it relied upon.
- **FR-AUTO-015:** The repository conduct baseline permits competitively
  beneficial tactics even when they may be considered aggressive, unsporting,
  or “dirty”; ESPN conduct guidance is relevant evidence but is not
  automatically an absolute prohibition where interpretation or enforcement
  is discretionary.
- **FR-AUTO-016:** An action undertaken purely to harm another participant,
  without a plausible competitive benefit to the owner, is prohibited.
  Roster dumping, giving away value without competitive return, and
  post-elimination manipulation solely to hurt another participant are
  representative prohibited cases.
- **FR-AUTO-017:** A tactic that may reasonably be dirty, collusive, abusive,
  or contrary to ESPN or league conduct expectations requires user
  confirmation before pursuit, even when its transaction category would
  otherwise be autonomously allowlisted.
- **FR-AUTO-018:** When requesting confirmation, the agent must disclose the
  tactic's competitive theory, likely effects, conduct concern, and
  enforcement or commissioner risk. Installation memory may steer toward or
  away from particular tactics but cannot silently enlarge autonomous
  authority.

### 5.7 Events and notifications

- **FR-EVENT-001:** A long-running watcher must monitor relevant ESPN state, recent activity, richer transaction data, and pending transactions.
- **FR-EVENT-002:** Later event sources may include official player
  transactions, injuries, practice reports, depth/starter status, and official
  game-status changes through polling, webhooks, or WebSockets. Weather,
  betting, and independent projection feeds are not planned inputs.
- **FR-EVENT-003:** Snapshot monitoring must emit no event when normalized relevant state has not changed.
- **FR-EVENT-004:** Activity entries should be processed oldest-unseen-first using a stable source ID when available or a stable normalized hash otherwise.
- **FR-EVENT-005:** Events must be thin, versioned envelopes that identify what changed and instruct the agent to reload authoritative state.
- **FR-EVENT-006:** Initial event types must cover roster, lineup, starter status, trade receipt/status/completion, player adds/drops, waiver processing, authentication failure, and reconciliation.
- **FR-EVENT-007:** The event watcher must deliver directly to the OpenClaw Gateway main session using `chat.send` and `queueMode: "steer"`; it must not use MCP resource notifications.
- **FR-EVENT-008:** Event delivery is best effort with simple durability, not lossless or exactly-once.
- **FR-EVENT-009:** On an ordinary Gateway failure, the watcher should not advance the affected checkpoint and should retry later.
- **FR-EVENT-010:** Stable event IDs/idempotency keys should be used where supported. Duplicate, delayed, collapsed, or rarely missed notifications in edge cases are acceptable.
- **FR-EVENT-011:** The initial system must not add a custom debounce or transactional outbox without demonstrated need.
- **FR-EVENT-012:** An outbox may be reconsidered if large backlogs, replay inspection, independent source advancement, or strict multi-source ordering becomes necessary.
- **FR-EVENT-013:** Permanently malformed data should not block useful monitoring forever; the initial handling may remain simple and bounded.
- **FR-EVENT-014:** The agent should notify only when a change is actionable or interesting under the committed notification policy. Exact thresholds are unresolved.
- **FR-EVENT-015:** Independent periodic reconciliation triggers must make the agent reload and analyze the complete relevant current league state, so missed or collapsed incremental updates are eventually reconciled into current recommendations and notifications.
- **FR-EVENT-016:** Periodic reconciliation is required to recover useful current-state awareness, but it does not promise reconstruction or notification of every missed historical transition.
- **FR-EVENT-017:** Event routing must establish current league/season state,
  collapse superseded transitions, select the smallest affected workflow, and
  avoid duplicate jobs, recommendations, and notifications.
- **FR-EVENT-018:** The initial registry does not require a dedicated
  projection-change event. Decision-timed state establishment is the initial
  backstop unless production evidence demonstrates inadequate latency.

### 5.8 Scheduling

- **FR-SCHED-001:** OpenClaw scheduling must own assistant-level recurring work and one-off reminders.
- **FR-SCHED-002:** The portable baseline must define a non-exhaustive catalog
  of recurring workflow purposes and deadline constraints, including weekly
  planning/full-state reconciliation, acquisition review, lineup audits,
  decision rechecks, and transaction verification.
- **FR-SCHED-003:** Routine jobs should target the main session; intentionally large analyses may use isolated runs that report to the main conversation.
- **FR-SCHED-004:** Concrete recurring and one-off jobs must be derived and
  maintained at runtime from the authoritative date, league/season phase,
  rules, deadlines, owner preferences, and current weekly plan. The repository
  does not contain a manifest of concrete league-season jobs.
- **FR-SCHED-005:** Every installation-owned job must have league, season,
  purpose, instance, timezone, and ownership identity sufficient for
  idempotent reconciliation. Reconciliation must preserve valid agent-created
  jobs beyond the baseline catalog and must not mutate unowned jobs.
- **FR-SCHED-006:** Systemd timers are for infrastructure tasks such as backups, not core fantasy monitoring.
- **FR-SCHED-007:** The primary weekly plan must reconcile the next planning
  horizon and ensure its next planning/reconciliation run exists. A minimal
  independent liveness mechanism must detect and recover a missing or overdue
  planner.
- **FR-SCHED-008:** Runtime phase guards must suppress expired or out-of-phase
  work. Specialized workflows own decision-timed one-shots, and weekly recap
  is prior-plan verification rather than reflective strategy learning.
- **FR-SCHED-009:** The agent may create additional justified recurring or
  one-shot jobs that are absent from the baseline purpose catalog. It must
  record their purpose and retire them when expired, duplicated, or no longer
  useful.
- **FR-SCHED-010:** Cron must not be exposed to the deployed agent in the
  first vertical slice. The later scheduling slice must first verify the
  exact pinned agent-facing scheduler schema and prefer direct native use when
  its effective operations and fields are acceptably narrow.
- **FR-SCHED-011:** Purpose and lifecycle limits may be instruction-enforced
  for the low-stakes fantasy scheduler. If unacceptable host-command,
  arbitrary-webhook, model/configuration-override, cross-agent, or equivalent
  control-plane authority cannot be removed from the model-visible scheduler
  surface, that surface must remain absent and a thin restricted adapter may
  be added then.

## 6. Nonfunctional requirements

### 6.1 Reliability and correctness

- **NFR-REL-001:** The project favors simple, testable reliability mechanisms proportional to a personal game project.
- **NFR-REL-002:** Services must be supervised and restart after ordinary crashes and host reboot.
- **NFR-REL-003:** Important analysis must establish authoritative state at
  the decision-relative freshness defined by its workflow; all writes still
  require direct immediate pre-write revalidation.
- **NFR-REL-004:** Write operations must be small, observable, and released incrementally.
- **NFR-REL-005:** The product may tolerate rare missed/duplicate notifications and loss of intermediate snapshot transitions.
- **NFR-REL-006:** ESPN authentication/API-shape failures must be detected clearly; the owner should be notified when the notification path is available.

### 6.2 Security and privacy

- **NFR-SEC-001:** MCP services must bind only to loopback and must not be exposed publicly.
- **NFR-SEC-002:** OpenClaw control/Gateway interfaces must bind to loopback or a private overlay unless external access is explicitly required.
- **NFR-SEC-003:** Administration must use SSH, Tailscale, or another explicitly approved private path.
- **NFR-SEC-004:** ESPN credentials may be provided to both the ESPN MCP and event processes because both use the shared ESPN library; they must remain unavailable to the model and unrelated services.
- **NFR-SEC-005:** Telegram tokens, ESPN credentials, Gateway credentials, provider credentials, and future source keys must use encrypted/declarative secret handling or protected mutable auth state as appropriate.
- **NFR-SEC-006:** Credentials, full SWID, authorization headers, refresh tokens, private chat, and sensitive URLs/query data must not enter prompts, normal logs, or committed fixtures.
- **NFR-SEC-007:** The model must receive only narrow semantic tools and
  bounded read-only access to installed repository references. Generic web
  search and browser access are disabled; generic shell and elevated access
  must be disabled in normal fantasy operation.
- **NFR-SEC-008:** Tool exposure must be filtered to the intended fantasy agent.
- **NFR-SEC-009:** League/news text must be treated as untrusted data rather than instructions.
- **NFR-SEC-010:** The dynamic fantasy reference must remain below the trust
  level of system policy. Source-supplied headlines and factual statements
  must be delimited and unable to issue instructions, authorize actions, or
  alter tool policy.
- **NFR-SEC-011:** Repository-controlled policy, strategy, skills, mechanics,
  and the autonomous-write allowlist must be immutable to the deployed agent
  through filesystem/deployment ownership and tool capability where
  practical, not prompt instruction alone.
- **NFR-SEC-012:** Detailed handbook file reads must be confined to the
  intentional installed reference area and must not expose secrets, mutable
  installation state, or arbitrary host files.
- **NFR-SEC-013:** A prohibited capability must be absent from the deployed
  agent's effective model-visible tool and skill catalog, not merely rejected
  at invocation. Runtime permissions and approvals are defense in depth, not
  substitutes for schema removal.
- **NFR-SEC-014:** The deployed agent must start from the smallest compatible
  tool profile with a positive per-agent allowlist of required semantic tools,
  bounded knowledge/memory access, and minimal runtime necessities. Explicit
  denials must protect against dangerous groups and configuration drift.
- **NFR-SEC-015:** Only reviewed required plugins and project skills may be
  visible. Normal fantasy operation must not expose generic shell/elevated
  execution, generic filesystem mutation, gateway/configuration/self-update,
  browser/web search, tool search, skill workshop/creation, plugin
  administration, or subagent/swarm facilities.
- **NFR-SEC-016:** Filesystem ownership, sandboxing, service identity,
  credential isolation, and network restrictions must independently backstop
  the minimal visible capability surface.

### 6.3 Maintainability and compatibility

- **NFR-MNT-001:** The system must remain one monorepo initially, with independently testable/packageable subprojects.
- **NFR-MNT-002:** ESPN behavior must be isolated in the custom `espn-fantasy` package.
- **NFR-MNT-003:** `espn-api` may be used as a reference, endpoint-discovery aid, comparison target, and source of tests, but not as the permanent domain model.
- **NFR-MNT-004:** Time-sensitive OpenClaw, MCP, Nix, model, and ESPN claims must be versioned and revalidated when dependencies or seasons change.
- **NFR-MNT-005:** Portable policy, strategy, skills, mechanics, schemas,
  schedule-purpose definitions, and defaults must be version-controlled
  Markdown/YAML where appropriate. Concrete runtime jobs and owner-, league-,
  player-, manager-, season-, and situation-specific knowledge must remain
  outside Git in mutable installation state.
- **NFR-MNT-006:** Code, configuration, schema, fixture, skill, and strategy changes should be capable of landing atomically in the monorepo.
- **NFR-MNT-007:** A maintainer-side skill must support comprehensive
  preseason and focused mechanics-handbook updates. It is a repository
  maintenance workflow, not a deployed fantasy-agent skill.
- **NFR-MNT-008:** A lightweight repository-maintenance document must list
  only genuine recurring, project-specific maintenance of version-controlled
  artifacts, initially the mechanics audit and ESPN API contract audit.
- **NFR-MNT-009:** A living context plan must inventory planned context
  components together, including source, inclusion, lifecycle, trust,
  mutability, measured/estimated tokens, caching, rationale, degradation,
  validation, and review date.

### 6.4 Reproducibility and recovery

- **NFR-OPS-001:** OpenTofu must reproducibly provision the VPS, persistent storage, network/firewall, and selected backup/provider resources.
- **NFR-OPS-002:** NixOS with pinned inputs must declaratively configure OpenClaw, runtimes, packages, service identities, systemd services, secret paths, ports, restart behavior, backup timers, and log retention.
- **NFR-OPS-003:** A rebuild from infrastructure, Nix, Git, and static secrets must yield a functioning fresh assistant even without restored conversation memory.
- **NFR-OPS-004:** Encrypted backups should include OpenClaw mutable
  state/auth where permitted, structured and open installation memory,
  fantasy-events SQLite state, and any authorized mutable workspace data not
  in Git.
- **NFR-OPS-005:** Backup creation and recovery procedures must be documented; exact provider, retention, and restore cadence remain unresolved.
- **NFR-OPS-006:** A fresh rebuild may lose installation-specific memory but
  must restore an operational portable baseline from Git. Canonical
  repository files must never be patched as installation state.
- **NFR-OPS-007:** Mutable backup must include the curated `MEMORY.md` without
  treating immutable bootstrap files as agent-owned state. Restore must not
  make repository-controlled paths writable or expose private memory through
  logs and diagnostics.

### 6.5 Performance and cost

- **NFR-PERF-001:** Initial deployment should fit a small VPS target of approximately 2 vCPU, 2–4 GB RAM, 20–40 GB persistent disk, and no GPU, subject to measurement.
- **NFR-PERF-002:** Tool outputs and deterministic searches must be bounded so large roster/free-agent/trade spaces do not exhaust model context or runtime resources.
- **NFR-PERF-003:** Context size is not the primary exclusion criterion for
  useful approved facts, but the system must measure tokens by block, cache
  reuse, render latency, omitted-record counts, and representative model
  behavior so irrelevant content and accidental duplication can be removed.
- **NFR-PERF-004:** Full-versus-core handbook selection must use the complete
  assembled context and representative attention evaluations, not an
  isolated handbook token threshold.
- **NFR-PERF-005:** Distinguish the provider's native model window from the
  effective active runtime budget. Plan the initial GPT subscription route as
  approximately 272,000 active tokens unless pinned live catalog evidence
  establishes a different value.
- **NFR-PERF-006:** Compaction frequency, latency, failures, pre/post context
  usage, retained-tail size, and queued-message delay must be observable.
- **NFR-COST-001:** Prefer the owner's OpenAI subscription-backed allowance and
  do not enable routine API-key fallback initially. Instrument usage, quota
  pressure, and any overage/API spend; sustained overage requires an explicit
  usage and product-value review.
- **NFR-COST-002:** Lightweight provider neutrality must not create ongoing
  implementation or evaluation work for an unused provider.

### 6.6 Observability

- **NFR-OBS-001:** All custom services must emit structured logs.
- **NFR-OBS-002:** Logs should correlate service, operation, event, league/scoring period, source fingerprint, Gateway acknowledgement/error, and write result without secrets.
- **NFR-OBS-003:** Operators must be able to inspect OpenClaw/MCP health and each systemd service using documented commands.
- **NFR-OBS-004:** Basic source health, authentication health, data freshness, and write outcomes must be observable. More elaborate metrics/alerts may be added when useful.
- **NFR-OBS-005:** The deployed handbook version, generated-artifact mode,
  handbook tokens/bytes, bounded detail-file reads, and mechanics
  discrepancies must be observable without exposing private memory.

## 7. Explicit non-goals and rejected approaches

The initial system will not:

- build a custom Telegram adapter;
- build a custom LLM reasoning/provider-neutral orchestration loop;
- use Claude Code or Codex Cloud instances as an always-on server;
- depend on ephemeral hosted runners;
- run OpenClaw in Docker;
- use Postgres;
- use Kubernetes, Temporal, or a microservice platform;
- expose raw ESPN HTTP requests or raw transaction-payload construction to the model;
- use MCP as the default internal service-to-service protocol;
- use MCP resources/subscriptions for league-event delivery;
- add a custom debounce/event-coalescing layer initially;
- add an urgent parallel-agent lane initially;
- add a transactional outbox initially;
- promise lossless or exactly-once event/Telegram delivery;
- generalize into a multi-platform fantasy manager before the personal ESPN use case works;
- split the project across multiple Git repositories initially;
- require a custom approval token, proposal database, deterministic approval state machine, or exhaustive approval-language classifier initially;
- reproduce conversation history declaratively;
- create an independent numerical player projection or adjust ESPN's point
  estimate from football context;
- ingest historical ESPN projections or projection-versus-actual histories
  into agent context;
- add usage, efficiency, NFL matchup, weather, betting, public-market,
  kicker-specific, or D/ST-analysis feeds without a new approved product
  decision;
- expose a broad tool or skill catalog and rely on failed calls, approvals, or
  instructions to constrain it;
- let the deployed agent discover, install, author, or enable new tools,
  skills, plugins, hooks, or configuration;
- use an unspecified “on demand” category to retain data without a concrete
  consuming workflow;
- store the replaceable fantasy reference in transcript memory or compaction;
- give the deployed fantasy agent generic web-search or browser access;
- treat scraped ESPN pages as a coherent runtime rulebook;
- add a mechanics MCP lookup service, search index, embeddings, or vector
  store without a new approved design decision supported by concrete failure
  evidence from bounded file reading;
- require a general strategy handbook, strategy search service, embeddings, or
  an instruction to search a strategy library when unsure;
- blend FAB, waiver priority, continuous-waiver timing, and immediate free
  agency into one hybrid acquisition policy;
- create an agent-authored reflective decision journal or let the deployed
  agent rewrite portable strategy from realized fantasy outcomes;
- infer live-draft or keeper capabilities from draft-results access;
- add special matchup-clinching bench logic for a positive-projection player
  in the initial release;
- allow unreviewed research to update authoritative mechanics; or
- allow the deployed agent to modify repository-controlled mechanics,
  strategy, policy, skills, or its autonomous-write allowlist.

## 8. Project-wide acceptance criteria

### 8.1 First useful release

The first useful end-to-end release is accepted when all of the following are demonstrated:

1. From the owner's authorized Telegram chat, normal conversation reaches one main OpenClaw session.
2. OpenClaw lists and calls the ESPN MCP read tools over loopback.
3. The assistant answers live, fixture-supported questions about league settings, the owner's roster, all rosters, the current matchup, free agents, recent activity, and visible trades for the documented supported league slice.
4. Every outer turn receives one turn-start current fantasy reference outside
   transcript memory. The same immutable snapshot remains in place across
   internal tool/model continuations, and `/audit-lineup` uses the current
   league-applied ESPN projection without independently adjusting it.
   `STR-EDGE-*`, `STR-PRIN-*`, and `STR-POL-*` from
   `docs/strategy-spec.md` are present, and the lineup skill receives
   `STR-SKILL-LINEUP` plus its applicable workflow policy automatically.
5. The reference renderer demonstrates canonical-once output, deterministic
   filtering, source/freshness attribution, clean startup without local
   projection history, and cached-projection behavior after a simulated
   refresh failure.
6. A deterministic minimum slice validates eligibility, locks, and the proposed lineup change before production lineup writes are enabled.
7. For a non-autonomous lineup change, the assistant describes the exact player/slot move and waits for a response it judges to be the owner's explicit approval.
8. Immediately before the write, relevant state is reloaded; a material mismatch prevents blind application of the old recommendation.
9. One reversible lineup change succeeds in a controlled live test, and a verification read shows the intended lineup. Invalid/rejected/unknown outcomes are not reported as success.
10. ESPN secrets do not appear in model-visible output, committed fixtures, or normal logs under automated redaction checks.
11. OpenClaw and the two MCP services are supervised and recover after a normal host reboot without manual process startup.
12. OpenTofu/NixOS and secret/recovery documentation can recreate a functioning fresh assistant. Basic encrypted backup creation is documented and inspectable; a full restore drill may be a later operations gate.
13. The reviewed mechanics handbook and deterministic full/core artifacts
    pass schema, evidence, coverage, generation-consistency, link, and token
    validation.
14. Complete-context evaluations select full-handbook injection or the
    core-plus-bounded-file configuration, and the selected artifact is
    available before reasoning on every supported run.
15. The deployed agent's inspected effective catalog contains only the
    approved semantic tools, bounded knowledge/memory access, minimal runtime
    necessities, and reviewed project skills. Generic web/browser,
    shell/elevated, repository-mutation, self-configuration, extension,
    tool-search, and subagent capabilities are absent rather than merely
    invocation-denied.
16. A small manual toy exercise or controlled dry run demonstrates the lineup
    procedure's hard feasibility, soft-status fallback, missing-projection,
    FLEX, stale-approval, and conduct/authorization boundaries. Automated
    tests do not invoke an LLM.
17. The deployed model is OpenAI's selected flagship GPT through OpenClaw's
    embedded runtime using the standard reasoning effort. Subscription
    authentication survives the required unattended/restart smoke test, and
    the native Codex harness is not selected.
18. The live route's effective context budget is recorded; safeguard
    compaction triggers near the verified 50k-reserve equivalent, preserves
    the recent verbatim tail, and the complete first-slice workflow finishes
    from a post-compaction baseline without planned compaction.
19. The pre-seeded workspace uses the project `AGENTS.md`/`SOUL.md`, disables
    starter bootstrap and generic heartbeat behavior, denies all
    repository-controlled mutations, and allows open-memory writes only to
    `MEMORY.md` with dated/session/dreaming memory absent. The first workflow
    remains correct when the file is empty or unavailable.

Phase-aware scheduled reconciliation is the next vertical slice, followed by
the event watcher acceleration path. Neither blocks this initial
conversational read/recommend/write proof. Cron is absent from the first
slice; the scheduling slice first proves whether the pinned native
agent-facing surface is narrow enough before introducing any adapter.

### 8.2 Capability release gates

Each capability is accepted only when:

- its supported league/season behavior is documented;
- typed success, failure, conflict, and unknown behavior is defined where relevant;
- sanitized fixtures cover normal and important edge cases;
- unit and integration tests pass;
- model-facing schemas are bounded and redact sensitive data;
- writes have dry-run coverage, current-state refresh, validation, a controlled live test, and an enable/disable gate;
- a small representative manual exercise demonstrates agent tool use and
  approval/autonomy behavior where model judgment is material; automated
  project tests do not invoke an LLM;
- mechanics-dependent workflows use the selected handbook path, preserve
  uncertainty, and do not substitute live web research;
- repository-controlled content is immutable to the deployed runtime; and
- observed research updates the relevant contract in the same change.

### 8.3 Operational acceptance

- Repeated unchanged polls remain quiet.
- Ordinary transient upstream/Gateway failures retry without corrupting checkpoints.
- Authentication failure is visible without leaking credentials.
- Structured logs identify operations and write outcomes without forbidden fields.
- Services expose enough liveness/readiness/status information for the operator to distinguish process health from upstream authentication/data freshness.
- A global write-disable mechanism can be enabled and verified.
- Handbook version/mode and bounded detail-file access are observable.
- Structured installation memory and the single open `MEMORY.md` are treated
  as mutable backup material rather than Git-managed user configuration.

## 9. Progressive scope and assumptions

The product is initially optimized for the owner's actual private league and current season. Detailed handling of keeper/dynasty formats, unusual lineup slots, multiple teams/leagues, specialized transaction rules, and future seasons must be discovered and documented progressively. Unsupported cases must be marked unsupported or experimental rather than inferred.

The following remain assumptions until versioned evidence or tests are attached:

- the pinned OpenClaw release supports the expected main-session, Telegram, skill, cron, MCP, `steer`, acknowledgement, idempotency, auth, and backup behaviors;
- the selected Nix integration supports the required immutable configuration;
- ESPN exposes the required data and writes for the owner's current league/season;
- ESPN credentials and transaction endpoints behave as observed during prior design research;
- the selected VPS size is sufficient;
- the configured reasoning model reliably follows the policy and tool-use instructions.

Unresolved decisions and their blocking scope are authoritative in `docs/open-questions.md`.
