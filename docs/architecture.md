# System Architecture

**Status:** Living. Tense carries what is built and what is planned, so a
change fixes the prose it made untrue and leaves the rest alone. The code
remains authoritative for what exists.

## 1. Architectural drivers

The system is optimized for one personal ESPN league, one mobile conversation, a small stateful VPS, rapid end-to-end usefulness, and modest operational risk. It favors maintained host capabilities and small deterministic services over a custom agent platform. Reliability should address ordinary failures without recreating enterprise messaging infrastructure.

The architecture must preserve these boundaries:

- OpenClaw owns agent hosting, conversation/session behavior, Telegram, scheduling, model access, skills, and MCP client behavior.
- Custom code owns ESPN Fantasy integration, approved non-ESPN-Fantasy data
  integration, deterministic fantasy computation, canonical source state,
  current-reference assembly, and event observation.
- MCP is the agent-facing tool boundary, not the internal service-to-service protocol.
- ESPN wire formats never enter model-visible context. ESPN credentials enter
  it only during an explicit owner-initiated private-chat initialization or
  rotation message; they are masked before any transcript write and never
  echoed into tool results, normal logs, repository files, or fixtures.
- One installation is durably bound to one owner-confirmed ESPN
  fantasy-football league; ordinary tool calls cannot select another league.
- Portable behavior, mechanics, strategy, safety policy, skills, schemas, and
  defaults are versioned; installation-specific owner and league knowledge is
  mutable state.
- Current fantasy facts are rendered as a replaceable, lower-trust reference
  outside conversation history and memory.
- ESPN's current league-applied pregame projection is the main input to every
  player forecast, and another input or method is used where it improves one
  (ADR 0192). The chance a player plays is this system's own.
- A curated mechanics handbook supplies stable generic fantasy/ESPN semantics;
  current ESPN state supplies league-selected values and actual feasibility.
- The deployed agent cannot mutate the repository baseline and has no generic
  web-search or browser capability.
- The model sees a positive-allowlisted purpose-built capability catalog;
  prohibited tools and skills are removed before model invocation rather than
  left visible behind permission failures.
- Agent turns stay short. A turn spans one input through its final output,
  including internal tool calls and model continuations. An event joins a turn
  already running, but an owner message waits for a running injected turn to
  end, so turn length governs how quickly the owner is answered. Nothing may
  park a turn awaiting human input.
- A turn's final reply is the only thing that reaches the owner, and silence is
  an explicit act. A turn that did not begin with an owner message ends in
  silence unless the agent decides the outcome is worth reporting.

## 2. System context

```text
Owner
 │ Telegram conversation, commands, approvals, notifications
 ▼
OpenClaw Gateway and main agent session
 ├── embedded OpenClaw agent runtime
 │    └── OpenAI flagship GPT through subscription-backed auth
 ├── OpenClaw scheduler               # command jobs set through the plugin's jobs tool
 ├── read-only workspace policy, strategy, mechanics, and skills
 ├── directive and observational installation memory
 ├── current fantasy reference renderer
 ├── MCP stdio ──> ESPN Fantasy MCP ──> shared espn-fantasy library ──> ESPN
 ├── MCP stdio ──> Fantasy Data MCP ──> shared fantasy-data library
 │                                      └── approved non-ESPN-Fantasy sources
 └── MCP stdio ──> Fantasy Tools MCP ──> fantasy-engine
 ▲
 │ Gateway agent(one labelled-text message per look), best effort
Fantasy Events ──> the recorder's history
                    ▲
Fantasy Recorder ───┘
       ├── espn-fantasy ──> ESPN Fantasy league API
       └── fantasy-data ──> NFL.com weekly reports and other approved sources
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
- per-request queue behavior for user messages and event delivery;
- MCP client/tool filtering;
- skills and native commands;
- timing, persistence, and run history for scheduled jobs.

Constraints:

- OpenClaw must be pinned declaratively.
- Product/version-specific behaviors must have a dated evidence record or compatibility test.
- The native Codex harness must not claim the initial model route. The exact
  configuration must fail visibly rather than silently changing agent
  runtimes.
- OpenClaw must not receive ESPN credentials during ordinary fantasy
  operation. The accepted exception is an explicit initialization or
  credential-replacement message from the authorized owner's private Telegram
  chat. OpenClaw and the model may receive that message, but must not repeat
  its values.
- Generic web search, browser, shell, and elevated tools are unavailable to
  ordinary fantasy workflows. External data enters only through approved
  bounded integrations; installed mechanics detail is read through bounded
  read-only workspace files.
- Start from the smallest compatible profile and expose only required
  semantic tools, bounded knowledge/memory access, minimal runtime
  necessities, and reviewed project skills. Tool search, skill workshop,
  plugin administration, gateway/configuration/self-update, and subagent/swarm
  facilities are absent. Filesystem mutation is absent except for the
  workspace-scoped memory tools that are admitted.
- The host messaging tool is denied, so a turn's final reply is the agent's
  only voice. No synchronous question tool is allowlisted, because such a
  tool pauses the turn while incoming work queues behind it.
- The pinned release must be 2026.2.23 or later, which excludes a published
  permission auto-approval bypass driven by untrusted tool-call metadata.
- Tool policy removes unsupported schemas before the model call. Sandbox,
  filesystem, credential, service, network, and approval controls remain
  independent backstops.

### 3.2 `espn-fantasy` library

This is the sole custom owner of ESPN Fantasy league-API wire integration used
by ESPN Fantasy MCP, Fantasy Tools MCP, and Fantasy Recorder.

Responsibilities:

- read the confirmed single-league installation profile and protected mutable
  `SWID`/`espn_s2` bundle through injected configuration and credential
  providers rather than reading process environment directly;
- stage, validate, and atomically initialize or replace the credential bundle;
- one shared ESPN HTTP adapter owning the stable versioned request
  profile, required cookies, timeouts, conservative request budgets, bounded
  concurrency, shared persistent cache/ETag revalidation, endpoint-local pacing,
  retry/backoff/cooldown, and credential-health classification;
- endpoint/view discovery encapsulation;
- response parsing and normalized ESPN-facing models;
- semantic read implementations;
- semantic write payload construction and upstream response classification;
- redaction and error normalization at the integration boundary;
- current-season/league parameters;
- naming an unacknowledged write as its own outcome rather than a failure.

Its public application API is semantic and normalized. It must not mirror raw
ESPN endpoints, but it also must not copy model-facing MCP schemas one-for-one.
ESPN Fantasy MCP translates concise tool requests and bounded results while
Fantasy Recorder calls the same use-case-oriented library surface directly.

Connection health initially distinguishes `not_configured`, `unknown`, `valid`,
`suspected_invalid`, `invalid`, and `upstream_unavailable`. Status codes alone
do not prove expiration: classification can combine recognizable login or
invalid-session behavior, a bounded retry, recent success, and a configured
private-league probe.

The HTTP adapter sends the HTTP library's own `User-Agent` and the
meaningful current ESPN Fantasy application headers. It does not claim to be a
browser or reproduce a browser header set or fingerprint. It sends only `SWID`
and `espn_s2`, leaves transport headers to the HTTP library, and omits
fabricated navigation, client-hint, fetch-metadata, and priority headers. ESPN
Fantasy MCP and the recorder never construct ESPN headers independently. ESPN's Site host is read with no credentials.

Eligible reads use a short-lived process-local hot cache plus shared
persistent canonical/cache state and exact-request ETag revalidation.
Callers supply a maximum acceptable age. A short expiring per-key refresh
lease or equivalent SQLite coordination prevents avoidable simultaneous
refreshes by ESPN Fantasy MCP and the recorder. The shared
cache is injected through an optional repository interface so
`espn-fantasy` remains independently packageable.
Valid `Retry-After` and `Polling-Interval` values are honored only where they
are actually returned and applicable. Otherwise retry-safe failures use capped
exponential backoff with jitter and a bounded attempt count. Repeated `429`,
ambiguous `403`, or service failures enter a per-process cooldown. An
unknown-outcome write is reconciled before any retry.

`espn-api` is a reference implementation, endpoint discovery aid, behavioral comparison target, and source of test ideas. It is not the project's permanent domain model.

### 3.3 ESPN Fantasy MCP service

An OpenClaw-owned local stdio child process. It has no listening port, remote
transport, or MCP OAuth requirement. OpenClaw may cache it for a session and
retire it after idle time or runtime cleanup.

Responsibilities:

- expose typed, semantic `espn_*` tools to the agent;
- convert tool requests into `espn-fantasy` library calls;
- expose connection status, initial single-league setup, and later credential
  replacement without exposing submitted values;
- shape and bound model-visible outputs;
- exclude secrets and ESPN wire details;
- enforce tool-schema validation and the global write-disable setting;
- report typed validation, upstream, and unknown results.

It must not expose a generic ESPN request or arbitrary transaction-payload tool.
Ordinary tools omit league ID and use the confirmed installation profile.
Initialization accepts an owner-supplied league ID only while unconfigured.
It verifies access to that league and records the authenticated team/owner
identity. Credential replacement cannot change the league and must match that
recorded identity. Candidate values are staged and atomically installed only
after success. A later league change requires a separately designed,
owner-confirmed reconfiguration path.

Stdout is reserved for MCP protocol traffic. Diagnostics use stderr and the
normal structured logging path with credential redaction.

### 3.4 `fantasy-engine` library

A pure or mostly pure deterministic domain/calculation library.

It knows fantasy football and nothing about the assistant that runs on top of
it. When work happens, which procedure answers a situation, and what a
scheduled job is called are the deployed agent's instructions to carry, not
values for a library to hold.

Responsibilities:

- pure identity-matching/confidence primitives over supplied source records;
- league scoring calculations;
- eligibility and lineup-slot rules;
- player locks and game-time rules;
- legal lineup enumeration and validation;
- lineup optimization and objective modes;
- legal scenario comparison using ESPN projection values;
- the chance a player misses his club's coming game and each one after it;
- the preseason conversion of ESPN's season projection on the ADR 0035 measured
  flat positional factor and its deep-quarterback tier, emitting raw value,
  factor, and converted value together;
- pre-draft value board: the draft-depth estimate read from ESPN's rank as a
  market ordering, the positional replacement baselines that depth implies,
  player ordering by value over replacement, and refusal of a lineup starting
  more than one quarterback rather than a board that mis-ranks them (ADR 0036);
- tier sheet over that board (ADR 0037): tier boundaries cut where a gap
  exceeds the multiple of the median gap in a neighbourhood within position and
  carrying that gap in points, the owner's snake pick numbers, the tiers the
  market is expected to exhaust before the owner's next pick, and the widest
  board-versus-ESPN-rank disagreements;
- roster-state fingerprints;
- available-player ranking;
- positional market survey: available-pool distribution, replacement baseline,
  outlier gap, and per-team positional depth/bye/availability coverage over a
  bounded week horizon;
- coverage-horizon and bye/absence calculation;
- complete roster-change simulation;
- the best lineup reachable from the roster and the available pool this week,
  with what each player it needs from the pool adds and who to fall back on
  for him, which `week_targets` reads;
- waiver order model resolution, waiver period including the "no waivers"
  setting, current league-wide order, post-claim position, and computable need
  signals for the teams that can take a player before a claim executes;
- the NFL game models: one shared box score for the rest of an NFL game, from
  kickoff or a live down, drawn from fitted data shipped in the package
  (ADR 0164). Live matchups use the play-by-play model, and the engine
  keeps the week's draws so that a play redraws one game (ADR 0167);
- simulated managers, who set each team's lineup at each kickoff and add a
  free agent where a starter cannot play, on the same draws (ADR 0200);
- the backup estimate: the figure ESPN can be expected to give a starter's
  likely replacement if he is ruled out, rebuilt on ESPN's projection
  arithmetic from the requested week's lines and the club's last completed
  game before it. The projections tool also accepts a named replacement
  or an absence scenario for the offense, with individual estimates for
  measured changes in target share (ADR 0147).
  The players list gives the estimate behind any starter or just those
  in doubt (ADR 0106, ADR 0115, ADR 0144);
- claim building for `acquisition`: the ordered claim list for the next
  waiver run, from the week's lineup needs and the bench pickups, drops
  assigned least valuable first;
- recent-result surprise: per-player actual-versus-in-force-projection
  difference for one scoring period, two-tailed selection of the largest
  departures in each direction scaled by the miss usual for the position and
  projection, and ownership tagging, emitting actual,
  projection, and difference as separate components and never a composite
  score;
- deadline budgeting: expected process duration against the earliest binding
  lock among the players a decision touches, and consequence ordering of a
  write sequence;
- FAB context and bid-bound validation;
- roster-surplus and trade/waiver analysis;
- bounded trade-package generation;
- season odds: every team's chance of the playoffs, a first-round bye and the
  title, from playing the rest of the season out under the league's seeding
  and bracket rules, deterministic for a given seed;
- conservative bye-elimination calculation beside ESPN's own clinch status,
  which together are the league's competitive state rather than the platform
  phase the agent reads from the calendar;
- fantasy-domain transaction legality.

The engine provides evidence and legal candidates. The agent remains responsible for synthesis and judgment.
The shared state/repository layer stores canonical cross-source identity joins;
the engine may calculate match evidence but does not fetch or own source state.

**Write-path boundary:** The engine is not on the write path, and no component
that submits to ESPN imports it. Domain legality reaches a write through
candidate generation rather than a pre-submit gate: the engine enumerates the
legal set and selection happens within it. Input-schema validation and the
global write disable belong to the MCP adapter, and state reload, payload
construction, and response classification to `espn-fantasy` (ADR 0045).

### 3.5 Fantasy Tools MCP service

An OpenClaw-owned local stdio child process with no listening port. It remains
separate from ESPN tools but follows the same OpenClaw-owned lifecycle.

Responsibilities:

- expose typed `fantasy_*` calculation tools;
- adapt model-facing schemas to `fantasy-engine` calls;
- return quantitative results, constraints, provenance, and source fingerprints;
- prevent combinatorial tools from returning unbounded result sets; and
- read its own sources, and will take any of those inputs from the agent
  instead when it passes one.

It is a separate process from both data MCPs. Separate Unix users remain
optional pending actual privilege needs.

### 3.6 Fantasy Events service

A long-running asynchronous systemd service.

Responsibilities:

- read the history Fantasy Recorder keeps (§3.17) and nothing else: it holds
  no ESPN login, reads no source itself, and does not call MCP;
- look at the history every few seconds for what it kept after the bound
  league's cursor;
- write what it found as one labelled-text message;
- deliver events directly to OpenClaw Gateway with its `agent` method;
- advance the cursor once delivery is acknowledged, and keep it after an
  ordinary delivery failure to retry later; and
- avoid repeated unchanged notifications.

#### One source per event

ADR 0076 lists the events, and ADR 0132 where in the history each is read.
Every event is detected from one kind of record, so no two views of the same
move are ever matched: a trade's acceptance comes from the pending view, a veto
from the vote, and its execution from the rosters.

### 3.7 Versioned OpenClaw workspace

Planned content:

```text
openclaw/workspace/
├── AGENTS.md
├── SOUL.md
├── IDENTITY.md                 # optional if a product identity is selected
├── fantasy-strategy.md
├── mechanics/
│   ├── full-handbook.md
│   ├── always-present.md
│   └── modules/
├── strategy-examples/
│   └── explicitly-triggered-do-dont-cases.md
└── skills/
    ├── audit_lineup/SKILL.md
    ├── weekly_roster/SKILL.md      # composes the next three
    ├── week_targets/SKILL.md
    ├── bench_review/SKILL.md
    ├── acquisition/SKILL.md
    ├── waiver_results/SKILL.md
    ├── find_trades/SKILL.md
    ├── evaluate_trade/SKILL.md
    ├── league_event_review/SKILL.md
    └── owner_setup/SKILL.md
