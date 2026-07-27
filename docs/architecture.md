# System Architecture

**Status:** Durable architecture source of truth  
**Last updated:** July 27, 2026
**Related:** `docs/product-spec.md`, `docs/testing-strategy.md`,
`docs/context-plan.md`, `docs/strategy-spec.md`, `docs/open-questions.md`, and
`docs/adr/`

## 1. Architectural drivers

The system is optimized for one personal ESPN league, one mobile conversation, a small stateful VPS, rapid end-to-end usefulness, and modest operational risk. It favors maintained host capabilities and small deterministic services over a custom agent platform. Reliability should address ordinary failures without recreating enterprise messaging infrastructure.

The architecture must preserve these boundaries:

- OpenClaw owns agent hosting, conversation/session behavior, Telegram, scheduling, model access, skills, and MCP client behavior.
- Custom code owns ESPN integration, deterministic fantasy computation, and event observation.
- MCP is the agent-facing tool boundary, not the internal service-to-service protocol.
- ESPN wire formats and credentials never enter model-visible context.
- Portable behavior, mechanics, strategy, safety policy, skills, schemas, and
  defaults are versioned; installation-specific owner and league knowledge is
  mutable state.
- Current fantasy facts are rendered as a replaceable, lower-trust reference
  outside conversation history and memory.
- ESPN's current league-applied pregame projection is the sole numerical
  player-performance forecast.
- A curated mechanics handbook supplies stable generic fantasy/ESPN semantics;
  current ESPN state supplies league-selected values and actual feasibility.
- The deployed agent cannot mutate the repository baseline and has no generic
  web-search or browser capability.
- The model sees a positive-allowlisted purpose-built capability catalog;
  prohibited tools and skills are removed before model invocation rather than
  left visible behind permission failures.

## 2. System context

```text
Owner
 │ Telegram conversation, commands, approvals, notifications
 ▼
OpenClaw Gateway and main agent session
 ├── embedded OpenClaw agent runtime
 │    └── OpenAI flagship GPT through subscription-backed auth
 ├── OpenClaw cron                    # later scheduling slice only
 ├── read-only workspace policy, strategy, mechanics, and skills
 ├── structured and open installation memory
 ├── current fantasy reference renderer
 ├── MCP ──> ESPN Fantasy MCP ──> shared espn-fantasy library ──> ESPN
 └── MCP ──> Fantasy Tools MCP ──> fantasy-engine
 ▲
 │ Gateway chat.send(queueMode=steer), best effort
Fantasy Events ──> shared espn-fantasy library ──> ESPN
       └── later official injury/depth/game-status sources
```

All normal user-facing activity converges on the main OpenClaw session. The model is invoked only when conversation, an event, or scheduled work requires a turn.

## 3. Components and responsibilities

### 3.1 OpenClaw Gateway

Responsibilities:

- private Telegram adapter and authorization surface;
- one primary rolling main session, expected to use `agent:main:main` if verified for the pinned release;
- OpenAI flagship-GPT selection and subscription-backed authentication through
  the embedded OpenClaw agent runtime;
- persistent sessions, memory, compaction, and background-result routing;
- `steer` queue behavior for user messages and event delivery;
- MCP client/tool filtering;
- skills and native commands;
- assistant-level cron and one-off reminders.

Constraints:

- OpenClaw must be pinned declaratively.
- Product/version-specific behaviors must have a dated evidence record or compatibility test.
- The native Codex harness must not claim the initial model route. The exact
  configuration must fail visibly rather than silently changing agent
  runtimes.
- OpenClaw must not receive ESPN credentials.
- Generic web search, browser, shell, and elevated tools are unavailable to
  ordinary fantasy workflows. External data enters only through approved
  bounded integrations; installed mechanics detail is read through bounded
  read-only workspace files.
- Start from the smallest compatible profile and expose only required
  semantic tools, bounded knowledge/memory access, minimal runtime
  necessities, and reviewed project skills. Tool search, skill workshop,
  plugin administration, gateway/configuration/self-update, generic
  filesystem mutation, and subagent/swarm facilities are absent.
- Tool policy removes unsupported schemas before the model call. Sandbox,
  filesystem, credential, service, network, and approval controls remain
  independent backstops.

### 3.2 `espn-fantasy` library

This is the sole custom owner of ESPN wire integration used by both the MCP adapter and event watcher.

Responsibilities:

- private-league authentication using protected `SWID` and `espn_s2` credentials;
- ESPN HTTP request behavior, timeouts, rate-limit/backoff handling, and credential-health classification;
- endpoint/view discovery encapsulation;
- response parsing and normalized ESPN-facing models;
- semantic read implementations;
- semantic write payload construction and upstream response classification;
- redaction and error normalization at the integration boundary;
- current-season/league parameters;
- pre-submit state reload and ESPN-specific stale/version checks where defined;
- verification reads and unknown-outcome handling where practical.

`espn-api` is a reference implementation, endpoint discovery aid, behavioral comparison target, and source of test ideas. It is not the project's permanent domain model.

### 3.3 ESPN Fantasy MCP service

An independent long-running Streamable HTTP MCP service, initially expected at `127.0.0.1:8765/mcp`.

Responsibilities:

- expose narrow, typed, semantic `espn_*` tools to the agent;
- convert tool requests into `espn-fantasy` library calls;
- shape and bound model-visible outputs;
- exclude secrets and ESPN wire details;
- enforce tool-schema validation and the global write-disable setting;
- report typed validation, conflict, upstream, and unknown results.

It must not expose a generic ESPN request or arbitrary transaction-payload tool.

### 3.4 `fantasy-engine` library

A pure or mostly pure deterministic domain/calculation library.

Responsibilities:

- canonical player identity across ESPN and later official external sources;
- league scoring calculations;
- eligibility and lineup-slot rules;
- player locks and game-time rules;
- legal lineup enumeration and validation;
- lineup optimization and objective modes;
- legal scenario comparison using ESPN projection values;
- roster-state fingerprints;
- available-player ranking;
- coverage-horizon and bye/absence calculation;
- complete roster-change and conditional-claim portfolio simulation;
- FAB context and bid-bound validation;
- roster-surplus and trade/waiver analysis;
- bounded trade-package generation;
- phase and conservative clinch/elimination calculation;
- scheduler inventory and ownership-aware diff;
- fantasy-domain transaction legality.

