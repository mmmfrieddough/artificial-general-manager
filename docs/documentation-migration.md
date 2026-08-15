# Documentation Migration and Traceability Summary

**Status:** Migration record  
**Last updated:** July 22, 2026
**Current-design amendment:** July 29, 2026 — the MCP transport/topology,
credential handling, shared source state, reference assembly, ESPN HTTP policy,
and external football-status source assumptions recorded at migration time were
superseded or refined by ADRs 0021–0026.

## 1. Source note

The requested source path `docs/reference/original-design.md` did not exist at migration time. The available historical source was `docs/original-design.md`, which was used together with `docs/design-audit.md`. No historical file was moved, deleted, or rewritten.

The durable source-of-truth documents are now:

- `docs/product-spec.md` for product intent, requirements, non-goals, and acceptance;
- `docs/architecture.md` for current system structure and constraints;
- `docs/conduct-policy.md` for the authoritative conduct classification;
- `docs/testing-strategy.md` for verification and release gates;
- `docs/adr/` for accepted significant decisions and rationale;
- `docs/open-questions.md` for unresolved questions and assumptions only.

The original design and audit remain historical context. When durable documents conflict with the original, the durable documents and later accepted ADRs take precedence.

## 2. Section-level traceability

| Original design section | Durable destination | Notes |
|---|---|---|
| Header, status, purpose | This migration record | Preserved as historical context; the original is no longer the normative implementation handoff. |
| §1 Executive Summary | Product spec §§1–2; Architecture §§1–2; ADRs 0001, 0003, 0006 | Product vision, component model, deployment, and simple event reliability separated. |
| §2 Decisions at a Glance | ADRs 0001–0010; Architecture §§3–13; Open Questions | Accepted decisions became ADRs; unresolved choices remain questions. |
| §3 Product Goals | Product spec §§2–6 | Core capabilities, reasoning quality, and accepted autonomy posture now have stable requirement IDs. |
| §4 Non-Goals and Rejected Approaches | Product spec §7; alternatives sections of ADRs | Every rejected approach is retained either globally or with its decision rationale. |
| §5 System Architecture | Architecture §§2–5; ADRs 0001, 0005, 0006 | Components, processes, and agent/event flows separated from product requirements. |
| §6 Repository and Package Layout | Architecture §4; ADRs 0002 and 0005 | Top-level package intent and independent packageability retained; illustrative module filenames consolidated. |
| §7 Infrastructure and Deployment | Architecture §§8–9; Product spec NFR-OPS; ADR 0003; Open Questions deployment/recovery items | OpenTofu/NixOS ownership, sizing, secrets, rebuild, and backup intent retained. |
| §8 OpenClaw Runtime | Architecture §§3.1, 5, 7; Product spec conversation/reasoning requirements; ADRs 0001 and 0010; OpenClaw questions/assumptions | Version-sensitive claims are assumptions pending repository evidence. |
| §9 ESPN Integration | Product spec read/write requirements; Architecture §§3.2, 5.2, 7.1; Testing §§2–5; ADRs 0004 and 0023; ESPN questions | Tool surfaces, auth, activity sources, wire capture, state refresh, conservative browser-compatible HTTP policy, and `espn-api` posture retained. |
| §10 MCP Design | Architecture §§3.3, 3.5, 3.13, 4; ADR 0024; Testing contract/integration sections | Three agent-facing domains retained as separate stdio subprocesses; only released capabilities are enabled. Loopback Streamable HTTP is superseded. Optional resources remain nonblocking and are not event delivery. |
| §11 Deterministic Fantasy Engine | Product spec §5.4; Architecture §§3.4, 6.4; Testing §2.2 | All named calculation responsibilities and planned tool categories retained without freezing illustrative output JSON. |
| §12 Skills and Prompt Architecture | `docs/strategy-spec.md`; Product spec §§4, 5.5; Architecture §§3.7, 3.10; Testing §2.5 | Canonical principles, policies, procedure contracts, artifact destinations, phase workflow, and automatic persistent-context/skill delivery supersede the earlier four-file strategy sketch. |
| §13 Event and Trigger System | Product spec §5.7; Architecture §§3.6, 5.3, 11; Testing event sections; ADR 0006; event questions | Sources, thin events, diff/cursor behavior, Gateway delivery, best-effort checkpointing, and deferred outbox/debounce retained. |
| §14 OpenClaw Cron | Product spec §5.8; Architecture §5.5; Testing §4.3; ADR 0016; schedule questions | OpenClaw ownership, main/isolated preference, runtime-derived phase-aware jobs, non-exhaustive purpose catalog, agent-created follow-ups, and infrastructure-timer split retained; ADR 0016 supersedes the original manifest design. |
| §15 Conversation, Notifications, Approvals | Product spec conversation/autonomy/event requirements; Architecture §§5.1–5.2, 8.4; Testing manual agent exercises; ADRs 0001 and 0008 | Later clarification accepting agent judgment and requiring a non-empty operational allowlist supersedes the original “if any” posture. |
| §16 Persistence and Memory | Architecture §6; Product spec NFR-MNT/NFR-OPS; ADR 0007; state questions | Git, OpenClaw mutable state, SQLite, backup ownership, and no-Postgres decision retained. |
| §17 Security Model | Product spec §6.2; Architecture §8; Testing security/static/infrastructure checks; ADRs 0004, 0008, 0024 | Credential contradiction resolved: ESPN MCP, Events, and reference preparation receive narrowly scoped ESPN access where needed; unrelated services do not. |
| §18 Testing Strategy | `docs/testing-strategy.md` throughout | Unit areas, fixture set, integration cases, and live-write rollout expanded and made authoritative. |
| §19 Observability and Operations | Product spec §6.6; Architecture §§10–11; Testing infrastructure and agent verification | Required structured fields/prohibited secrets/operator visibility retained; enterprise SLOs not invented. |
| §20 Implementation Phases | Architecture §13; Testing §5; Product acceptance gates | All deliverables retained, but fixed ordering is superseded by the user-approved dependency-corrected sequence. |
| §21 First Useful Release Acceptance | Product spec §8; Testing §§4–5 | Rewritten as measurable, risk-proportionate outcomes and capability gates. |
| §22 Risks and Mitigations | Product/architecture constraints; failure table; testing layers; open assumptions | Risks were consolidated beside their controlling requirements, architecture behavior, tests, or unresolved question. |
| §23 Open Decisions | `docs/open-questions.md` | All ten original choices retained unless later clarification resolved part of them. Blocking scope is explicit. |
| §24 Implementing Agent Instructions | Testing §7; Architecture §§4, 7, 13; Product release gates | Verify-before-pin, reads-before-writes, fixtures, loopback/secrets, no premature outbox/debounce, and vertical-slice intent retained. |
| Appendix A: MCP config | Architecture §§3.3, 3.5, 12; OpenClaw question; Testing contract tests | Ports/transport/tool-filter intent retained. Exact illustrative schema is not normative until verified. |
| Appendix B: service roles | Architecture §§3–4, 8–9; ADRs 0003 and 0005; operations questions | Four services, state, ports, secret needs, and restart intent retained. Unix-user split remains open. |
| Appendix C: event schema | Architecture §6.3; ADR 0007; Testing event/SQLite coverage | Logical snapshots/cursors/health model retained; exact SQL/table naming is implementation detail. No outbox retained. |
| Appendix D: lineup tool contract | Product write requirements; Architecture §5.2; Testing write gates | Semantic action, scoring period/fingerprint concept, and wire isolation retained; example JSON is illustrative. |
| References | Historical original; Open Questions assumptions; future `docs/research/` evidence | URLs were not duplicated as timeless proof. Relied-upon claims require version/date/method evidence. |
| End State | Product goals; Architecture §§1–3 | Responsibility summary retained across authoritative component descriptions. |

