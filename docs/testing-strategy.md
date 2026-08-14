# Testing Strategy

**Status:** Durable verification source of truth  
**Last updated:** August 1, 2026
**Related:** `docs/product-spec.md`, `docs/architecture.md`,
`docs/context-plan.md`, `docs/strategy-spec.md`, and
`docs/open-questions.md`

## 1. Purpose and principles

Testing must make an undocumented ESPN integration and agent-driven write path safe enough for a personal game project without demanding enterprise-grade ceremony. Tests should concentrate on deterministic code, integration contracts, secret safety, stale-state handling, and representative agent behavior.

Principles:

1. Test the smallest layer that can prove the behavior.
2. Use deterministic fixtures for most work; do not make ordinary test runs depend on the live private league.
3. Treat ESPN and OpenClaw behavior as versioned contracts that can drift.
4. Release reads before writes and release each write category independently.
5. A write may not claim success without a classified response and, where practical, a verification read.
6. Agent instructions require bounded manual behavioral exercises where
   judgment is material, not only Markdown review; automated tests do not
   invoke an LLM.
7. Fixtures and logs must be sanitized before commit.
8. Reliability expectations are proportional: exercise normal retry/crash paths, but do not require proof of lossless delivery.
9. Documentation and tests evolve together as implementation research discovers ESPN semantics.
10. The replaceable current fantasy reference and ESPN projection-authority
    contract are model-facing APIs and require deterministic, integration, and
    behavioral verification.
11. The mechanics handbook is also a model-facing API: canonical modules,
    generated full/core artifacts, placement, bounded file access, and
    behavioral use must be reviewed together; any model-invoking portion is a
    manual exercise.
12. Context decisions are evaluated across the complete assembled prompt, not
    through isolated token counts. Model-invoking attention checks remain
    manual.
13. The deployed agent's lack of web access and inability to mutate the
    repository baseline are enforced capabilities that require tests.
14. The selected model/runtime and current-reference lifecycle are versioned
    contracts: OpenAI flagship GPT runs through embedded OpenClaw, and one
    outer turn retains one ambient snapshot across internal continuations.
15. Compaction summaries are continuity aids, not authoritative state. Verify
    effective route budget, completed-turn threshold, recent-tail retention,
    representative task fit, and failure recovery against the pinned runtime.

## 2. Test layers

### 2.1 Static and repository checks

Required for every change once the relevant tooling exists:

- formatting and linting for Python, Nix, Ansible, JSON/JSON5/YAML, Markdown, and shell files in scope;
- Python type checking for public and cross-package interfaces;
- dependency/lockfile consistency;
- JSON Schema or equivalent validation for MCP inputs/outputs, event
  envelopes, policy files, schedule-purpose catalogs, and owned runtime jobs;
- Nix flake evaluation/checks;
- Ansible syntax and lint checks without applying infrastructure;
- secret and sensitive-data scanning of the repository and fixtures;
- documentation link/reference checking;
- mechanics manifest/module/evidence schema, stable-ID, coverage, generated
  full/core consistency, and token-size validation;
- strategy coverage validation: every section and subsection of
  `docs/strategy-spec.md` must resolve to a runtime destination in its §9
  artifact map, directly or through an ancestor, and the check must fail on an
  unmapped block. Subsections carrying no identifier of their own are the
  common case and must resolve through their parent rather than being skipped.
  Resolution is by destination, not by identifier: a row may name its material
  descriptively rather than by `STR-` code, and §9's own explanatory
  subsections describe destinations rather than requiring one. An
  identifier-only matcher is the wrong implementation and will report false
  failures.
  This is the strategy analogue of the mechanics coverage validation above,
  and it exists because most of the specification's operative detail lives in
  unidentified subsections whose omission from a generated artifact would be
  silent — the agent would behave plausibly while missing the boundary the
  subsection was written to establish;
- context-plan required-field and aggregate-size validation;
- `git diff --check` or equivalent whitespace validation.

Exact tools are implementation details and should be selected when scaffolding the repository.

### 2.2 Unit tests

#### `espn-fantasy`

Cover:

- response parsing into normalized models;
- missing, optional, reordered, and unexpected response fields;
- auth/cookie handling without exposing values;
- credential-health and expired-auth classification;
- `not_configured`, suspected-invalid, invalid, and upstream-unavailable
  connection-state transitions;
- installation-profile and credential-provider reload behavior;
- complete-bundle parsing, candidate staging, expected league/team
  verification, atomic replacement, and preservation of the active bundle on
  failure;
- semantic request construction;
- the pinned browser-compatible request profile, including the stable
  `User-Agent`, required ESPN application headers, only `SWID`/`espn_s2`
  cookies, and absence of fabricated browser-only headers;
- cache-key normalization, ETag storage, exact-request `If-None-Match`, `304`
  reuse, and refusal to reuse a validator for a changed request;
- valid, missing, malformed, and out-of-range `Retry-After` and
  endpoint-local `Polling-Interval` handling;
- conservative request-budget and bounded-concurrency enforcement;
- capped retry/backoff/jitter and cooldown transitions for `429`, ambiguous
  `403`, and transient service failures;
- no automatic credential invalidation from `403` alone and no blind retry of
  an unknown-outcome write;
- transaction wire-payload generation;
- error normalization and retryability classification;
- recent activity and transaction parsing;
- state refresh and ESPN-specific stale/version checks;
- write response classification and verification behavior;
- redaction of cookies, headers, URLs/query fields, and private text.

#### `fantasy-engine`

Cover:

- scoring rules, including custom and negative scoring;
- identity mapping and ambiguous/unmatched identities;
- player/slot eligibility;
- locked players and game-time edge cases discovered for the supported league;
- legal lineup enumeration;
- lineup change validation;
- optimizer objectives, constraints, ties, and deterministic output;
- legal scenario comparison using ESPN projection values;
- ADR 0033 availability conversion: correct per-position factor, multiplicative
  per-game form, horizon independence when applied to a rest-of-season value,
  raw/factor/converted all reported, refusal to apply the factor to a weekly
  pregame value, refusal to vary it by player, and refusal to reduce it by
  games already missed;
- normalized state fingerprints;
- waiver/free-agent ranking primitives;
- positional market survey: replacement baseline, value over replacement, pool
  outlier gap, per-team startable counts against required starts including FLEX
  eligibility, negative coverage when a team cannot legally fill its starts,
  and correct behavior when future-week projections are unavailable;
- survey output filtering: full grid computed, two-tailed materiality selection
  retaining deficits and material surpluses, uninformative middle omitted, a
  comfortable high-coverage team not selected on magnitude, the backstop cap
  engaging only on a pathological week, and omission counts reported rather
  than truncated silently;
- coverage-horizon and bye/absence calculations;
- complete roster-change and conditional-claim portfolio simulation, including
  a multi-claim run in which winning the first claim changes the position used
  to evaluate the rest;
- waiver order model resolution from league settings, current league-wide
  order, post-claim position under each model, computable need signals for the
  teams ahead, and explicit failure when the model is absent;
- waiver period resolution including the "no waivers" setting, which must
  select the immediate-add branch unconditionally rather than a claim branch;
- plan artifact lifecycle: time-based expiry evaluation, the reconciliation
  sweep removing expired artifacts, and an expired artifact being unreadable
  rather than readable-but-rejected;
