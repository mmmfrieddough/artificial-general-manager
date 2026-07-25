# Product Roadmap

**Status:** Durable delivery plan  
**Last updated:** July 25, 2026  
**Related:** `docs/product-spec.md`, `docs/architecture.md`,
`docs/testing-strategy.md`, and `docs/open-questions.md`

This roadmap orders capabilities by dependency. It does not imply that every
later capability will be implemented; each release gate still requires
evidence, tests, and current owner priority.

## 1. First vertical slice

The first useful slice is one deployed, projection-backed lineup audit and one
controlled reversible lineup write:

```text
authorized Telegram message
  -> pinned OpenClaw main session
  -> replaceable current fantasy reference
  -> ESPN Fantasy MCP reads
  -> minimum Fantasy Tools legality/lock/fingerprint/optimizer
  -> recommendation scored only by ESPN's league-applied projections
  -> conversational approval
  -> current-state reload and validated semantic lineup write
  -> verification read and Telegram result
```

### Required before the recommendation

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
- Full retained context inventory, structured league notebook, and advanced
  league-relative calculations.
- Autonomous writes, publication, API fallback, and full recovery drill.

## 2. Delivery sequence

1. **Evidence and contracts**
   - Resolve `OQ-CONTEXT-01`, `OQ-ESPN-01`, `OQ-ESPN-03`, and relevant
     OpenClaw assumptions.
   - Resolve `OQ-STRATEGY-01` before enabling affected uncertain-availability
     recommendations.
   - Establish sanitized fixtures and capability matrices.
2. **Repository and runtime foundation**
   - Monorepo/package skeleton, CI, NixOS/OpenClaw/Telegram host, two loopback
     MCP services, secrets, and write disable.
3. **Canonical read and reference slice**
   - ESPN reads, canonical models, reference renderer, source health, retained
     core fields, prompt-placement contract, and projection-authority
     evaluations.
4. **Read-only lineup audit**
   - Minimum engine legality/locks/fingerprint/optimizer using only ESPN
     projections.
5. **Controlled lineup write**
   - Conversational approval, stale-state reload, dry-run, one reversible live
     write, and verification.
6. **Events and reconciliation**
   - SQLite checkpoints, thin Gateway events, best-effort retry, bounded
     material event tape, and periodic full-state review.
7. **Scheduled workflows**
   - Versioned schedule reconciliation and main-session lineup/waiver/recap
     jobs.
8. **Waiver and roster workflows**
   - Available-player pool, FAAB/priority state, scarcity, replacement value,
     roster surplus, legal alternatives, and gated add/drop/claim writes.
9. **Trades and keeper workflows**
   - Trade history, bounded packages, negotiation notebook, keeper assets, and
     separately gated trade actions.
10. **League-relative calculations**
    - Weekly fantasy-team score sequence, mean/median/last-three, all-play
      record, past/remaining fantasy-league strength of schedule, playoff
      state, and visible formulas/sample sizes.
11. **Official football-status sources**
    - Approved injury, practice, roster/depth, return-timeline, and official
      game-status sources with identity, authority, licensing, freshness, and
      outage contracts.
12. **Operational autonomy and recovery**
    - Non-empty tested autonomous-write allowlist, backup/restore drill, and
      measured runtime/cost tuning.

## 3. Context-specific release gates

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
