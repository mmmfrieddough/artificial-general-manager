# Product Roadmap

**Status:** Durable delivery plan  
**Last updated:** July 26, 2026
**Related:** `docs/product-spec.md`, `docs/architecture.md`,
`docs/testing-strategy.md`, `docs/context-plan.md`, and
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
  -> reviewed full/core mechanics artifact
  -> applicable installation memory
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
  behavior evaluations. Do not use an arbitrary handbook token threshold.
- Verify the pinned OpenClaw mechanism for stable mechanics inclusion and, if
  core mode is selected, bounded read-only access to installed detailed
  modules.
- Prove that the deployed fantasy agent has no generic web-search/browser
  capability and cannot write repository-controlled content.
- Verify the pinned OpenClaw mechanism that inserts the reference after
  completed history and before the latest trigger while excluding it from
  transcript, memory, and compaction.
- Capture sanitized current-season ESPN evidence for league settings, roster,
  matchup, eligibility, game/lock state, current league-applied pregame
  projections, and recent actual league-scored results.
- Build canonical league, roster-slot, player, game, availability, and
  projection records needed by the slice.
- Render one compact-English reference with stable-to-volatile blocks, source
  health, deterministic filtering, canonical-once output, and untrusted-data
  delimiters.
- Implement typed availability semantics, explicit source authority, and the
  narrow deterministic hard-conflict rules.
- Demonstrate clean startup without local projection history and a simulated
  refresh failure that retains and marks the cached ESPN projection.
- Enforce the projection-authority policy in optimizer behavior and agent
  evaluations.
- Before recommending on a materially uncertain non-hard status, resolve
  `OQ-STRATEGY-01` and implement its wait/contingency/alternative/escalation
  behavior.
- Evaluate current-ESPN/deterministic-legality precedence, safe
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

### Deferred from the first slice

- Fantasy Events and Gateway delivery.
- Recurring schedules and full-state reconciliation.
- Waiver/FAAB and trade writes.
- External official injury, practice, depth, and game-status providers.
- Structured-memory implementation and advanced league-relative calculations.
- Autonomous writes, publication, API fallback, and full recovery drill.
- Detailed tactic-by-tactic conduct policy.

## 2. Delivery sequence

1. **Evidence and contracts**
   - Generate and independently review the mechanics handbook and maintainer
     skill.
   - Resolve `OQ-CONTEXT-01`, the mechanics-context question,
     `OQ-ESPN-01`, `OQ-ESPN-03`, and relevant OpenClaw assumptions.
   - Resolve `OQ-STRATEGY-01` before enabling affected uncertain-availability
     recommendations.
   - Establish sanitized fixtures and capability matrices.
2. **Repository and runtime foundation**
   - Monorepo/package skeleton, CI, NixOS/OpenClaw/Telegram host, two loopback
     MCP services, immutable repository workspace, absent web tools, secrets,
     and write disable.
3. **Mechanics and context foundation**
   - Deterministic full/core build, context-plan measurement, stable inclusion,
     bounded detailed-file access if needed, and behavior evaluations.
4. **Canonical read and reference slice**
   - ESPN reads, canonical models, reference renderer, source health, retained
     core fields, prompt-placement contract, and projection-authority
     evaluations.
5. **Read-only lineup audit**
   - Minimum engine legality/locks/fingerprint/optimizer using only ESPN
     projections.
6. **Controlled lineup write**
   - Conversational approval, stale-state reload, dry-run, one reversible live
     write, and verification.
7. **Events and reconciliation**
   - SQLite checkpoints, thin Gateway events, best-effort retry, bounded
     material event tape, and periodic full-state review.
8. **Scheduled workflows**
   - Versioned schedule reconciliation and main-session lineup/waiver/recap
     jobs.
9. **Waiver and roster workflows**
   - Available-player pool, FAAB/priority state, scarcity, replacement value,
     roster surplus, legal alternatives, and gated add/drop/claim writes.
10. **Trades and keeper workflows**
   - Trade history, bounded packages, negotiation notebook, keeper assets, and
     separately gated trade actions.
11. **League-relative calculations**
    - Weekly fantasy-team score sequence, mean/median/last-three, all-play
      record, past/remaining fantasy-league strength of schedule, playoff
      state, and visible formulas/sample sizes.
12. **Official football-status sources**
    - Approved injury, practice, roster/depth, return-timeline, and official
      game-status sources with identity, authority, licensing, freshness, and
      outage contracts.
13. **Operational autonomy and recovery**
    - Non-empty tested autonomous-write allowlist, backup/restore drill, and
      measured runtime/cost tuning.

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

A new reference field or calculation is released only when:

- a concrete workflow or always-present orientation need is identified;
- one canonical source and authority rule exists;
- hard exclusion, uncertain status, and source-conflict semantics are explicit;
- freshness, missing, cached, and conflict behavior are defined;
- deterministic relevance and retention rules prevent silent unbounded growth;
- duplicate raw facts are not emitted;
- source text is delimited as untrusted data;
- fixtures, renderer tests, and representative agent evaluations pass; and
- token/byte cost, omission counts, cache behavior, and attention effects are
  measured.

Rejected context candidates are recorded in
`docs/reference/dynamic-context-rejected.md`. Reopening one requires a new
approved use case, not merely possible usefulness.
