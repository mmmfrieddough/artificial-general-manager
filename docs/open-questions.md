# Open Questions and Assumptions

**Status:** Authoritative unresolved-item register  
**Last updated:** July 25, 2026

This file contains only unresolved questions and assumptions. Resolved decisions belong in `docs/adr/`; requirements belong in `docs/product-spec.md`; current architecture belongs in `docs/architecture.md`.

Blocking classifications:

- **Blocks implementation:** must be answered or validated before the named component/capability can be implemented or enabled responsibly. It does not necessarily block unrelated repository work.
- **Blocks later feature:** may remain open through the first vertical slice but blocks the named later capability.
- **Nonblocking:** can be chosen during ordinary implementation or operations without changing current product intent.

## 1. Questions that block implementation

| ID | Question | Blocking scope | Current assumption or constraint | Resolution evidence |
|---|---|---|---|---|
| OQ-ARCH-01 | What is the exact API/ownership split among fantasy-domain move legality, ESPN state/version checks, ESPN wire validation, and MCP input validation? | **Blocks implementation:** production lineup writes, then each later write category. | Intended layering is Fantasy Engine for domain legality, `espn-fantasy` for current ESPN/upstream/wire checks, and MCP for input/tool policy; this is not yet an accepted API contract. | Component API design plus tests proving one authoritative owner per rule. |
| OQ-ESPN-01 | Which reads, fields, pagination rules, transaction states, and trade views actually work for the owner's current league and season? | **Blocks implementation:** completion of each affected read and any workflow that relies on it. | Prior design research reportedly verified many claims, but evidence is not yet stored in the repository. | Sanitized captures, dated capability matrix, and contract tests. |
| OQ-ESPN-02 | What are the legal/lock/stale-state/success/failure/unknown semantics for each ESPN write? | **Blocks implementation:** enablement of that individual write; does not block reads. | Discover progressively from actual ESPN behavior. Unsupported configurations remain experimental. | Sanitized request/response timelines, typed contract, dry-run tests, controlled live verification. |
| OQ-OPENCLAW-01 | What pinned OpenClaw/nix-openclaw versions and configuration schemas support the required Telegram, main-session, MCP, skill, cron, auth, and immutable-config behavior? | **Blocks implementation:** reproducible OpenClaw/Telegram host and MCP configuration. | These behaviors were reportedly verified during design; repository evidence is pending. | Dated claim records, pinned inputs, config validation, and compatibility smoke tests. |
| OQ-OPENCLAW-02 | What do Gateway `chat.send` acknowledgement and idempotency mean in the pinned release, including retryable errors and restart behavior? | **Blocks implementation:** event checkpoint/delivery logic. | Delivery remains best effort even after verification; acknowledgement may be treated as sufficient for checkpoint advancement without proving Telegram delivery. | Gateway contract tests and dated evidence record. |
| OQ-CONTEXT-01 | What pinned OpenClaw mechanism can insert a replaceable, lower-trust current fantasy reference after completed history and before the latest trigger while excluding it from transcript persistence, memory, and compaction? | **Blocks implementation:** required current-reference path and therefore the first projection-backed recommendation. | The logical renderer contract is accepted. Do not simulate it by appending repeated transcript messages or by placing live facts in a rules file. | Pinned-version prompt assembly/extension evidence, cache-boundary inspection, restart/compaction tests, and an end-to-end run for user, schedule, event, and callback triggers. |
| OQ-ESPN-03 | Which ESPN fields and views expose the current league-applied pregame projection, recent league-scored actuals, eligibility, locks, game state, and status data needed by the initial reference? | **Blocks implementation:** projection-backed lineup recommendations and the initial reference schema. | Public research supports the contract, but the owner's current private league and current season still require sanitized evidence. Missing values remain unknown; no fallback projection is allowed. | Sanitized current-season captures, league-scoring comparison, field capability matrix, and contract tests. |
| OQ-STRATEGY-01 | How should a lineup workflow act on material but non-hard availability uncertainty when ESPN may not yet reflect it? | **Blocks implementation:** releasing lineup recommendations for affected questionable/doubtful or newly downgraded players; it does not block basic reads or hard inactive handling. | Refresh ESPN; preserve event and observed-change times; do not infer incorporation from an unchanged value; do not numerically adjust ESPN. The strategy must choose among waiting, preparing contingencies, selecting a legal alternative, or asking the owner. | Owner-approved lineup/availability strategy with representative timing, lock, replacement, and late-swap evaluations. |
| OQ-DEPLOY-01 | Will AWS or Azure host the VPS, and in which region? | **Blocks implementation:** actual infrastructure provisioning, not local application development. | The choice is intentionally narrowed to AWS or Azure because the operator is familiar with both. The selected offering must provide a suitable Linux VPS, OpenTofu support, persistent disk, and acceptable snapshot/backup options. | Provider/region comparison and final selection recorded in a new ADR or deployment decision. |
| OQ-DEPLOY-02 | Which encrypted secret mechanism will be used, and how are ESPN credentials granted to both ESPN MCP and Fantasy Events while excluded from other services? | **Blocks implementation:** deployed credential wiring. | `sops-nix` or `agenix` are candidates; one shared encrypted definition/file is acceptable with deliberate permissions. | NixOS secret design and permission test. |
| OQ-DEPLOY-03 | Which exact primary model/auth path will be configured initially? | **Blocks implementation:** completing the live conversational deployment, not model-independent application code. | Use an available flagship through OpenClaw, preferably subscription-backed if reliable; historical candidate names are not requirements. | Runtime availability/auth smoke test and config choice. |