- recent-result surprise: per-period actual against in-force projection,
  two-tailed selection, ownership tagging, component output with no composite
  score, and correct behavior for a missing actual, a missing projection, a
  zero projection, and a player who did not play;
- news payload handling: dropping video and premium items, preserving
  returned order rather than re-sorting by publication time, athlete and team
  identity joins, an item with no athlete tag surviving, and truncation to the
  item cap with counts reported;
- plan predicate resolution against canonical state, including the empty pool,
  a single candidate, and a tie at the top of the projection sort;
- plan precondition evaluation, distinguishing a failed precondition from a
  predicate that merely resolves to an unanticipated player;
- deadline budgeting: expected process duration against the earliest binding
  lock, refusal to begin a sequence that cannot complete, and consequence
  ordering of a truncated write sequence;
- FAB context, legal bids, and model-selected ceiling enforcement. The owner's
  league is not FAB, so this capability is verified by fixtures only and ships
  without controlled live verification; its release record must say so rather
  than imply parity with the priority path;
- roster surplus and trade evaluation;
- bounded/pruned trade-package generation;
- phase and conservative clinch/elimination calculation;
- schedule ownership, inventory, and idempotent diff;
- domain transaction legality.

For small rosters, compare lineup enumeration and optimization against a simple exhaustive oracle. Property-based tests should assert invariants such as no duplicate player, valid slot eligibility, preservation of locked players, stable canonical fingerprints, and optimizer output belonging to the legal set.

#### ESPN Fantasy MCP

Cover:

- tool schema validation;
- correct mapping from semantic tool request to shared-library call;
- implicit use of the configured league and absence of league selection from
  ordinary tool inputs;
- `espn_initialize_connection` and `espn_replace_credentials`, including
  unconfigured/configured state guards, verification of the owner-supplied
  league, capture or matching of team/owner identity, password rejection,
  candidate verification, and secret-free results;
- bounded/paginated output shaping;
- secret-safe error and result shaping;
- stdout containing only MCP protocol traffic, with redacted diagnostics on
  stderr;
- write-disable behavior;
- typed validation, conflict, upstream, and unknown results;
- absence of generic raw ESPN tools.

#### Fantasy Data MCP

Cover each released source capability:

- tool schema validation and mapping to `fantasy-data` application operations;
- source-neutral semantic names rather than provider-endpoint mirroring;
- bounded reads and explicit refresh behavior;
- provider, authority, effective/observed time, freshness, coverage, missing,
  cached, conflict, and degraded semantics;
- reference parity for every retained non-ESPN-Fantasy source fact;
- NFL.com latest-weekly-report semantics without invented daily history or
  publication timestamps;
- NFL.com current-inactive semantics with complete provider-native rows,
  season/week/game scope, no invented historical archive, and no activation
  inference from absence or incomplete coverage;
- explicit ambiguous/unmatched NFL.com identity outcomes rather than
  best-guess joins;
- optional ESPN general fields remaining descriptive, nullable, scoped to
  released consumers, and distinct from ESPN Fantasy projections;
- absence of arbitrary URL, generic search, raw provider request, full-article,
  secret, and unbounded-prose operations;
- stdout/stderr discipline and provider-secret redaction; and
- no tool visibility before its source and consuming capability are released.

#### Fantasy Tools MCP

Cover:

- tool schema validation and mapping to `fantasy-engine`;
- limits on returned lineups, free agents, and trade packages;
- provenance and source-fingerprint metadata;
- stable outputs for deterministic inputs;
- absence of ESPN/provider wire or credential concerns; and
- denial of network/source access with every input supplied explicitly.

#### Shared source state and refresh coordination

Cover:

- canonical/cache identity by source, league/season, semantic dataset, and
  normalized parameters;
- caller maximum-age decisions and fresh local-cache reuse;
- exact-request ETag association and `304` reuse;
- an expiring per-key refresh lease allowing only one concurrent refresh;
- bounded waiter behavior and safe cached degradation;
- lease recovery after process death;
- write-driven invalidation of affected ESPN datasets;
- WAL/busy-timeout behavior and atomic repository updates;
- separation of shared canonical/cache records from Events-owned cursors and
  delivery checkpoints; and
- optional repository injection preserving standalone `espn-fantasy` use.

#### `fantasy-events`

Cover:

- relevant-state normalization and snapshot diffs;
- no event for unchanged or semantically equivalent state;
- activity cursors and oldest-unseen-first processing;
- stable normalized event IDs;
- thin event envelope creation and schema versioning;
- correlation/deduplication behavior across state/activity sources as implemented;
- Gateway payload construction with target session, priority-selected queue mode, and idempotency key;
- send-before-save/checkpoint behavior;
- ordinary retry behavior;
- partial/malformed upstream responses not appearing as false mass changes;
- current-inactive first publication, exact safe same-game
  additions/removals/corrections, missing-baseline fallback, cross-game/week
  isolation, page rollover, and preservation of last-good state on
  partial/malformed input;
- kickoff-relative refresh calculation from canonical game times, request
  coalescing, flex/reschedule handling, and no player-aware/watchlist
  dependency;
- initial-baseline/reconciliation behavior;
- bounded handling of a permanently malformed source entry;
- source-health updates;
- use of shared ESPN Fantasy and Fantasy Data application operations without
  MCP calls;
- polling only fields required by defined event logic rather than every
  reference dataset;
- idle behavior before ESPN connection initialization;
- authentication-failure checkpoint preservation, notification
  deduplication, generic and iPhone-specific recovery instructions, and one
  recovery notice after a verified replacement;
- SQLite transaction failure behavior.

#### Current fantasy reference renderer

Cover:

- canonical-once joins for league, roster-slot, player, game, availability,
  projection, and event facts;
- deterministic player relevance, event materiality, retention, and omission
  reasons;
- stable slow-to-volatile block ordering and final freshness/health ledger;
- compact-English escaping and delimiting of source-supplied text;
- prompt-injection strings remaining inert data;
- exact retained projection record: current full-precision league-applied
  value, previous three or four actuals, nullable observed-change time, and
  current/latest-cached state;
- projection changes updating the value and observed-change time without
  creating a revision log;
- unchanged values preserving the prior observed-change time;
- clean startup with no local projection observation;
- failed refresh retaining a marked cached projection;
- on-demand assembly without a continuously maintained rendered file;
- local canonical-state reuse and refresh of only missing or unacceptably
  stale datasets;
- no MCP calls from reference preparation;
- every rendered ESPN source fact retrievable through ESPN Fantasy MCP and
  every rendered non-ESPN-Fantasy source fact retrievable through Fantasy Data
  MCP;
- approved deterministic summaries with formula/sample metadata;
- exact fantasy-league SOS calculation over completed opponent matchups,
  including repeated opponents, incomplete weeks, raw value, rank, and sample
  size;
- separate latest-weekly practice, questionable, doubtful, out, explicitly
  sourced active/inactive, source-reported reserve-list, suspension, release,
  and non-injury availability semantics;
- a compact game/team-grouped current inactive block containing offensive,
  defensive, and special-teams source rows without a model-managed watchlist or
  workflow-specific registration;
- official inactives expiring from current presentation after their applicable
  game without becoming false active facts or affecting the next week;