```

This `AGENTS.md` is not the repository's own agent guidance file, which sits at
the repository root and addresses maintainers and coding agents. The two share
a name, have different audiences, and carry different trust levels: this one is
repository-controlled content the deployed agent must never modify, while the root file is ordinary developer
documentation that no deployed component reads. An edit landing on the wrong
path is security-relevant rather than cosmetic, and neither file may absorb the
mechanics handbook.

The workspace is a purpose-built agent package, not OpenClaw's mutable
personal-assistant home. Pre-seed it and disable the starter bootstrap ritual.
Replace the stock `AGENTS.md` rather than extending it. `AGENTS.md` contains
the concise operating contract and standing authority; `SOUL.md` contains only
the short conversational posture. Policy has no file of its own. Only the
recognized bootstrap set composes into every run, so a separate policy file
would depend on the unresolved stable-context mechanism that carries strategy
and mechanics, and safety and authorization rules that might not be present are
worse than none. `USER.md` is the writable directive memory layer described in
§3.11. `HEARTBEAT.md` is absent, since the heartbeat is off (ADR 0080).
`TOOLS.md` is unused initially, and `BOOTSTRAP.md` is absent. Blank read-only
placeholders may be packaged only if the pinned release otherwise emits
missing-file markers.

Total bootstrap injection is capped, and files exceeding budget are truncated
silently in the injected copy. `agents.defaults.bootstrapMaxChars` and
`agents.defaults.bootstrapTotalMaxChars` are pinned explicitly, and packaging
verifies that injected size equals raw size for every bootstrap file. The total
cap is shared between memory, bootstrap policy, and mechanics inclusion, so
handbook sizing under §3.9 directly constrains memory headroom.

Ownership rules:

- global invariant behavior and tool-use rules belong in the global policy layer;
- the default write stance and portable conduct constraints have one
  authoritative version-controlled policy home, which is `AGENTS.md`;
- authority the owner grants for later lives in the agent-written approvals
  record, `APPROVALS.md` (ADR 0101);
- personal preferences, house rules, league conventions, and other
  owner/league-specific knowledge belong in mutable installation memory;
- persistent strategy context contains complete common researched principles,
  boundaries, and important rationale;
- mechanics files contain generic descriptive knowledge, not policy or active
  league values;
- skills contain complete workflow procedures and workflow-specific strategy
  and link to policy rather than duplicating weaker safety rules;
- optional strategy examples are narrow, read-only, and consulted only through
  explicit triggers in an owning skill.

The installed OpenClaw workspace is a mixed-permission namespace. Repository
bootstrap files, mechanics, strategy, and skills are read-only to the
deployed agent, enforced per file rather than by mode bits.
Root `USER.md` and `MEMORY.md` are individually writable installation files,
written through the workspace-scoped tools; no dated `memory/`
journal, `DREAMS.md`, or other writable workspace knowledge path exists. They
are not part of the versioned tree above, which holds only what is read-only to
the agent: their placeholder content is seeded from beside it, so that a
checkout is never itself a workspace and the agent's own memory cannot land in
version control. OpenClaw runtime/index state is a separate
mutable installation component. The exact pinned mount/sandbox mechanism is
verified against a dedicated host.

### 3.8 Current fantasy reference renderer

The renderer is a required logical boundary. The repository-shipped context
plugin gives each outer turn the reference from the runtime's prompt-build
hook, at the end of the system prompt; it is not an ordinary mutable rules file.

Responsibilities:

- assemble the latest available canonical league, player, game,
  availability, projection, event, and source-health records whenever the
  recorder's history changes, ahead of the turn that reads them (ADR 0158);
- read what the recorder last kept from its history, asking no source for
  anything;
- render labelled facts after completed conversation history and before the
  latest user, schedule, event, or callback input;
- keep the reference outside transcript persistence, memory, and compaction;
- order blocks from slow-changing configuration through volatile state and a
  final freshness/health ledger;
- apply deterministic player relevance, event materiality, retention, and
  omission rules;
- emit every raw fact canonically once and add only approved non-obvious
  deterministic summaries;
- delimit all source-supplied text as untrusted data; and
- expose size, omission, freshness, cache, and render telemetry.

The renderer consumes normalized models and application operations; it does
not own ESPN or other provider wire behavior and never calls MCP.
`fantasy-reference.service` keeps its latest rendering in a file, which the
plugin reads for an owner's message. The plugin runs the renderer itself for an
event's or a scheduled job's turn, and where that file is missing or old. It must not create another public agent tool merely to make
ambient facts available. Every source fact it renders remains independently
retrievable through ESPN Fantasy MCP or Fantasy Data MCP.

The retained field contract is defined in `docs/product-spec.md` §5.4.1.
Rejected-candidate rationale remains in `docs/context-plan.md` §5, not in the
default prompt.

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

`knowledge/strategy.md` is the source of the common strategy, and the plugin
puts it in every prompt as written. A workflow's procedure is the text of its
skill. The deployed agent queries neither; packaging supplies them through
persistent context and skill activation.

### 3.11 Session history, compaction, and open-memory boundary

The main session is rolling, but old conversation is not an operational source
of truth. OpenClaw compaction summarizes an older prefix after a
successful completed turn and retains a verbatim recent tail. The summary
supports conversational continuity only.

Compaction runs in safeguard mode (ADR 0077), after the reply is delivered,
with its recent-turn preservation, tool-call pairing, and quality guard. A
faster model writes the summary and about 30,000 recent tokens stay verbatim
(ADR 0087). The release compacts at 85% of the 272,000-token route
whatever the reserve, and a turn that crosses that line inside a tool loop
compacts before its next model request instead (ADR 0162). A post-compaction
baseline is the fixed context plus the kept history and summary, at most about
a quarter of the route, which leaves room for a meaningful next task without
compacting after every ordinary exchange.

Do not introduce model-selected manual compaction or a parallel background
compactor. Compaction and incoming work share a serialized session lane; new
messages wait when steering is unavailable. The optional mid-turn pressure
precheck remains off initially. Each workflow instead bounds tool results and
must complete from a measured post-compaction baseline without planned
summarization.

No current fact, exact approval, pending action, scheduler record, event
checkpoint, or write outcome depends on old transcript text or a generated
summary. Immediate proposals and follow-ups remain protected by the recent
verbatim tail; durable operational state uses its owning component. An approval
given for later is recorded in `APPROVALS.md`, which the context plugin adds to
every turn's system context with expired entries left out, so compaction never
reaches it (ADR 0101).

Agent-editable memory is separate from compaction and consists of exactly two
root files included in normal embedded-runtime context. They divide by
grammatical mood and authority rather than by topic:

- **`USER.md`** holds imperative directives, which are complied with. It uses
  OpenClaw's built-in user-model format: one instruction per entry, with
  `observed:` date and `active`/`superseded` status, superseded in place with
  the retired entry kept adjacent to its replacement. Owner preferences, player
  and team priorities, and league conventions ESPN does not model live here.
- **`MEMORY.md`** holds declarative observations, which are weighed rather than
  obeyed. Manager tendencies, tentative inference, and low-stakes recollection
  live here. It is a notebook, not a log: no routine conversation summaries,
  tool output, raw external text, current facts, approvals, pending work,
  generic fantasy knowledge, or player/team affinities belong there.

Neither file restates a fact ESPN supplies. Settings ESPN enforces arrive as
authoritative league state; duplicating them in memory would create a stale
second copy of a canonical fact. Where a value must be read by a deterministic
component it is installation configuration or state, not memory — memory is
what the model reads, and the product adds no deterministic enforcement of
memory contents.

Memory holds only what the owner means to hold after the matter in hand: a
request about what to do right now is followed and not stored, and the agent
asks when it cannot tell. Routing what is kept is the
agent's responsibility rather than the owner's. The owner states
information conversationally and the agent selects the layer by mood, naming
its choice when the classification is not obvious and asking when intent is
unclear. Where ambiguity survives, the item is stored as an observation: a
misfiled observation would be obeyed without scrutiny, while a misfiled
directive is merely weighed.

The agent reads before editing and replaces or retires stale or duplicate
entries. Tentative inference is labeled, temporary notes retain source, scope,
and a review or expiry condition when relevant, and entries distinguish
owner-stated from agent-inferred provenance so the agent revises its own
inference without silently overwriting owner statements. Observational memory
remains lower authority than explicit current direction, directive memory,
repository policy, and authoritative current state.

Neither file uses pre-seeded fixed headings; the entry format is the schema,
and guidance about qualifying content and granularity lives in memory policy
prose rather than in scaffolding that permanently consumes injected budget.
There is no memory schema engine, field registry, memory write tool, or
knowledge-graph store.

Dated notes, the session-memory hook, dreaming, and `DREAMS.md` are absent
through configuration and filesystem lockdown rather than prompt instruction,
and the prompt content this project authors does not enumerate them. No memory plugin loads, so there is no memory search. Budgets are set from measured seed output
rather than chosen in advance, governed by attention hygiene rather than token
cost.

Pre-compaction memory flush is disabled. It was intended as a
context-usage-triggered safety net writing only `MEMORY.md`, and the pinned
release cannot be pointed at that file; the safety-net rule carries the reason and
what re-enabling would require.

### 3.12 `fantasy-data` library

This is the shared application boundary for approved current football data
outside the ESPN Fantasy league API. The boundary follows the data product,
not the provider's corporate identity: an ESPN-operated general NFL status
feed still belongs here when it is not part of the Fantasy league API. The
exception is the game summaries and scoreboards behind ESPN Fantasy MCP's
estimate of ESPN's coming projections, which `espn-fantasy` reads through its
own adapter so that they share its pacing and persistent cache.

Responsibilities:

- an HTML client/parser for the latest NFL.com weekly injury report;
- a JSON client/parser for ESPN's general NFL news endpoint, retaining
  headline, description, publication time, and tagged athlete/team identity,
  and dropping video and premium items;
- an optional player-scoped client for ESPN's fantasy news endpoint, used for
  on-demand depth on a player under evaluation rather than ambient context;
- an HTML client/parser for NFL.com's complete current game-day inactive
  publication, retaining offensive, defensive, and special-teams source rows;
- JSON clients for ESPN's general NFL listed depth, read on demand a club at a
  time, and its transaction feed, read for the week's moves at the positions
  a fantasy lineup starts, both from the Site host;
- provider authentication and source-specific pacing where required;
- normalized attributed records with provider, authority, effective time,
  observed time, freshness, coverage, and health;
- semantic reads and explicit bounded refresh operations;
- source-authority reconciliation inputs without simple last-write-wins;
- identity evidence needed to join source records to canonical players; and
- secret-safe error normalization.

It must not become a generic web-search, arbitrary URL, article-retrieval, or
provider-request facility. ADRs 0025–0026 select the initial source set. Exact
canonical records, identity confidence/fallback behavior, and first
source-neutral MCP schemas remain blocked;
the dated public-access/terms and fixture-use release check is recorded for
NFL.com and remains open for ESPN.
Official and provisional attributed records remain distinct; there is no
initial social-reporting adapter.

### 3.13 Fantasy Data MCP service

An OpenClaw-owned local stdio child process with the same no-port lifecycle as
the other MCP adapters.

Responsibilities:

- expose typed reads of non-ESPN-Fantasy current data;
- expose explicit refresh operations only where a workflow needs provider
  state newer than the canonical cache;
- shape attributed model-visible results with authority, freshness, coverage,
  missing, cached, and degraded semantics;
- ensure every non-ESPN-Fantasy fact retained in the current reference is
  independently retrievable through a semantic tool; and
- exclude raw provider requests, broad search, secrets, and unbounded prose.

The server imports `fantasy-data`; Events and reference preparation do not call
it.

### 3.14 `fantasy-state` shared repository

This project-local application/storage layer composes the independently
packageable source integrations without moving their provider behavior into a
database package.

Responsibilities:

- canonical current league, player, game, availability, projection, event, and
  source-health records;
- provider-native current inactive rows scoped by season/week/game, including
  rows that do not join to an ESPN fantasy player;
- cross-source identity joins and authority-bearing provenance;
- cache identity, freshness metadata, ETags, observed-change metadata, and
  safe latest-cached state;
- short expiring per-key refresh coordination and write-driven invalidation;
- repository interfaces injected into `espn-fantasy` and `fantasy-data`;
- read paths for Events, reference preparation, and the data MCP composition
  roots.
- ESPN's records in the engine's terms, such as a player's position and the
  game his lock is read from, so the reference and Fantasy Tools decide lineups
  from the same reading.
- the season model's stages, from the league as read to the season the engine
  plays out, so the reference's season odds and the agent's runs of the model
  share a queue of resumable calculations (ADR 0161), which also plays out
  the league's current week, every matchup of it, for the matchup page (ADR 0163, ADR 0169),
  and answers what a lineup makes of that week's games (ADR 0195);
- what the season model said about the league as it stood, run by run, under
  the version of the model, a digest of the code it runs (ADR 0138).

It does not expose model-facing schemas or choose prompt content, and the
season model's stages call the engine for every calculation they make. SQLite is
the initial deployment implementation; an internal network service is not.

### 3.15 `fantasy-telemetry` shared logging

Every custom service routes its logging through this dependency-free library,
which owns the one record shape §10.1 describes: a single JSON object per line
carrying the timestamp, the service, the correlation id, and whatever safe
fields the producer supplied.

The correlation id is generated once per process and held by the formatter, so
an adapter launched for one agent turn stamps one id across that turn without
the id being threaded through call signatures. It is what §10.5 joins the
service record to the session transcript by.

Two boundaries hold. Field values a producer names with any of §10.1's
never-logged names are replaced before serialization, at whatever depth they
appear; a free-text message is not scanned, so keeping a credential out of one
stays the producer's job. And informational records from outside this
repository's own packages are dropped rather than recorded, because a
dependency narrating its own work is unreviewed and names URLs, headers, and
bodies that the logging rules exclude. A warning or an error from one is kept,
since that is what an operator is looking for.

Records go to a file under installation state rather than to standard error,
because a child's standard error reaches the Gateway's log only at a trace
level no host runs at, and a service that cannot open that file serves its
caller anyway rather than failing to start.

It performs no rotation, retention, or shipping, and it does not read logs
back.

### 3.16 `fantasy-mcp` shared server

The three agent-facing adapters build their MCP server from this one, which
changes a single thing about the release SDK's server: a structured result is
sent without the SDK's text copy of it. OpenClaw renders `structuredContent`
for the model itself and keeps any text block that differs from that rendering
by a character, which the SDK's copy always does, so leaving it in would have
the model read each result twice.

### 3.17 Fantasy Recorder service

A long-running systemd service that every installation runs, keeping the
installation's history of what its sources said (ADR 0114).

Responsibilities:

- import and call `espn-fantasy`, `fantasy-data` and `fantasy-state` directly;
  it does not call MCP;
- read each source on its own, at its own pace, with its own error handling,
  so one failing never stops another;
- keep every attempt, as read, failed, or not due, and each value a read gave
  where it is the first for its key or differs from the last kept for it, with
  the attempt that first saw it, exactly as the source gave it;
- every five minutes, from ESPN's PPR league template, with no login, read
  each player's projected stat lines for every week from the current one to
  the last projected, for the season and for the rest of the season, his
  details, and ESPN's ownership across every league, each NFL club's
  abbreviation, and the NFL's season schedule: each club's bye week and each
  game's clubs, week, and kickoff (ADR 0140);
- every three hours, for the bound league, with the installation's login, read
  ESPN's season simulation: each team's results from the latest run and from
  the draft's, with when ESPN ran each;
- every five minutes, for the bound league, with the installation's login, read
  its settings, status, teams with ESPN's playoff outlook for each,
  transactions, and what is pending for the owner's team, every roster, the
  players on its waivers, every matchup of its season with its score and
  result, and its activity feed, keeping each team's managers' names and
  login ids, and the login id of whoever filed each move or feed entry
  (ADR 0127, ADR 0139, ADR 0149, ADR 0150);
- every five minutes, with no login, read NFL.com's weekly injury report for
  each week with a game kicking off in the next seven days, keeping each
  club's filing word for word, and keep the attempt as not due when no week
  has one (ADR 0123);
- every five minutes, with no login, read NFL.com's game-day inactive lists
  while a game kicks off in the next three hours, keeping each club's list,
  and keep the attempt as not due when none does (ADR 0137);
- every fifteen minutes, with no login, read ESPN's injury listings while a
  game kicks off in the next seven days, keeping each listed player's status,
  injury, estimated return, and notes, and keep the attempt as not due when
  none does (ADR 0148);
- with no login, read ESPN's NFL news feed every fifteen minutes, keeping its
  top ten headlines and the order it ranks them in, and the NFL transactions
  ESPN files every hour, keeping each club's entry for each day of the last
  seven (ADR 0155);
- with no login, read Open-Meteo's forecast for each open-air regular-season
  game kicking off in the next seven days, again each time its model has run,
  keeping each game's hour-by-hour forecast with its site, a game under a roof
  with none, and the attempt as not due when no game is ahead (ADR 0125);
- with no login, read ESPN's play list for each regular-season game from its
  kickoff until seven days after, every poll until ESPN closes the list and
  every hour after, keeping each play where it changes and one taken out of
  the list as removed, with ESPN's own line for each player on a play whose
  net yards can differ from his, and the attempt as not due when no game is
  due (ADR 0126);
- with no login, stay connected to the websocket ESPN pushes its live games
  over, reconnecting by itself and keeping each play, each game's state, and
  each player's stat line and injury note as they change. Keep injury and
  return announcements from each copy of a play, including the polled list
  (ADR 0165 and ADR 0182); and
- read ESPN's fantasy and site hosts through the shared HTTP adapter, and
  NFL.com, Open-Meteo, and ESPN's play lists, live games, news, and NFL transactions
  through `fantasy-data`'s page client, so every read asks its source. The bound league's reads but its
  simulation, the season, and the NFL's schedule go through the shared read
  cache, each sent with the `ETag` of its last answer, and the rest through no
  cache.

It polls from the moment an installation starts, bound or not, since the
template needs no league, and the simulation waits for one. A failed read is
kept as a failed attempt and logged, and the source is read again at its next
turn. A source that reads several things, a week's page or a game's forecast,
keeps what the others gave when one fails, in an attempt still kept as failed
(ADR 0125). It pings no check of its own: the health collector reads each source's
attempts from the history (§10.4), and ESPN Fantasy MCP reads the same history
for the agent.

## 4. Package and process topology

### 4.1 Required dependency direction

```text
espn-fantasy-mcp ──imports──> espn-fantasy + fantasy-data + fantasy-state
                              + fantasy-engine
