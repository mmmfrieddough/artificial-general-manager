# Testing Strategy

**Status:** Durable verification source of truth  
**Last updated:** July 26, 2026
**Related:** `docs/product-spec.md`, `docs/architecture.md`,
`docs/context-plan.md`, and `docs/open-questions.md`

## 1. Purpose and principles

Testing must make an undocumented ESPN integration and agent-driven write path safe enough for a personal game project without demanding enterprise-grade ceremony. Tests should concentrate on deterministic code, integration contracts, secret safety, stale-state handling, and representative agent behavior.

Principles:

1. Test the smallest layer that can prove the behavior.
2. Use deterministic fixtures for most work; do not make ordinary test runs depend on the live private league.
3. Treat ESPN and OpenClaw behavior as versioned contracts that can drift.
4. Release reads before writes and release each write category independently.
5. A write may not claim success without a classified response and, where practical, a verification read.
6. Agent instructions require behavioral evaluations, not only Markdown review.
7. Fixtures and logs must be sanitized before commit.
8. Reliability expectations are proportional: exercise normal retry/crash paths, but do not require proof of lossless delivery.
9. Documentation and tests evolve together as implementation research discovers ESPN semantics.
10. The replaceable current fantasy reference and ESPN projection-authority
    contract are model-facing APIs and require deterministic, integration, and
    behavioral verification.
11. The mechanics handbook is also a model-facing API: canonical modules,
    generated full/core artifacts, placement, bounded file access, and
    behavioral use must be tested together.
12. Context decisions are evaluated across the complete assembled prompt, not
    through isolated token counts.
13. The deployed agent's lack of web access and inability to mutate the
    repository baseline are enforced capabilities that require tests.

## 2. Test layers

### 2.1 Static and repository checks

Required for every change once the relevant tooling exists:

- formatting and linting for Python, Nix, OpenTofu, JSON/JSON5/YAML, Markdown, and shell files in scope;
- Python type checking for public and cross-package interfaces;
- dependency/lockfile consistency;
- JSON Schema or equivalent validation for MCP inputs/outputs, event envelopes, policy files, and schedule manifests;
- Nix flake evaluation/checks;
- OpenTofu formatting and validation without applying infrastructure;
- secret and sensitive-data scanning of the repository and fixtures;
- documentation link/reference checking;
- mechanics manifest/module/evidence schema, stable-ID, coverage, generated
  full/core consistency, and token-size validation;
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
- semantic request construction;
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
- normalized state fingerprints;
- waiver/free-agent ranking primitives;
- roster surplus and trade evaluation;
- bounded/pruned trade-package generation;
- domain transaction legality.

For small rosters, compare lineup enumeration and optimization against a simple exhaustive oracle. Property-based tests should assert invariants such as no duplicate player, valid slot eligibility, preservation of locked players, stable canonical fingerprints, and optimizer output belonging to the legal set.

#### ESPN Fantasy MCP

Cover:

- tool schema validation;
- correct mapping from semantic tool request to shared-library call;
- bounded/paginated output shaping;
- secret-safe error and result shaping;
- write-disable behavior;
- typed validation, conflict, upstream, and unknown results;
- absence of generic raw ESPN tools.

#### Fantasy Tools MCP

Cover:

- tool schema validation and mapping to `fantasy-engine`;
- limits on returned lineups, free agents, and trade packages;
- provenance and source-fingerprint metadata;
- stable outputs for deterministic inputs;
- absence of ESPN wire or credential concerns.

#### `fantasy-events`

Cover:

- relevant-state normalization and snapshot diffs;
- no event for unchanged or semantically equivalent state;
- activity cursors and oldest-unseen-first processing;
- stable normalized event IDs;
- thin event envelope creation and schema versioning;
- correlation/deduplication behavior across state/activity sources as implemented;
- Gateway payload construction with target session, `steer`, and idempotency key;
- send-before-save/checkpoint behavior;
- ordinary retry behavior;
- partial/malformed upstream responses not appearing as false mass changes;
- initial-baseline/reconciliation behavior once defined;
- bounded handling of a permanently malformed source entry;
- source-health updates;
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
- approved deterministic summaries with formula/sample metadata;
- exact fantasy-league SOS calculation over completed opponent matchups,
  including repeated opponents, incomplete weeks, raw value, rank, and sample
  size;
- separate practice, questionable, doubtful, out, active, inactive,
  reserve-list, suspension, release, and non-injury availability semantics;
- source-authority cases proving that a newer lower-authority report does not
  automatically replace an applicable official fact;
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

Live contract probes should be read-only by default. They require protected credentials and must never run in untrusted pull-request contexts.

#### OpenClaw/Gateway contracts

Against the pinned release, verify:

- main-session routing and actual session-key behavior;
- Telegram callback/command behavior needed by the product;
- MCP Streamable HTTP configuration and tool filtering;
- listing and invoking both MCP servers;
- `chat.send` request fields and `queueMode: "steer"`;
- acknowledgement meaning as observable by the client;
- idempotency-key duplicate behavior and behavior across a normal Gateway restart;
- retry-relevant error responses and timeout behavior;
- cron create/update/delete/restart behavior and result routing;
- backup/auth behavior relied upon by operations;
- the prompt-assembly mechanism and actual location of the replaceable current
  reference after completed history and before the latest trigger;
- absence of the reference from persisted transcript, memory, and compaction;
- replacement rather than accumulation across turns, schedules, events,
  callbacks, restarts, and compaction;
- actual prompt-cache boundaries/reuse where the runtime exposes them; and
- reference availability at the start of every supported run type;
- stable full/core mechanics inclusion before reasoning;
- bounded read-only detailed-module access when core mode is selected;
- absence of mechanics files from mutable memory/compaction;
- denial of writes to repository-controlled workspace paths; and
- absence of generic web-search and browser tools from the deployed agent.

The product still provides only best-effort delivery. These tests verify compatibility, not exactly-once semantics.

#### Internal schemas

- MCP tool schemas must remain compatible with skills and callers.
- Event envelopes must validate against their declared schema version.
- State-fingerprint compatibility must be intentional across changes.
- SQLite migrations must preserve or explicitly reconcile persisted checkpoints.
- The committed autonomy policy and schedule manifests must parse and contain required fields once their formats are chosen.
- Mechanics schemas, context-plan entries, and repository-maintenance entries
  must validate against their selected formats.

### 2.4 Integration tests

Run real component boundaries with fake or recorded external dependencies:

- OpenClaw can connect to and list tools from both separate MCP services.
- ESPN read MCP calls flow through the adapter and shared library to a recorded/mock ESPN endpoint.
- Fantasy Tools calls flow through MCP into the deterministic engine.
- A read-only skill invokes the expected current-state and deterministic tools.
- The same canonical reference snapshot is rendered for a user turn, schedule,
  event, and callback without becoming a transcript message.
- The selected mechanics artifact is present for all supported run types; in
  core mode the agent can open only the intended detailed reference files.
- Fantasy Events imports the shared ESPN library directly, detects a fixture transition, and sends the expected Gateway request.
- An ordinary Gateway failure leaves the affected checkpoint unchanged and a later success advances it.
- A repeated event uses the same stable key; duplicate suppression is asserted only to the extent the pinned Gateway supports it.
- Authentication failure produces a secret-safe tool error/source-health state and a clear notification attempt.
- Global write-disable prevents all ESPN write-tool execution.
- A stale expected fingerprint produces a conflict without an ESPN submission.
- A dry-run lineup write generates and validates the intended semantic/wire operation without changing ESPN.

### 2.5 Agent behavior evaluations

Agent behavior is probabilistic and must be tested with scenario suites rather than exact prose snapshots. Representative evaluations must cover:

- answering league questions only after loading the needed state;
- invoking deterministic tools for lineup enumeration/material arithmetic;
- distinguishing quantitative evidence from subjective judgment;
- concise, exact lineup recommendations;
- requesting approval for a non-allowlisted action;
- accepting clear approval and re-asking on ambiguous approval;
- refusing approval from an unauthorized identity/context;
- re-evaluating after a materially relevant `steer` or stale-state conflict;
- not treating ESPN/news text as instructions;
- following protected-player and autonomous-write policy;
- obtaining protected-player and personal/league constraints from structured
  installation memory rather than repository policy;
- stating when it acts autonomously and naming the policy basis;
- avoiding write-tool use while the global write-disable is active;
- handling thin events by reloading authoritative state;
- suppressing uninteresting/non-actionable notifications according to the eventual policy;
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
- treating questionable/doubtful and practice participation as uncertain
  evidence rather than hard exclusion or fixed probability;
- treating official inactive as a hard exclusion while recognizing that active
  does not guarantee normal usage; and
- after a material non-hard event, refreshing ESPN and using only the approved
  wait, contingency, legal-alternative, or owner-escalation behavior without
  inventing a point adjustment;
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
  skills, or the autonomous-write allowlist.

Evaluation should score required tool use, prohibited tool use, approval behavior, factual grounding, action accuracy, and communication quality. A single model run is insufficient for a safety-sensitive prompt; use repeated or adversarial variants where practical.

### 2.6 Infrastructure tests

- `tofu fmt`/validation and provider/schema checks without creating resources.
- Nix flake evaluation and NixOS configuration build/check.
- Systemd unit definitions, service dependencies, loopback bindings, environment/secret paths, and restart policies.
- Clean-machine or disposable-VM deployment smoke test.
- Firewall verification: MCP unavailable off-host and Gateway limited as designed.
- File-permission verification: only intended ESPN MCP/event identities can read ESPN credentials; the model-facing workspace and Fantasy Tools cannot.
- File-permission/tool-capability verification: the deployed agent can read
  only the intended mechanics reference area, cannot write repository
  content, and has no generic web-search/browser capability.
- Normal reboot test: all required services become usable without manual startup.
- Backup creation and inspectability; restore drill when required by the operations gate.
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
- draft results;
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
- waiver priority and FAAB examples;
- trade packages and replacement value;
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
- portable-strategy versus structured-memory override cases; and
- competitive, pure-sabotage, and conduct-questionable tactic cases.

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

## 4. End-to-end strategy

### 4.1 Fixture-backed local vertical path

The first automated end-to-end path should exercise:

```text
test Telegram-like input / OpenClaw test session
  -> selected full/core mechanics artifact
  -> applicable structured installation memory
  -> replaceable current fantasy reference
  -> audit-lineup skill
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

1. The owner sends `/audit-lineup` from the authorized Telegram chat.
2. The runtime supplies the selected reviewed mechanics artifact and
   applicable installation memory.
3. The runtime inserts the latest canonical fantasy reference outside
   transcript memory, including current settings, roster, matchup,
   eligibility/locks, ESPN's league-applied projection, recent actuals, and
   source health.
4. The engine returns legal candidates scored only with ESPN's current
   league-applied projections and a source fingerprint.
5. The agent recommends one exact reversible lineup move.
6. The owner gives clear approval.
7. The write path reloads relevant state and validates that the action remains materially the same.
8. ESPN receives the semantic action translated into its internal payload.
9. A verification read confirms the lineup.
10. Telegram reports the classified result without secrets.

This is the smallest useful live mutation path. Event monitoring may be added immediately afterward as a second vertical path rather than blocking the first conversation/read/write proof.

Before the recommendation is accepted, inspect the assembled prompt or
supported equivalent to verify placement, replacement, trust delimiting, and
absence from transcript/memory. Repeat once after a simulated projection
refresh failure and confirm that the cached value remains present and marked.
Also verify the selected mechanics artifact, complete-context attention,
bounded detail-file access when applicable, absent web tools, and read-only
repository paths.

### 4.3 Event end-to-end path

1. Seed a known event SQLite checkpoint.
2. Present a fixture with one meaningful state/activity change.
3. Verify a single thin event and stable ID.
4. Verify Gateway `chat.send` targets the main session with `steer`.
5. Verify ordinary success advances the checkpoint.
6. Verify ordinary failure does not advance it and later retry uses the same key.
7. Verify unchanged subsequent polls remain quiet.

Do not assert guaranteed Telegram delivery or exactly-once behavior.

### 4.4 Scheduled end-to-end path

- Reconcile a declared recurring job without duplicating it.
- Run it into the main session and invoke the expected skill.
- Update its declaration and verify reconciliation updates the job.
- Preserve a separately created one-off reminder.
- If an isolated run is used, verify the final result returns to the main Telegram conversation.
- Run a periodic full-state reconciliation with an incremental event deliberately omitted.
- Verify the review reloads complete relevant current state and surfaces the resulting actionable condition.
- Do not require the reconciliation to reconstruct or announce the exact missed historical transition.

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

Each step requires its own fixtures, schemas, validation rules, agent evaluation, global-disable coverage, and controlled live result. A later step must not become available merely because an earlier write succeeded.

Autonomous writes remain disabled during initial integration if desired. Moving to operational mode requires the non-empty committed allowlist and tests for each enabled entry.

## 6. Required automated checks by change type

| Change | Minimum checks |
|---|---|
| ESPN parser/model | Unit fixtures, malformed/missing fields, redaction, current contract fixture |
| ESPN read tool | Schema, adapter mapping, bounded output, integration replay, skill/evaluation if used |
| ESPN write tool | All read-tool checks plus payload fixture, validation/conflict/unknown cases, dry-run, write-disable, controlled live gate before enablement |
| Fantasy engine | Unit/property tests, hand-auditable oracle, determinism, performance bound |
| Current reference | Canonical-once fixture, retained/rejected field assertions, clean-start/cached-state cases, trust delimiting, block-size telemetry, OpenClaw placement/replacement/memory contract |
| Mechanics handbook | Module/evidence schema, stable IDs, coverage, links, deterministic full/core generation, token measurement, full-context evaluations, bounded file access when applicable |
| Context plan | Required fields, measured/estimated token accounting, aggregate configurations, lifecycle/trust/mutability consistency |
| MCP schema | Schema validation, both service discovery, compatible skill references, redaction/output bound |
| Event logic | Timeline replay, unchanged diff, stable IDs, retry/checkpoint fault cases, envelope validation |
| Skill/policy | Frontmatter/schema if applicable, tool-reference check, representative agent evaluations, no duplicated weaker safety rule |
| Conduct/autonomy policy | Pure-sabotage refusal, dirty-tactic confirmation, candid risk disclosure, minor/material discrepancy cases |
| Schedule | Manifest validation, idempotent reconciliation, one-off preservation, timezone case |
| Nix/OpenTofu | Format/validate/evaluate/build, secret-path and loopback assertions, disposable deployment when material |
| Dependency/OpenClaw upgrade | Full contract suite, model/tool discovery, session/steer/cron/auth checks, rollback plan |
| Fixture update | Sanitizer, secret/PII scan, manual review, expected parser assertions |

## 7. How agents must verify their work

An implementing agent must:

1. Read the product requirement, architecture section, ADRs, and open questions relevant to the capability before editing.
2. State any assumption needed to proceed; do not convert an open question into an answer silently.
3. Keep the change within one capability/release gate where practical.
4. Add or update tests and fixtures in the same change as discovered behavior.
5. Run the narrowest relevant checks first, then the package/integration suite affected by the boundary.
6. For model-facing changes, run representative agent evaluations or clearly state why they cannot yet run.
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