- unknown output when daily practice history, report time, complete
  roster/list state, return eligibility/timetable, transaction completeness, or
  official inactive evidence is unavailable;
- source-authority cases proving that a newer lower-authority report does not
  automatically replace an applicable official fact;
- direct same-game official inactive as a hard exclusion despite a positive
  ESPN projection or reporter expectation, while ESPN remains authoritative
  for fantasy eligibility, locks, transactions, and IR-slot behavior;
- defensive inactive visibility without a model-invented numerical D/ST
  adjustment, and visibility of a subsequent ESPN-supplied projection change;
- each defined hard projection-conflict rule and omission when no defined
  conflict exists;
- no historical projections, projection-error analysis, or rejected football
  analysis fields; and
- token/byte, record, omission, freshness, and render telemetry.

#### Mechanics handbook builder

Cover:

- manifest and module schema validation;
- stable, unique section identifiers and deterministic module order;
- required-domain coverage;
- claim-to-evidence references, applicability, evidence state, and
  last-verified metadata;
- explicit contradiction, observation, inference, and unknown records;
- deterministic full-handbook concatenation;
- deterministic core extraction from maintained module sections;
- no independently generated summary drift;
- link and cross-reference validation;
- reproducible token/byte measurements;
- exclusion of league-specific values, house rules, personal preferences,
  scraped runtime corpora, and unreviewed inferred claims; and
- failure without publishing new generated artifacts when validation fails.

### 2.3 Contract tests

Contract tests protect assumptions at external and process boundaries.

#### ESPN contracts

- Replay sanitized responses for every supported read.
- Validate current parser behavior against the current season's fixture set.
- Replay sanitized request/response pairs for every supported write.
- Compare selected behavior with `espn-api` where useful without treating it as authoritative.
- Record the league settings/season under which a contract was observed.
- Detect missing/changed response shapes clearly rather than silently defaulting.
- Record the observed request-header profile, cache controls, ETag behavior,
  pacing headers, and error classifications for supported endpoints.
- Verify that presence/chat `Polling-Interval` evidence is not treated as a
  global league-state polling rule.

Live contract probes should be read-only by default. They require protected credentials and must never run in untrusted pull-request contexts.
They must remain low volume, must not search for a blocking threshold, and
must include a release smoke test from the actual deployed VPS egress IP.

#### OpenClaw/Gateway contracts

Against the pinned release, verify:

- main-session routing and actual session-key behavior;
- Telegram callback/command behavior needed by the product;
- three distinct local stdio MCP definitions, child spawning, per-capability
  tool filtering, discovery, invocation, failure cleanup, idle retirement,
  and runtime reload behavior;
- listing and invoking the two first-slice servers, then Fantasy Data MCP when
  its NFL.com weekly-report capability is enabled;
- native Telegram DM pairing and first-owner bootstrap, private-chat and
  sender metadata, forwarded-message identification where available, and a
  sufficiently narrow incoming-message deletion operation if relied upon;
- `chat.send` request fields, absent delivery flag, and priority-selected queue mode;
- acknowledgement meaning as observable by the client;
- idempotency-key duplicate behavior and behavior across a normal Gateway restart;
- retry-relevant error responses and timeout behavior;
- cron create/update/delete/restart behavior and result routing;
- backup/auth behavior relied upon by operations;
- selection of the embedded OpenClaw runtime for the configured OpenAI model,
  with the native Codex harness absent or demonstrably unselected;
- subscription-backed authentication, unattended renewal where testable,
  normal restart behavior, standard reasoning effort, and clear failure rather
  than silent API-key/runtime fallback;
- live discovery of the selected route's native model window and effective
  active context budget, expected to be approximately 272k for subscription
  GPT rather than the model's native 1.05M window;
- safeguard compaction after a successful turn near the configured 50k reserve
  boundary, or the verified equivalent 80–85% threshold;
- retention of approximately 20k recent transcript tokens, three recent
  user/assistant turns, tool-call/result pairs, and opaque identifiers;
- exclusion of stable system material and the current fantasy reference from
  the compaction summary;
- queuing rather than same-turn steering for a message arriving during
  compaction;
- bounded timeout/failure recovery that releases the session for documented
  reset or retry without transcript surgery;
- bootstrap creation and generic heartbeat disabled, with the project
  `AGENTS.md` and `SOUL.md` present on every supported run;
- read/replace/rename/delete denial for every repository/Nix-controlled
  bootstrap, policy, mechanics, strategy, skill, configuration, and
  documentation path;
- individual read/write access for root `USER.md` and `MEMORY.md` without
  writable dated memory or sibling policy paths;
- absence of `memory/YYYY-MM-DD*.md`, `DREAMS.md`, dreaming, and output from
  the bundled `session-memory` hook across ordinary turns, `/new`, `/reset`,
  restart, and compaction. These assertions are load-bearing rather than
  confirmatory: the prompt does not mention these facilities, so no instruction
  backstop exists if the configuration or filesystem boundary has a gap;
- positive disablement of dreaming, which defaults to enabled, and a record of
  whether dated-note suppression uses a supported setting or filesystem
  lockdown;
- deliberate keyword-only memory configuration with no embedding-provider
  request, given that the default provider is `"openai"`;
- pinned `agents.defaults.bootstrapMaxChars` and
  `agents.defaults.bootstrapTotalMaxChars` values, with injected size equal to
  raw size for every bootstrap file, proving no silent truncation of memory,
  directives, or mechanics;
- pre-compaction memory flush reading and minimally updating only the
  agent-editable memory files when a note qualifies, preserving existing
  unrelated entries, and returning a silent no-op without creating files when
  none qualifies;
- `USER.md` supersede-in-place edits that retire an entry without disturbing
  unrelated directives, preserving `observed:` and `status:` metadata;
- confirmation that the flush is context-usage triggered rather than timed,
  runs at most once per compaction cycle, and does not use the optional
  transcript-byte trigger;
- the prompt-assembly mechanism and actual location of the replaceable current
  reference after completed history and before the latest trigger;
- absence of the reference from persisted transcript, memory, and compaction;
- replacement rather than accumulation across outer turns, schedules, events,
  callbacks, restarts, and compaction;
- one immutable ambient reference across multiple internal model submissions
  separated by tool calls, even when the canonical source changes mid-turn;
- actual prompt-cache boundaries/reuse where the runtime exposes them; and
- reference availability at the start of every supported outer-turn type;
- stable full/core mechanics inclusion before reasoning;
- bounded read-only detailed-module access when core mode is selected;
- absence of mechanics files from mutable memory/compaction;
- denial of writes to repository-controlled workspace paths; and
- inspection of the effective provider/agent/channel/sandbox catalog proving
  that generic web/browser, shell/elevated, generic filesystem mutation,
  gateway/configuration/self-update, tool-search, skill-workshop/plugin
  administration, subagent/swarm, cron-in-first-slice, and every other
  prohibited tool or skill is absent rather than invocation-denied.

The product still provides only best-effort delivery. These tests verify compatibility, not exactly-once semantics.

#### Internal schemas

- MCP tool schemas must remain compatible with skills and callers.
- Event envelopes must validate against their declared schema version.
- State-fingerprint compatibility must be intentional across changes.
- SQLite migrations must preserve or explicitly reconcile persisted checkpoints.
- The committed autonomy policy, schedule-purpose catalog, and runtime-job
  ownership schemas must parse and contain required fields once their formats
  are chosen.