The engine provides evidence and legal candidates. The agent remains responsible for synthesis and judgment.

**Unresolved boundary:** The exact division among fantasy-domain legality, ESPN state/version validation, and ESPN wire validation must be finalized before production writes. The intended layering is engine/domain, ESPN integration/upstream, and MCP/input respectively, but this is marked as an assumption rather than a settled API design. See `OQ-ARCH-01`.

### 3.5 Fantasy Tools MCP service

An independent long-running Streamable HTTP MCP service, initially expected at `127.0.0.1:8766/mcp`.

Responsibilities:

- expose narrow, typed, bounded `fantasy_*` calculation tools;
- adapt model-facing schemas to `fantasy-engine` calls;
- return quantitative results, constraints, provenance, and source fingerprints;
- prevent combinatorial tools from returning unbounded result sets.

It is a separate process from ESPN Fantasy MCP from the start. The split may be reconsidered only if measured implementation complexity materially blocks a functional vertical slice. Separate Unix users remain optional pending actual privilege needs.

### 3.6 Fantasy Events service

A long-running asynchronous systemd service.

Responsibilities:

- import and call `espn-fantasy` directly; it does not call MCP;
- poll ESPN state, activity, richer transactions, and pending transactions;
- later consume official injury, practice, depth, transaction, and game-status
  sources or webhooks/WebSockets;
- normalize source state, compare snapshots, and manage activity cursors;
- produce stable, thin, versioned event envelopes;
- deliver events directly to OpenClaw Gateway with `chat.send` and `queueMode: "steer"`;
- retain the affected source checkpoint after an ordinary delivery failure and retry later;
- persist source state and health in SQLite;
- avoid repeated unchanged notifications.

### 3.7 Versioned OpenClaw workspace

Planned content:

```text
openclaw/workspace/
├── AGENTS.md
├── SOUL.md
├── IDENTITY.md                 # optional if a product identity is selected
├── fantasy-policy.md
├── fantasy-strategy.md
├── mechanics/
│   ├── full-handbook.md
│   ├── always-present.md
│   └── modules/
├── strategy-examples/
│   └── explicitly-triggered-do-dont-cases.md
└── skills/
    ├── audit-lineup/SKILL.md
    ├── emergency-lineup/SKILL.md
    ├── waiver-review/SKILL.md
    ├── find-trades/SKILL.md
    ├── evaluate-trade/SKILL.md
    ├── weekly-plan/SKILL.md
    ├── league-event-review/SKILL.md
    └── manage-season-phase/SKILL.md
```

The workspace is a purpose-built agent package, not OpenClaw's mutable
personal-assistant home. Pre-seed it and disable the starter bootstrap ritual.
Replace the stock `AGENTS.md` rather than extending it. `AGENTS.md` contains
the concise operating contract and standing authority; `SOUL.md` contains only
the short conversational posture. `USER.md`, `TOOLS.md`, and `HEARTBEAT.md`
are unused initially, and `BOOTSTRAP.md` is absent. Blank read-only
placeholders may be packaged only if the pinned release otherwise emits
missing-file markers.

Ownership rules:

- global invariant behavior and tool-use rules belong in the global policy layer;
- the autonomous-write allowlist and portable conduct constraints have one
  authoritative version-controlled policy home;
- protected players, personal preferences, house rules, league conventions,
  and other owner/league-specific constraints belong in mutable installation
  memory;
- persistent strategy context contains complete common researched principles,
  boundaries, and important rationale;
- mechanics files contain generic descriptive knowledge, not policy or active
  league values;
- skills contain complete workflow procedures and workflow-specific strategy
  and link to policy rather than duplicating weaker safety rules;
- optional strategy examples are narrow, read-only, and consulted only through
  explicit triggers in an owning skill.

The installed OpenClaw workspace is a mixed-permission namespace. Git/Nix
bootstrap files, policy, mechanics, strategy, and skills are read-only to the
deployed agent. One root `MEMORY.md` is an individually writable installation
file; no dated `memory/` journal, `DREAMS.md`, or other writable workspace
knowledge path exists. Structured memory and OpenClaw runtime/index state are
separate mutable installation components. The exact pinned mount/sandbox
mechanism remains `OQ-STATE-02`.

### 3.8 Current fantasy reference renderer

The renderer is a required logical boundary. Its exact OpenClaw extension,
hook, plugin, or adapter mechanism remains unresolved pending pinned-version
verification; it is not assumed to be an ordinary mutable rules file.

Responsibilities:

- assemble the latest available canonical league, player, game, availability,
  projection, event, and source-health records before every outer agent turn;
- render compact English after completed conversation history and before the
  latest user, schedule, event, or callback input;
- keep the reference outside transcript persistence, memory, and compaction;
- order blocks from slow-changing configuration through volatile state and a
  final freshness/health ledger;
- establish a genuine prompt/cache boundary where the selected OpenClaw/model
  stack supports one;
- apply deterministic player relevance, event materiality, retention, and
  omission rules;
- emit every raw fact canonically once and add only approved non-obvious
  deterministic summaries;
- delimit all source-supplied text as untrusted data; and
- expose size, omission, freshness, cache, and render telemetry.

The renderer consumes normalized models; it does not own ESPN wire behavior.
It may use direct application-library calls or preassembled state depending on
the verified OpenClaw integration point. It must not create another public
agent tool merely to make ambient facts available.

The retained field contract is defined in `docs/product-spec.md` §5.4.1.
Rejected-candidate history remains in `docs/design-context-candidates.md` and
`docs/design-expansion.md`, not in the default prompt.

### 3.9 Mechanics handbook build and runtime boundary

The canonical mechanics source is modular Markdown with structured metadata,
stable section IDs, evidence links, applicability, evidence state, and
last-verified information. Deterministic repository tooling validates it and
generates:

- a complete handbook; and
- an always-present core extracted from maintained core sections in the same
  modules.

The first-generation and update workflow runs in a separate human-directed
maintenance-agent session using a repository maintainer skill. It may research
the web, but it cannot promote unreviewed research. The deployed fantasy agent
receives generated artifacts only.

Prefer full-handbook inclusion on every run. Select the core only after
measuring the complete assembled context and evaluating attention, latency,
cost, caching, and behavior. If the core is selected, detailed modules are
installed in a bounded read-only reference directory and read through normal
workspace file tools. No mechanics MCP service, search index, embeddings, or
vector store is planned.