## 3. Clarification traceability

| Audit clarification | Durable destination |
|---|---|
| Agent judgment is the primary approval mechanism; risk accepted | Product spec §5.6; Architecture §§5.2, 8.4; ADR 0008; Testing manual agent exercises |
| Optional classifier/runtime approval only as secondary defense | Product spec FR-AUTO-010; ADR 0008. Closed July 31, 2026 by ADR 0032: no runtime approval gate exists for MCP tool calls, and a custom classifier is redundant against typed bounded write schemas. |
| Gateway delivery is best effort, not enterprise/lossless | Product spec §5.7; Architecture §§5.3, 11; ADR 0006; Testing event contract/E2E |
| ESPN MCP, Events, and reference preparation need narrowly scoped ESPN credentials when they call the shared library | Product spec NFR-SEC-004; Architecture §§3.2–3.8, 8.3; ADRs 0022 and 0024 |
| Implementation phase order may change | Architecture §13; Testing §5 |
| Domain semantics discovered progressively | Product spec §§5.2–5.4, 9; Architecture §§6.4, 7.1; Testing contracts/fixtures; ESPN open questions |
| Previously verified facts need evidence records | Product spec §9; Architecture §7.5; Open Questions assumptions |
| MCP is only agent-facing; Events and reference preparation import shared source libraries | Architecture §§3.2–3.8, 4.1; ADR 0024 |
| Three MCP domains remain separate; only released capabilities are enabled | Architecture §§3.3, 3.5, 3.13, 4.2; ADR 0024 |
| Current reference renders on demand over shared state rather than through continuous file updates | Product spec FR-CONTEXT-018–019; Architecture §§3.8, 5.2; ADR 0024 |
| Eligible ESPN reads share persistent freshness/cache state and refresh coordination | Product spec NFR-PERF-007; Architecture §§3.2, 6.3; ADRs 0023–0024 |
| Operational autonomous allowlist is non-empty and committed | Product spec FR-AUTO-002–014; Architecture §§3.7, 5.2; ADR 0008; OQ-AUTO-01 |
| Periodic comprehensive reviews reconcile rare missed incremental events | Product spec FR-EVENT-015–016; Architecture §5.5 and failure table; Testing scheduled E2E; ADRs 0006 and 0009 |
| Cloud provider candidates narrowed to AWS or Azure | Architecture deployment model; ADR 0003 consequences; OQ-DEPLOY-01 |

