# Product Roadmap

**Status:** Archived. The GitHub milestones and their tracker issues own
delivery order, and this document is not maintained. It is kept because
decision records cite it; read it when one does. Instructions in the body about
keeping this or another document current no longer apply.

This roadmap orders capabilities against two fixed external dates, and within
each phase by dependency and then by expected edge. It does not imply that
every later capability will be implemented; each release gate still requires
evidence, tests, and current owner priority.

## 1. Fixed dates and ordering rules

| Date | What it gates |
| --- | --- |
| September 4, 2026 | §3 draft capability complete, polish included. |
| September 9, 2026 | NFL season opener. Every §4 capability working. |

September 4 is the draft deadline, and it sits ahead of any draft this
installation will run rather than on the day of one. An installation's own draft
date is its own and is not recorded here; what that date changes is when the
work gets used, never when it is due. Both dates are external. **Scope is the
adjustable quantity**: a phase behind schedule sheds capabilities rather than
its date.

Draft is the only phase with no partial credit. Everything intended for it,
including polish, has to be finished before it happens, because a draft
improvement delivered afterwards has no use for twelve months. Every other
phase degrades gracefully: a capability that lands in week 3 still serves the
rest of the season.

Within §4 and §5, order by expected edge among the capabilities that are
**unblocked**. Several are gated on evidence rather than on preference, and
their position is decided by when that evidence arrives:

- multi-game trade reasoning, on ADR 0033 and `OQ-ESPN-03`;
- recent-result surprise, on `OQ-ESPN-03` — if ESPN overwrites a past period's
  stored projection retrospectively, the block does not ship at all;
- trade-review voting, on the league's configured review mode and then
  `OQ-ESPN-06`;
- the tight post-clear acquisition path, on `OQ-ESPN-05`;
- distribution-dependent strategy, closed until `OQ-ESPN-03` shows ESPN exposes
  a usable range.

Where regular-season and playoff-specific capability compete for the same
position, the regular-season one goes first.

## 2. MVP: a local assistant that reads

An assistant the owner can hold a conversation with, that reads the real league
and answers from it. No projection-backed recommendation, no optimizer, no
write. It runs from a checkout rather than from a host: `openclaw/config/` is
portable under ADR 0042, so this phase needs no server. It still needs what
any installation needs, which `NFR-OPS-011` names: the assembled workspace, the
installation values, and the bot token and model credentials it reads from the
environment.

**The deployed host is its own phase and follows the draft.** Most of this
project's unresolved implementation questions are questions about the pinned
OpenClaw release rather than about fantasy football, and a local run answers
those at the cost of a command instead of a deploy. Ordering the host first
front-loads the substrate's unknowns rather than the product's, and the draft
capability in §3 runs from a checkout either way. What defers with the host:
Ansible provisioning, the host configuration, the deploy and teardown
workflows, the workspace assembly unit, retention sizing, and the ADR 0039
health collector. What stays here is everything the agent needs in order to
answer: the packages, the MCP adapters and the tools they expose, the portable
configuration, the credential path, and the conversation surface.

This is the first vertical slice. Where another document defers a capability
"from the first slice," this phase is the one it means.

```text
authorized Telegram message
  -> pinned OpenClaw main session
  -> OpenAI flagship GPT through embedded OpenClaw and subscription auth
  -> two MVP OpenClaw-owned stdio MCP adapters
  -> if unconfigured, private-chat league ID + ESPN credential initialization
  -> verified one-league installation profile and atomic credential bundle
  -> ESPN Fantasy MCP reads over canonical records
  -> answer in the owner's Telegram conversation
```

### Repository foundation, and the host that follows the draft

- Lay out the repository before implementation starts: the `uv` workspace with
  its virtual root, `just` as the task entry point, the Python toolchain resolved
  from the workspace lockfile and the rest pinned by `pre-commit`, secret
  scanning, relative-link checking,
  and a `README.md` that maps which documents are authoritative and which are
  history. Dependency and
  toolchain updates arrive as unmerged pull requests from Renovate, which covers
  the workspace lockfile, the pinned pre-commit hooks, the OpenClaw release, and
  workflow references in one configuration. A minimum release age keeps a
  freshly published malicious version from being adopted within hours. Moving
  the OpenClaw pin is not a routine merge, so its pull request carries the note
  that dated observations are revalidated first.
  Neither dependency nor toolchain currency becomes a recurring human
  obligation.