The exact stable-context injection hook and bounded file-read configuration
must be verified against the pinned OpenClaw release. Generic bootstrap
truncation or placing the handbook inside `AGENTS.md` is not an acceptable
substitute.

### 3.10 Strategy delivery boundary

Normal strategy is delivered without an agent-initiated retrieval step:

- complete portable principles, policies, boundaries, and important rationale
  are persistent repository-controlled context;
- invoking a workflow supplies its complete skill procedure and
  workflow-specific strategy;
- deterministic current state selects clearly separated branches such as FAB,
  waiver order, continuous waivers, and immediate free agency; and
- only narrow do/don't examples or unusual exceptions may live in an optional
  read-only collection, each with an explicit owning-skill trigger.

There is no general strategy handbook, semantic strategy search, embeddings,
or generic “look it up when unsure” path. Deterministic assembly from shared
reviewed source is allowed as an implementation consistency technique but is
not required architecture. Strategy remains a normative authority class
separate from the descriptive mechanics handbook.

`docs/strategy-spec.md` is the canonical authoring source for persistent
common strategy, shared procedure contracts, workflow-specific skill
procedures, artifact allocation, and stable `STR-*` identifiers. The deployed
agent does not query that document; packaging supplies the relevant content
through persistent context and skill activation.

### 3.11 Session history, compaction, and open-memory boundary

The main session is rolling, but old conversation is not an operational source
of truth. OpenClaw safeguard compaction summarizes an older prefix after a
successful completed turn and retains a verbatim recent tail. The summary
supports conversational continuity only.

Use the pinned release's default recent-tail, recent-turn, tool-pairing,
identifier-preservation, quality-guard, and primary-model behavior when
verified. Configure approximately 50,000 tokens of reserve on the expected
272,000-token GPT subscription route, or the smallest pinned-release
equivalent that triggers compaction near 80–85% active-window utilization.
This leaves room for a meaningful next task without compacting after every
ordinary exchange.

Do not introduce model-selected manual compaction or a parallel background
compactor. Compaction and incoming work share a serialized session lane; new
messages wait when steering is unavailable. The optional mid-turn pressure
precheck remains off initially. Each workflow instead bounds tool results and
must complete from a measured post-compaction baseline without planned
summarization.

No current fact, exact approval, pending action, scheduler record, event
checkpoint, or write outcome depends on old transcript text or a generated
summary. Immediate proposals and follow-ups remain protected by the recent
verbatim tail; durable operational state uses its owning component.

Open memory is separate from compaction and consists of one small curated
root `MEMORY.md` that is included in normal embedded-runtime context. It may
retain low-stakes owner-directed customization or tentative observations that
do not merit a structured field. It is a notebook, not a log: no routine
conversation summaries, tool output, raw external text, current facts,
approvals, pending work, or generic fantasy knowledge belong there.

The agent reads before editing and replaces or retires stale/duplicate entries.
Tentative inference is labeled, and temporary notes retain source, scope, and
a review or expiry condition when relevant. Action-sensitive information is
promoted to structured memory. Open memory remains lower authority than
explicit current direction, structured memory, repository policy, and
authoritative current state.

OpenClaw's dated notes, session-memory hook, dreaming, and `DREAMS.md` are
disabled. Memory search uses deliberate keyword-only mode initially, without
an embedding API dependency. Approximately 1,000–2,000 tokens is the initial
soft `MEMORY.md` budget.

Pre-compaction memory flush remains enabled as a context-usage-triggered safety
net, not a timer. Replace its default dated-note prompt: it may read and
minimally update only `MEMORY.md` when information satisfies the policy and
must otherwise remain silent. Leave the transcript-byte force trigger off and
measure no-op flush frequency and quota cost.

## 4. Package and process topology

### 4.1 Required dependency direction

```text
espn-fantasy-mcp ──imports──> espn-fantasy
fantasy-events  ───imports──> espn-fantasy
fantasy-tools-mcp ─imports──> fantasy-engine

OpenClaw ──MCP──> espn-fantasy-mcp
OpenClaw ──MCP──> fantasy-tools-mcp
fantasy-events ──Gateway protocol──> OpenClaw
```

No internal component should introduce MCP merely to cross a package boundary. Shared models must not cause ESPN wire details to leak into `fantasy-engine`, skills, or events.

### 4.2 Target process set

```text
openclaw-gateway.service
espn-fantasy-mcp.service
fantasy-tools-mcp.service
fantasy-events.service
```

All four target processes are supervised by systemd. The first conversational
vertical slice may omit `fantasy-events.service`; it is added in the next
event/reconciliation slice. MCP processes are separate from the start. Shared
server scaffolding is encouraged so long as the services retain distinct tool
namespaces and responsibilities.

### 4.3 Monorepo shape

The intended top-level layout remains:

```text
packages/
├── espn-fantasy/
├── fantasy-engine/
├── espn-fantasy-mcp/
└── fantasy-tools-mcp/
services/
└── fantasy-events/
openclaw/
├── config/
└── workspace/
knowledge/
└── espn-mechanics/
maintenance-skills/
└── update-espn-mechanics/
infra/
├── opentofu/
└── nixos/
fixtures/
docs/
pyproject.toml
uv.lock
justfile or Makefile       # unresolved choice
README.md
```

Each package must be independently testable and packageable. Extraction or publication of ESPN packages is deferred until an external consumer exists.

## 5. Data flows

### 5.1 Conversational read

```text
Telegram message
  -> OpenClaw main session
  -> stable policy, persistent common strategy, and selected mechanics artifact
  -> invoked skill supplies complete workflow procedure
  -> applicable structured/open installation memory
  -> runtime assembles and inserts current fantasy reference
  -> agent selects semantic ESPN/Fantasy tools
  -> MCP service validates input
  -> shared library computes or fetches
  -> bounded, redacted tool result
  -> agent synthesizes response
  -> Telegram
```

The ambient reference may itself satisfy a workflow fact when its timestamp,
source health, and detail are fit for that decision. The workflow retrieves
only absent, stale, inconsistent, degraded, or overly coarse state. It never
replaces the direct authoritative reload and conflict check immediately before
a write.
The mechanics handbook supplies generic semantics, while live ESPN state and
deterministic tools control actual values, feasibility, calculation, and
enumeration.