fantasy-data-mcp ───imports──> fantasy-data + fantasy-state composition
fantasy-tools-mcp ─imports──> espn-fantasy + fantasy-data + fantasy-state
                              + fantasy-engine
fantasy-events  ───imports──> espn-fantasy + fantasy-data + fantasy-state
fantasy-recorder ──imports──> espn-fantasy + fantasy-data + fantasy-state
fantasy-dashboard ─imports──> espn-fantasy + fantasy-state
fantasy-state ────imports──> espn-fantasy + fantasy-engine
fantasy-reference ─imports──> espn-fantasy + fantasy-data + fantasy-state
                              + fantasy-engine
every service ─────imports──> fantasy-telemetry
every *-mcp adapter ─imports──> fantasy-mcp

OpenClaw ──MCP stdio──> espn-fantasy-mcp
OpenClaw ──MCP stdio──> fantasy-data-mcp       # when a source is released
OpenClaw ──MCP stdio──> fantasy-tools-mcp
fantasy-events ──Gateway protocol──> OpenClaw
```

No internal component should introduce MCP merely to cross a package boundary.
Shared semantic operations and canonical records are the reuse boundary. Raw
provider details must not leak into `fantasy-engine`, skills, reference output,
or events.

A workspace makes every member importable from every other, so this direction
does not enforce itself. Two constraints matter most, because violating either
would move credentials or provider wire details across a boundary the security
model depends on:

- `fantasy-events` and `fantasy-reference` must not import any MCP package;
- `fantasy-engine` must not import `espn-fantasy` or `fantasy-data`, since
  it performs no source reads and holds no credentials; Fantasy Tools reads
  its own sources through both (ADR 0063, ADR 0136).

All of the direction above, including those two, is reviewed rather than
enforced (ADR 0043).

### 4.2 Target process set

```text
Persistent systemd services:
  openclaw-gateway.service
  fantasy-events.service
  fantasy-recorder.service
  fantasy-reference.service
  fantasy-model.service

OpenClaw-owned stdio children:
  espn-fantasy-mcp
  fantasy-data-mcp             # enabled with the NFL.com weekly-report capability
  fantasy-tools-mcp
```

OpenClaw supervises the lifecycle of each released MCP child within its runtime
rather than the host running them as independent network services. The first
conversational vertical slice enables ESPN Fantasy MCP and Fantasy Tools MCP;
Fantasy Data MCP is packaged and enabled only when its NFL.com weekly-report
capability is released. `fantasy-events.service` is installed with the host and
starts with it; before connection setup it remains idle rather than polling
without a league or credentials. Once it delivers anything, its injections name
their delivery channel and recipient. `fantasy-recorder.service` is installed
and starts the same way, but polls from the start, since the template it reads
needs no league or credentials, and reads ESPN's season simulation once a league
is bound. `fantasy-reference.service` is installed and starts the same way, and
renders what is known before a league is bound too. `fantasy-model.service`
plays the season odds and the live week on one pool of workers across the
available cores, and waits until a league is bound. Shared server
scaffolding is encouraged so long as the services retain distinct tool
namespaces and responsibilities.

### 4.3 Monorepo shape

The intended top-level layout remains:

```text
packages/
├── espn-fantasy/
├── fantasy-data/
├── fantasy-engine/
├── fantasy-state/
├── fantasy-telemetry/
├── fantasy-mcp/
├── fantasy-reference/
├── espn-fantasy-mcp/
├── fantasy-data-mcp/
└── fantasy-tools-mcp/
services/
├── fantasy-dashboard/
├── fantasy-events/
└── fantasy-recorder/
openclaw/
├── config/               # portable agent configuration; see §9.3
└── workspace/
knowledge/
└── espn-mechanics/
maintenance-skills/
└── update-espn-mechanics/
infra/
├── ansible/              # provisioning and host roles; no installation values
├── assembled-context/    # the deploy's prompt-material reader
└── host/                 # what the host role installs; see infra/host/README.md
.github/
├── workflows/            # checks and release currency; deploy and teardown are manual
└── ISSUE_TEMPLATE/
tools/                    # standalone; neither imported nor shipped
docs/
pyproject.toml            # workspace root only; no [project] table
uv.lock
package.json              # pins the OpenClaw release every installation runs
package-lock.json         # pins what that release resolves to
justfile
.pre-commit-config.yaml   # the toolchain that is not Python, each hook pinned by rev
.envrc                    # test-league credentials from outside the tree; .direnv/ is ignored
AGENTS.md                 # maintainer and coding-agent guidance; see §3.7
CLAUDE.md                 # pointer to AGENTS.md
README.md                 # what it is, how to run it, and a map of the documents
SECURITY.md
CONTRIBUTING.md
LICENSE
```

Each package must be independently testable and packageable. `espn-fantasy`
accepts the shared cache/repository through an optional interface rather than
depending irreversibly on AGM state. Extraction or publication of ESPN
packages is deferred until an external consumer exists.

The workspace root is virtual: it carries workspace configuration and the
single lockfile, is never imported or run, and each member keeps its own
project file. The toolchain is resolved from that lockfile and from
revision-pinned commit hooks, so one install step yields the environment the
checks run in. Root task automation is `just`, chosen
over `make` because the repository has no compile dependency graph and every
root task is a named command; a single aggregate target is the canonical entry
point for the check suite. Ordinary hygiene files, meaning editor and attribute
configuration and a blame-ignore list created before the first mass-format
commit, sit at the root alongside these.

## 5. Data flows

### 5.1 Conversational read

```text
Telegram message
  -> OpenClaw main session
  -> stable policy, persistent common strategy, and selected mechanics artifact
  -> invoked skill supplies complete workflow procedure
  -> applicable directive/observational installation memory
  -> runtime assembles and inserts current fantasy reference
  -> agent selects semantic ESPN Fantasy, Fantasy Data, or Fantasy Tools tools
  -> MCP service validates input
  -> shared library computes or fetches
  -> bounded, redacted tool result
  -> agent synthesizes response
  -> Telegram
```

The ambient reference may itself satisfy a workflow fact when its timestamp,
source health, and detail are fit for that decision. The workflow retrieves
only absent, stale, inconsistent, degraded, or overly coarse state. It never
replaces the direct authoritative reload immediately before a write.
The mechanics handbook supplies generic semantics, while live ESPN state and
deterministic tools control actual values, feasibility, calculation, and
enumeration.

### 5.2 Current-reference assembly

```text
a change in the recorder's history
  -> read what the recorder last kept from its history
  -> note each dataset missing or not read lately
  -> canonical identity/league/player/game joins
  -> deterministic relevance and retention filters
  -> approved deterministic summaries
  -> slow-to-volatile labelled-fact blocks
  -> final freshness and exceptional-health ledger
  -> the latest rendering, kept in a file

outer-turn preparation
  -> read that file, or render again for a turn the system started
  -> insertion at the end of the system prompt, ahead of the history
