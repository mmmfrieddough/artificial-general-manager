# Product Roadmap

**Status:** Durable delivery plan  
**Last updated:** July 31, 2026
**Related:** `docs/product-spec.md`, `docs/architecture.md`,
`docs/testing-strategy.md`, `docs/context-plan.md`,
`docs/strategy-spec.md`, and
`docs/open-questions.md`

This roadmap orders capabilities by dependency. It does not imply that every
later capability will be implemented; each release gate still requires
evidence, tests, and current owner priority.

## 1. First vertical slice

The first useful slice is one deployed, projection-backed lineup audit and one
controlled reversible lineup write:

```text
authorized Telegram message
  -> pinned OpenClaw main session
  -> OpenAI flagship GPT through embedded OpenClaw and subscription auth
  -> two first-slice OpenClaw-owned stdio MCP adapters
  -> if unconfigured, private-chat league ID + ESPN credential initialization
  -> verified one-league installation profile and atomic credential bundle
  -> reviewed full/core mechanics artifact
  -> persistent common strategy and complete lineup skill
  -> applicable installation memory when present
  -> replaceable current fantasy reference
  -> ESPN Fantasy MCP reads
  -> minimum Fantasy Tools legality/lock/fingerprint/optimizer
  -> recommendation scored only by ESPN's league-applied projections
  -> conversational approval
  -> current-state reload and validated semantic lineup write
  -> verification read and Telegram result
```

### Required before the recommendation

- Run the dedicated first-generation research session from
  `docs/reference/espn-mechanics-authoring-brief.md`; review the canonical
  modules, evidence, contradictions, unknowns, generated full/core artifacts,
  maintainer skill, and validation report.
- Measure the complete assembled context and select full-handbook inclusion or
  core-plus-bounded-file access through attention, latency, cost, caching, and
  manual behavior review. Do not use an arbitrary handbook token threshold.
- Verify the pinned OpenClaw mechanism for stable mechanics inclusion and, if
  core mode is selected, bounded read-only access to installed detailed
  modules.
- Verify native Telegram DM pairing/first-owner bootstrap and the private-chat
  metadata needed to reject group, channel, forwarded, and unauthorized
  credential input before a privileged connection tool runs.
- Pin an OpenClaw release of 2026.2.23 or later and confirm long polling with
  no webhook configuration.
- Present the Telegram surface deliberately: bot name, avatar, and
  pre-conversation descriptions; underscore skill commands registered with
  non-user-invocable skills excluded; tool-call narration and status drafts
  suppressed; no acknowledgement reactions; link previews off; the football
  response prefix; channel error delivery limited to once per cooldown; and a
  provisional typing indicator with its disable setting as the fallback.
- Establish output formatting conventions: brief posture in `SOUL.md` covering
  the supported markup subset, absence of tables, and phone-width monospace
  blocks, with workflow-specific output shape carried by each owning skill.
- Configure and probe both first-slice local stdio MCP adapters, including
  child cleanup, tool filters, stdout/stderr discipline, and an initially
  unconfigured ESPN connection. Validate the reusable third-adapter packaging
  pattern without enabling Fantasy Data tools before an approved source
  exists.
- Exercise private-chat `espn_initialize_connection`: supply league ID plus a
  synthetic credential pair, verify the recognized league/team, atomically
  activate mutable installation state, and prove that normal reads become
  healthy without a restart.
- Inspect the effective provider/agent/channel/sandbox catalog and prove that
  only positive-allowlisted semantic tools, bounded mechanics/memory access,
  minimal runtime necessities, and reviewed project skills are visible.
  Generic web/browser, shell/elevated, repository mutation,
  self-configuration/extension, tool search, subagent, and cron capabilities
  must be absent rather than merely invocation-denied.
- Pre-seed the purpose-built workspace with the project `AGENTS.md` and
  `SOUL.md`; disable the starter bootstrap, generic heartbeat, dated memory,
  session-memory hook, and dreaming, preferring a supported setting over
  filesystem denial where one exists. Prove that only root `USER.md` and
  `MEMORY.md` are writable and that the selective usage-triggered flush cannot
  create a journal.
- Pin the bootstrap character caps and assert that injected size equals raw
  size for every bootstrap file, since exceeding a cap truncates the injected
  copy silently while leaving the on-disk file intact.
- Verify the pinned OpenClaw mechanism that inserts the reference after
  completed history and before the latest trigger while excluding it from
  transcript, memory, and compaction.
- Verify that the OpenAI model uses embedded OpenClaw with standard reasoning
  effort and subscription-backed auth, and that native Codex is not selected.
- Record the live route's effective context budget separately from the
  model-native window; assume approximately 272k for planning until verified.