### 5.2 Current-reference assembly

```text
latest normalized source records
  -> canonical identity/league/player/game joins
  -> deterministic relevance and retention filters
  -> approved deterministic summaries and hard-conflict alerts
  -> slow-to-volatile English blocks
  -> final freshness and exceptional-health ledger
  -> insertion after completed history and before the latest trigger
```

The reference is replaced during preparation for each outer agent turn; it is
never appended as a transcript message. Preparation reads the latest canonical
source state, but one outer turn sees one immutable snapshot across all
internal model continuations after tool calls. The canonical source may keep
updating independently. Those updates become ambient context on the next outer
turn; a current turn obtains newer decision-relevant facts through semantic
tools.

This is an intentional runtime boundary, not a claim that the source file
itself is stale. OpenClaw's current public plugin surface has no modifying hook
that replaces a named context block before every internal model submission.
Tool-result middleware can append an update but cannot remove the older active
snapshot, so the initial design does not use that approximation. Exact
intra-turn replacement requires a future supported context-transform hook or
an explicitly accepted OpenClaw patch.

Canonical records remain the single source of raw facts. For example, matchup
and player views reference one roster-slot assignment and one game record
rather than emitting independently refreshed copies.

Availability reconciliation uses typed source authority, not simple
last-write-wins ordering. Official game inactive/out status and applicable
roster/league eligibility facts control hard usability. Practice
participation, questionable/doubtful designations, and attributed reports
remain separate evidence. A newer lower-authority report does not silently
replace an applicable official fact.

Hard projection-conflict alerts are deterministic renderer outputs over the
canonical records. They are limited to the rules in `docs/product-spec.md`
§5.4.1 and do not invoke an LLM reconciliation or projection adjustment.

### 5.3 Approved or autonomous write

```text
recommendation or allowlisted trigger
  -> agent applies committed autonomy/approval policy
  -> concrete action stated to the owner when approval is required
  -> owner approval or autonomous-policy judgment
  -> ESPN MCP typed write request
  -> relevant ESPN state reload
  -> input/domain/upstream validation layers
  -> semantic operation converted to ESPN wire payload
  -> ESPN submission
  -> response classification and verification read where practical
  -> result reported and logged
```

If relevant state changed materially, the operation returns a conflict and the agent reconsiders. The initial approval model relies on agent judgment; it does not use a proposal database or token. The system accepts that this can occasionally be wrong because the project is a game. A runtime classifier/approval feature may be added as secondary defense.

A mechanics discrepancy does not automatically block an allowlisted,
time-sensitive action. The agent may adapt when the difference is minor, the
outcome and intent remain substantially unchanged, confidence remains high,
and authority is unchanged. It logs and normally reports the deviation after
acting. A material change to player, drop, cost, transaction, purpose, risk,
irreversibility, conduct classification, or authorization requires renewed
approval.

The portable conduct policy permits competitively beneficial aggressive
tactics but prohibits pure sabotage without plausible owner benefit. Any
tactic reasonably identified as dirty, collusive, abusive, or contrary to
ESPN/league conduct expectations requires user confirmation even when the
ordinary transaction category is allowlisted. The agent presents the
competitive theory and enforcement risk rather than concealing them.

### 5.4 Event observation and delivery

```text
load last successful source snapshot/cursor
  -> fetch current ESPN source through shared library
  -> normalize and diff/process oldest unseen activity
  -> build thin event(s) with stable IDs
  -> Gateway chat.send(main session, queueMode=steer, idempotency key)
  -> on ordinary acknowledgement, advance affected checkpoint
  -> on ordinary failure, retain checkpoint and retry later
```

The precise Gateway acknowledgement and idempotency behavior must be verified for the pinned release. The design promises best effort, not exactly-once or guaranteed Telegram delivery. It explicitly accepts rare duplicates, missed notifications, and collapsed intermediate snapshot transitions.

No custom debounce or transactional outbox is present initially. Reconsider an outbox only for demonstrated backlog, replay, independent cursor-advancement, or strict-ordering needs.

A planned event envelope contains:

```text
schema_version
type
priority
event_id
observed_at
league_id
scoring_period when relevant
entity identifiers and previous/current values needed to identify the change
requested_workflow when useful
instruction to reload authoritative state
```

The initial planned event registry includes `STARTER_STATUS_CHANGED`, `ROSTER_CHANGED`, `LINEUP_CHANGED`, `TRADE_RECEIVED`, `TRADE_STATUS_CHANGED`, `PLAYER_ADDED`, `PLAYER_DROPPED`, `WAIVER_PROCESSED`, `TRADE_COMPLETED`, `AUTH_FAILED`, and `RECONCILE_LINEUP_STATE`. Exact fields and compatibility rules become authoritative only with a versioned schema and tests.

On delivery, the agent validates league/season identity, establishes current
state, collapses superseded transitions, and routes to the smallest workflow
whose decision can change. Event delivery accelerates awareness; it is not the
only reliability path. A dedicated projection-change event is not in the
initial registry because decision-timed state establishment is the first
backstop.

### 5.5 Scheduled work

Cron is absent from the first vertical slice. Before this flow is enabled, the
pinned agent-facing scheduler schema is inspected and tested. Direct native
use is preferred when policy can remove operator-grade fields and operations;
instructions then govern the allowed low-stakes fantasy purposes. If the
native surface cannot exclude host commands, arbitrary webhooks,
model/configuration overrides, cross-agent targets, or equivalent authority,
it remains hidden and a thin fixed-shape adapter is introduced at this later
boundary.

```text
repository schedule policy and non-exhaustive baseline purpose catalog
  + current date, league rules, season phase, deadlines, preferences, plan
  + installation-owned scheduler inventory
  -> agent derives ownership-aware job diff
  -> OpenClaw cron mutations
  -> main-session system event or intentionally isolated run
  -> named workflow
  -> main Telegram conversation
```

Concrete job times and active-season bounds are runtime installation state,
not version-controlled declarations. Jobs carry installation ownership plus
league, season, purpose, instance, and timezone identity. Reconciliation
repairs missing baseline-purpose work, preserves still-useful additional
agent-created jobs, retires expired or duplicate owned jobs, and never mutates
unowned jobs.