## 2. Questions that block later features

| ID | Question | Blocking scope | Current assumption or constraint | Resolution evidence |
|---|---|---|---|---|
| OQ-AUTO-01 | What exact actions and constraints belong in the initial non-empty autonomous-write allowlist? | **Blocks later feature:** operational autonomous writes. Initial integration may keep all autonomous writes disabled. | Allowlist is opinionated, committed in one authoritative policy file, and instruction-enforced initially. | Owner-approved policy entries plus scenario evaluations for each entry. |
| OQ-DATA-01 | Which official or dependably attributed injury, practice-report, roster/depth, return-timeline, and game-status sources will be used? | **Blocks later feature:** external current-football status and event data. | Independent projection, ranking, usage/efficiency, weather, odds, public-market, and rumor feeds are not planned. Stable strategy stays separate from ephemeral facts; source provenance/freshness must be visible. | Provider evaluation covering authority, cost, license, freshness, fields, reliability, API access, and retained use. |
| OQ-DATA-02 | What canonical player identity schema and confidence/fallback policy will connect ESPN to later official football-status sources? | **Blocks later feature:** reliable external-data joins. | ESPN player IDs are insufficient alone once another source exists. | Identity contract and fixture-backed match evaluation. |
| OQ-EVENT-01 | What polling intervals, adaptive game-window behavior, timeouts, jitter, and retry limits should each source use? | **Blocks later feature:** enabling production event monitoring. | Likely minutes and tuned around game windows; avoid request storms. | Observed ESPN behavior, notification-latency preference, and rate-limit tests. |
| OQ-EVENT-02 | What changes are actionable/interesting, what priorities exist, and are quiet hours/rate limits needed? | **Blocks later feature:** useful proactive notifications. | No custom debounce initially; unchanged polls are quiet. Periodic comprehensive reviews backstop missed incremental updates. | Owner-approved notification policy and realistic burst/reconciliation replay. |
| OQ-EVENT-03 | How should snapshot, recent activity, richer transactions, and pending transactions correlate when they describe the same real-world action? | **Blocks later feature:** high-quality multi-source event monitoring, but a limited single-source slice can precede it. | Best effort; strict global ordering is not required. | Recorded event timelines and explicit precedence/deduplication rules. |
| OQ-SCHED-01 | What exact recurring workflow and full-reconciliation times, breadth, and timezones should be configured? | **Blocks later feature:** production scheduled reviews and the periodic reconciliation backstop. | Depends on league waiver processing and kickoff habits; likely America/New_York unless changed. | Owner-approved schedule informed by league timing and acceptable reconciliation delay. |
| OQ-SCHED-02 | How will declared recurring jobs be distinguished from conversational one-off reminders during reconciliation? | **Blocks later feature:** safe schedule reconciliation. | Static jobs are version-controlled; one-off reminders must be preserved. | Manifest/job-ID ownership contract and reconciliation test. |
| OQ-TRADE-01 | What bounds and objectives should trade-package generation use? | **Blocks later feature:** exhaustive/large trade search. | Unbounded enumeration is not acceptable; realistic mutually plausible options are preferred. | Performance target, package-size bounds, pruning rules, and evaluation fixtures. |
| OQ-RECOVERY-01 | Which remote backup provider, retention, encryption/key-custody method, and restore-test cadence will be used? | **Blocks later feature:** claiming durable operational recovery; does not block a fresh reproducible deployment. | Nightly encrypted backup is the target. A fresh assistant must work without restored mutable state. | Backup design and successful restore drill. |
| OQ-MODEL-01 | Will there be an API-key fallback, which providers/models are allowed, and what monthly ceiling applies? | **Blocks later feature:** automated fallback/cost policy. | Instrument subscription usage first. | Usage data and owner-approved budget/fallback policy. |
| OQ-APPROVAL-01 | Does the pinned OpenClaw release support a useful runtime approval facility or can an independent classifier be added cheaply? | **Blocks later feature:** optional secondary approval defense only. | Conversational agent judgment remains primary and is sufficient for the initial design. | Product research/spike and agent evaluation. |