- Secret scanning and the `NFR-SEC-020` workflow controls belong here
  regardless of publication, because they protect the owner's league data in a
  private repository too. Workflow linting is the exception on timing: it
  belongs with the deploy and teardown workflows in the phase below, which are
  the first workflows here to hold a secret. **Publication itself is
  owner-timed and unscheduled** (`OQ-PUBLISH-01`); no capability waits on it.
  What moves with it is one ordering advantage: publishing before the first
  real-league capture means fixtures are authored under public discipline,
  while publishing afterwards means reviewing committed history for residual
  identifying content first. `SECURITY.md`, a code of conduct, a pull-request
  template, and any published documentation site travel with publication rather
  than with this phase — per ADR 0002 they are publication artifacts, not
  development ones.
- Monorepo/package skeleton, CI, stateless Ansible provisioning of the Hetzner
  host, manually triggered deploy and teardown workflows and the `NFR-SEC-020`
  workflow linting they make meaningful, the OpenClaw/Telegram
  host, the deployed Python environment installed on it from the workspace
  lockfile (ADR 0053), first-owner admission through the configured Telegram
  allowlist, three independently packageable stdio MCP adapters with only ESPN
  Fantasy MCP and Fantasy Tools MCP enabled initially, single-league mutable
  installation profile, protected atomic ESPN credential bundle, purpose-built
  mixed-permission workspace, custom immutable bootstrap files, writable
  `USER.md` and `MEMORY.md`, pinned bootstrap character caps with a
  no-truncation assertion, absent dated/session/dreaming memory and
  web tools, externally held secrets written to the host at deploy time, write
  disable, the ADR 0039 health collector timer and its external check registered
  from the deploy secret set, and OpenAI flagship GPT through embedded OpenClaw
  with subscription-auth/runtime smoke tests.
- **Within that bullet, the portable agent configuration comes before the
  host** (ADR 0042, `NFR-OPS-011`). Once the packages and adapters above exist,
  `openclaw/config/` is path-independent and runs the same from a local
  checkout as from the deployed host. Most of what this phase asks is discovery
  against the pinned OpenClaw release rather than fantasy football, and every
  answer that would otherwise cost a deploy — the effective catalog, bootstrap
  caps, MCP child behavior, context assembly — becomes answerable in the
  development shell. Sequence accordingly: configuration, then local run, then
  the host. The deployed host is the real installation, so the local path is
  kept small rather than grown; a run concurrent with a deployed one needs its
  own Telegram bot, and sharing one ESPN account between two installations
  coordinates nothing.
- Add the single shared ESPN HTTP policy adapter with the versioned request
  profile, timeouts, conservative per-process budget, shared persistent
  cache/freshness state, cache/ETag handling, expiring per-key refresh
  coordination, server-directed pacing, bounded retry/backoff, cooldown, and
  secret-safe telemetry.

### Host, model, and session

- Pin an OpenClaw release of 2026.2.23 or later and confirm long polling with
  no webhook configuration.
- Verify that the OpenAI model uses embedded OpenClaw with standard reasoning
  effort and subscription-backed auth, and that native Codex is not selected.
- Record the live route's effective context budget separately from the
  model-native window; assume approximately 272k for planning until verified.
- Measure the post-compaction fixed baseline and prove that post-turn
  compaction triggers near the provisional 50k reserve while retaining the
  default recent tail.
- Run a representative conversational read task from that baseline without
  planned compaction and with comfortable remaining headroom.
- Establish how the assembled context is captured (`OQ-CONTEXT-07`) and emit it
  from the deploy as the `NFR-OBS-013` artifact. Everything later that measures
  or inspects context depends on it existing, and a build-side reconstruction
  does not substitute.
- Assert the `docs/testing-strategy.md` §2.5 invariants that apply without a
  current reference: injected size equals raw size for every bootstrap file,
  the total is within the route budget, and no credential appears in it. The
  placement invariants attach in §4 alongside the reference itself.
- Resolve `OQ-ESPN-01`, `OQ-ESPN-03`, and the relevant OpenClaw assumptions.
  Establish written fixtures and capability matrices from those reads. Secret
  scanning gates the first capture of the owner's real league; publication does
  not.