### 5.6 Periodic full-state reconciliation

The primary active-season weekly plan must run a comprehensive review
independently of incremental event delivery:

```text
runtime-derived weekly planning/reconciliation job
  -> OpenClaw main session
  -> reload complete relevant ESPN league state
  -> run lineup, roster, transaction, waiver, and trade checks appropriate to the schedule
  -> compare current conditions with policy/preferences
  -> notify or recommend when the current state is actionable
```

This is the primary backstop for rare missed, collapsed, or undelivered incremental events. It reconciles the assistant to useful current state; it does not guarantee reconstruction of every historical transition that occurred between reviews. The exact cadence and review breadth remain configurable and must be chosen with the normal schedule policy.

The weekly plan also verifies prior-plan results, derives the next planning
horizon, creates decision-timed one-shots, reconciles installation-owned jobs,
and ensures its own next run exists. A minimal independent liveness mechanism
recovers a missing or overdue planner. Every recurrence has a runtime phase
guard.

## 6. Storage and data model overview

### 6.1 Git-managed data

Version control is authoritative for:

- code and infrastructure;
- OpenClaw declarative configuration;
- portable global instructions;
- approval/autonomy and conduct policy, including the autonomous-write
  allowlist;
- researched portable strategy;
- the canonical mechanics handbook, evidence metadata, generated artifacts,
  schemas, and validation tooling;
- skills;
- schedule policy, non-exhaustive baseline purpose catalog, ownership schema,
  and portable defaults;
- sanitized fixtures and documentation.

Repository content is the portable baseline and is immutable to the deployed
agent. A maintenance agent may propose reviewed repository changes under human
direction; installations must not patch canonical files to store local state.

### 6.2 OpenClaw mutable state

OpenClaw owns:

- conversation transcripts;
- main and isolated session state;
- structured owner/league memory;
- the single curated open `MEMORY.md` and compaction layers;
- runtime cron state/history;
- current weekly plan, phase snapshot, pending workflow state, and concrete
  league-season jobs;
- auth profiles;
- background task records.

This state is backup/restore material, not declarative configuration. It
contains protected players, house rules, preferences, manager observations,
and league-specific strategy overrides once their schemas are designed. A
fresh rebuild may omit prior installation memory and still be functional from
the portable baseline.

Compaction summaries and freeform memory are not authoritative workflow state.
Informal requests such as watching for a type of opportunity may live in the
curated file, while action-sensitive constraints are promoted to structured
memory and exact pending actions, current state, and approvals remain in their
explicit owning paths. Dated journals and automatic transcript-memory capture
are not part of mutable state.

### 6.3 Fantasy Events SQLite

SQLite stores small operational state without a separate database server. The logical model includes:

- `state_snapshots`: normalized source fingerprint/payload and update time;
- `source_cursors`: per-source activity/pending cursor and update time;
- `source_health`: status, non-secret detail, and check time.
- optional `projection_observations`: the last full-precision ESPN projection
  value per player/surface and the nullable time a different value was first
  observed.

The original names `activity_cursors` and `pending_transaction_cursors` are consolidated into the logical `source_cursors` concept; final table names and migrations are implementation contracts, not an ADR.

Required properties:

- atomic checkpoint updates;
- ownership by the event service;
- backup coverage;
- schema migrations as the shape evolves;
- bounded retention/payload size once measured.

There is no initial outbox table and no Postgres.

The projection observation is minimal optional state, not a revision log. The
current projection remains usable if this state is absent, empty, or
unavailable; the observed-change time is then omitted. The first vertical
slice may operate without persistence until the event/state owner exists.

### 6.4 Domain data

The domain model will be defined progressively from the owner's actual league and sanitized evidence. Important concepts include:

- league, season, team, owner, scoring/matchup period;
- roster and lineup slot;
- player identity, eligibility, team, game time, and lock state;
- league scoring and ESPN projection surface/horizon/game-state provenance,
  current value, optional provider update time, nullable locally observed
  value-change time, and current/latest-cached state;
- transaction, waiver claim/FAAB bid, trade offer, and lifecycle status;
- normalized relevant source state and versioned fingerprint;
- event envelope and stable event ID;
- phase snapshot and transition fingerprint;
- schedule ownership plus league/season/purpose/instance identity;
- configured acquisition branch;
- bounded trade-search limits and truncation.

Raw facts use canonical identifiers and one source path. Calculated summaries
record their formula, inputs, and sample size. The prompt renderer selects
these records; it does not define a parallel prompt-only data model.

Unknown league configurations remain unsupported or experimental until documented and tested.

## 7. External integrations

### 7.1 ESPN Fantasy

ESPN is authoritative but unsupported and undocumented. Integration must be isolated and empirically verified against the current league and season. Planned sources include recent activity, richer transaction views such as observed `mTransactions2` behavior, pending transactions, lineups/rosters, trade inbox, matchups, settings, players, and free agents.

Implementation sequence for each write:

1. Capture the actual ESPN web request using browser developer tools.
2. Sanitize request/response evidence.
3. Model a typed semantic input and internal wire payload.
4. Add deterministic validation and dry-run/fixture tests.
5. Exercise a low-risk controlled live action.
6. Add verification reads and document observed behavior.

### 7.2 Telegram

Telegram is the primary private user surface. Only the owner's authorized identity/chat may approve or initiate privileged behavior. Ordinary conversation, commands, buttons, stop/queue controls, scheduled notifications, and event results should share the one-assistant experience.

Exact bot-versus-channel setup and authorization fields must be verified in the pinned OpenClaw release.

### 7.3 Model providers

The initial provider is OpenAI, using its current flagship GPT available in the
pinned release through the embedded OpenClaw agent runtime and the standard
reasoning-effort setting. Prefer subscription-backed authentication. Routine
API-key fallback is disabled initially; sustained overage prompts an explicit
usage and product-value review.

The model's native window and runtime budget are distinct. OpenAI documents a
1.05M-token native window, while OpenClaw's subscription catalog commonly
advertises a 272k active budget. The deployment assumes 272k until live pinned
catalog evidence proves otherwise. Expensive direct-API long-context opt-in is
not the initial solution; reduce fixed context or reconsider the provider when
representative workflows cannot retain comfortable headroom.