## 3. Nonblocking questions

| ID | Question | Why nonblocking | Current constraint |
|---|---|---|---|
| OQ-PUBLISH-01 | Whether and when should `espn-fantasy` or its MCP adapter be published/extracted? | No external consumer exists. | Preserve clean package boundaries and review licensing/privacy before publication. |
| OQ-OPS-01 | Should ESPN MCP, Fantasy Tools MCP, Fantasy Events, and OpenClaw each use distinct Unix users/groups? | Processes are already separate; user split can follow actual secret/privilege needs. | Unrelated services must not read ESPN credentials; Fantasy Tools needs no ESPN secret. |
| OQ-OPS-02 | Should administration use SSH, Tailscale, or both? | Either can support initial private administration. | Gateway/MCP must not become public; retain a documented recovery path. |
| OQ-OPS-03 | Does Home Manager have a unique role in addition to NixOS modules? | No required responsibility currently depends on it. | Remove it if it owns nothing unique. |
| OQ-STATE-01 | How much long-term manager knowledge should use structured data versus Markdown notes? | Both can evolve without changing the initial read/lineup slice. | Policy, preferences, skills, strategy, and static schedules are version-controlled. |
| OQ-STATE-02 | Which OpenClaw workspace paths are immutable Git/Nix artifacts versus mutable memory, and may any mutable workspace file be edited locally? | Can be resolved while packaging/backups are built. | Avoid having the same file be both Nix-managed and runtime-edited. |
| OQ-STATE-03 | What SQLite table names, WAL/busy settings, migrations, retention, and corruption recovery are appropriate? | These are bounded implementation choices for the event service. | SQLite remains the selected operational store; no Postgres/outbox initially. |
| OQ-REPO-01 | Should root task automation use `just` or `make`? | No architectural behavior depends on the choice. | Choose one and document standard commands. |
| OQ-MCP-01 | Should optional MCP resources such as `fantasy://league/current` ever be exposed? | No initial workflow needs them. | They must not become the event-delivery mechanism. |
| OQ-MCP-02 | Are separate Unix identities for the two MCP processes useful from day one? | The accepted decision requires separate processes, not necessarily separate users. | Revisit only based on secret/privilege isolation. |
| OQ-NOTIFY-01 | Should isolated OpenClaw runs return a summary, forwarded transcript, or new main-session event? | Routine workflows stay in the main session; isolated work is optional. | Any user-facing result must return to the main Telegram conversation. |
| OQ-BACKUP-01 | Are subscription auth profiles permitted and desirable in encrypted backups? | Reauthentication is an acceptable fallback. | Never assume provider terms permit backup; protect refresh credentials. |
| OQ-TEST-01 | Is a dedicated test/low-risk ESPN league available? | Fixture and dry-run development can proceed without one. | A controlled live gate is still required before enabling each production write. |
| OQ-CONTEXT-02 | What exact deterministic player-relevance thresholds, event materiality/retention limits, and block-size limits should the reference renderer use? | A conservative initial rule can be chosen and tuned without changing the accepted reference architecture. | Do not use LLM selection, a miscellaneous on-demand category, or silent truncation. Emit omission reasons and size telemetry. |