### Workspace, catalog, and identity

- Inspect the effective provider/agent/channel/sandbox catalog and prove that
  only positive-allowlisted semantic tools, bounded memory access, minimal
  runtime necessities, and reviewed project skills are visible. Generic
  web/browser, shell/elevated, repository mutation, self-configuration/extension,
  tool search, subagent, and cron capabilities must be absent rather than merely
  invocation-denied.
- Pre-seed the purpose-built workspace with the project `AGENTS.md` and
  `SOUL.md`, and with the `HEARTBEAT.md` the tick ADR 0047 declared reads;
  disable the starter bootstrap, dated memory, the session-memory hook, and
  dreaming, preferring a supported setting over filesystem denial where one
  exists. Prove that only root `USER.md` and `MEMORY.md` are writable and that
  no repository-controlled path in the workspace can be replaced.
- Pin the bootstrap character caps and assert that injected size equals raw
  size for every bootstrap file, since exceeding a cap truncates the injected
  copy silently while leaving the on-disk file intact.
- Verify that the channel policy refuses group, channel, and unauthorized
  input ahead of the turn, and that private-chat metadata distinguishes a
  forwarded message before a privileged connection tool runs.
- Present the Telegram surface deliberately: bot name, avatar, and
  pre-conversation descriptions; a written underscore command menu carrying
  the user-invocable skills and nothing else; tool-call narration and status drafts
  suppressed; no acknowledgement reactions; link previews off; no response
  prefix; channel error delivery limited to once per cooldown; and a
  provisional typing indicator with its disable setting as the fallback.
- Establish output formatting conventions: brief posture in `SOUL.md` covering
  the supported markup subset, absence of tables, and phone-width monospace
  blocks, with workflow-specific output shape carried by each owning skill.
- MVP may exercise both curated memory layers, but its reads and answers must
  remain correct with those files empty or absent. ADR 0027 adds no
  implementation cost of its own: the directive layer is the built-in `USER.md`
  rather than a schema engine.

### ESPN connection and reads

- Configure and probe both MVP local stdio MCP adapters, including child
  cleanup, tool filters, stdout/stderr discipline, and an initially unconfigured
  ESPN connection. Validate the reusable third-adapter packaging pattern without
  enabling Fantasy Data tools before an approved source exists.
- Exercise the private-chat connection tools: supply a credential pair,
  choose from the leagues it holds a team in, verify the recognized
  league/team, atomically activate mutable installation state, and prove that
  normal reads become healthy without a restart.
- Verify the shared browser-compatible ESPN request profile against the
  current first-party application, including the stable `User-Agent`,
  meaningful ESPN application headers, required-cookie-only behavior, and
  omission of fabricated browser headers.
- Demonstrate exact-request ETag revalidation and `304` reuse, bounded
  concurrency/retry/cooldown behavior, shared persistent cache/freshness state,
  expiring per-key refresh coordination, and a low-volume read smoke test from
  the actual deployed VPS egress IP. Do not probe for a blocking threshold.
- Capture sanitized current-season ESPN evidence for league settings, roster,
  matchup, eligibility, game/lock state, current league-applied pregame
  projections, and recent actual league-scored results.
- Build the canonical league, roster-slot, player, game, and projection records
  those reads produce, including the game and lock state the schedule read
  returns. The typed availability records travel with the semantics that give
  them meaning, in §4, because their other sources arrive with Fantasy Data MCP
  and their identity joins are open under `OQ-DATA-02`.

### Health and operations

- Ship the ADR 0039 health collector with the host: a systemd timer composing a
  status body from systemd, disk, SQLite, and journald facts, pushing to one
  external check with Telegram and email alerts. Prove the ping resumes after a
  reboot inside the grace window, that a simulated degraded condition sends a
  failure ping naming the reason, that the body carries no secret, and that no
  health capability appears in the agent's catalog. The collector reads only what
  exists at MVP time — unit state, disk, credential health, and canonical cache
  freshness — and gains the rest as later phases create it.

### Exit condition