Provider/model configuration remains declarative, and application-domain code
and external interfaces use generic model/provider terminology. This keeps a
future switch possible without committing the project to implement, test, or
automatically fail over to another provider. The native Codex harness is not
the selected runtime because its native thread and compaction ownership do not
preserve the required ephemeral prompt-placement boundary.

### 7.4 Official football-status sources

Later integrations are limited to sources with a concrete retained use:
official or dependably attributed transactions, injuries, practice reports,
depth/starter status, return timelines, and official game-status changes.
Provider selection, source precedence, freshness, identity matching, outage
fallback, and licensing remain unresolved.

Independent projections, rankings, usage/efficiency feeds, weather, odds,
public-market signals, kicker/D/ST analysis, long-form articles, and rumor
feeds are not planned integrations. Reconsidering one requires a new product
decision rather than treating it as generic external data.

### 7.5 OpenClaw Gateway and MCP

The architecture relies on version-specific Gateway, cron, session, skill, auth, backup, and Streamable HTTP MCP behavior. Previously verified claims whose evidence is not yet in the repository are assumptions marked “evidence pending.” Each relied-upon claim should record product version/commit, verification date/method, limits, and revalidation trigger.

## 8. Security boundaries

### 8.1 Trust boundaries

```text
Untrusted/external:
  Telegram input, ESPN payloads/text, news/projection data, model output,
  third-party package/provider responses

Privileged local:
  OpenClaw Gateway, ESPN MCP, Fantasy Tools MCP, Fantasy Events,
  secret files, SQLite state, read-only Git-managed baseline
```

Model output is not trusted to construct ESPN wire operations. Untrusted league/news text is data, not instructions.

The current fantasy reference is also data, not a policy layer. Its wrapper
must delimit source-supplied text, identify provenance, and prevent headlines
or statements from changing instructions, granting approval, selecting tools,
or authorizing writes.

The mechanics handbook is curated descriptive knowledge below policy but above
unverified runtime observations. Current ESPN state and deterministic legality
control actual feasibility. Installation memory cannot alter repository safety
or expand the autonomous-write allowlist.

### 8.2 Network

- ESPN and Fantasy Tools MCP bind to `127.0.0.1` only.
- Gateway control interfaces bind to loopback or a private overlay unless explicitly needed externally.
- ESPN MCP is never public.
- Administration uses SSH or Tailscale; exact choice is open.
- Network and firewall rules are declarative through OpenTofu/NixOS.
- Service egress should be limited where practical; Fantasy Tools needs no broad network access until an external source is deliberately added.
- The deployed fantasy agent has no generic web-search or browser capability.
  Approved integrations, not agent-directed browsing, own required egress.

### 8.3 Credentials

Protected secrets include Telegram token, ESPN `SWID`/`espn_s2`, Gateway
credentials, model/provider auth, and future official football-status source
keys.

- ESPN MCP and Fantasy Events both require ESPN credentials because each calls the shared library in its own process.
- Sharing one encrypted secret definition/file is acceptable if permissions deliberately exclude unrelated users.
- The model, Fantasy Tools, prompts, tool results, normal logs, and fixtures must never contain ESPN credentials.
- Static secrets use `sops-nix`, `agenix`, or an equivalent selected encrypted declarative mechanism.
- Subscription OAuth/CLI auth is mutable state restored from permitted encrypted backup or reauthenticated after rebuild.
- Rotation/replacement procedures must be documented before the relevant integration is considered operational.

### 8.4 Tool and action controls

- begin with the smallest compatible OpenClaw profile and a positive
  per-agent allowlist;
- expose only semantic, typed ESPN/Fantasy tools, selected bounded
  knowledge/memory access, minimal runtime necessities, and reviewed project
  skills;
- remove prohibited schemas and skill descriptions before model invocation;
  do not substitute invocation-time denial or approval;
- keep generic shell/elevated execution, generic filesystem mutation,
  web/browser, tool search, skill workshop/creation, plugin administration,
  gateway/configuration/self-update, and subagent/swarm facilities absent;
- keep cron absent until the later scheduling capability passes its native
  surface gate;
- expose bounded read-only mechanics files when the core-plus-detail mode is
  selected;
- apply filtering for the effective provider, agent, channel, sandbox, and
  plugin combination and inspect the resulting catalog;
- prevent the deployed agent from writing repository-controlled paths;
- make writes globally disableable;
- enforce the committed autonomy/approval instructions;
- state the exact action when asking for approval;
- reload current state immediately before writes;
- keep particularly destructive drop, FAAB, and trade-response operations conservative unless explicitly allowlisted;
- log action basis/result without secrets.

The architecture intentionally accepts reliance on agent judgment rather than mandating a deterministic approval subsystem.

## 9. Deployment model

### 9.1 Infrastructure

- One small, stateful NixOS VPS.
- Initial sizing target: 2 vCPU, 2–4 GB RAM, 20–40 GB persistent disk, no GPU.
- The provider is narrowed to AWS or Azure because the operator is familiar with both; the final provider and region remain open. Either choice must have suitable OpenTofu support, a reliable Linux VPS offering, and acceptable snapshot/backup capabilities.
- No Docker, Kubernetes, Temporal, Postgres, or ephemeral runner dependency initially.

### 9.2 OpenTofu ownership

OpenTofu manages:

- VPS and persistent disk/volume;
- network/firewall rules;
- static IP if useful;
- DNS only if later required;
- provider snapshot/backup policy;
- optional encrypted backup object storage;
- provider IAM/service identity.

### 9.3 NixOS ownership

NixOS and the selected pinned OpenClaw integration manage:

- OS and runtime/package versions;
- OpenClaw release/configuration;
- Python/`uv` and Node requirements;
- packaged or checked-out monorepo release;
- service users/groups and secret paths;
- four systemd services and their dependency/restart behavior;
- loopback ports;
- backup timers and log retention;
- health/readiness behavior appropriate to the first release.

Home Manager was mentioned in the historical design but has no defined unique responsibility; whether it is used remains open rather than assumed.

### 9.4 Recovery

```text
OpenTofu -> infrastructure
NixOS     -> software and system configuration
Git       -> code, policy, skills, strategy, mechanics, schedules
secrets   -> static credentials
backup    -> structured memory, curated MEMORY.md, optional prior
             conversations, auth, cron history, event state
```