- Measure the post-compaction fixed baseline and prove that safeguard
  compaction triggers near the provisional 50k reserve while retaining the
  default recent tail and three recent turns.
- Run the complete first-slice task from that baseline without planned
  compaction and with comfortable remaining headroom.
- Prove one immutable ambient reference across internal tool/model
  continuations. If decision-relevant source state changes mid-turn, use a
  semantic read; do not append another ambient snapshot.
- Capture sanitized current-season ESPN evidence for league settings, roster,
  matchup, eligibility, game/lock state, current league-applied pregame
  projections, and recent actual league-scored results.
- Verify the shared browser-compatible ESPN request profile against the
  current first-party application, including the stable `User-Agent`,
  meaningful ESPN application headers, required-cookie-only behavior, and
  omission of fabricated browser headers.
- Demonstrate exact-request ETag revalidation and `304` reuse, bounded
  concurrency/retry/cooldown behavior, shared persistent cache/freshness state,
  expiring per-key refresh coordination, and a low-volume read smoke test from
  the actual deployed VPS egress IP. Do not probe for a blocking threshold.
- Build canonical league, roster-slot, player, game, availability, and
  projection records needed by the slice.
- Render one compact-English reference with stable-to-volatile blocks, source
  health, deterministic filtering, canonical-once output, and untrusted-data
  delimiters.
- Implement typed availability semantics, explicit source authority, and the
  narrow deterministic hard-conflict rules.
- Demonstrate clean startup without local projection history and a simulated
  refresh failure that retains and marks the cached ESPN projection.
- Enforce the projection-authority policy in optimizer behavior. Include the
  rationale that ESPN already synthesizes many relevant factors and ad hoc
  adjustment risks double-counting.
- Put complete common strategy in persistent context and make the complete
  `STR-SKILL-LINEUP` procedure automatically available through
  `audit_lineup`, using `docs/strategy-spec.md` as the authoring source.
- Manually exercise hard infeasibility, soft availability with a
  latest-useful fallback, missing projection, FLEX placement, locks, stale
  approval, and no-action.
- Review current-ESPN/deterministic-legality precedence, safe
  minor-discrepancy adaptation, material-discrepancy escalation, pure-sabotage
  refusal, and confirmation for conduct-questionable tactics.

### Required before the write

- Minimum deterministic eligibility, lock, legal-lineup, and state-fingerprint
  support.
- Global write disable and dry-run.
- Exact proposed move and conversational approval.
- Immediate state reload, stale/conflict handling, classified write result,
  and verification read.
- One controlled reversible live action after fixture-backed tests.
- A simulated invalid-credential condition that stops writes, preserves event
  progress where applicable, sends deduplicated browser/iPhone recovery
  instructions, accepts a verified pair atomically, and reports recovery
  without echoing credentials or restarting services.

### Deferred from the first slice

- Fantasy Events and Gateway delivery.
- Recurring schedules and full-state reconciliation.
- Waiver/FAAB and trade writes.
- Fantasy Data MCP, NFL.com latest weekly injury reports/current game-day
  inactives, and optional consumer-backed ESPN general NFL enrichments.
- The `owner_setup` knowledge phase. ESPN connection is in the first slice;
  the manager and league-convention pass is not, since every workflow must
  remain correct with both memory files empty.
- Advanced league-relative calculations, including computed manager-behavior
  measures — optimal-lineup shortfall, transaction frequency, claim timing,
  and injured-player resolution speed — which require historical rosters and
  projections and are intended to supersede subjective manager assessment
  rather than supplement it.
  The first slice may exercise both curated memory layers, but its
  recommendation and write must remain correct with those files empty or
  absent. ADR 0027 removes structured memory from this list: it is the
  built-in `USER.md` directive layer rather than a schema engine, so it carries
  no implementation cost of its own.
- Autonomous writes, publication, API fallback, and full recovery drill.
- Exact intra-turn replacement of the ambient current-reference block. Revisit
  only when a pinned OpenClaw release exposes a supported modifying
  per-model-call context hook or the owner explicitly accepts patch
  maintenance; tool-result snapshot appends are not the fallback.
- Detailed tactic-by-tactic conduct policy.
- A network ESPN request broker or distributed coalescer unless the selected
  SQLite-backed shared cache and refresh lease prove insufficient.

## 2. Delivery sequence

1. **Evidence and contracts**
   - Generate and independently review the mechanics handbook and maintainer
     skill.
   - Resolve `OQ-CONTEXT-01`, the mechanics-context question,
     `OQ-ESPN-01`, `OQ-ESPN-03`, and relevant OpenClaw assumptions.
   - Establish sanitized fixtures and capability matrices.