- Run the assistant against the owner's real league read-only and watch what it
  does before any write capability is enabled. Behavior worth attention: missing
  projections, degraded sources, and the conduct boundary in both directions —
  an unenumerated tactic the agent finds questionable must proceed without
  asking, since over-refusal is the failure mode that leaves no trace. A gap
  found here is fixed where behavior is determined, not recorded as a test case
  (ADR 0040). The lineup-specific behaviors are watched for in §4, where the
  lineup path exists.

### Deferred from MVP

- Everything in §3, §4, and §5.
- The `owner_setup` knowledge phase. ESPN connection is in MVP; the manager and
  league-convention pass is not, since every workflow must remain correct with
  both memory files empty.
- Exact intra-turn replacement of the ambient current-reference block. Revisit
  only when a pinned OpenClaw release exposes a supported modifying
  per-model-call context hook or the owner explicitly accepts patch
  maintenance; tool-result snapshot appends are not the fallback.
- A network ESPN request broker or distributed coalescer unless the selected
  SQLite-backed shared cache and refresh lease prove insufficient.
- The agent-path half of ADR 0039 liveness, which has nothing to prove until the
  reconciliation tick exists. Whether it needs a second external check or folds
  into the collector as an overdue-tick failure reason waits on `OQ-OPS-05`.
- Operational alarms beyond the initial `NFR-OBS-011` set. Each addition must
  name the owner action it implies before it is added.

## 3. Draft: complete by September 4

Draft depends on exactly two things MVP does not deliver: an ESPN write path
and derived scheduling. It needs no mechanics handbook, no current fantasy
reference, no optimizer, and no event subsystem, which is what makes it
inexpensive to bring forward. The value board and the availability factors
already exist as standalone tools under `tools/`; this phase ports them into
the product rather than deriving them again.

`draftStrategy.draftList` is the first controlled live write, and a better one
to start with than a lineup change: it is a stored preference list rather than
a roster mutation, it is overwritable, it creates no transaction, and under
`AS-ESPN-04` a role-gated failure surfaces at setup rather than at the draft.
The §4 lineup write then inherits a proven path.

### Write path

- Global write disable and dry-run.
- Exact proposed action and conversational approval, for every write but the
  board. ADR 0051 makes that one autonomous, because the runs that produce it
  have no owner in them and asking is the same as not writing.
- Classified write result, with reconciliation of an unacknowledged one.
- One controlled reversible live action after fixture-backed tests.
- A simulated invalid-credential condition that stops writes, preserves event
  progress where applicable, sends deduplicated browser/iPhone recovery
  instructions, accepts a verified pair atomically, and reports recovery
  without echoing credentials or restarting services.
- Confirm `AS-ESPN-04` from a second non-commissioner ESPN account in a test
  league, ahead of setup rather than at it.

### Board and tier sheet

- Build the league-aware value board from ESPN's league-applied projections
  on the ADR 0036 VORP baseline, with the ADR 0035 availability factors, and
  write it as `draftStrategy.draftList`. Refuse superflex and 2QB rather than
  mis-rank them.
- Deliver the tier sheet: tier boundaries, the owner's own pick numbers, which
  tiers cannot survive to the next pick, and the largest board-versus-ESPN-rank
  disagreements.

### Draft day

- Derive the ADR 0037 draft-day one-shots from live draft settings on every
  run, guard each write with a fresh `inProgress` read, and report a schedule
  that ESPN has deleted.
- Derive and own the draft-day one-shots through the native scheduler, under
  the ADR 0047 ownership contract, from a main-session job. The declared
  reconciliation tick, scheduler inventory/diff, and the full phase-aware
  subtree stay in §4; what draft requires is one-shot derivation and the
  ownership contract.

### After the draft

- Read the completed draft record and produce roster reconciliation, VORP
  baseline calibration against the actual undrafted set, the deviation log, and
  the dual-currency roster ranking. No grade. `FR-READ-007` already
  characterizes the record as a post-completion snapshot: `mDraftDetail` reports
  no picks while a draft is in progress, unfilled slots carry `playerId: -1`,
  and D/ST use negative ids, so a `playerId > 0` filter silently drops every
  defence.
- This is the one part of the phase that executes after the deadline, and it
  must be built before it. The completed record is available exactly once, and
  the baseline calibration it produces informs next preseason.

## 4. Weekly management — working by September 9

Items 1 and 2 are enablers and are ordered by dependency. Everything after
them is ordered by expected edge among the unblocked.