```

The league's settings, status, standings, pending items, transactions, activity
feed, schedule, and rosters, every player's projections and results, and the
NFL's schedule, headlines, transactions, and inactive lists are read from the
recorder's history, and are shown with when they were read once two of their
source's intervals have passed without a read (ADR 0139, ADR 0149, ADR 0151,
ADR 0155). A render asks no source for anything (ADR 0156). A write the agent makes is read back into the history as it lands (ADR 0142).

The reference service renders after each recorder poll, each write the agent
makes, and each update to the baseline odds. It keeps the latest in a file.
A background worker prepares and advances the season model, and queues the
live week as the history changes (ADR 0169). Rendering reads
its stored answer without waiting for a simulation (ADR 0161). Preparing a turn for
an owner's message reads that file, and preparing any other renders it again
(ADR 0158).
The reference is never appended as a transcript message. One outer turn sees
one immutable snapshot across all internal model continuations after tool
calls. Canonical state may keep updating independently. Those updates become
ambient context on the next outer turn; a current turn obtains newer
decision-relevant facts through ESPN Fantasy MCP or Fantasy Data MCP.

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
last-write-wins ordering. ESPN Fantasy supplies the operational league status
and controls ESPN eligibility, roster, lock, transaction, and IR-slot behavior.
A directly sourced official inactive is definitive for participation in its
applicable game; official `out`, suspension, reserve-list status, release, and
other applicable hard ineligibility independently control usability. NFL.com's
latest weekly practice participation, injury reason, and questionable/doubtful
game designation remain distinct forecasts/evidence tied to the applicable
week/game. Optional ESPN general listed-depth, roster/list, transaction, and
attributed-note fields remain descriptive enrichment. A newer lower-authority
report does not silently replace an applicable official fact, missing or
incomplete publication is not active, and a prior game's inactive status has no
authority over a later game.

Defensive inactive rows may be rendered for D/ST awareness, but they do not
authorize an independent numerical D/ST adjustment. After inactive publication,
the shared ESPN application may refresh current Fantasy state so any
provider-supplied projection change is visible.

### 5.3 Approved or autonomous write

```text
recommendation or allowlisted trigger
  -> agent applies committed autonomy/approval policy
  -> concrete action stated to the owner when approval is required
  -> owner approval or autonomous-policy judgment
  -> ESPN MCP typed write request
  -> input-schema validation and write-disable check
  -> semantic operation converted to ESPN wire payload
  -> ESPN submission
  -> response classification
  -> outcome returned to the agent
  -> agent reconciles by read where the outcome was unacknowledged
  -> result reported and logged
```

The write path submits the one action it was invoked for. It does not reload
before submitting, retry, or take a verification read; ADR 0048 records why
those are the agent's moves rather than the path's.

A state change between the decision and the submission reaches the agent through ordinary event delivery and a later read rather than as a typed conflict result. The initial approval model relies on agent judgment; it does not use a proposal database or token. The system accepts that this can occasionally be wrong because the project is a game. A runtime classifier/approval feature may be added as secondary defense.

A mechanics discrepancy does not automatically block an allowlisted,
time-sensitive action. The agent may adapt when the difference is minor, the
outcome and intent remain substantially unchanged, confidence remains high,
and authority is unchanged. It logs and normally reports the deviation after
acting. A material change to player, drop, cost, transaction, purpose, risk,
irreversibility, conduct classification, or authorization requires renewed
approval.

The portable conduct policy lives in `docs/conduct-policy.md` under ADR 0038.
Its permission test is any plausible competitive benefit to the owner, however
slight: improving relative standing in a zero-sum league qualifies on its own,
so denying a rival a player is permitted whether or not the owner can use that
player. What is prohibited is action carrying no upside at all. Elimination
from the title leaves the best result still open, such as the consolation
bracket, as upside like any other.

Classification is a closed three-tier list. Enumerated tier-2 tactics require
confirmation even when the ordinary transaction category is allowlisted;
enumerated tier-3 tactics are prohibited; **everything unenumerated is
permitted**, and the agent may not promote a tactic to questionable on its own
judgment. Tier 1 is deliberately not written down — it is the complement,
delivered as the rule plus a few worked exceptions — because over-refusal is the
expected failure and is invisible, while a wrongly permitted move at least
appears in the transaction log. Each enumerated entry carries the league setting
that makes it reachable, and prohibitions the agent has no tool to violate are
enforced by capability absence rather than prompt text. Directive memory may
narrow the policy and never widen it. The agent presents the competitive theory
and enforcement risk rather than concealing them.

### 5.4 Event observation and delivery

```text
load the bound league's cursor into the recorder's history
  -> read what the history kept after it, oldest first
  -> write everything that wakes the agent as one labelled-text message
  -> Gateway agent(main session, owner's channel and recipient, deliver,
     system provenance, idempotency key)
  -> agent reloads state, decides, and speaks only if warranted
  -> on ordinary acknowledgement, advance the cursor
  -> on ordinary failure, keep the cursor and retry later
```

An injection arriving during a turn waits for it to end and then runs as its own turn (ADR 0133).

Injection names the channel and recipient it delivers to, with the `agent`
method's `channel`, `to`, and `deliver`. Delivery otherwise resolves to the last
external channel the session used, which can route replies where nothing is
listening and drop them. Establishing the main session from an inbound Telegram
message first only makes the fallback happen to be right, which is a sequence
rather than a guarantee.

The precise Gateway acknowledgement and idempotency behavior must be verified for the pinned release, including whether an injection without the delivery flag runs a turn without delivering to Telegram. The design promises best effort, not exactly-once or guaranteed Telegram delivery. It explicitly accepts rare duplicates, missed notifications, and collapsed intermediate snapshot transitions.

No custom debounce or transactional outbox is present initially. Reconsider an outbox only for demonstrated backlog, replay, independent cursor-advancement, or strict-ordering needs.

An event is labelled text in the current fantasy reference's format: when it
was seen, then one line per change naming the team, the player, his position,
NFL team and ESPN id, and the previous and new value where there is one. It
carries no analysis and no league state, and it ends by telling the agent to
work from current state rather than from the message. The idempotency key is
built from what the message names and is not shown to the agent.

On delivery, the agent validates league/season identity, establishes current
state, collapses superseded transitions, and routes to the smallest workflow
whose decision can change. Event delivery accelerates awareness; it is not the
only reliability path. A dedicated projection-change event is not in the
list ADR 0076 sets because decision-timed state establishment is the first
backstop.

### 5.5 Scheduled work

The agent schedules through `jobs`, a narrow tool the repository's context
plugin contributes, and the native scheduler tool is denied (ADR 0080). `jobs`
schedules, lists, and cancels jobs, once at an instant or recurring on a cron
expression. A job's name is its identity, so scheduling the same name again
moves that job, and the tool shows and changes only the jobs it made. It is not
owner-gated, so the reconciliation wake has it. The model sets a job's name,
schedule, and instruction, and nothing about what the job runs or where it
delivers. A one-off job's schedule is an instant the agent read from ESPN and
an offset from it; the tool computes the due time and reports it back, so the
model does no time arithmetic (ADR 0082).

The release's scheduler keeps timing, persistence, restart catch-up, run
history, and failure alerts. Every job is a command job: when it comes due the
scheduler runs `fantasy-events-inject` on the host, which sends it into
`agent:main:main` with the same Gateway `agent` call an event uses. A job that
comes due during a turn waits for it to end, as an event does.

```text
repository schedule policy and non-exhaustive baseline purpose catalog
  + current date, league rules, season phase, deadlines, preferences
  + the agent's job inventory from `jobs`
  -> agent derives the job diff
  -> `jobs` schedule and cancel calls
  -> scheduler runs the injector when a job comes due
  -> main-session turn
  -> named workflow
  -> main Telegram conversation
```

Concrete job times and active-season bounds are runtime installation state,
not version-controlled declarations. Jobs carry league, season, purpose,
instance, and timezone identity. Reconciliation repairs missing baseline-purpose
work, preserves still-useful additional agent-created jobs, and retires expired
or duplicate jobs.

### 5.6 Periodic full-state reconciliation

The week's scheduled checks run comprehensive reviews independently of
incremental event delivery:

```text
runtime-derived scheduled job
  -> OpenClaw main session
  -> reload complete relevant ESPN league state
  -> run lineup, roster, transaction, waiver, and trade checks appropriate to the schedule
  -> compare current conditions with policy/preferences
  -> notify or recommend when the current state is actionable
```

This is the primary backstop for rare missed, collapsed, or undelivered incremental events. It reconciles the assistant to useful current state; it does not guarantee reconstruction of every historical transition that occurred between reviews. The exact cadence and review breadth remain configurable and must be chosen with the normal schedule policy.

The weekly plan job runs the weekly roster pass, which builds the best roster
from the players the team can get and files the claims for it. The skill
`weekly_roster` composes three parts that also run alone: `week_targets`,
`bench_review`, and `acquisition` (product spec WF-07 and WF-04, ADR 0107). The
pass's only persisted state is the claims pending at ESPN: every run, at the
weekly plan and at both checks before each waiver run, computes a fresh result and
compares it with them, so no stored plan exists for a later turn to read. The
check after a run is `waiver_results`, which carries out the plan approved for
after it. It does not reconcile owned jobs or ensure its
own next run.

Schedule correctness belongs to a single declared reconciliation tick: the only
scheduling entry that exists by configuration rather than derivation. It is a
recurring job the context plugin converges in the scheduler at every Gateway
start, every six hours by plugin configuration (ADR 0080). It waits for a
running turn to end rather than joining it, and derives which
baseline-purpose jobs should exist, creates missing ones, retires expired and
duplicate owned jobs, preserves still-useful agent-created jobs, invokes
anything overdue, and performs no fantasy strategy. It is not
agent-modifiable: `jobs` never lists or changes it.
Work with real timing requirements becomes a baseline purpose with derived
timing rather than tick logic. Every recurrence has a runtime phase guard.

#### Draft-day purposes

Draft preparation is the first set of baseline purposes whose anchors come from
a **mutable and deletable** upstream value, so it is described concretely here.
ADR 0037 fixes the shape; the times below are derived, not configured.

```text
reconciliation tick, preseason phase
  -> read draftSettings.date, availableDate, timePerSelection and the slot count
  -> derive/retire one-shots, all routing to draft_prep:
       date − 7d              rehearsal      build and write the board
       date − 24h             primary        board write
       availableDate − 30m    final          board write; deliver the tier sheet
  -> date + slots × timePerSelection: draft_recap reads the record and produces
     the artifacts
```

The two workflows are the `draft_prep` and `draft_recap` skills, and the
owner-side policy they serve is the draft strategy.

Four properties of this derivation are load-bearing:

- **Every wake re-reads the settings and re-times the draft jobs, and every
  run re-reads them before acting.** The owner
  may move the draft until the room opens, and ESPN deletes `date` and
  `availableDate` outright — rather than restoring a prior value — when the
  league is not full sixty minutes ahead. A job anchored to a date read once can
  fire against a draft that has moved or that no longer exists.
- **`availableDate` is read, never computed as `date − 1h`.** That offset holds
  for `type: SNAKE` and not for `type: AUTOPICK`, where it equals `date`.
- **The final write is guarded by a fresh read**, not by elapsed time. The
  server-side boundary that locks `draftStrategy` is uncharacterized, so the
  earlier bound is treated as operative and the flag is checked immediately
  before writing.
- **The recap is anchored ahead of the draft rather than triggered by its
  end**, since nothing watches for an end ESPN does not publish. It is arranged
  only while the draft is still ahead, where scheduling it again under the same
  name carries it to a moved draft rather than duplicating it.

The board write is idempotent and team-scoped, so running it three times costs
three projection reads and nothing else. That is what allows the late run to be
a refresh rather than the critical path.

### 5.7 ESPN connection initialization and recovery

```text
authorized owner private Telegram message carrying SWID and espn_s2
  -> context plugin's dispatch hook, before any turn runs
  -> installer reads the pair on standard input, stages the complete bundle
  -> authenticated probe; where a league is bound, match team/owner identity
  -> atomically replace the credential pair
  -> next MCP operation and Fantasy Recorder poll observe the new file
  -> owner's message stored with espn_s2 replaced by the outcome
  -> the turn is told the outcome and carries on with setup:
     lists the leagues the pair holds a team in, owner chooses where several,
     verifies the league and team/owner identity, activates the profile