## 4. Assumptions awaiting evidence

These assumptions are unresolved because the design says they were verified previously but the evidence is not yet in the repository, or because they require measurement. They should be recorded under `docs/research/` with version/season, date, method, evidence, limits, revalidation trigger, and related requirement/ADR IDs.

| ID | Assumption | Blocking classification |
|---|---|---|
| AS-OPENCLAW-01 | OpenClaw can provide the intended single main-session behavior across Telegram, cron, events, commands, and callbacks. | **Blocks implementation:** one-assistant integration verification. |
| AS-OPENCLAW-02 | OpenClaw supports two loopback Streamable HTTP MCP services and the required tool filters. | **Blocks implementation:** agent-to-tool integration. |
| AS-OPENCLAW-03 | `steer` behaves as expected at model/tool-call boundaries. | **Blocks implementation:** event/active-run compatibility, not basic reads. |
| AS-OPENCLAW-04 | Subscription-backed unattended authentication is supported, reliable enough, and permitted for the VPS use case. | **Blocks implementation:** selected live model/auth configuration. |
| AS-OPENCLAW-05 | OpenClaw backup tooling can capture consistent mutable state and restore it usefully. | **Blocks later feature:** durable recovery claim. |
| AS-ESPN-01 | `SWID` and `espn_s2` authorize the planned reads/writes and expose recognizable expiration behavior. | **Blocks implementation:** each live ESPN capability. |
| AS-ESPN-02 | Recent activity IDs are stable/ordered enough and richer/pending transaction views mean what prior research observed. | **Blocks later feature:** reliable activity monitoring. |
| AS-ESPN-03 | ESPN data alone supplies adequate early projection/status evidence before external sources are selected. | **Blocks implementation:** any first-release recommendation that claims projection-backed quality. |
| AS-INFRA-01 | The target 2 vCPU, 2–4 GB RAM, and 20–40 GB disk are sufficient for build, idle runtime, peak analysis, and backup. | **Nonblocking:** measure and resize if needed. |
| AS-AGENT-01 | The configured model follows explicit approval, tool-use, and autonomous-policy instructions reliably enough for the owner's accepted risk. | **Blocks implementation:** enabling live writes, proven through evaluations and controlled rollout. |
| AS-FIXTURE-01 | ESPN fixtures can be sanitized sufficiently for repository storage without destroying tested behavior. | **Blocks implementation:** committing live-derived fixtures. |

## 5. Resolution procedure

When resolving an item:

1. Add the supporting evidence or experiment.
2. Update the affected product, architecture, testing, or operational contract.
3. Create an ADR only if the answer is a significant durable choice with alternatives and consequences.
4. Remove the item from this file rather than retaining resolved history here.
5. Link the implementing test/release gate where applicable.

Do not mark an assumption verified merely because it was discussed previously. Use **previously verified; evidence pending** until the versioned evidence is present.