## 4. Information omitted, consolidated, or superseded

### 4.1 Meaningful requirements and decisions

No meaningful product requirement, accepted decision, rejected approach, workflow, test expectation, risk, or open decision was intentionally omitted.

### 4.2 Consolidated material

The following was consolidated rather than copied verbatim:

- Repeated statements about the one main session, loopback services, current-state refresh, credentials, and semantic tools now have one authoritative home and are referenced elsewhere.
- The detailed illustrative repository tree was reduced to durable top-level package/process boundaries. Individual proposed module filenames remain available in the historical design and are ordinary implementation details.
- Planned MCP tool names are retained in the product spec, while example payload/output JSON is represented as contract intent rather than frozen schema.
- `activity_cursors` and `pending_transaction_cursors` are consolidated into the logical `source_cursors` concept; final SQL naming is intentionally not decided.
- The original risk table was distributed to requirements, failure handling, tests, assumptions, and ADR consequences so mitigations sit beside the behavior that implements them.
- The audit's resolved or accepted-risk findings were not copied into `open-questions.md`; only genuinely unresolved questions remain there.
- The audit's extensive enterprise-grade suggestions were reduced to controls proportionate to a personal game project. Stronger mechanisms remain reconsideration options, not hidden requirements.

### 4.3 Superseded statements