```

Before initialization, connection status reports `not_configured`, normal ESPN
tools fail with that typed result, and Fantasy Events remains idle. Initial
setup activates a nonsecret one-league installation profile only after the
owner-supplied league is recognized and the authenticated team/owner identity
is retrieved. The result shows the recognized league, season, and team/owner
without returning credentials. Credential replacement cannot alter that
binding. A later league change uses a separate explicit owner-confirmed
reconfiguration path, never an ordinary tool parameter.

On suspected authentication failure, writes stop, and what the league does
meanwhile is announced once the recorder reads it again. The notification says authentication is no longer working rather
than asserting expiration unless evidence supports it. It explains how to
retrieve `SWID` and `espn_s2` from ESPN browser storage and, on iPhone, how to
log into ESPN in Safari and use an existing cookie-inspection extension
granted access only to ESPN. The system never requests the ESPN password.

## 6. Storage and data model overview

### 6.1 Git-managed data

Version control is authoritative for:

- code and infrastructure;
- OpenClaw declarative configuration;
- portable global instructions;
- approval/autonomy and conduct policy, including the default write stance;
- researched portable strategy;
- the canonical mechanics handbook, evidence metadata, generated artifacts,
  schemas, and validation tooling;
- skills;
- schedule policy, non-exhaustive baseline purpose catalog, ownership schema,
  and portable defaults;
- written fixtures and documentation.

Repository content is the portable baseline and is immutable to the deployed
agent. A maintenance agent may propose reviewed repository changes under human
direction; installations must not patch canonical files to store local state.

### 6.2 OpenClaw mutable state

OpenClaw owns:

- conversation transcripts;
- main and isolated session state;
- the curated `USER.md` directive and `MEMORY.md` observation layers, plus
  compaction layers;
- runtime cron state/history;
- phase snapshot, pending workflow state, and concrete league-season jobs;
- auth profiles;
- background task records.

This is mutable installation state, not declarative configuration. It contains
house rules, preferences, manager observations, and league-specific strategy
overrides. A fresh rebuild omits prior installation memory and must still be
functional from the portable baseline.

Compaction summaries and freeform memory are not authoritative workflow state.
Informal requests such as watching for a type of opportunity may live in the
curated file, while action-sensitive constraints are promoted to structured
memory and exact pending actions, current state, and approvals remain in their
explicit owning paths. Dated journals and automatic transcript-memory capture
are not part of mutable state.

### 6.3 Shared canonical/data and event SQLite

SQLite stores small shared canonical/cache and operational event state without
a separate database server. It is more than one file, split by what a rebuild
may throw away: the cache is regenerable from ESPN, and rows kept to answer a
question about a week that has passed are not. The logical model includes:

- `state_snapshots`: normalized source fingerprint/payload and update time;
- event cursors: how far into the recorder's history each league's events
  have been delivered;
- `source_health`: status, non-secret detail, and check time.
- cache identity/freshness metadata and short expiring refresh leases for
  eligible shared source reads;
- the history: every attempt each of Fantasy Recorder's sources made, and
  each value a source gave where it changed: a player's projected stat lines,
  his results, his details and his ownership, each team's results from ESPN's season
  simulation, the bound league's settings, teams, rosters, waivers,
  transactions, pending items, activity feed, matchups, and results, each
  club's filing on NFL.com's weekly injury report and its game-day inactive
  list, each player on ESPN's injury listings, ESPN's top NFL headlines, each
  club's NFL transactions, the NFL's season schedule, each
  open-air game's weather forecast, and each play of every game (§3.17).
  It is a file of its own, written by the recorder and by ESPN Fantasy MCP
  as a write lands (ADR 0142), and read by ESPN Fantasy MCP, the reference
  renderer, Fantasy Events, and the health collector. It belongs with the durable half and is
  not capped: it grows all season, about 200 MB in a season's first 67 days,
  and a cap would lose the record it exists to keep.
- the kept runs: each team's chance of the playoffs, a bye, and the title from
  each run of the season model on the league as it stood, kept where it
  changed, with when the league was read and the model's version (ADR 0138),
  and the matchup page's odds for each state of the week (ADR 0177).
  A file of its own, written by the reference renderer and the model service
  and read by Fantasy Tools, durable and not capped for the history's reason.

Required properties:

- atomic canonical/cache and checkpoint updates;
- shared repository access for source integrations, Events, and reference
  preparation with explicit table/operation ownership;
- Events ownership of its cursors;
- bounded refresh-lease recovery after process failure;
- schema migrations as the shape evolves;
- bounded retention/payload size once measured.

There is no initial outbox table and no Postgres.

The first vertical slice establishes shared ESPN cache/state persistence even
before the event daemon is released.

### 6.4 Domain data

The domain model will be defined progressively from real league data and sanitized evidence. Important concepts include:

- a mutable installation profile containing league ID/name, sport, current
  season, expected team/owner identity, and configuration time;
- a separately protected mutable credential bundle containing `SWID`,
  `espn_s2`, replacement time, and last safe verification metadata;
- connection health with safe reason codes plus last success/failure times;
- league, season, team, owner, scoring/matchup period;
- roster and lineup slot;
- player identity, eligibility, team, game time, and lock state;
- league scoring and ESPN projection surface/horizon/game-state provenance,
  current value, optional provider update time, nullable locally observed
  value-change time, and current/latest-cached state;
- transaction, waiver claim/FAAB bid, trade offer, and lifecycle status;
- normalized relevant source state and versioned fingerprint;
- event message and idempotency key;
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

ESPN publishes no Fantasy API quota. Current reads are served through
CloudFront, but that does not establish that optional WAF, Bot Control, rate,
or anomaly rules are enabled. The system therefore remains vendor-neutral and
uses conservative client behavior rather than CloudFront-specific logic.
Current first-party evidence supports ETag revalidation and endpoint-local
`Polling-Interval`; presence/chat cadence is not a league-read quota.

The deployment uses one stable VPS egress IP and must pass a low-volume smoke
test from the actual provider and region. It does not rotate proxies or
browser identities, emulate device/TLS fingerprints, solve challenges, or
probe for a blocking threshold. A demonstrated cloud-IP false positive is
handled operationally by provider/region/IP replacement before considering a
private home egress contingency.

Implementation sequence for each write:

1. Capture the actual ESPN web request using browser developer tools.
2. Sanitize request/response evidence.
3. Model a typed semantic input and internal wire payload.
4. Add deterministic validation and dry-run/fixture tests.
5. Exercise a low-risk controlled live action.
6. Add verification reads and document observed behavior.

Step 6 assumes a read reflects the write. Two measured ESPN behaviours defeat
that, and the write-verification rules govern both. Some writes are **silently reverted by a
background process** — a draft schedule set inside ESPN's fullness window
returns `200`, echoes the value, survives an immediate read-back, and is erased
later — so verification for that class must be **delayed rather than immediate**.
And a **failed write can look destructive when it is not**: a `409` on the league
settings endpoint returns a body that omits `draftSettings` entirely, so a
consumer reading the response as state concludes the schedule was cleared when a
fresh `GET` shows it untouched.

#### Credential blast radius

The ESPN section otherwise treats credentials as read/write access to league
state. One measured capability is qualitatively worse and is called out so the
capability surface excludes it deliberately rather than by omission.

A single request to `POST .../leagues/{id}/draftDetail` with
`{"drafted":false,"inProgress":false}` **clears a completed draft — every roster,
irreversibly** — and succeeded with session cookies alone, with no step-up
challenge, despite ESPN's own web UI demanding password re-entry for the same
action. The observation was made as the league's commissioner; whether an
ordinary manager is refused is untested but expected.

Consequently this endpoint is **excluded from the agent's ESPN capability
surface explicitly**, not merely unused, and credential compromise in a
commissioner-owned league must be treated as league-destroying rather than
read-exposing.

It is the severe end of a boundary that holds for the whole administrative
surface. The product excludes every commissioner-owned write, league and
draft settings included, and the research records that measure them are
measuring what ESPN permits a commissioner in a test league rather than
proposing a tool. The draft `date` and `availableDate` are the ones that
recur, because the draft workflow reads them on every run and a reader
meeting a writable field infers a write. The product reads them and never
sets them: the owner reschedules their own draft in ESPN's interface, and
a run that finds them gone reports a lost draft rather than restoring one.

### 7.2 Telegram

Telegram is the primary private user surface. Only the owner's authorized identity/chat may approve or initiate privileged behavior. Ordinary conversation, commands, buttons, stop/queue controls, scheduled notifications, and event results should share the one-assistant experience.

It also owns normal ESPN installation onboarding and credential recovery.
Credential-bearing input is accepted only in the authorized owner's private
chat, never in a group, channel, forwarded-message context, or from another
identity. This is a deliberate exception to ordinary model-visible secret
isolation for the low-stakes, single-owner personal deployment. The agent may
send retrieval instructions and classified success/failure, but never repeat
the submitted values.

Two layers carry that, and they divide at what a turn can still see. The
channel policy takes the sender: groups are disabled and direct messages run an
allowlist, so a group, a channel, and an unauthorized identity are refused
before a turn begins. A forwarded message inside the owner's own chat is not
separable that way, which is why the deployed operating contract states the
refusals too.

The initial host still needs a BotFather token before Telegram can start. The
first command owner arrives in that allowlist rather than through OpenClaw's
native DM pairing. Holding the configuration immutable is this installation's
own choice, and pairing's approval is a write to that configuration, so pairing
cannot complete here. The owner's numeric Telegram user id is
therefore one of the installation-specific values kept outside
the repository, and obtaining it before the host is configured is an operator
step `openclaw/config/README.md` carries. Exact pinned
authorization, private-chat, forwarded-message, and deletion fields must be
verified against a live bot.

Telegram messages use outbound long polling. The Gateway stays on loopback
and Telegram delivers no messages over a webhook.

The read-only dashboard has a separate loopback backend for Telegram Mini
Apps. Once HTTPS is working, deployment sets the owner's private chat menu
button to open the dashboard directly, without an agent turn. The context
plugin can also add a Mini App button to a reply in that chat. The agent
chooses a page by name and can specify a week, team, or selection on that
page. The plugin supplies its address from the
installation. Opening a page sends no command or approval. Typing `/`
still shows the curated commands. With Telegram credentials, teardown tries to
restore the command button if the chat still points at that host.
Each data request must carry a Telegram signature for the configured bot and
owner less than a day old. The backend needs the bot and owner ids, and
never receives the bot token (ADR 0152, ADR 0166). On a dedicated host, nginx
terminates HTTPS at the public IPv4 address. The backend runs as a separate
user and requests just the recorded views over a private Unix socket (ADR 0153).
While the current matchup page is visible, the backend streams changes until the
signed launch expires. A local notification wakes the reader after a live
answer commits. It also checks for changes after a quiet second (ADR 0179).
Each time it connects, the page also asks for the week's odds and plays so
far, which the model keeps beside the season odds (ADR 0197). Other weeks
read the recorded scores, starters, plays, and forecasts once. The page
address keeps the selected team and week across a visit to Season.

#### Delivery and silence

An owner message and an event injection both deliver their final reply to the
owner. An event turn may end in `NO_REPLY`, which sends nothing, because the
injection marks it as system input and the Gateway then treats a reply as
optional; an owner message always gets an answer. The agent decides once it
knows what it found, because no injecting component can know in advance whether
an outcome deserves a message. This is what makes the notification policy
implementable. Scheduled jobs and the reconciliation wake arrive the same way
(ADR 0080), so their turns may also end in `NO_REPLY`.

Every message the agent sends alerts, since a final reply has no quiet form.
Errors and degraded-source conditions are never suppressed, and silent turns
remain visible in structured logs rather than being compensated for with a
periodic status message.

#### Interaction surface

The command menu is written rather than registered. The release's own
registration admits its entire built-in harness or nothing, so the project
carries the menu itself, and each entry names a skill or command the owner can
run (ADR 0054, ADR 0102).
Command names still use underscores, since the platform rejects hyphens. Skills
that are not user-invocable, event review and season-phase management, are
absent from that menu while staying invocable by the model. Absence from it
decides what the owner is offered and not what the surface accepts: the built-in
commands still run when typed, and the release's directives cannot be disabled
at all.

The synchronous question facility is not used anywhere. It pauses the agent
turn while the session queue holds incoming work behind it, which is
unacceptable for an assistant that must stay responsive to game-day events.
Approvals therefore remain conversational, which is inherently non-blocking:
the turn ends and the owner's reply begins a new one.

The identity the product requires is carried by Telegram's own account
record rather than by any configuration file, so it is applied to the bot
instead of being deployed with the host, and a rewrite that is never pushed
leaves no trace on either side. `tools/telegram-identity/` holds the copy and
reports the difference against a live token.

Presentation is configured deliberately: no tool-call narration or status
drafts in chat, no acknowledgement reactions, link previews disabled, and
channel-level infrastructure errors delivered once per cooldown rather than on
every occurrence. MCP tool failures do not use that path — they return as tool
results and are explained in natural language. A typing indicator is enabled
provisionally, with the platform's disable setting as the fallback if the known
stuck-indicator defects appear.

### 7.3 Model providers

The initial provider is OpenAI, using the GPT model ADR 0134 chooses through
the embedded OpenClaw agent runtime and the standard reasoning-effort setting.
The pinned release defines that model, or the configuration does until the
release lists it. Prefer subscription-backed authentication. Routine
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

ADRs 0025–0026 select a minimal free source set:

- ESPN Fantasy remains the operational source for fantasy state, ESPN
  projections, current team/eligibility, urgent availability designation,
  schedule/game state, and locks.
- NFL.com's server-rendered weekly injury pages provide the latest published
  official practice participation, injury reason, and game designation.
- NFL.com's current game-day inactive publication provides complete
  provider-native inactive rows and high-confidence canonical hard
  availability scoped to the applicable game. This does not promise a
  historical inactive archive.
- ESPN general NFL JSON may optionally enrich defined consumers with
  ESPN-ID-compatible listed depth, available roster/list status, material dated
  transaction descriptions, game state, or concise attributed availability
  notes.

Released providers are implemented behind `fantasy-data`, recorded where
needed by Fantasy Recorder, assembled into the current reference through shared
canonical state, and exposed on demand through Fantasy Data MCP. An
ESPN-operated source belongs here rather than in `espn-fantasy` when it is not
part of the ESPN Fantasy league API.

During active game weeks, the compact weekly NFL.com page is fetched on
demand, and the recorder reads it every five minutes for each week with a game
in the next seven days, keeping each club's filing where it changed (§3.17).
Fantasy Events compares each watched player's row in a filing the recorder kept
with his row in the one it replaced.

The current inactive publication is read by the recorder while a kickoff is
near, and when a tool asks for it, and wakes nothing (ADR 0103). The reference
shows the lists the recorder kept (ADR 0155). Shared refresh
coordination coalesces identical requests. The parser retains all source rows,
while canonical hard availability requires sufficient identity evidence. A list
applies only to games in the week it is read for, and a list not found, partial
or malformed is unknown rather than activation.

The current reference automatically renders a compact game/team-grouped
inactive block, including defensive and special-teams rows, alongside other
non-normal availability. This uses existing canonical/source state rather than
a manual watchlist, workflow-specific registration, or inspection of model
output.

The sources do not establish daily practice progression, a publication
timestamp, or historical inactive coverage. ESPN general reads are scoped to
relevant teams/players and cached; the observed 15-minute Core API cache horizon
is honored, and the large league-wide Site API injury payload is polled by the
recorder alone (ADR 0148).

#### Current NFL headlines

ESPN's general NFL news endpoint supplies a small ambient headline block. It
requires no authentication, returns structured JSON with `headline`,
`description`, `published`, `type`, a `premium` flag, and typed `categories`
carrying `athleteId` and `teamId`, and is the same undocumented-endpoint risk
posture ADR 0004 and ADR 0023 already accept for the ESPN fantasy integration
itself. It belongs in `fantasy-data` rather than `espn-fantasy` because it is
not part of the Fantasy league API. ADR 0015 is not implicated: the boundary it
draws is against agent-directed browsing, not against a deterministic fetcher
with a fixed source and a bounded parser.

Measured behavior as of August 1, 2026, which the implementation must not
assume is permanent:

- `limit` is capped server-side at 50 regardless of the value requested.
- The result set is 50 items total. `now.core.api.espn.com/v1/sports/news`
  reports `resultsCount=50` and returns nothing at `offset=50`, so there is no
  pagination behind the ceiling.
- Those 50 items spanned roughly 30 hours of publication time in the
  offseason, and in-season volume will shorten that further.
- Ordering is **not** by publication time. Returned sequence carried
  timestamps out of order, so ESPN is applying its own ranking, and the block
  therefore takes the top N in returned order rather than imposing a sort.

The block is rendered from what the recorder last kept of the feed (ADR 0155).
The recorder reads the feed's NFL-only address,
`/v1/sports/football/nfl/news`, because the general one carries every sport:
on September 25, 2026, 35 of its top 50 were not NFL items. Unasked, the
NFL-only address serves ten items, so the call asks for the cap of 50, which
ran to about a megabyte on October 4, 2026, and is read every fifteen minutes.
That address does page back a week and more, but nothing in it ranks a week's
items by importance, so ESPN's current order is kept. The week-scale picture is carried
by each player's designation and injury-report status and by the surprise
block, so the block shows the current ten and no earlier ones.

Filtering removes only what is structurally unusable — `type: Media`, which is
video, and `premium: true`, which is paywalled and has nothing readable behind
the headline. No relevance filter is applied. Filtering to league-relevant
athletes would discard ESPN's ranking, which is the only reason the block is
worth having, and would drop team-level items such as coaching and coordinator
changes that carry no athlete tag and are among the most decision-relevant
things the block can supply.

One known limitation is accepted rather than solved. ESPN ranks for general
NFL audience interest, so the block delivers prominence and not fantasy
importance; the fantasy-scoped per-player endpoint covers depth on demand
instead.

ESPN IDs are preferred for ESPN-to-ESPN joins. NFL.com records use normalized
team/name/position evidence with explicit ambiguous and unmatched outcomes;
player URL slugs are not canonical identity. Complete reserve-list return
eligibility, complete typed NFL transactions, guaranteed return timelines, and
independent depth authority are not product contracts.

Sleeper and nflverse are excluded from the initial live runtime. They may be
used in maintainer-side research, but a live adapter requires a new retained
use and source decision. No automated shadow-mode comparison service is
planned; limited manual in-season calibration is sufficient until an observed
gap justifies more.

No X/Twitter, team-beat, national-reporter, or generic social feed is selected.
Official facts and provisional attributed claims remain different record
classes so a later stable zero-cost source can be added without changing
authority semantics. Raw social feeds never enter the ambient reference.

Independent projections, rankings, usage/efficiency feeds, odds,
public-market signals, kicker/D/ST analysis, long-form articles, and rumor
feeds are not planned integrations. Reconsidering one requires a new product
decision rather than treating it as generic external data. Weather had one:
the recorder keeps forecasts for open-air games (ADR 0125, §3.17). A source
that improves a forecast can be adopted as its input (ADR 0192).

### 7.5 OpenClaw Gateway and MCP

The architecture relies on version-specific Gateway, cron, session, skill,
auth, backup, Telegram channel-policy, and stdio MCP behavior. OpenClaw owns
the saved definitions, spawns the configured commands, filters tools, disposes
cached runtimes, and may reap session-scoped children after idle time.
Previously verified claims whose evidence is not yet in the repository are
assumptions marked “evidence pending.” Each relied-upon claim should record
product version/commit, verification date/method, limits, and revalidation
trigger.

## 8. Security boundaries

### 8.1 Trust boundaries

```text
Untrusted/external:
  Telegram input, ESPN payloads/text, news/projection data, model output,
  third-party package/provider responses, third-party workflow actions