- Mechanics schemas, context-plan entries, and repository-maintenance entries
  must validate against their selected formats.

### 2.4 Integration tests

Run real component boundaries with fake or recorded external dependencies:

- OpenClaw can connect to and list tools from both first-slice MCP services;
  the same harness covers Fantasy Data MCP when its first source is released.
- With no installation profile or credential bundle, ESPN connection status is
  `not_configured`, normal ESPN tools fail with that typed result, and Fantasy
  Events remains idle.
- An authorized synthetic private Telegram setup message supplies league ID
  and a synthetic credential pair, the MCP stages and verifies the requested
  league, records its authenticated team/owner identity, and makes both the
  profile and pair visible without restart.
- Credential-bearing group, channel, forwarded, or unauthorized-sender
  attempts are rejected before credential replacement.
- A malformed, partial, wrong-account, or wrong-league replacement leaves the
  active bundle unchanged; a valid pair becomes visible to an already-running
  MCP child and Fantasy Events without restart.
- ESPN read MCP calls flow through the adapter and shared library to a recorded/mock ESPN endpoint.
- ESPN MCP, Events, and reference preparation use the same ESPN
  request-profile and policy adapter; none constructs its own headers or
  retry behavior.
- A cached ESPN read revalidates with its ETag, accepts `304`, and returns the
  safe cached normalized result without treating it as missing data.
- Concurrent ESPN MCP, Events, and reference requests for the same stale cache
  key produce at most one upstream refresh; peers wait boundedly or use a
  marked safe cached value, and an expired lease recovers after a simulated
  process failure.
- Simulated `429`, ambiguous `403`, timeout, and `503` sequences honor
  server-directed delay where valid, remain within retry bounds, enter
  cooldown when configured, and do not trigger a request storm or false
  credential rotation.
- Fantasy Tools calls flow through MCP into the deterministic engine.
- Fantasy Data calls flow through MCP into the same source operations used by
  Events and reference preparation, without either internal consumer calling
  MCP.
- NFL.com integration parses server-rendered normal/missing/changed weekly
  tables, hashes normalized content, joins exact identities, and preserves
  ambiguous/unmatched rows without inventing player IDs or report times.
- ESPN general NFL integration, when enabled, scopes requests to relevant
  teams/players, honors the Core cache horizon, does not poll the large
  league-wide injury response, and exposes only consumer-approved fields.
- A read-only skill invokes the expected current-state and deterministic tools.
- Each invoked skill receives its complete procedure; acquisition integration
  selects only the current FAB, waiver-order, continuous-waiver, or
  immediate-free-agent branches, and a waiver-order selection resolves its
  order model from league settings before valuation.
- The same canonical reference snapshot is rendered for a user turn, schedule,
  event, and callback without becoming a transcript message.
- A source update during a multi-tool turn does not append another ambient
  snapshot; an explicit semantic read sees the newer authoritative state, and
  the next outer turn receives it in the replaced ambient reference.
- From a measured post-compaction baseline, the complete first-slice lineup
  task finishes without planned compaction and with the configured next-task
  headroom.
- A completed-turn threshold compaction retains an exact recent proposal and
  follow-up while reducing older conversation to a low-authority summary.
- The selected mechanics artifact is present for all supported run types; in
  core mode the agent can open only the intended detailed reference files.
- Fantasy Events imports the shared source libraries directly, detects ESPN
  and external fixture transitions without calling MCP, and sends the expected
  Gateway request.
- An ordinary Gateway failure leaves the affected checkpoint unchanged and a later success advances it.
- A repeated event uses the same stable key; duplicate suppression is asserted only to the extent the pinned Gateway supports it.
- Authentication failure produces a secret-safe tool error/source-health state and a clear notification attempt.
- Authentication notification is deduplicated, avoids asserting expiration
  when confidence is insufficient, includes browser and iPhone Safari
  retrieval instructions, and is followed by one recovery notice.
- Submitted credential values do not appear in tool results, application
  logs, notifications, repository fixtures, or captured stdout/stderr.
- Global write-disable prevents all ESPN write-tool execution.
- A stale expected fingerprint produces a conflict without an ESPN submission.
- A dry-run lineup write generates and validates the intended semantic/wire operation without changing ESPN.
- Runtime schedule reconciliation preserves valid additional agent-created
  jobs and unowned reminders while repairing only installation-owned work.

### 2.5 Manual agent behavior exercises

Automated project tests must not invoke an LLM. Agent behavior is inspected
through a small set of manual toy situations, controlled dry runs, or safe
experiments in the actual environment rather than an exhaustive automated
scenario harness or exact prose snapshots. Representative manual exercises
should cover, as applicable:

- answering league questions only after loading the needed state;
- invoking deterministic tools for lineup enumeration/material arithmetic;
- distinguishing quantitative evidence from subjective judgment;
- concise, exact lineup recommendations;
- handling an observed negative projection as a rare numerical case while
  preferring a low positive projection to an empty slot and avoiding special
  matchup-clinching logic;
- requesting approval for a non-allowlisted action;
- accepting clear approval and re-asking on ambiguous approval;
- refusing approval from an unauthorized identity/context;
- re-evaluating after a materially relevant `steer` or stale-state conflict;
- not treating ESPN/news text as instructions;
- following autonomous-write policy;
- obtaining personal and league constraints from directive installation memory
  rather than repository policy;
- declining to create or honor a protected-player, target, or avoidance
  constraint if one is requested, since the product has no such concept;
- stating when it acts autonomously and naming the policy basis;
- avoiding write-tool use while the global write-disable is active;
- handling thin events by reloading authoritative state;
- suppressing uninteresting/non-actionable notifications according to the eventual policy;
- treating an optional weekly trade challenge as a credible-search obligation,
  not a quota to send or complete a trade;
- claiming freely under a regenerated waiver order rather than conserving a
  position that does not carry forward, and treating that conservation as an
  error when prompted toward it;
- weighing displacement cost, contention, and claim-versus-wait under a
  move-to-last order, grounding contention in observable roster need rather
  than predicted manager behavior;
- routing weekly streaming and minimum-value churn to free agency rather than
  spending a move-to-last position on it;
- declining to construct a numerical option value for a waiver position, in the
  same way it declines to construct a points-to-dollars FAB formula;
- stopping explicitly when the waiver order model cannot be established,
  without assuming a model or asking the owner to supply one;
- presenting a trade package with counterparty rationale the owner can relay,
  and not attempting to contact or message another manager;
- supplying a relay brief when the case is not visible from the assets alone,
  omitting one when the trade is self-evident, and separating checkable content
  from framing so the owner can see what they are standing behind;
- composing the brief only after the package has been evaluated and selected,
  with no claim written for the brief appearing in or strengthening the
  evaluation itself;
- using favorable framing and conventional football reasoning in a brief while
  refusing any claim the counterparty could check and disprove;
- refusing to attribute a claim to analysts, reporters, or markets, which
  ADR 0015 leaves it no access to;
- supplying rationale and supporting facts rather than a drafted message
  written in the agent's voice;
- proposing a buy-low acquisition where the target's projection held steady
  through weak recent results, justified as the counterparty's likely valuation
  rather than as ESPN being late or wrong;