Items 5 through 7 are grouped deliberately: each is worth much less without
the others. An inactive published ninety minutes before kickoff has no value
unless something is scheduled to look for it and something can speak without
being asked first.

1. **Mechanics, strategy, and context foundation**
   - Run the dedicated first-generation research session from
     `docs/espn-mechanics-authoring-brief.md`; review the canonical
     modules, evidence, contradictions, unknowns, generated full/core artifacts,
     maintainer skill, and validation report.
   - Deterministic full/core build, context-plan measurement, stable inclusion,
     bounded detailed-file access if needed, persistent common strategy,
     canonical `STR-*` contract validation, complete lineup-skill delivery,
     post-turn compaction/retained-tail verification, representative
     post-compaction task measurement, and a small manual behavior exercise.
   - Measure the complete assembled context and select full-handbook inclusion
     or core-plus-bounded-file access through attention, latency, cost, caching,
     and manual behavior review. Do not use an arbitrary handbook token
     threshold.
   - Verify the pinned OpenClaw mechanism for stable mechanics inclusion
     (`OQ-CONTEXT-03`) and, if core mode is selected, bounded read-only access
     to installed detailed modules.
   - Put complete common strategy in persistent context and make the complete
     `STR-SKILL-LINEUP` procedure automatically available through
     `audit_lineup`, using `docs/strategy-spec.md` as the authoring source.
2. **Canonical reference slice**
   - Verify the pinned OpenClaw mechanism that inserts the reference after
     completed history and before the latest trigger while excluding it from
     transcript, memory, and compaction (`OQ-CONTEXT-01`).
   - Prove one immutable ambient reference across internal tool/model
     continuations. If decision-relevant source state changes mid-turn, use a
     semantic read; do not append another ambient snapshot.
   - Assert the remaining `docs/testing-strategy.md` §2.5 invariants against
     the `NFR-OBS-013` artifact: every `docs/context-plan.md` §3 component
     present, and the current reference sitting after completed history.
   - On-demand reference preparation, source health, retained core fields, and
     the prompt-placement contract.
   - Render one compact-English reference with stable-to-volatile blocks, source
     health, deterministic filtering, canonical-once output, and untrusted-data
     delimiters.
   - Add the typed availability records, then implement their semantics,
     explicit source authority, and the narrow deterministic hard-conflict
     rules.
   - Demonstrate clean startup without local projection history and a simulated
     refresh failure that retains and marks the cached ESPN projection.
3. **Read-only lineup audit**
   - Minimum engine legality/locks/fingerprint/optimizer using only ESPN
     projections.
   - Enforce the projection-authority policy in optimizer behavior. Include the
     rationale that ESPN already synthesizes many relevant factors and ad hoc
     adjustment risks double-counting.
   - Watch against the real league before the write is enabled: hard
     infeasibility, soft availability with a latest-useful fallback, missing
     projections, FLEX placement, locks, stale approval, and no-action.
4. **Controlled lineup write**
   - Minimum deterministic eligibility, lock, and legal-lineup support.
   - Conversational approval, state reload, dry-run, one reversible live
     write, and verification, over the §3 write path.
5. **Phase-aware scheduled reconciliation**
   - Runtime-derived installation-owned jobs, weekly planning, phase guards,
     scheduler inventory/diff, the single declared six-hourly reconciliation
     tick, and an independent full-state backstop.
   - Resolve `OQ-OPS-05` and complete the agent-path liveness signal, either as
     an overdue-tick failure reason the collector derives or as a second
     external check the tick pings.
6. **Events**
   - The service itself, polling the league and detecting an executed
     transaction, with delivery stubbed until `OQ-TELEGRAM-01` is answered.
     Its polling is what feeds `OQ-ESPN-05` the waiver timestamps, whose
     deadline is the season's first week rather than the milestone's.
   - SQLite checkpoints, thin Gateway events, best-effort retry, bounded
     material event tape, and smallest-workflow routing.
   - The events ADR 0076 lists, as labelled text with one message per poll:
     league activity from the activity feed, the owner's trade lifecycle,
     watched players' ESPN status, NFL.com designations and game-day
     inactives, and credential refusal and recovery.
   - Prove the suppressed-delivery model before enabling monitoring: an
     injection without the delivery flag runs a turn without speaking, the
     messaging tool delivers from within that turn, and an event concluding
     nothing notable produces no Telegram message.
   - Confirm injections name their delivery channel rather than relying on
     the last-channel fallback. Every event is handled the same way, with no
     priority.