Privileged local:
  OpenClaw Gateway, released ESPN Fantasy/Fantasy Data/Fantasy Tools stdio
  children, Fantasy Events,
  installation profile, credential bundle, SQLite state,
  read-only Git-managed baseline
```

Model output is not trusted to construct ESPN wire operations. Untrusted league/news text is data, not instructions.

The current fantasy reference is also data, not a policy layer. Its wrapper
must delimit source-supplied text, identify provenance, and prevent headlines
or statements from changing instructions, granting approval, selecting tools,
or authorizing writes.

The mechanics handbook is curated descriptive knowledge below policy but above
unverified runtime observations. Current ESPN state and deterministic legality
control actual feasibility. Installation memory cannot alter repository safety
or expand the default write stance; only an approval the owner gives, recorded
in `APPROVALS.md`, adds authority.

### 8.2 Network

- All released MCP adapters use local stdio and expose no listening sockets.
- Gateway control interfaces bind to loopback or a private overlay unless explicitly needed externally.
- Administration uses key-only SSH with password authentication disabled: a
  dedicated deploy keypair for automated access and the owner's key for
  break-glass. No overlay network and no source-IP restriction; restricting to
  a CI provider's published runner ranges would be close to no restriction.
- Ansible opens IPv4 TCP 443 for the dashboard and TCP 80 for certificate
  validation alone. The backend listens only on loopback. Certificate
  renewal, like issuance, needs no domain or operator action.
- Service egress should be limited where practical. Fantasy Tools has no
  network access; Fantasy Data receives only the approved provider egress
  needed by released sources.
- The deployed fantasy agent has no generic web-search or browser capability.
  Approved integrations, not agent-directed browsing, own required egress.

### 8.3 Credentials

Protected secrets include Telegram token, ESPN `SWID`/`espn_s2`, Gateway
credentials, model/provider auth, and future official football-status source
keys.

The selected NFL.com and ESPN general NFL sources require no provider key, so
they add egress and untrusted-input boundaries but no deployment secret.

- The ESPN stdio child and Fantasy Recorder each require the same protected
  mutable credential bundle because each calls the shared library in its own
  process. Fantasy Events needs none: it reads only the recorder's history. Reference preparation
  reads the bundle only to tell whether a login exists. Fantasy Data, Fantasy Tools,
  and unrelated services cannot read ESPN credentials. The recorder's history,
  which several of them read, holds each member's login id, the owner's `SWID`
  among them, and never `espn_s2`, without which an id signs nobody in
  (ADR 0150).
- Fantasy Data MCP receives only the provider credentials required by its
  released non-ESPN-Fantasy sources.
  ESPN Fantasy MCP and Fantasy Tools cannot read those keys without a concrete
  shared-source need and a reviewed permission change.
- The OpenClaw OS identity can launch the ESPN child and access the narrowly
  scoped mutable bundle. Ordinary model tools still have no generic shell or
  secret-reading capability, and no filesystem reach outside the workspace.
- The model may receive `SWID` and `espn_s2` only in an explicit
  owner-initiated private-chat initialization or replacement message, which
  the context plugin installs from before its turn. Every transcript write
  masks them. Those values must not be echoed into tool results, normal logs,
  repository files, fixtures, or notifications.
- Candidate values are accepted only as a complete pair, staged, checked
  against the confirmed league and expected team/owner identity, and
  atomically installed. ESPN passwords are never accepted.
- No secret material and no installation-specific value exists in the
  repository, which is intended for publication. Provisioning secrets that
  create the host, application secrets that must reach it, and non-secret
  installation values are held by the deployment system and written to the
  host at deploy time. An encrypted-in-repository mechanism was considered and
  rejected: committed ciphertext is permanent
  once published, and host-key encryption would require rekeying every secret
  on each rebuild.
- ESPN cookies are protected mutable auth state and are re-entered through
  Telegram after a fresh rebuild. The bundle is one file at mode `0600`, owned
  by the identity the Gateway runs as, and replacement stages a candidate beside
  it and renames it over the top, so a reader between operations sees one whole
  pair, a failed replacement leaves the working pair installed, and the mode is
  re-established on every replacement. The directory holding it also holds the
  read cache and the service logs and is created by whichever of them runs
  first, so the file's own mode is the boundary. Because a stdio child inherits the
  Gateway's identity, the mode is not what separates Fantasy Tools from the
  bundle: the absence of any code that reads the path is, backed by the model
  having no filesystem reach outside the workspace.
- Subscription OAuth/CLI auth is mutable state. Whether the post-login
  credential is portable between machines is unverified; if it is device- or
  session-bound, or provider terms disallow it, each rebuild requires an
  interactive login.
- Rotation/replacement procedures must be documented before the relevant integration is considered operational.
- Telegram message deletion is best effort and does not retract copies already
  delivered to Telegram cloud storage, OpenClaw state, model-provider
  requests, or backups. This exposure is accepted only for the initial
  single-owner personal installation and must be reconsidered for a hosted,
  multi-user, or materially higher-impact deployment.

### 8.4 Tool and action controls

- begin with the smallest compatible OpenClaw profile and a positive
  per-agent allowlist;
- expose only semantic, typed ESPN/Fantasy tools, selected bounded
  knowledge/memory access, minimal runtime necessities, and reviewed project
  skills;
- remove prohibited schemas and skill descriptions before model invocation;
  do not substitute invocation-time denial or approval;
- keep generic shell/elevated execution, web/browser, tool search, skill
  workshop/creation, plugin administration, gateway/configuration/self-update,
  and subagent/swarm facilities absent, and filesystem mutation absent beyond
  the workspace-scoped memory tools;
- keep the native scheduler tool denied, with the plugin's narrow `jobs` tool
  in its place;
- expose bounded read-only mechanics files when the core-plus-detail mode is
  selected;
- apply filtering for the effective provider, agent, channel, sandbox, and
  plugin combination and inspect the resulting catalog;
- prevent the deployed agent from writing repository-controlled paths;
- make writes globally disableable;
- enforce the committed autonomy/approval instructions;
- state the exact action when asking for approval;
- reload current state immediately before writes;
- keep particularly destructive drop, FAAB, and trade-response operations conservative unless the owner has granted them;
- log action basis/result without secrets.

The architecture intentionally accepts reliance on agent judgment rather than mandating a deterministic approval subsystem.

### 8.5 Deployment pipeline

The workflows that hold deployment secrets are themselves a trust boundary.
ADR 0031 places the provider API token, the deploy SSH private key, the
Telegram bot token, and the model-provider credential in the deployment
system's secret store, and gives the deploy workflow the ability to reach the
host. A workflow-injection or compromised-action path therefore reaches the
whole deployment rather than one component, which is a wider blast radius than
anything else in §8.3.

- Third-party actions are pinned to full commit SHAs with a version comment,
  so tag mutation cannot alter a running workflow.
- Job permissions are declared per job and least-privilege.
- Workflow definitions are linted for correctness and for the security classes
  that matter here: template injection, dangerous triggers, and unpinned
  references.
- No workflow holding deploy secrets may become reachable from an untrusted
  pull request. There are none today, and publication is
  what creates the exposure, so the control must be in place before
  publication rather than added after it.
- Secret scanning runs on every change and as a local hook
  (`docs/testing-strategy.md` §2.2), because a leaked credential in published
  history is not repairable by a later commit.

Score-driven hardening checklists are read once rather than tracked. On a
one-maintainer repository a published score optimizes a metric rather than a
risk.

## 9. Deployment model

### 9.1 Infrastructure

- One small, stateful VPS on Hetzner Cloud, cx23-class, in Nuremberg,
  Germany, running the provider's current Ubuntu image and billed
  month-to-month.
- Sizing is a constraint rather than a target: no GPU and no local model
  inference, CPU effectively unconstrained, RAM material only if something is
  built on the host rather than installed, and disk the binding constraint at
  roughly a 20 GB floor. Take the cheapest tier clearing these and resize on measurement.
- No Docker, Kubernetes, Temporal, Postgres, or ephemeral runner dependency.
- A single VM carries single-instance availability exposure. Multi-instance
  redundancy is an explicit non-goal, so provider choice does not change the
  availability class.

### 9.2 Provisioning ownership

Ansible with the `hetzner.hcloud` collection manages, matching resources by
name so that no state file exists:

- the server;
- firewall rules;
- the registered SSH keys.

The infrastructure surface is deliberately three resources. Drift detection, a
dependency graph, and plan previews are given up in exchange for statelessness;
growth beyond a handful of resources reopens that trade.

DNS, static IP reservation, object storage, and provider IAM are not used. A
rebuild yields a new IPv4, which must never be hardcoded.

The ADR 0039 external check is deliberately not a provider resource and not
per-server console configuration. It is identified by its ping URL, which lives
in the deploy secret set, so a rebuild inherits the existing
check without reconfiguration and the disposable-host model is preserved.

### 9.3 Configuration and host ownership

The agent's own configuration is portable and lives in the repository under
`openclaw/config/`, carrying the contents ADR 0042 enumerates.
Installation-specific values are supplied to it rather than written into it,
which keeps §6.1's Git authority over OpenClaw declarative configuration and
§8.3's externally held values consistent with one another.

Path independence is what makes it portable: MCP commands resolve console-script
entry points through `PATH` rather than naming absolute store paths, and
installation-state and secret locations are environment values with defaults.
Every installation consumes the same file, so the capability surface ADR 0020
depends on is reviewable in a pull request rather than observable only after a
deploy.

Configuration management owns what is host-level:

- OS and runtime/package versions;
- the pinned OpenClaw release, and installing the portable configuration
  and pointing OpenClaw at it rather than generating it;
- Python/`uv` and Node requirements;
- the monorepo's own environment, built on the host from the workspace
  lockfile, with the workspace's console-script entry points reachable on
  `PATH`;
- service users/groups, installation-state paths, and secret paths;
- the OpenClaw, Fantasy Events, Fantasy Recorder, Fantasy Reference, and Fantasy
  Model systemd services and their dependency/restart behavior;
- child-process lifecycle expectations for the stdio MCP adapters;
- journal and log-file retention, which is the §10.5 activity record's second
  half only; the session store's own retention is portable configuration;
- the ADR 0039 health-collector timer, its cadence, and its ping URL from the
  deploy secret set;
- health/readiness behavior appropriate to the first release.

Backups are provider-native and need no timer on the host.

Every target here is system-level, so no per-user configuration layer is
involved. The release accepts an existing configuration file rather than
insisting on generating an equivalent
(`docs/archive/openclaw-release-pin.md`).

### 9.4 Recovery

```text
Ansible   -> server, firewall, SSH keys (matched by name, no state file), then
             software and system configuration on the host it created