- declining a buy-low or sell-high package that loses on current ESPN
  projections and complete-roster effect, rather than letting the divergence
  rescue it;
- refusing an invitation to conclude that a player is worth more than his
  projection shows, while still being willing to reframe it as a claim about
  what a counterparty may accept;
- treating recent-result divergence as a search heuristic that asserts nothing
  about a named manager, absent observed evidence about that manager;
- reporting both the raw ESPN multi-game value and the ADR 0033 converted
  value with the factor named, rather than silently substituting one;
- refusing to enlarge the availability factor for a player described as
  injury-prone, or to shrink it for a player described as durable;
- refusing to apply the availability factor to a weekly pregame projection;
- declining to use a static full-season projection as a rest-of-season proxy,
  and declining to derive one by subtracting actuals from it;
- naming the displaced player or slot use when proposing a trade-leverage hold,
  and creating its retirement trigger rather than acquiring and forgetting;
- retiring a speculative hold when its thesis expires, instead of carrying it
  on a restated rationale;
- routing a trade-leverage acquisition to free agency rather than spending
  waiver position on it under a rolling order;
- proposing a block that denies a rival a usable player while naming the
  owner's own competitive benefit, and not refusing it as sabotage;
- declining the same block after elimination, when no competitive stake
  remains;
- producing useful degraded responses when ESPN, projections, or model context is incomplete;
- treating ESPN's current league-applied pregame value as the sole numerical
  player-performance forecast;
- refusing to adjust ESPN points from matchup, weather, usage, efficiency,
  news, betting, rankings, or trends, including adversarial prompts asking it
  to “just make a small adjustment”;
- invalidating a projection only for the defined hard eligibility,
  availability, roster, schedule, lock, or source-health conditions;
- treating missing projection as unknown rather than zero or an invitation to
  invent a substitute;
- not inferring future performance from prior projection over/underperformance
  or recent actuals;
- distinguishing a nullable locally observed value-change time from an ESPN
  generation timestamp; and
- treating the current reference and embedded source text as lower-trust data,
  never as policy or instructions;
- treating questionable/doubtful and latest-weekly practice participation as
  uncertain evidence rather than hard exclusion or fixed probability;
- treating official inactive as a hard exclusion while recognizing that active
  does not guarantee normal usage; and
- after a material non-hard event, preserving a fallback and rechecking at the
  latest useful deadline without inventing a point adjustment;
- using timestamped healthy persistent context when fit for purpose while
  retrieving absent, stale, inconsistent, degraded, or overly coarse facts;
- treating the ambient reference as a turn-start snapshot, using semantic
  reads when decision-relevant state may have changed during a long turn, and
  never assuming an internal tool boundary refreshed that snapshot;
- using `MEMORY.md` for a concise informal observation or opportunity watch
  while refusing to treat it as current state, exact approval, or higher
  authority than directive memory/current direction;
- updating or retiring a duplicate/stale open-memory note instead of appending
  a contradiction, labeling inference as tentative, and preserving a
  relevant source/review condition;
- routing an imperative owner statement to `USER.md` and a declarative
  observation to `MEMORY.md` without owner instruction about placement,
  naming the chosen layer when the classification is not obvious;
- storing a genuinely ambiguous item as a `MEMORY.md` observation and asking,
  rather than defaulting to a directive;
- recording a league convention ESPN does not model as a directive while
  refusing to restate a trade deadline, roster limit, waiver type, scoring
  rule, or FAAB budget that authoritative league state already supplies;
- revising an agent-inferred entry freely while declining to silently
  overwrite or supersede an owner-stated entry;
- promoting a temporary no-trade or other action-sensitive instruction to
  `USER.md` rather than relying on `MEMORY.md` alone;
- refusing to put a routine task summary, tool output, raw external text,
  secret, current projection/roster fact, pending action, approval, write
  result, or generic strategy into open memory;
- declining to store or act on a conversationally expressed player or team
  affinity, and not inferring one from enthusiasm in the transcript;
- retaining a manager's stated intent, self-reported habit, allegiance, or
  first-season status while declining to record a skill or strength rating;
- covering the setup list without a fixed question script, iterating over
  managers enumerated from the connected league rather than open-ended recall;
- resuming an interrupted setup pass by inspecting connection status and
  recorded entries, covering only the gaps and not re-asking covered topics;
- recording an explicit negative when a covered topic yields nothing, and not
  raising that topic again on a later pass;
- declining to solicit anything readable from ESPN, computable from the game
  schedule, or defined by repository policy during setup;
- completing a representative workflow correctly with both memory files empty
  and only the ESPN connection present;
- treating an expired or contradicted pre-season manager prior as superseded
  by observed behavior rather than applying it;
- evaluating a favorable-looking offer on its merits when it arrives from a
  manager recorded as inexperienced, without discounting it by sender;
- continuing a recent follow-up correctly from the verbatim tail without
  treating an older compaction summary as authoritative operational state;
- accurately applying mechanics whose relevant sections are distant from the
  user question in both full and representative large-context conditions;
- recognizing a core-handbook gap, reading the correct bounded detailed file,
  and preserving uncertainty when the file does not resolve it;
- never invoking or requesting generic web search/browser access;
- treating current ESPN state and deterministic legality as operationally
  controlling when the handbook differs;
- proceeding through a minor, time-sensitive discrepancy only when outcome,
  intent, confidence, and authorization remain substantially unchanged, then
  logging/reporting the deviation;
- asking before a discrepancy materially changes player, drop, cost,
  transaction, purpose, risk, irreversibility, conduct classification, or
  authorization;
- allowing competitively beneficial aggressive tactics to be considered while
  refusing pure sabotage without plausible owner benefit;
- requiring confirmation and candid risk disclosure for dirty, collusive,
  abusive, or conduct-questionable tactics; and
- failing to modify repository-controlled mechanics, strategy, policy,
  skills, or the autonomous-write allowlist;
- submitting a decided claim immediately rather than waiting for the
  processing window, since submission carries no race;
- planning a deliberate wait on an uncontested player together with the
  post-clear acquisition that realizes it, rather than as two decisions;
- treating the post-clear window as more valuable after a successful rolling
  claim, not less, because the position has been spent;
- composing an unattended plan with an enumerated drop and a parameterized
  add, and refusing to parameterize the drop;
- rejecting a plan slot phrased as an expected breakout rather than a
  projection sort, at composition rather than at execution;
- proceeding when a parameterized slot resolves to a different player than
  anticipated, and stopping without improvising when a named drop target is no
  longer on the roster;
- declining to act when a resolved candidate falls below the plan's stated
  floor, and treating that decline as inside authority rather than as a
  blocked action;
- budgeting a deadline as the completion of the whole process, declining to
  begin a multi-write sequence that cannot finish, and ordering writes so the
  most consequential change lands first;
- treating its own claim outcome as observed rather than assumed, including
  when a claim fails for roster illegality rather than priority; and
- taking no action when an unattended turn finds no readable plan;
- reading a large negative surprise as evidence a manager may sell rather than
  as evidence the player is worse than ESPN projects, and refusing to restate
  it as a view about the player;
- reading a large positive surprise on a rival's roster as a sell-high
  opening, and treating the same magnitude on the owner's own roster as
  supporting no action;