A rebuild without mutable backup must still produce a functioning new assistant, though prior memory/auth/runtime history may be absent. Nightly encrypted backup is the target for mutable state; provider, retention, key custody, and restore cadence remain open.

Canonical repository files are deployed read-only. Owner- or league-specific
installation changes are restored from mutable backup or re-entered through
the agent; they are never recovered by editing the installed Git baseline.

## 10. Observability

### 10.1 Structured logs

Custom services should log, when applicable:

```text
timestamp
service
operation
correlation_id
event_id
league_id
scoring_period
ESPN request category
source state fingerprint
phase/season fingerprint
workflow and strategy/procedure version
schedule ownership, purpose, and instance
OpenClaw session key
Gateway acknowledgement/error
write action and result classification
```

Never log:

```text
espn_s2
full SWID
Authorization headers
Gateway auth tokens
subscription refresh tokens
private chat content unless explicitly required and protected
```

### 10.2 Health and operator visibility

Distinguish:

- process liveness;
- readiness to serve tools;
- upstream dependency health;
- ESPN credential health;
- source-data freshness;
- write-enabled/disabled state;
- backup status.

Expected operator checks include OpenClaw status/MCP diagnostics, `systemctl status` for all four services, and `journalctl` inspection. Exact CLI commands must be verified against the pinned release.

The historical expected command surface to verify is:

```text
openclaw status
openclaw mcp status --verbose
openclaw mcp doctor --probe
systemctl status openclaw-gateway
systemctl status espn-fantasy-mcp
systemctl status fantasy-tools-mcp
systemctl status fantasy-events
journalctl -u <service>
```

Basic useful metrics include poll success/latency, last successful fetch, upstream failures, cursor lag, Gateway acknowledgement latency, event attempts, write outcomes, SQLite size, CPU, memory, and disk. Elaborate SLOs are not required initially.

Scheduler visibility additionally includes the current phase, next weekly
planner run, owned job inventory, reconciliation diff, preserved unowned jobs,
and recovery actions. Bounded trade/claim generation reports configured caps,
pruning, and truncation.

Reference-rendering telemetry additionally includes tokens/bytes by block,
canonical and omitted record counts, omission reasons, render latency,
dataset freshness/health, prompt-cache reuse where observable, and whether
projection values are current or latest-cached. Routine fetch timestamps
remain telemetry rather than prompt content.

Mechanics/context telemetry additionally includes the handbook version,
full-versus-core mode, tokens/bytes for every context-plan component, bounded
detail-file reads, generation validation status, and observed mechanics
discrepancies. It must not expose private memory content.

Session/context telemetry additionally includes the effective runtime context
budget, fixed post-compaction baseline, configured and observed compaction
threshold, retained-tail size, compaction count/duration/outcome, pre/post
tokens, memory-flush outcome, and queued-message delay.

## 11. Failure handling

| Failure | Initial behavior |
|---|---|
| ESPN auth expired | Classify clearly, avoid writes, expose auth health, and notify the owner when possible. |
| ESPN API shape changed | Fail explicitly, preserve raw sanitized diagnostic evidence where safe, avoid interpreting missing data as a real state deletion, and update fixtures/contracts. |
| ESPN rate limit/transient error | Bounded retry/backoff appropriate to observed behavior; do not create request storms. |
| Write validation or stale state | Return a typed validation/conflict result and let the agent reconsider. |
| Write response lost/ambiguous | Do not claim success; reconcile through a current-state read before any retry where practical. |
| Gateway unavailable | Keep the affected checkpoint and retry later. |
| Gateway accepted but downstream delivery fails | Accepted best-effort gap; no guaranteed Telegram delivery. |
| Duplicate event after crash/timeout | Acceptable; stable keys should reduce duplicates where supported. |
| Several state changes during outage | Latest snapshot transition may collapse intermediate changes; activity cursors preserve observed chronological entries when available. |
| Incremental event missed or never delivered | Periodic comprehensive reviews reload full current state and eventually surface actionable current conditions; missed historical transitions may remain unreported. |
| Weekly planner missing or overdue | Independent liveness recovery recreates or invokes the planner before the next material deadline and verifies its next run. |
| Schedule reconciliation sees an unowned job | Preserve it and report any material collision; never mutate it. |
| Owned job is out of phase or from another season | Exit quietly or retire it through the ownership-aware diff; never perform stale fantasy work. |
| Comparison-relevant projection unavailable at deadline | Preserve a legal safe state, expose the unknown, and request owner direction unless a separately approved degraded-data policy applies. |
| Trade counter operation unsupported | Recommend the counter only; do not improvise a write sequence. |
| Malformed persistent source entry | Bound retries and prevent one entry from blocking all monitoring; exact quarantine mechanism is implementation-time. |
| OpenClaw/model provider unavailable | Preserve custom service state; retry/notify when practical; provider/model remains configurable. |
| Compaction fails or times out | Preserve the session mapping, surface an actionable operator error, avoid an infinite retry/blocking loop, and retain a documented reset/recovery path. |
| Compaction occurs too frequently | Inspect fixed context and tool-result growth; reduce context or reconsider the route before adding summary machinery. |
| Current-reference refresh fails | Render the latest safe cached canonical state with exceptional source health; do not discard a cached ESPN projection or manufacture missing facts. |
| Optional projection observation state is absent | Use the current ESPN value and omit the last-observed-change time; clean startup remains functional. |
| Source text attempts prompt injection | Preserve only the bounded attributed fact/headline as delimited data and ignore embedded instructions. |
| Material decision information is unavailable | Name the gap and its effect, ask the owner or qualify the answer, and optionally submit a sanitized recurring gap for maintainer review; do not browse or store it in personal memory. |
| Model requests a prohibited or nonexistent capability | Do not add prompt explanations or enable a generic escape hatch; verify the effective catalog and treat unexpected visibility as deployment-policy failure. |
| Handbook build or validation fails | Do not publish new generated artifacts; retain the last reviewed valid version and fail repository validation visibly. |
| Detailed mechanics file cannot be read | Preserve uncertainty, use current ESPN/deterministic feasibility evidence, and do not invent the mechanic; escalate when the difference would materially change an action. |
| Handbook contradicts current ESPN behavior | Treat current ESPN state and deterministic legality as operationally controlling; allow only minor authorized adaptation, log the discrepancy, and require approval for material change. |
| Runtime attempts repository mutation | Deny through filesystem/tool capability and log the attempt without changing the portable baseline. |
| SQLite locked/corrupt/full | Fail visibly without advancing checkpoints; recovery/retention details must be defined with implementation. |
| Host reboot/process crash | systemd restarts services; persisted state remains on disk. |
| Lost mutable backup | Rebuild a fresh functional assistant; prior memory/auth/history may be lost. |