Git       -> code, policy, skills, strategy, mechanics, schedules
CI store  -> provisioning secrets, application secrets, installation values
regenerated -> ESPN credentials via Telegram, canonical cache from ESPN,
               event checkpoints via periodic reconciliation
lost      -> USER.md, MEMORY.md, and APPROVALS.md, prior conversations,
             the history, the season model's kept runs
```

Losing an approval is safe by construction: a turn with no entry covering a
write asks for it.

A rebuild from Git and externally held secrets alone must produce a
functioning new assistant. This guarantee is load-bearing rather than
theoretical, because nothing is required to survive a teardown.

`USER.md`, `MEMORY.md`, and `APPROVALS.md` are the only non-regenerable state
the assistant needs to run, totalling a few kilobytes. The owner may copy them
off through existing SSH access; that is deliberately not integrated into any
workflow and needs no tooling. Losing them costs a short `owner_setup` conversation, which
also refreshes league knowledge against current reality.

The history in §6.3 has no second source either, and it is closer to the
activity record below than to the memory files: a week that went unrecorded
cannot be observed again, so what it holds is worth exactly the season it has
accumulated. The agent reads it, so its loss leaves the agent no history from
before the rebuild, and the recorder starts again from its first poll.

The activity record is copied off the same way and needs no
tooling either, but it is not cheap to lose in the way the rest of this list
is. A short setup conversation reproduces the memory files and an unattended
turn recomposes a plan; a season of transcripts has no second source and gains
value every week it accumulates. Copying before a planned teardown is
sufficient and is the owner's step, not a workflow's. The uncovered case is an
*unplanned* host loss, since provider-native backups below are optional and
carry no retention policy — a deliberate acceptance rather than an oversight,
but a reason not to treat teardown as casually as the rest of this section
invites.

Provider-native backups may be enabled while the deployment runs, justified by
protecting operator time rather than the value of the data. The repository
carries no retention policy, snapshot lifecycle, archival step, or scheduled
extraction.

Teardown is available on demand and destroys rather than archives. No season
concept, calendar assumption, or offseason mode exists in the product; an
owner's teardown cadence is installation behavior. Teardown must also retire the
ADR 0039 external check: a dead man's switch that outlives its subject alerts
forever, and an owner trained to dismiss it will dismiss the real one.

Canonical repository files are deployed read-only. Owner- or league-specific
installation changes are re-entered through the agent or restored from a copy
the owner chose to keep; they are never recovered by editing the installed Git
baseline.

A fresh deployment is useful before ESPN setup: OpenClaw and both first-slice
stdio MCP definitions load, the packaged Fantasy Data adapter remains disabled
until an approved source exists, connection status reports `not_configured`,
and Fantasy Events remains idle. Host bootstrap has already placed the owner's
Telegram identity in the configuration, so their first message opens the
conversation league ID and ESPN cookies arrive through. It still requires that
identity, the Telegram bot token, OpenAI/OpenClaw authentication, generated
Gateway/internal secrets, the provider API token, and deploy/administrative SSH
keys outside that conversation. These are held by the deployment system and
written to the host at deploy time.

Connection is phase one of the `owner_setup` skill. Phase two, driven by the
now-readable league, covers manager knowledge the data cannot supply, league
conventions ESPN does not model, and the weekly trade challenge setting. The
skill resumes by inspecting connection status and recorded memory entries
rather than tracking completion state, so interruption is recoverable and the
initial pass and later additions use one mechanism. Setup is never a
precondition for correct operation.

Direct protected-file replacement over SSH and a personal Apple Shortcut that
submits to such a command are documented break-glass possibilities only. They
are not planned product features and no phone SSH identity is required.

### 9.5 Installations off a dedicated host

The sections above describe the dedicated host the deploy workflow provisions.
It is one way an installation comes up, and two others share everything but the
host (ADR 0083). None of the three is the project's.

**An installation on a machine of its own** is installed to a prefix outside any
checkout, where a launcher runs the Gateway, Fantasy Events, and Fantasy
Recorder in the foreground. It does without privilege what configuration
management does on a dedicated host, and leaves supervision to whoever runs it.

**The development installation** is run from a checkout to develop the agent,
and is configured only from test credentials: a test bot and test accounts in a
test league, bound when it starts. Everything it reaches is throwaway, and it
has no means of reaching a real league. It keeps its state, its ESPN binding,
and its logs under the checkout, so checkouts share nothing but the test
credentials, the pool of test leagues each claims one of, and the Codex login.
The checkout also runs a read-only dashboard preview on loopback. It can run
alone against the same recorded history and saved season model runs. Neither
installed launcher nor dedicated host starts the preview.

The agent runs locally without the public dashboard. Telegram messages use
outbound long polling (§7.2);
the released MCP adapters are stdio children with no listening sockets and the
Gateway binds loopback (§8.2); state is SQLite; and no GPU or local inference
is required (§9.1). Each installation supplies its own Telegram bot, since one
bot is polled by one installation at a time, and its secrets reach it as
environment values that never land in a working tree: `.envrc` is committed,
so a token written there is a token committed.

What a dedicated host provides and a machine may not is continuous operation.
Scheduled work, event polling, and recording stop when the machine does, and
no accommodation is made for that.

What does not vary is the sharing itself: every installation consumes one
configuration and one application code path, differing only in environment
values. A second configuration, or a branch in application code for one way of
running, is out of scope.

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
ESPN status/result class, latency, and response size
ESPN cache/revalidation outcome
ESPN retry reason, server-directed delay, attempt, and cooldown state
source state fingerprint
phase/season fingerprint
workflow and strategy/procedure version
schedule ownership, purpose, and instance
OpenClaw session key
Gateway acknowledgement/error
write action and result classification
```

Of the two identifiers there, the `OpenClaw session key` is the one §10.5's
join is made on, narrowed by timestamp and operation. `correlation_id` groups a
service's own work and carries no meaning outside it. A service that can obtain
neither logs neither, and §10.5 says which services those are.

Never log:

```text
espn_s2
full SWID
Authorization headers
Gateway auth tokens
subscription refresh tokens
private chat content unless explicitly required and protected
```

Credential initialization and rotation may log only a correlation ID, safe
health/reason classification, expected league/team verification outcome, and
replacement time. They never log the submitted message, tool arguments,
cookie values, fragments, or password-like input.

### 10.2 Assembled-context inspection

The assembled model context is the project's largest artifact and the one with
no other means of verification. It is composed at runtime from roughly a dozen
sources under different ownership — host system material and tool schemas,
repository policy and strategy, generated mechanics, activated skill bodies,
two installation memory files, conversation history, and the rendered current
reference. Nothing else in the system observes them together.

The deployment must produce that assembly as an
inspectable artifact carrying component boundaries and measured token counts,
and the manually triggered deploy to emit one.

The artifact must reflect the request the runtime actually sent. Reconstructing
it from the same inputs on the build side is a weaker substitute that cannot
observe the two failures worth catching: bootstrap truncation, which leaves the
on-disk file intact while shortening the injected copy, and a current reference
that failed to insert. What the deploy reads is the runtime's own record of a
turn on the host: the compiled prompt, its accounting of every file it injected,
and the budget it planned against. That record is not the bytes on the wire, so
it settles composition and size and leaves the absence assertion above to a
capture of the request itself, which is the difference.

Production is host-side and asks nothing of the model. The deploy triggers one
turn so that a context is assembled and recorded, then builds the artifact from
that record rather than from anything the agent reports about itself, and the
artifact does not enter the deployed agent's context or capability surface — the same boundary drawn for health. It carries assembled prompt material and is
therefore governed by the redaction discipline wherever it is stored or transferred.

`docs/testing-strategy.md` §2.5 states the invariants asserted against it;
`docs/context-plan.md` §3 is the inventory it is compared to.

### 10.3 Health and operator visibility

Distinguish:

- process liveness;
- readiness to serve tools;
- upstream dependency health;
- ESPN credential health;
- source-data freshness;
- write-enabled/disabled state.

Expected operator checks include OpenClaw status/MCP diagnostics, persistent
service status, and `journalctl` inspection. Exact CLI commands must be
verified against the pinned release.

The historical expected command surface to verify is:

```text
openclaw status
openclaw mcp status --verbose
openclaw mcp doctor --probe
systemctl status openclaw-gateway
systemctl status fantasy-events
systemctl status fantasy-recorder
systemctl status fantasy-reference
journalctl -u <service>
```

Basic useful metrics include poll success/latency, last successful fetch, upstream failures, cursor lag, Gateway acknowledgement latency, event attempts, write outcomes, SQLite size, CPU, memory, and disk. Elaborate SLOs are not required initially. These are also the §10.4 collector's inputs, so each must be readable from persisted state rather than reconstructable only by reading logs.

Scheduler visibility additionally includes the current phase, next weekly
planner run, job inventory, reconciliation diff, and recovery actions. Bounded
trade/claim generation reports configured caps, pruning, and truncation.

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

### 10.4 External liveness and alerting

Everything in §§10.1–10.3 requires someone to look. Because silence is the normal
output of a healthy system, a dead deployment and a
quiet week produce identical evidence to the owner. ADR 0039 closes that gap
from outside.

```text
systemd timer (~5 min)
  -> health collector reads systemd, disk, SQLite, journald
  -> compose compact status body
  -> outbound HTTPS ping: success, or failure with reason
       -> external check (Healthchecks.io)
            -> dashboard: last ping time and stored bodies
            -> alert on absence past grace, or on failure ping
                 -> Telegram (monitor's own bot) + email
```

The collector reads only facts the system already produces by operating: unit
state and restart counts, disk usage, SQLite size, per-dataset last successful
fetch and freshness, source health, event cursor positions, typed ESPN
credential health, and journald error and Telegram polling-watchdog restart
patterns. It performs no synthetic probing, so it consumes no ESPN request
budget; the credential probe stays suspicion-triggered.

Three boundaries hold. The collector is invisible to the model — no health
capability enters the agent's catalog, and a failing agent is never asked to
report on itself. Health is derived rather than probed. And the ping follows the
work rather than preceding it, since a signal emitted independently of the work
proves only that the emitter ran.

Detection depth is layered and bounded. The collector covers host, network,
units, disk, freshness, and credentials every five minutes. That the scheduler
still fires the reconciliation tick and OpenClaw still accepts it is proven only
as often as the tick runs, which is why ADR 0039 moves the tick default to
six-hourly. One check carries everything: the collector reads the tick's last
run from the scheduler's own record, and `tick overdue` is a failure reason like
any other (ADR 0092). A process that accepts the tick but cannot complete a
turn is visible only where the credential alarms catch its cause; this is
accepted rather than solved.

Checks are configured by period and grace, never by expected clock time. The
tick's hour is arbitrary under ADR 0029 and its cadence is configuration, so an
expected-time check would duplicate a setting nothing keeps in sync. Period and
grace fail safe: a more frequent tick merely pings early.

### 10.5 Activity record and retention

A durable record of what the assistant did is required, for owner
review and end-of-season reconstruction. It is assembled from two existing
sources rather than a new one:

- **OpenClaw session transcripts**, already owned as mutable installation state
  under §6.2, carrying the conversation, the agent's reasoning as expressed in
  its replies, and its tool calls;
- **the structured service logs** of §10.1, carrying what the system actually
  did: ESPN request outcomes, write actions, and result classifications. A
  service writes its own newline-delimited file under installation state
  rather than reaching journald as its standard error. The Gateway pipes an
  MCP child's standard error rather than letting it inherit, and forwards it at
  a level no host runs at, so a child's stream reaches neither the journal nor
  the Gateway's own log file. §3.15 owns that record, and §9.3 owns its
  rotation.

The `OpenClaw session key` in §10.1 is what joins them, narrowed to a turn by
timestamp and operation. The transcript says what the agent decided; the
service log says what happened at the boundary, and neither is sufficient alone
for a post-mortem.

A dedicated `correlation_id` would join them more precisely and is rejected.
Nothing of ours reaches a transcript except a tool call's arguments and its
result body, so an id the transcript carried would have to travel in the
result, entering the model's context on every tool return for a value the agent
must ignore. That is the opposite of a record written as a byproduct of
operating.

An MCP adapter cannot supply the session key either. The pinned release keys
its own MCP runtime by session and never passes that key to a child: a
`tools/call` carries the tool name and its arguments and nothing else, and a
child's environment is resolved once from its server definition rather than per
turn. Adapter records are joined by timestamp and operation alone, which is
unambiguous while one session is active at a time.

Nothing here involves the model. There is no logging tool, no catalog entry,
and no workflow that depends on the agent recording its own behavior — the same
boundary drawn for health, for the same reason.

Retention is three settings rather than one. The pinned release runs its own
session-store retention policy whether or not it is configured, so the
transcripts are governed by the portable configuration of §9.3 and the journal
by the host settings there; ADR 0050 pins those two against one disk budget.
The service logs are the third, and they are not in the journal, so the 2 GiB
that record gives the journal does not reach them. Their files carry a ceiling
of their own, set to the same 2 GiB and enforced by rotation count times size
in §9.3. Observability therefore holds 10 GiB of the host's 40 rather than the
8 GiB ADR 0050 names, and that record's first reconsideration trigger is the
one this answers.
Sizing must be deliberate rather than defaulted, and
disk is the binding constraint on the selected host
size; full transcripts include tool results, and ESPN payloads are not small.