7. **External football-status data**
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
   - Add the ESPN general NFL headline block: one call per reference build,
     no retained news state, drop video and premium items, take the top ten
     in returned order without imposing a sort or a relevance filter. Record
     top-ten composition weekly against `OQ-DATA-06`; the offseason sample
     was dominated by evergreen trackers and the in-season yield is the
     thing that decides whether this block survives. Add the player-scoped
     fantasy news endpoint as an on-demand Fantasy Data read rather than
     ambient context.
8. **Waiver and roster workflows**
   - Available-player pool, FAAB/priority state, scarcity, replacement value,
     roster surplus, legal alternatives, and gated add/drop/claim writes.
   - Resolve the waiver order model from league settings and implement both
     `STR-WF-PRIORITY` sub-policies plus the waiver-priority context tool. Both
     branches are fixture-tested. Controlled live verification covers whichever
     branch the configured league exercises, and no second league is set up to
     verify the other.
   - Define positional scarcity and build the positional market survey. This is
     repair rather than expansion: `STR-SKILL-ACQUISITION`, WF-04, and the
     reference alert set already depend on a "scarcity" concept that has no
     contract. The current-period version needs only weekly projections and
     structural facts, so it does not wait on `OQ-ESPN-03`.
   - Wake the agent once when a waiver run processes a claim, raising the
     Events cadence across the nightly processing band so the run is seen
     soon after it completes rather than at a clock time. The timestamp instrumentation `OQ-ESPN-05` needs ships with the
     service in item 6; the season begins before any observation is possible,
     so the initial design must not depend on the answer.
   - Build the ADR 0034 plan artifact store, its Fantasy Tools write path, the
     predicate and precondition evaluation, and the reconciliation-tick expiry
     sweep. This is what makes `STR-WF-PRIORITY`'s deliberate wait realizable;
     without it the strategy assumes a capability that does not exist.
9. **Initial trade workflows**
   - Trade history, bounded redraft packages, bilateral complete-roster
     evaluation, optional weekly trade challenge, and separately gated trade
     actions.
   - Counterparty positional vulnerability from the market survey, the
     trade-leverage acquisition purpose, and its displacement test and
     retirement trigger. Anything reasoning past the current scoring period is
     gated on ADR 0033 and `OQ-ESPN-03`.
   - Establish the configured trade-review mode, and with it whether the
     `docs/conduct-policy.md` veto entries and `FR-WRITE-015` exist at all.
     Under commissioner review or no review the whole subtree is absent rather
     than idle. The vote capability itself is §5 work.
   - Add the outbound-proposal count and the declined-package rule from
     `STR-WF-TRADE`. Both depend on `OQ-ESPN-06`'s retention half; if ESPN does
     not retain declined offers, decide the installation-state counter
     deliberately rather than defaulting into it.

## 5. After the opener

These are ordered by edge among the unblocked like §4, but none of them has to
be working on September 9, and several cannot be until in-season evidence
arrives.

- **League-relative calculations.** Weekly fantasy-team score sequence,
  mean/median/last-three, all-play record, past/remaining fantasy-league
  strength of schedule, playoff state, and visible formulas/sample sizes.
  Recent-result surprise — per-period actual against the in-force projection,
  two-tailed, ownership-tagged, components not composites — is gated on
  `OQ-ESPN-03` establishing that a past period's stored projected value
  preserves the pregame figure; if it is overwritten retrospectively the
  comparison is meaningless and the block does not ship.
- **Passive-question analysis.** Waiver-related state transitions
  (`OQ-ESPN-05`) accumulate from the first week the Events service runs, since
  it polls those surfaces for its own reasons. Projection values
  (`OQ-ESPN-03`) accumulate only as fast as something reads projections, which
  before the reference slice is whenever the owner asks about a player.
  Neither is relied on: each feeds a question whose negative answer closes a
  capability rather than breaking one. Top-ten headline composition
  (`OQ-DATA-06`) cannot record before its block exists in §4 and its window is
  the whole season.