2. **Repository and runtime foundation**
   - Monorepo/package skeleton, CI, stateless Ansible provisioning of the
     Hetzner host, manually triggered deploy and teardown workflows,
     NixOS/OpenClaw/Telegram host, native
     first-owner pairing, three independently packageable stdio MCP adapters
     with only ESPN Fantasy MCP and Fantasy Tools MCP enabled initially,
     single-league mutable installation profile, protected atomic ESPN
     credential bundle, purpose-built mixed-permission workspace, custom
     immutable bootstrap files, writable `USER.md` and `MEMORY.md`, pinned
     bootstrap character caps with a no-truncation assertion, absent
     dated/session/dreaming memory and web tools, externally held secrets
     written to the host at deploy time,
     write disable, and OpenAI flagship GPT through embedded OpenClaw with
     subscription-auth/runtime smoke tests.
   - Add the single shared ESPN HTTP policy adapter with the versioned request
     profile, timeouts, conservative per-process budget, shared persistent
     cache/freshness state, cache/ETag handling, expiring per-key refresh
     coordination, server-directed pacing, bounded retry/backoff, cooldown,
     and secret-safe telemetry.
3. **Mechanics, strategy, and context foundation**
   - Deterministic full/core build, context-plan measurement, stable inclusion,
     bounded detailed-file access if needed, persistent common strategy,
     canonical `STR-*` contract validation, complete lineup-skill delivery,
     safeguard compaction/retained-tail verification, representative
     post-compaction task measurement, and a small manual behavior exercise.
4. **Canonical read and reference slice**
   - ESPN reads, canonical models and shared state, on-demand reference
     preparation, source health, retained core fields, prompt-placement
     contract, and projection-authority deterministic tests plus manual
     exercise.
5. **Read-only lineup audit**
   - Minimum engine legality/locks/fingerprint/optimizer using only ESPN
     projections.
6. **Controlled lineup write**
   - Conversational approval, stale-state reload, dry-run, one reversible live
     write, and verification.
7. **Phase-aware scheduled reconciliation**
   - Runtime-derived installation-owned jobs, weekly planning, phase guards,
     scheduler inventory/diff, the single declared reconciliation tick, and an
     independent full-state backstop.
   - Inspect the pinned native agent-facing scheduler first. Use it directly
     when its effective schema is narrow enough; add a thin adapter only if
     unacceptable control-plane fields cannot be removed.
8. **Events**
   - SQLite checkpoints, thin Gateway events, best-effort retry, bounded
     material event tape, and smallest-workflow routing.
   - Prove the suppressed-delivery model before enabling monitoring: an
     injection without the delivery flag runs a turn without speaking, the
     messaging tool delivers from within that turn, and an event concluding
     nothing notable produces no Telegram message.
   - Select queue mode from event priority. Test `interrupt` for
     partial-output leakage and next-turn state stability, and confirm the
     main session was established from an inbound Telegram message first.
9. **Waiver and roster workflows**
   - Available-player pool, FAAB/priority state, scarcity, replacement value,
     roster surplus, legal alternatives, and gated add/drop/claim writes.
10. **Initial trade workflows**
   - Trade history, bounded redraft packages, bilateral complete-roster
     evaluation, optional weekly trade challenge, and separately gated trade
     actions.
11. **League-relative calculations**
    - Weekly fantasy-team score sequence, mean/median/last-three, all-play
      record, past/remaining fantasy-league strength of schedule, playoff
      state, and visible formulas/sample sizes.
12. **External football-status data**
    - Enable Fantasy Data MCP first with NFL.com's latest published weekly
      injury report: practice participation, injury reason, and game
      designation.
    - Add NFL.com's current game-day inactive publication with complete
      provider-native offensive/defensive/special-teams rows, game-scoped hard
      availability for confident identity joins, a compact current-reference
      block, and exact changed-player events backed by one last-good snapshot.
      Begin with bounded afternoon weekly-report checks and approximately
      95/85/75-minute pre-kickoff inactive checks rather than player-aware
      polling, a manual watchlist, or a hard-coded reporting calendar.
    - Add normalized team/name/position identity matching with explicit
      ambiguity, source authority/freshness, public-access/terms and
      fixture-retention review, HTML parser drift, partial/rollover/outage,
      cross-week isolation, reference-parity, and bounded on-demand-refresh
      contracts.
    - Add ESPN general NFL listed-depth, roster/list, transaction, game-status,
      or attributed-note enrichment only for a defined consumer. Do not promise
      daily practice history, complete transactions/roster lists, exact return
      eligibility, historical official inactives, or guaranteed return
      timelines.
13. **Operational autonomy and recovery**
    - Non-empty tested autonomous-write allowlist, a restore drill, and
      measured runtime/cost tuning. No rebuild cadence is guaranteed, so the
      drill remains a deliberate exercise rather than something normal
      operation satisfies.