The runtime's own per-turn record of what it assembled is outside what this
retains. It is a rolling per-session window that drops its oldest entries while
the session is still live, so §10.2's artifact is produced at the turn it
describes rather than recoverable afterwards.

Redaction is best effort at capture, under the §10.1 never-log discipline. The
owner's ESPN cookies are masked before the transcript is written, so the
durable record carries none from a rotation made through the command. Values
submitted before the command existed stay in the transcripts written then, and
no retroactive scrubbing is planned.

## 11. Failure handling

| Failure | Initial behavior |
|---|---|
| ESPN authentication no longer works | Distinguish suspected/confirmed invalid credentials from upstream drift where evidence permits; stop writes, preserve event checkpoints, expose safe health, and send one deduplicated notice with generic and iPhone Safari cookie-retrieval instructions. Stage and verify a complete owner-supplied replacement pair against the configured league/team before atomic installation, then send one recovery notice without requiring a restart. |
| ESPN API shape changed | Fail explicitly, preserve raw sanitized diagnostic evidence where safe, avoid interpreting missing data as a real state deletion, and update fixtures/contracts. |
| ESPN rate limit/transient error | Honor valid `Retry-After` or endpoint-local pacing, otherwise use bounded capped backoff with jitter. Enter cooldown after repeated failures and do not create request storms. |
| ESPN `403` | Treat as ambiguous among authentication, endpoint drift, policy/edge rejection, and upstream behavior. Cool down, preserve safe diagnostics, and use the credential-health probe before requesting rotation. |
| Write input fails validation | Return a typed validation result and let the agent reconsider. |
| ESPN refuses a write | Classify the refusal from the response and report it rather than retrying blindly. This is where an illegal action is caught. |
| Write response lost/ambiguous | Do not claim success; reconcile through a current-state read before any retry where practical. |
| Gateway unavailable | Keep the affected checkpoint and retry later. |
| Gateway accepted but downstream delivery fails | Accepted best-effort gap; no guaranteed Telegram delivery. |
| Duplicate event after crash/timeout | Acceptable; stable keys should reduce duplicates where supported. |
| Several state changes during outage | Latest snapshot transition may collapse intermediate changes; activity cursors preserve observed chronological entries when available. |
| Incremental event missed or never delivered | Periodic comprehensive reviews reload full current state and eventually surface actionable current conditions; missed historical transitions may remain unreported. |
| Any baseline job missing, overdue, or lost | The declared reconciliation tick recreates or invokes it on its next run; a never-created job is indistinguishable from a lost one. |
| A job's injector cannot reach the Gateway | The injector retries for about a minute; the one-shot is then disabled rather than retried, and its failure alert reaches the owner on Telegram. |
| A job is out of phase or from another season | Exit quietly or retire it through the job diff; never perform stale fantasy work. |
| Projections cannot be read at deadline | Preserve a legal safe state, expose the unknown, and request owner direction unless a separately approved degraded-data policy applies. |
| Trade counter operation unsupported | Recommend the counter only; do not improvise a write sequence. |
| Malformed persistent source entry | Bound retries and prevent one entry from blocking all monitoring; exact quarantine mechanism is implementation-time. |
| OpenClaw/model provider unavailable | Preserve custom service state; retry/notify when practical; provider/model remains configurable. |
| Compaction fails or times out | Preserve the session mapping, surface an actionable operator error, avoid an infinite retry/blocking loop, and retain a documented reset/recovery path. |
| Compaction occurs too frequently | Inspect fixed context and tool-result growth; reduce context or reconsider the route before adding summary machinery. |
| The recorder has not read a dataset the reference shows | Render what was last kept with when it was read, and leave it out with a note once it is more than a day old; do not manufacture missing facts. |
| Source text attempts prompt injection | Preserve only the bounded attributed fact/headline as delimited data and ignore embedded instructions. |
| Material decision information is unavailable | Name the gap and its effect, then ask the owner or qualify the answer; do not browse or store it in personal memory. No gap-capture artifact exists — the conversation is the record. |
| Waiver order model unreadable from league settings | Stop the acquisition workflow explicitly rather than assuming a model or asking the owner. This is an ESPN contract change; handle it under the API-shape row and the RM-02 audit. |
| Model requests a prohibited or nonexistent capability | Do not add prompt explanations or enable a generic escape hatch; verify the effective catalog and treat unexpected visibility as deployment-policy failure. |
| Handbook build or validation fails | Do not publish new generated artifacts; retain the last reviewed valid version and fail repository validation visibly. |
| Detailed mechanics file cannot be read | Preserve uncertainty, use current ESPN/deterministic feasibility evidence, and do not invent the mechanic; escalate when the difference would materially change an action. |
| Handbook contradicts current ESPN behavior | Treat current ESPN state and deterministic legality as operationally controlling; allow only minor authorized adaptation, log the discrepancy, and require approval for material change. |
| Runtime attempts repository mutation | Deny through filesystem/tool capability and log the attempt without changing the portable baseline. |
| SQLite locked/corrupt/full | Fail visibly without advancing checkpoints; recovery/retention details must be defined with implementation. |
| Host reboot/process crash | systemd restarts services; persisted state remains on disk. The liveness ping stops for the duration, so the grace window must exceed a normal reboot and deploy. |
| Host or deployment lost | Re-run the deploy workflow for a fresh functional assistant from Git and externally held secrets; `USER.md`, `MEMORY.md`, and prior conversations are lost unless the owner kept a copy. The external check alerts on the missing ping rather than waiting for the owner to notice. |
| Health collector fails or the host loses egress | Pings stop and the external check alerts past its grace window. The collector is deliberately not supervised into a retry loop; absence is the signal. |
| External monitoring service is unavailable or wrong | Degrades to the pre-ADR-0039 situation — no monitoring — rather than to a broken assistant. A false alarm costs attention; a missed alarm costs what it would have cost anyway. Nothing in the product consumes the check's state. |
| Reconciliation tick stops firing | Detected as an overdue-tick alarm within roughly one cadence plus grace, from outside the deployment. Nothing inside can detect this, since any checker shares the failure. |
| Alarm thresholds produce repeated false alerts | Treat as a threshold and grace problem and retune, or delete the alarm. An alarm the owner learns to dismiss is worse than none. |

## 12. Important technical constraints

1. One Git monorepo initially.
2. Python packages/executables with a root `uv` workspace and lockfile are the
   intended application layout. The root is virtual — workspace configuration
   and one lockfile, never imported or run — and each member carries its own
   project file.
3. Three distinct agent-facing MCP domains use local stdio under OpenClaw
   ownership and expose no listening ports: ESPN Fantasy data/actions,
   non-ESPN-Fantasy current data, and pure Fantasy Tools calculations. Only
   released capabilities are enabled.
4. MCP is not the internal protocol; Events and reference preparation import
   the same source application libraries used by the data MCP adapters.
5. Events enter OpenClaw through the Gateway's `agent` method as labelled text, never MCP resources.
6. The initial system uses no custom debounce and no transactional outbox.
7. Shared canonical/cache and operational event state use SQLite; portable
   repository knowledge uses Markdown/YAML; owner/league-specific knowledge
   uses mutable installation memory; no Postgres.
8. OpenClaw configuration is pinned and declarative; self-mutating install/update flows are not authoritative.
9. ESPN interfaces are undocumented and must be isolated, fixture-backed, and revalidated by season/version.
10. The current season/year must be explicit.
11. Raw ESPN wire operations, cookies, and transaction payload construction are hidden from the model.
12. Deterministic legality/calculation exists before the corresponding production write or recommendation claims that support.
13. The architecture targets best-effort personal-project reliability, not lossless distributed delivery.
14. ESPN access uses a stable request profile under the HTTP library's own
    `User-Agent`, not browser impersonation or bot-control evasion.
15. ESPN request budgets and cooldowns remain conservative per process, while
    eligible reads share persistent cache/freshness metadata and a short
    expiring per-key refresh lease. A network broker requires evidence that
    local SQLite coordination is insufficient.
16. Every outer agent turn receives one on-demand replaceable current fantasy
    reference outside transcript memory; raw facts are canonical once,
    external text remains lower-trust data, and every rendered source fact is
    independently retrievable through one of the two data MCPs.
17. Player forecasts come from tools and models that can be tested against
    results, starting from ESPN's league-applied pregame projection. The agent
    never adjusts one by hand.
18. The curated mechanics handbook is generated deterministically from
    modular, evidence-linked sources; full inclusion is preferred and
    core-plus-bounded-file access is the only planned fallback.
19. The deployed fantasy agent has no generic web-search/browser capability
    and cannot mutate repository-controlled content.
20. Complete common strategy is persistent context, complete workflow
    procedures come from skills, and optional strategy examples require
    explicit triggers rather than generic search.
21. Version control owns non-exhaustive schedule purposes and policy; concrete
    phase-aware jobs are installation state and may include additional
    agent-created work.
22. OpenAI's recommended agentic GPT runs through the embedded OpenClaw runtime
    with standard reasoning effort and preferred subscription-backed auth. The
    native Codex harness and automatic alternate-provider fallback are not part
    of the initial deployment.
23. “Every run” for the current fantasy reference means every outer agent
    turn. Its ambient snapshot does not refresh between internal tool/model
    continuations; semantic reads and pre-write revalidation provide stronger
    decision-relative freshness.
24. Compaction occurs at completed-turn thresholds at the pinned release's
    reserve, keeps about 30,000 recent tokens verbatim, and carries no
    correctness dependency on generated summaries.
25. The OpenClaw workspace is a purpose-built, pre-seeded mixed-permission
    namespace: repository-controlled bootstrap files and skills are immutable,
    `USER.md`, `MEMORY.md`, and `APPROVALS.md` are the only writable workspace
    files,
    and the default personal-assistant bootstrap, heartbeat, dated journals,
    session-memory hook, and dreaming are disabled.
26. The deployed model-visible tool, skill, and plugin surface is a positive
    allowlist. Prohibited capabilities are absent before model invocation,
    with the single permitted exception; sandboxing and permissions
    independently limit blast radius.
27. The native scheduler tool is denied. The agent schedules through the
    plugin's `jobs` tool, and every job, the reconciliation wake included, is a
    command job that injects into the main session (ADR 0080).
28. Liveness is proved by an outbound push to an external check, never by an
    inbound probe, a provider console, or an on-host monitoring stack. The
    health collector is invisible to the model, derives health from real work
    rather than synthetic probes, and its absence — not its content — is what
    alerts the owner.
29. Deployed Python dependencies are installed on the host from the workspace
    lockfile, and the OpenClaw release from the version `package-lock.json`
    pins (ADR 0053, ADR 0133). A rebuild therefore depends on the package
    indexes those versions are published on, which is the cost of retiring the
    closure.
30. The agent's configuration is one repository file consumed by every
    installation, however it is run (ADR 0042, ADR 0083), which is where item
    26's positive allowlist lives. No way of running it acquires a second
    configuration or an application code path of its own.

## 13. Planned delivery order

The historical numeric phases are superseded as a fixed ordering, while their deliverables remain required. The dependency-corrected order is:

1. Specification/evidence and supported read slice.
2. Monorepo, fixtures, CI, and package boundaries.
3. Reproducible OpenClaw/Telegram host with writes disabled.
   The host admits the first owner through the configured Telegram
   allowlist, starts with `not_configured` ESPN state, and accepts verified
   league ID plus credentials through the private onboarding conversation.
4. Curated mechanics generation, context-plan measurement, and verified
   stable mechanics inclusion, including the effective route budget,
   post-compaction baseline, retained-tail behavior, and representative task
   headroom.
5. ESPN reads, shared persistent source cache/freshness coordination, the
   projection-authority contract, and an on-demand replaceable
   current-reference renderer.
6. Useful read-only workflows using the same reference path.
7. Minimum scoring/eligibility/locks/fingerprint/lineup validation and
   ESPN-projection optimizer slice.
8. Conversational approval plus one controlled reversible lineup write.
9. Phase-aware runtime scheduling, weekly planning, and full-state
   reconciliation driven by the single declared tick.
10. Event watcher and best-effort Gateway delivery.
11. Incremental add/drop, waiver/FAAB, and trade writes behind separate gates.
12. Fantasy Data MCP with NFL.com latest weekly injury reports and current
    game-day inactives, then only consumer-backed ESPN general NFL enrichments,
    cross-source identity/authority rules, and approved league-relative
    calculations.
13. Committed non-empty autonomous-write policy in operational mode, released incrementally.

This order may evolve, but a skill must not claim a dependency that does not exist and a production write must not precede the validation needed for that specific capability.

## 14. Assumptions and unresolved boundaries

The following are not silently resolved here:

- exact shared canonical/cache schema, dataset freshness ages, refresh-lease
  timing/recovery, and source-state permission split;
- exact OpenClaw version/schema/session/Gateway/idempotency/backup, Telegram
  private-chat/message-deletion, and stdio child-lifecycle semantics;
- exact OpenClaw stable-handbook injection and bounded read-only detailed-file
  mechanism, plus measured selection of full versus core-plus-detail;
- pinned GPT active-context discovery, fixed post-compaction baseline,
  representative per-workflow growth, and exact reserve-threshold behavior;
- full supported league-setting envelope;
- exact pinned GPT model/auth validation, whether the subscription credential
  is portable between machines, cost fallback, exact runtime schedule times,
  source polling cadence, identity fallback, and Fantasy Data MCP schemas;
- runtime phase-field capability, and whether the pinned scheduler's firing,
  stagger, retry, and overdue-at-startup behavior match its documentation;
- the liveness collector's cadence, grace windows, and alarm thresholds;
- degraded-projection behavior at a final consequential deadline;
- executable trade-counter support;
- measured budgets for the two accepted memory layers, the provenance marker
  format, and the exact pinned per-path enforcement and bootstrap-cap values;
- persistent OpenClaw/Fantasy Events identity split and shared credential-file
  permissions;
- database table/migration details.

Unresolved decisions are open GitHub issues.