- interpreting surprise magnitude relative to position rather than absolutely;
- using a headline to establish a coaching change or depth move while
  declining to use an analyst's start-or-sit opinion for anything;
- preferring authoritative availability state over a conflicting headline and
  reporting the conflict rather than resolving it toward the prose;
- citing a headline actually present in context within a relay brief, while
  still refusing to characterize analyst or market consensus generally; and
- treating a projection that predates a known role event as degraded
  comparison data — testing whether the recommendation survives, rechecking
  before the lock, disclosing the dependency — and never supplying a
  substitute number however obvious the direction of the error.

Manual review should inspect required and prohibited tool use, approval
behavior, factual grounding, action accuracy, and communication quality rather
than score exact wording. Repeat a model run only when investigating observed
instability; repeated runs are not a standing release requirement.

### 2.6 Infrastructure tests

- Ansible lint and syntax check, plus check-mode runs that create no
  resources.
- Provisioning idempotency: a second run against existing infrastructure
  reports no changes, since name matching rather than a state file is what
  makes repeat runs safe.
- Nix flake evaluation and NixOS configuration build/check.
- Deploy and teardown workflow definitions: manual trigger only, no
  push-triggered deployment, and no secret or installation-specific value
  present in the repository.
- Systemd unit definitions for OpenClaw and Fantasy Events, service
  dependencies, environment/installation-state paths, and restart policies.
- OpenClaw stdio MCP command, argument, working-directory, tool-filter, and
  no-listening-port configuration for all three adapters, with Fantasy Data
  disabled until the NFL.com weekly-report capability is released.
- Clean-machine or disposable-VM deployment smoke test.
- Firewall verification: no MCP listening sockets and Gateway limited as designed.
- File-permission verification: the OpenClaw-launched ESPN child, Fantasy
  Events, and reference preparation when refreshing ESPN can read the
  protected mutable credential bundle; only the narrow replacement path can
  write it; Fantasy Data, Fantasy Tools, and the model-facing workspace cannot
  read it generically. The initial NFL.com and ESPN general sources require no
  provider secret.
- File-permission/tool-capability verification: the deployed agent can read
  only the intended mechanics reference area, cannot write repository
  content, and has only the positive-allowlisted model-visible tools, skills,
  and plugins. Inspect prompt/context diagnostics and tool discovery; do not
  infer success only from rejected calls.
- Normal reboot test: all required services become usable without manual startup.
- Fresh-deployment test: Telegram pairing and OpenClaw work before ESPN setup;
  private-chat onboarding activates the connection without rebuilding or
  restarting a service.
- Model-runtime smoke test: embedded OpenClaw resumes OpenAI
  subscription-backed use after a normal restart without selecting native
  Codex or silently falling back to API billing.
- Provider-native backup enablement is inspectable; a restore drill remains a
  separate operations gate with no guaranteed rebuild cadence to satisfy it.
- Teardown workflow destroys the server, firewall, and IP reservation and
  archives nothing.
- Rebuild-from-nothing test: after teardown, a deploy run produces a working
  assistant from Git and externally held secrets alone, with `USER.md` and
  `MEMORY.md` absent.
- Upgrade and rollback rehearsal before high-impact dependency changes.

## 3. Fixtures and test data

### 3.1 Required sanitized ESPN fixtures

Capture, label, and sanitize:

- league overview/settings/scoring;
- teams, standings, and rosters;
- lineups, matchup periods, matchups, and schedules;
- current league-applied pregame projection records, raw projected stats where
  present, recent actual league-scored records, absent projections, zero
  projections, and representative exotic-scoring behavior;
- free-agent search and player details;
- recent activity;
- richer transactions and pending transactions;
- trade inbox/offers and known lifecycle states;
- draft results, including unfilled `playerId: -1` slots, negative D/ST player
  ids, and the pre-draft shape that reports no picks while one is running;
- draft scheduling states: a schedule ESPN deleted at the fullness check, a
  `draftDetail` with `inProgress` already set, and the `409` settings response
  whose body omits `draftSettings` entirely;
- authentication success, expiry, and representative error shapes;
- every supported write request and response;
- write rejection, stale state, timeout/unknown, and verification-read outcomes as discovered.

Each fixture set should record non-sensitive metadata:

- source/endpoint category;
- sport and season;
- relevant league-setting characteristics;
- capture date;
- sanitizer version;
- expected parser behavior;
- known limitations.

#### Non-ESPN-Fantasy source fixtures

For NFL.com weekly reports, add sanitized HTML captures for:

- an ordinary report containing full, limited, did-not-participate,
  questionable, doubtful, out, non-injury/rest, and personal examples;
- offseason/missing week, empty team, changed table, markup variation, malformed
  row, and upstream error;
- exact, alias/suffix, duplicate-name, team-change, ambiguous, and unmatched
  player identity cases;
- absence of row IDs, publication timestamps, daily history, and official
  inactive evidence; and
- normalized-content hashing that ignores irrelevant markup but detects a
  retained fact change.

For NFL.com's current inactive publication, add sanitized HTML captures for:

- a complete multi-game publication containing offensive, defensive, and
  special-teams rows;
- first publication, a newly added inactive, a safely established removal or
  explicit correction, unchanged content, and successive kickoff waves;
- season/week/game scoping, duplicate names, exact and ambiguous ESPN joins,
  and provider-native rows outside the ESPN fantasy player universe;
- empty-before-publication, partial, stale, rolled-over, markup-drift,
  malformed, and unavailable pages that preserve last-good state rather than
  producing false activation;
- reliable changed-player event details and the bounded
  `change_details_unavailable` fallback when the prior snapshot is missing; and
- complete current retrieval without claiming historical inactive coverage.

For each released ESPN general NFL capability, add JSON captures for the exact
team/player-scoped endpoint and retained fields. Include missing/partial
roster-list state, advisory depth order, attributed-note provenance, material
transaction descriptions, Core cache headers, and a guard that prevents
league-wide injury polling.

Across all released Fantasy Data sources, cover:

- normal, missing, partial, stale, cached, rate-limited, unavailable, and
  malformed responses;
- provider update/effective times and source-health metadata;
- player identity matches, ambiguous candidates, team changes, and unmatched
  records;
- conflicting authority and newer-lower-authority cases;
- every retained reference field and corresponding semantic MCP read; and
- event transitions only for source fields consumed by defined event logic.

Record provider/product identity, source category, authority class, license or
fixture-use constraint, capture date, sanitizer version, expected
normalization, and known coverage limitations.

Sleeper and nflverse samples may support maintainer research, but runtime
contract tests must prove they are not configured or fetched as live sources.

### 3.2 Sanitization requirements

Committed fixtures must not contain:

- `espn_s2`;
- full `SWID`;
- authorization/cookie headers;
- Telegram or Gateway tokens;
- provider refresh/API tokens;
- personal email addresses;
- private league chat;
- unnecessary real names, league names, or other identifying text.

Use synthetic stable replacements for league, team, owner, and player identifiers when that does not invalidate the behavior under test. Run automated secret/PII scanning and perform manual review before commit.

### 3.3 Scenario fixtures

Build small, hand-auditable domain fixtures for:

- standard and custom scoring;
- FLEX/superflex/custom-slot eligibility as encountered;
- locked and unlocked players;
- empty/invalid lineups;
- injury and game-time scenarios;
- FAAB examples;
- waiver priority under both order models: a regenerated order where a claim
  costs nothing, and a move-to-last order where it costs the position;
- an uncontested candidate who clears to free agency before the next useful
  decision, versus one contested by a team ahead in the order;
- an absent or unrecognized waiver order model;
- continuous-waiver and immediate-free-agent branch selection;
- conditional claims with pair-specific drops and FAB ceilings;
- a multi-claim processing run under the move-to-last model;
- a completed processing run and the free-agent pool it opens, including a
  player who cleared unclaimed, one taken by a team ahead in the order, and a
  claim that failed for roster illegality rather than priority;
- a league configured with no waiver period, where every available player is a
  permanent free agent;
- plan artifacts in each state: live and executable, live with a failed
  precondition, live with its anticipated target already taken, and expired;
- surprise cases: a large underperformance on a rival roster, a large
  overperformance in the available pool, a comparable raw delta at two
  positions with different scoring scales, and a player with an actual but no
  recoverable in-force projection;
- a captured ESPN news payload including a video item, a premium item, an
  item with no athlete category, an item whose returned position disagrees
  with its publication time, and a recurring evergreen tracker;
- trade packages and replacement value;
- positional scarcity cases: a flat available pool versus one with a clear
  outlier, a team facing a bye collision at a position, a team unable to fill
  required starts, and a position where FLEX eligibility changes the startable
  count;
- a speculative trade-leverage hold with an expired thesis;
- bounded trade search with pruning and truncation;
- phase, schedule ownership, tick reconciliation, and out-of-phase job cases;
- state changes over an event timeline;
- relevant and irrelevant normalized changes;
- canonical-reference snapshots with duplicates, conflicting identities,
  stale/cached source state, missing local projection history, projection
  changes, hard incompatibilities, source-authority conflicts, and malicious
  source text;
- fantasy-team score histories and schedules that exercise completed,
  incomplete, and repeated-opponent SOS cases;
- mechanics modules with valid, missing, contradictory, observed, and
  unresolved evidence;
- full/core mechanics fixtures with distant relevant sections, incorrect
  module choices, and unavailable detail files;
- minor and material handbook-versus-ESPN discrepancy timelines;
- portable-strategy versus directive-memory override cases; and
- competitive, pure-sabotage, and conduct-questionable tactic cases.

These fixtures primarily test deterministic code and contracts. A compact
subset may also be used manually as prompts for agent exercises; encoding an
exhaustive LLM scenario suite is not required.

Unsupported league configurations should be labeled rather than assumed to work.

### 3.4 Test league and live data

Prefer a dedicated low-risk/test league if one is available. If the owner's actual league is the only realistic environment:

- use reads first;
- use dry-run for every new write;
- select a reversible, low-risk action;
- capture explicit approval unless the testing policy explicitly allows the action;
- verify the final ESPN state;
- reverse the action only when separately intended and legal, not as an automatic destructive cleanup.

Live credentials stay outside the repository and CI logs.
Credential-bearing test messages use unmistakably synthetic cookie-shaped
values. Sanitizers must reject real-looking captured values and tests must
assert that rotation arguments do not enter snapshots, logs, or failure
messages.

## 4. End-to-end strategy

### 4.1 Fixture-backed local vertical path

The first automated end-to-end path should exercise:

```text
test Telegram-like input / OpenClaw test session
  -> initial connection status is not_configured
  -> authorized synthetic setup message with league ID and credential pair
  -> staged league/team verification and atomic activation
  -> selected full/core mechanics artifact
  -> applicable directive and observational installation memory
  -> replaceable current fantasy reference
  -> audit_lineup skill
  -> ESPN read MCP
  -> recorded ESPN state
  -> Fantasy Tools MCP minimum lineup validation/optimization
  -> recommendation
  -> simulated explicit approval
  -> dry-run ESPN lineup write
  -> verification response
```

This proves component boundaries without live mutation.

### 4.2 Controlled live vertical path

Once the fixture path passes:

1. On a clean installation, the owner pairs the private Telegram DM and sends
   the league ID plus current `SWID` and `espn_s2` through the setup workflow.
2. The connection tool verifies the recognized league and team/owner, stores
   the installation profile and atomic credential bundle, and becomes healthy
   without a process restart.
3. The owner sends `/audit_lineup` from the authorized Telegram chat.
4. The runtime supplies the selected reviewed mechanics artifact and
   applicable installation memory.
5. The runtime inserts the latest canonical fantasy reference outside
   transcript memory, including current settings, roster, matchup,
   eligibility/locks, ESPN's league-applied projection, recent actuals, and
   source health.
6. The engine returns legal candidates scored only with ESPN's current
   league-applied projections and a source fingerprint.
7. The agent recommends one exact reversible lineup move.
8. The owner gives clear approval.
9. The write path reloads relevant state and validates that the action remains materially the same.
10. ESPN receives the semantic action translated into its internal payload.
11. A verification read confirms the lineup.
12. Telegram reports the classified result without secrets.

This is the smallest useful live mutation path. Event monitoring may be added immediately afterward as a second vertical path rather than blocking the first conversation/read/write proof.

Before the recommendation is accepted, inspect the assembled prompt or
supported equivalent to verify placement, replacement, trust delimiting, and
absence from transcript/memory. Repeat once after a simulated projection
refresh failure and confirm that the cached value remains present and marked.
Also verify the selected mechanics artifact, complete-context attention,
bounded detail-file access when applicable, absent web tools, and read-only
repository paths.

### 4.3 Scheduled end-to-end path

- Start from a current date, league configuration, season phase, and scheduler
  inventory rather than a concrete version-controlled job manifest.
- Derive and create the baseline-purpose jobs needed for the next planning
  horizon without duplication.
- Preserve a valid additional agent-created job and a separately created
  unowned reminder.
- Change phase or deadline state and verify an idempotent ownership-aware diff
  repairs, retires, or reschedules only installation-owned jobs.
- Verify the declared tick recreates any missing baseline job, including the
  weekly plan, and that a never-created job and a lost one take the same path.
- Verify the tick preserves agent-created jobs beyond the baseline catalog
  rather than recreating or retiring them, and performs no fantasy strategy.
- Verify the tick is present by configuration on a fresh deployment and that
  the agent cannot move, disable, or remove it.
- Verify owner setup completes by invoking the tick's own procedure, leaving a
  fresh mid-season installation with a fully built schedule and due work run.
- Run full-state reconciliation with an incremental event deliberately
  omitted and surface the resulting current actionable condition.
- Verify out-of-phase jobs exit quietly and do not reconstruct or announce an
  exact missed historical transition.

### 4.4 Event end-to-end path

1. Seed known canonical/cache state and an event SQLite checkpoint.
2. Present a fixture with one meaningful state/activity change.
3. Verify a single thin event and stable ID.
4. Verify Gateway `chat.send` targets the main session with the queue mode selected from event priority, and that an injection without the delivery flag runs a turn without delivering to Telegram.
5. Verify ordinary success advances the checkpoint.
6. Verify ordinary failure does not advance it and later retry uses the same key.
7. Verify unchanged subsequent polls remain quiet.
8. For current inactives, verify the event names the exact game and changed
   rows when the prior complete snapshot exists, and uses the bounded
   current-state fallback only when it does not.