Later roadmap-only features include:

- dedicated preseason draft preparation and live-draft support;
- keeper/dynasty offseason, rookie, auction, and future-asset management;
- trade search beyond two assets per side or involving draft picks, auction
  dollars, or keeper rights;
- executable counter/modify support until ESPN capability is verified;
- the optional owner-configured weekly trade challenge, including approval
  behavior and whether another outgoing proposal satisfies the week;
- tappable approval buttons using native command-action dispatch, resolving
  the referenced proposal from the retained conversation tail. Typed approval
  already works, so this is a mobile convenience. Callback-routed buttons are
  not the path, since they require channel plugin code the project otherwise
  avoids entirely;
- a dedicated projection-change event source only if scheduled freshness
  proves inadequate; and
- a restricted read-only, attributed, approved-domain search lane only if
  observed recurring capability gaps justify revisiting ADR 0015; never a
  generic browser fallback; and
- positive-projection matchup-clinching bench logic only if later evidence and
  owner demand justify the edge-case complexity; and
- a live Sleeper or nflverse adapter, paid consolidated provider, or automated
  source shadow-comparison subsystem only after a new decision supported by an
  observed seasonal gap; and
- a bounded national- or team-reporter feed only if a stable, complete-enough,
  zero-cost and policy-compatible delivery source emerges. X API payment or
  public-page scraping is not the planned implementation, raw social feeds do
  not enter ambient context, and any future source must preserve provisional
  claim authority below official facts.

Direct ESPN credential replacement over SSH and an Apple Shortcut that invokes
such a command are documented break-glass possibilities, not roadmap
commitments. A custom Telegram form/operator endpoint, custom iPhone
extension, and automated ESPN login/refresh are intentionally not planned.
Residential proxies, proxy rotation, browser/TLS fingerprint emulation, and
challenge bypass are rejected. A private home egress tunnel is only a
break-glass contingency after a demonstrated cloud-IP false positive, not a
planned feature.

## 3. Context-specific release gates

The mechanics context is released only when:

- canonical modules cover the required domains and every claim has an explicit
  evidence state;
- source, contradiction, observation, unknown, and last-verified records pass
  validation;
- full and core artifacts build deterministically from the same modules;
- the selected full/core mode passes complete-context attention and behavior
  evaluations;
- core mode, if selected, uses only bounded read-only workspace file access;
- no mechanics MCP/search/vector feature or generic web capability is present;
- handbook discrepancies preserve uncertainty and the approved
  minor/material action boundary; and
- the deployed agent cannot mutate the repository baseline.

Strategy delivery is released only when:

- complete common principles, boundaries, and projection rationale are present
  without a retrieval step;
- the invoked skill supplies its complete workflow procedure;
- acquisition modes remain cleanly separated and current configuration selects
  the applicable branch;
- any optional example/exception entry has an explicit owning-skill trigger;
  and
- a small manual exercise demonstrates the applicable hard behavioral
  invariants without automated LLM testing.

A new reference field or calculation is released only when:

- a concrete workflow or always-present orientation need is identified;
- one canonical source and authority rule exists;
- hard exclusion, uncertain status, and source-conflict semantics are explicit;
- freshness, missing, cached, and conflict behavior are defined;
- deterministic relevance and retention rules prevent silent unbounded growth;
- duplicate raw facts are not emitted;
- source text is delimited as untrusted data;
- fixtures and renderer tests pass, and a small representative manual agent
  exercise is reviewed where useful; and
- token/byte cost, omission counts, cache behavior, and attention effects are
  measured.

The current-reference runtime path is released only when:

- outer-turn preparation reads the latest canonical source and inserts one
  lower-trust block at the required location;
- the block is absent from transcript, memory, and compaction;
- internal model continuations reuse the same turn-start snapshot without
  accumulating replacement snapshots;
- explicit semantic reads can observe newer authoritative state during a turn;
- pre-write revalidation remains independent of ambient-context freshness; and
- user, schedule, event, callback, restart, and compaction cases pass against
  the pinned embedded OpenClaw runtime.

The session-context path is released only when:

- the effective selected-route budget is observed rather than inferred from
  the model-native window;
- a provisional 50k reserve, or verified equivalent, compacts after a
  successful turn near 80–85% utilization;
- the default recent token tail, recent turns, tool pairs, and identifiers
  remain verbatim;
- stable system/current-reference material remains outside the summary;
- incoming work queues safely during compaction and timeout recovery is
  documented;
- a representative workflow finishes from the post-compaction baseline
  without planned mid-task compaction; and
- compaction frequency is low enough not to interrupt ordinary conversation.

Rejected context candidates are recorded in
`docs/reference/dynamic-context-rejected.md`. Reopening one requires a new
approved use case, not merely possible usefulness.