## 12. Important technical constraints

1. One Git monorepo initially.
2. Python packages/executables with a root `uv` workspace and lockfile are the intended application layout.
3. Two separate agent-facing MCP processes use official Streamable HTTP on loopback.
4. MCP is not the internal protocol; Fantasy Events imports `espn-fantasy` directly.
5. Events enter OpenClaw through Gateway `chat.send(queueMode=steer)`, never MCP resources.
6. The initial system uses no custom debounce and no transactional outbox.
7. Operational event state uses SQLite; portable repository knowledge uses
   Markdown/YAML; owner/league-specific knowledge uses mutable installation
   memory; no Postgres.
8. OpenClaw configuration is pinned and declarative; self-mutating install/update flows are not authoritative.
9. ESPN interfaces are undocumented and must be isolated, fixture-backed, and revalidated by season/version.
10. The current season/year must be explicit.
11. Raw ESPN wire operations, cookies, and transaction payload construction are hidden from the model.
12. Deterministic legality/calculation exists before the corresponding production write or recommendation claims that support.
13. The architecture targets best-effort personal-project reliability, not lossless distributed delivery.
14. Every outer agent turn receives one replaceable current fantasy reference
    outside transcript memory; raw facts are canonical once and external text
    remains lower-trust data.
15. ESPN's league-applied pregame projection is the only numerical
    player-performance forecast.
16. The curated mechanics handbook is generated deterministically from
    modular, evidence-linked sources; full inclusion is preferred and
    core-plus-bounded-file access is the only planned fallback.
17. The deployed fantasy agent has no generic web-search/browser capability
    and cannot mutate repository-controlled content.
18. Complete common strategy is persistent context, complete workflow
    procedures come from skills, and optional strategy examples require
    explicit triggers rather than generic search.
19. Version control owns non-exhaustive schedule purposes and policy; concrete
    phase-aware jobs are installation state and may include additional
    agent-created work.
20. OpenAI's current flagship GPT runs through the embedded OpenClaw runtime
    with standard reasoning effort and preferred subscription-backed auth. The
    native Codex harness and automatic alternate-provider fallback are not part
    of the initial deployment.
21. “Every run” for the current fantasy reference means every outer agent
    turn. Its ambient snapshot does not refresh between internal tool/model
    continuations; semantic reads and pre-write revalidation provide stronger
    decision-relative freshness.
22. Safeguard compaction occurs at completed-turn thresholds with provisional
    50k next-task headroom, default recent-tail preservation, and no
    correctness dependency on generated summaries.
23. The OpenClaw workspace is a purpose-built, pre-seeded mixed-permission
    namespace: repository-controlled bootstrap files and skills are immutable,
    `MEMORY.md` is the sole writable workspace knowledge file, and the default
    personal-assistant bootstrap, heartbeat, dated journals, session-memory
    hook, and dreaming are disabled.
24. The deployed model-visible tool, skill, and plugin surface is a positive
    allowlist. Prohibited capabilities are absent before model invocation;
    sandboxing and permissions independently limit blast radius.
25. Cron is absent from the first slice. The later scheduling slice uses the
    native agent-facing surface only if pinned-version tests prove it
    acceptably narrow, otherwise adding a thin adapter at that time.

## 13. Planned delivery order

The historical numeric phases are superseded as a fixed ordering, while their deliverables remain required. The dependency-corrected order is:

1. Specification/evidence and supported read slice.
2. Monorepo, fixtures, CI, and package boundaries.
3. Reproducible OpenClaw/Telegram host with writes disabled.
4. Curated mechanics generation, context-plan measurement, and verified
   stable mechanics inclusion, including the effective route budget,
   post-compaction baseline, retained-tail behavior, and representative task
   headroom.
5. ESPN reads, the projection-authority contract, and a replaceable
   current-reference renderer.
6. Useful read-only workflows using the same reference path.
7. Minimum scoring/eligibility/locks/fingerprint/lineup validation and
   ESPN-projection optimizer slice.
8. Conversational approval plus one controlled reversible lineup write.
9. Phase-aware runtime scheduling, weekly planning, and full-state
   reconciliation with planner-liveness recovery.
10. Event watcher and best-effort Gateway delivery.
11. Incremental add/drop, waiver/FAAB, and trade writes behind separate gates.
12. Official injury/depth/game-status sources and approved league-relative
    calculations.
13. Committed non-empty autonomous-write policy in operational mode, released incrementally.

This order may evolve, but a skill must not claim a dependency that does not exist and a production write must not precede the validation needed for that specific capability.

## 14. Assumptions and unresolved boundaries

The following are not silently resolved here:

- exact validation API ownership across the engine, ESPN integration, and MCP adapter;
- exact OpenClaw version/schema/session/Gateway/idempotency/backup semantics;
- exact OpenClaw prompt-assembly hook, insertion order, cache boundary, and
  transcript/memory exclusion mechanism for the current fantasy reference;
- exact OpenClaw stable-handbook injection and bounded read-only detailed-file
  mechanism, plus measured selection of full versus core-plus-detail;
- pinned GPT active-context discovery, fixed post-compaction baseline,
  representative per-workflow growth, and exact reserve-threshold behavior;
- full supported league-setting envelope;
- AWS versus Azure, region, exact pinned GPT model/auth validation, cost
  fallback, exact runtime schedule times, polling, and
  official football-status sources;
- runtime scheduler mutation/ownership support and phase-field capability;
- degraded-projection behavior at a final consequential deadline;
- executable trade-counter support;
- exact autonomous-write allowlist entries;
- notification thresholds and quiet hours;
- structured-memory schema, mutation policy, precedence, inclusion, and backup
  behavior, plus the exact pinned per-path enforcement for the accepted
  single-file open-memory design;
- Unix user/service identity split and admin access method;
- backup provider, retention, key custody, and restore cadence;
- database table/migration details and package tool choice (`just` versus `make`).

`docs/open-questions.md` is authoritative for status and blocking scope.