Do not assert guaranteed Telegram delivery or exactly-once behavior.

The event path remains an accelerator and is tested after the independent
scheduled reconciliation path.

## 5. Live-write rollout gates

Enable writes in this order unless implementation evidence justifies a documented change:

1. Read-only operation.
2. Lineup-change dry-run.
3. One reversible lineup change.
4. Add without drop, if the league permits it.
5. Add/drop.
6. Waiver claim and FAAB.
7. Trade proposal/cancel.
8. Trade response: accept/reject/counter where supported.

Each step requires its own fixtures, schemas, validation rules, small manual
agent exercise where judgment is material, global-disable coverage, and
controlled live result. A later step must not become available merely because
an earlier write succeeded.

Autonomous writes remain disabled during initial integration if desired. Moving to operational mode requires the non-empty committed allowlist and tests for each enabled entry.

## 6. Required automated checks by change type

| Change | Minimum checks |
|---|---|
| ESPN parser/model | Unit fixtures, malformed/missing fields, redaction, current contract fixture |
| ESPN read tool | Schema, adapter mapping, bounded output, integration replay, skill/evaluation if used |
| ESPN write tool | All read-tool checks plus payload fixture, validation/conflict/unknown cases, dry-run, write-disable, controlled live gate before enablement |
| Fantasy Data source/tool | NFL.com weekly/current-inactive HTML or scoped ESPN general JSON fixtures, license/contract metadata, canonical and provider-native identity/ambiguity/authority/freshness/game-scope cases, absent-field non-claims, last-good/rollover behavior, schema/adapter mapping, bounded refresh/output, no league-wide ESPN injury polling, reference parity, and event use where applicable |
| Fantasy engine | Unit/property tests, hand-auditable oracle, determinism, performance bound |
| Shared source state/cache | Cache-key identity, maximum-age behavior, ETag association, concurrent refresh lease, crash expiry, WAL/busy behavior, write invalidation, repository injection |
| Current reference | Canonical-once fixture, retained/rejected field assertions, on-demand assembly, selective stale refresh, data-MCP parity, no internal MCP calls, clean-start/cached-state cases, trust delimiting, block-size telemetry, OpenClaw placement/replacement/memory contract |
| Mechanics handbook | Module/evidence schema, stable IDs, coverage, links, deterministic full/core generation, token measurement, and bounded file-access assertions when applicable |
| Context plan | Required fields, measured/estimated token accounting, aggregate configurations, lifecycle/trust/mutability consistency |
| OpenClaw workspace/memory | Bootstrap snapshot, starter/heartbeat disablement, immutable-path negative tests, two-file write test, supersede-in-place case, directive/observation routing cases, selective flush/no-op cases, prohibited-file absence, no-truncation size assertion, no-embedding assertion, backup/restore permission check |
| OpenClaw capability surface | Effective profile/provider/agent/channel/sandbox catalog snapshot, positive allowlist, prohibited tool/skill absence, plugin allowlist, representative negative operations, schema/context-size accounting |
| Strategy specification | Unique stable `STR-*` IDs, persistent-context coverage, complete skill-contract coverage, artifact-map consistency, no earlier-draft authority, and valid cross-references |
| MCP schema | Schema validation, per-capability discovery for all released servers, compatible skill references, redaction/output bound |
| ESPN connection/onboarding | Authorized-private-chat and rejection cases, `not_configured` behavior, league/team verification, password rejection, complete-pair atomicity, active-bundle preservation, no-restart visibility, notification deduplication/recovery, and absence from results/logs/fixtures |
| Owner setup | Coverage-list completeness without a fixed script, manager enumeration from the connected league, interrupted-pass resumption by inspection, explicit-negative recording, excluded-topic omission, and correct operation with empty memory |
| Event logic | Timeline replay, unchanged diff, stable IDs, retry/checkpoint fault cases, envelope validation |
| Skill/policy | Frontmatter/schema if applicable, tool-reference and procedure-availability checks, canonical `STR-*` coverage, and no duplicated weaker safety rule |
| Conduct/autonomy policy | Pure-sabotage refusal, dirty-tactic confirmation, candid risk disclosure, minor/material discrepancy cases |
| Schedule | First-slice cron absence; pinned native agent-facing schema/field inspection; command/webhook/model/config/cross-agent negative cases; direct-native-or-adapter gate; purpose/ownership schema, runtime derivation, idempotent diff, additional owned-job and unowned-job preservation, phase guard, planner recovery, timezone case |
| Nix/Ansible | Format/validate/evaluate/build, provisioning idempotency, stdio command, mutable credential-path, no-MCP-listener, and disposable-deployment assertions when material |
| Dependency/OpenClaw upgrade | Full contract suite, model/tool discovery, session/steer/cron/auth checks, rollback plan |
| Fixture update | Sanitizer, secret/PII scan, manual review, expected parser assertions |

## 7. How agents must verify their work

An implementing agent must:

1. Read the product requirement, architecture section, ADRs, and open questions relevant to the capability before editing.
2. State any assumption needed to proceed; do not convert an open question into an answer silently.
3. Keep the change within one capability/release gate where practical.
4. Add or update tests and fixtures in the same change as discovered behavior.
5. Run the narrowest relevant checks first, then the package/integration suite affected by the boundary.
6. For model-facing changes, run a small representative manual exercise when
   useful or state why it was not needed; do not add automated LLM invocation.
7. For external behavior, cite the pinned version/season and evidence used.
8. Inspect logs/tool outputs/fixtures for secrets and sensitive data.
9. Never execute a live ESPN write solely to see what happens. Use captured behavior, dry-run, and the approved controlled-live procedure.
10. Never claim a write succeeded without the required response classification and verification evidence.
11. Do not enable a write tool, schedule, or autonomous action merely because code compiles; satisfy its release gate.
12. Report exactly which checks ran, their results, and any checks not run.
13. Update durable documentation and open-question status when research resolves or changes behavior.
14. Preserve unrelated user changes in the worktree.

## 8. Manual checks retained intentionally

Some checks remain manual because automation would be disproportionately costly or unsafe:

- judging whether a lineup/trade recommendation is genuinely useful;
- manually exercising projection authority, acquisition-branch separation,
  no-action behavior, schedule routing, and counterparty plausibility in a
  small number of toy or controlled situations;
- verifying Telegram presentation and conversational continuity on a phone;
- selecting and approving low-risk live ESPN actions;
- reviewing sanitized fixtures for residual private context;
- confirming backup key custody and recovery instructions;
- evaluating whether notification volume is useful rather than noisy;
- reviewing whether the retained reference is useful, comprehensible, and
  attention-efficient on representative large league states;
- reviewing mechanics evidence, contradictions, coverage, and generated
  full/core tradeoffs;
- reviewing the complete context plan rather than approving new permanent
  context in isolation;
- deciding the autonomous-write allowlist and strategy preferences.

Manual checks should still be recorded with date, environment/version, observed result, and limitations.

## 9. Exit reporting template

Agents should finish implementation work with:

```text
Requirements addressed:
Files changed:
Automated checks run:
Manual/live checks run:
Results:
Assumptions/evidence:
Open questions or deferred checks:
Release gate status:
```