- **Trade-review voting** (`FR-WRITE-015`, `WF-11`). The conduct classification
  is settled by ADR 0038. Where a league vote is the configured review mode,
  resolve `OQ-ESPN-06` and add the third-party pending-trade read, the vote
  write, the review-window one-shot, and the `WF-11` procedure. This is the
  first write aimed at another manager's transaction and the only one publicly
  attributed to the owner, so it is gated separately from the §4 trade writes.
- **Operational autonomy and recovery.** The autonomous-write allowlist beyond
  its first entry, which ADR 0051 committed in §3 because the draft-day runs are
  unattended; a restore drill; and measured runtime/cost tuning including the
  `OQ-MODEL-01` fallback decision. No rebuild cadence is guaranteed, so the
  drill remains a deliberate exercise rather than something normal operation
  satisfies.
- **Advanced league-relative calculations**, including computed manager-behavior
  measures — optimal-lineup shortfall, transaction frequency, claim timing, and
  injured-player resolution speed. These require historical rosters and
  projections that accumulate as the season runs, and are intended to supersede
  subjective manager assessment rather than supplement it.

## 6. Beyond this season

Later roadmap-only features include:

- **live-draft support** — an agent present in the draft room, driving ESPN's
  socket. ADR 0036 splits this from preseason draft preparation, which it
  accepts as a REST-only pre-draft board the owner drafts from manually. What
  the socket buys is now precisely known: control over **positional allocation**,
  because the live queue is consumed in strict order while the stored board is
  not. That is where the measurable draft edge sits. It still requires a
  persistent transport reacting inside a 90-second clock, exclusive ownership of
  the league seat — one session per team, so the owner is signed out of ESPN's
  own clients while it runs — and a supervision surface that does not exist
  (`OQ-DRAFT-C`). It is not an increment on the read layer;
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
- a tighter post-clear acquisition path, held as one entry because its parts
  depend on the same missing evidence from `OQ-ESPN-05`: narrowing the polling
  burst to the league's observed processing band, and a deterministic staged
  executor that resolves an approved plan's predicate and holds a prepared
  write so that execution carries no reasoning. Both are worth building only if
  processing exposes a detectable start, which converts a blind race into a
  warm-up window; without one, the dominant term is when to begin looking and
  neither part improves it. Neither is a prerequisite for the capability, whose
  stated advantage is presence rather than speed, and neither is a reason to
  enter a reaction-time contest against purpose-built automation; and
- a restricted read-only, attributed, approved-domain search lane only if
  recurring capability gaps the owner has noticed justify revisiting ADR 0015,
  since no gap-tracking artifact exists; never a generic browser fallback; and
- distribution-dependent strategy, held as one entry because these stand or
  fall together on a single missing input: variance-aware lineup leverage
  (favoring higher-variance starters when a heavy underdog and lower-variance
  when favored), correlation-aware roster construction beyond bye coverage, and
  optimizing championship probability directly rather than through weekly
  points as a proxy. Each is well supported in the wider fantasy and daily
  fantasy literature, and each requires a defensible player-outcome
  distribution. ESPN supplies a point estimate whose statistical meaning
  `FR-REASON-011` declines to assume, and manufacturing the distribution is a
  competing forecast under ADR 0011. The unlock condition is evidence from
  `OQ-ESPN-03` that ESPN exposes a usable range; absent that, all three stay
  closed. Reopening one individually is not a reason to reopen the others;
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

## 7. Context-specific release gates

The mechanics context is released only when:

- canonical modules cover the required domains and every claim has an explicit
  evidence state;
- full and core artifacts build deterministically from the same modules;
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
  the applicable branch; and
- any optional example/exception entry has an explicit owning-skill trigger.

A new reference field or calculation is released only when:

- a concrete workflow or always-present orientation need is identified;
- one canonical source and authority rule exists;
- hard exclusion, uncertain status, and source-conflict semantics are explicit;
- freshness, missing, cached, and conflict behavior are defined;
- deterministic relevance and retention rules prevent silent unbounded growth;
- duplicate raw facts are not emitted;
- source text is delimited as untrusted data;
- renderer tests pass for the deterministic output; and
- token/byte cost and omission counts are measured.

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

Rejected context candidates are recorded in `docs/context-plan.md` §5.
Reopening one requires a new approved use case, not merely possible
usefulness, under the gate in §6 of that document.