- “ESPN credentials must only be readable by the ESPN MCP service” is
  superseded: ESPN MCP, Fantasy Events, and reference preparation may receive
  narrowly scoped access when each calls the shared library.
- The accepted two-MCP target is superseded by three distinct agent-facing
  domains. The first slice still enables only ESPN Fantasy MCP and Fantasy
  Tools MCP; Fantasy Data MCP appears with the NFL.com weekly-report/current
  game-day-inactive capabilities selected by ADRs 0025–0026.
- Per-process ESPN caches without cross-process coordination are superseded by
  shared persistent cache/freshness state and a short expiring refresh lease.
- “The initial autonomous allowlist is probably none” is superseded: testing may disable writes, but operational mode intends a non-empty committed allowlist.
- The historical phase numbering is no longer an architectural constraint. Deliverables remain, but deterministic lineup legality/locks/fingerprints precede production lineup writes.
- Gateway idempotency no longer implies a guaranteed delivery promise. Delivery is explicitly best effort.
- Candidate model names are historical examples, not permanent requirements; the exact current model remains open.

### 4.4 Historical evidence and examples

- Original external references remain in the historical design and were not duplicated as permanent proof.
- Exact OpenClaw JSON5, systemd role examples, SQL, event text, and lineup tool JSON were not copied verbatim. Their meaningful constraints are preserved, and exact schemas must be verified/implemented before becoming authoritative.
- The original source path discrepancy was not “fixed” by moving files.

## 5. Smallest useful end-to-end vertical slice

### Recommendation

Build one deployed conversational lineup-audit path:

```text
Owner's authorized Telegram chat
  -> pinned OpenClaw main session
  -> replaceable current fantasy reference outside transcript memory
  -> ESPN Fantasy MCP read tools
  -> shared espn-fantasy library
  -> owner's live league settings/roster/matchup
  -> minimum Fantasy Tools MCP legality/lock/fingerprint/lineup analysis
  -> exact lineup recommendation using only ESPN's league-applied projection
  -> owner's conversational approval
  -> ESPN lineup write with state reload and dry-run/validation
  -> one controlled reversible live write
  -> verification read and Telegram result
```

### Included

- monorepo/package skeleton needed by this path;
- one reproducible NixOS/OpenClaw/Telegram deployment;
- protected ESPN credentials supplied only to ESPN MCP and narrowly scoped
  reference preparation for this slice (Events is not yet running);
- ESPN auth health, settings, roster, matchup, and player/lineup reads required by the audit;
- verified OpenClaw prompt insertion/replacement/memory-exclusion behavior and
  a canonical reference renderer for the slice;
- ESPN's current league-applied pregame projections, recent actuals, source
  health, clean-start behavior, and marked cached-value fallback;
- a minimum deterministic engine for eligibility, locks, fingerprinting, legal lineup validation, and a bounded recommendation/optimizer;
- separate ESPN and Fantasy Tools MCP processes;
- `audit-lineup` skill and minimum policy/preferences;
- global write-disable, dry-run, conversational approval, stale-state conflict, write classification, verification read, and secret-safe structured logs;
- fixture-backed tests followed by one approved reversible live action.

### Deferred from this slice

- Fantasy Events and Gateway delivery;
- recurring schedules;
- waiver/FAAB and trade writes;
- full trade/waiver analysis;
- external official injury, practice, depth, and game-status sources beyond
  whatever ESPN evidence is explicitly documented;
- publication/extraction;
- API-key fallback;
- autonomous writes during integration;
- elaborate backup restore, alerting, outbox, debounce, and strict event correlation.

### Why this is the smallest useful slice

It proves the full human-to-agent-to-two-first-slice-MCP-to-ESPN round trip and
the highest-value safety boundary without requiring every management feature,
Fantasy Data MCP, or the event subsystem. It produces immediate personal
utility, exercises the intended package/process separation, and creates the
foundation for external data, events, schedules, and additional transaction
types without pretending that unsupported behavior is already known.
