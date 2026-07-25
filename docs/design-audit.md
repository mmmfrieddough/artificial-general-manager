# Design Audit and Documentation Decomposition

**Audited document:** `docs/original-design.md`  
**Audit date:** July 22, 2026  
**Implementation status:** No implementation was performed as part of this audit.  
**Interpretation rule:** This document records ambiguities and conflicts; it does not silently decide them. `original-design.md` remains the historical design-session record until the proposed durable documents are created and approved.

## 1. Executive assessment

The original design has a coherent product direction: a personal, Telegram-first ESPN fantasy manager hosted by OpenClaw, with semantic ESPN tools, deterministic calculation tools, event-driven notifications, declarative infrastructure, and conservative write autonomy. It also makes several useful negative decisions that should survive any rewrite, especially avoiding a custom agent loop, raw ESPN request tools, public MCP endpoints, premature multi-platform abstraction, Postgres, Kubernetes, an outbox, and debounce logic.

It is not yet an implementation-ready specification despite describing itself as an “agreed design and implementation handoff.” The largest blockers are:

1. The conversational approval model is not sufficiently defined for destructive or irreversible writes in a session that can be changed by user messages, scheduled prompts, and steered events.
2. Event acknowledgement, idempotency, ordering, cursor advancement, and snapshot replacement depend on Gateway guarantees that are asserted but not specified or tested.
3. Service ownership and credential isolation conflict: ESPN credentials are said to be readable only by the ESPN MCP service, while the event service is also expected to poll ESPN directly with ESPN credentials.
4. The implementation phases are not dependency-safe. Read-only skills require an optimizer before the engine exists, and live lineup writes precede the deterministic legality/lock engine intended to validate them.
5. Core domain semantics—league identity, scoring period, lineup locks, transaction lifecycle, roster fingerprints, projections, materiality, and legal moves—lack authoritative contracts and acceptance examples.
6. Several architecture choices are recorded as decisions even though they rely on current product or undocumented API behavior that must first be verified.
7. The first useful release acceptance criteria are broad but not measurable enough to establish safety, recovery, or behavioral correctness.

The recommended next documentation step is to convert the design-session narrative into a small set of source-of-truth documents: product requirements, architecture, domain contracts, safety policy, event-delivery semantics, operations/security, verification strategy, phased delivery plan, ADRs, and an explicit decision/assumption register. The historical document should then be marked superseded, not deleted.

### 1.1 Clarification log — round 1

**Recorded:** July 22, 2026

This section records the owner's clarifications after the initial audit. These are design inputs, not inferred resolutions. Where a finding is closed or narrowed, the disposition is stated explicitly.

#### Approval model and accepted risk

The owner explicitly accepts the modest risk of relying primarily on the agent's judgment to recognize and obey approval requirements. This is a personal game project; an erroneous action may have an outward-facing and irreversible effect inside the league, but it is not expected to cause material real-world harm. The initial design therefore does **not** require a proposal database, cryptographic approval token, or deterministic approval state machine.

The intended baseline remains:

- The agent may read, analyze, and notify without approval.
- The agent must ask for the owner's explicit approval for the write categories identified in the autonomy policy.
- The agent uses the current conversational context to determine whether the owner approved the specific action it proposed.
- The agent asks again when it judges the response or target action to be ambiguous.
- A separate approval classifier or OpenClaw runtime approval feature should be investigated as an additional defense if OpenClaw supports it, but it is not assumed to be the primary approval mechanism.

The remaining definition needed is intentionally small and operational rather than a new approval subsystem:

1. Identify which write categories require approval and which, if any, are autonomous.
2. Ensure the proposal states the concrete action in user-understandable terms: players, lineup slots or transaction, and FAAB amount where applicable.
3. Define the conservative response to a materially changed ESPN state after approval: re-evaluate and ask again when the approved action is no longer substantially the same.
4. Restrict approval to the owner's authorized Telegram identity/chat.
5. Record the recommendation, approval message, attempted tool action, and result in ordinary audit logs where practical.
6. Keep a simple global write-disable mechanism for testing or unexpected behavior.

No formal expiry period, exhaustive approval-language grammar, or immutable action-binding object is required initially. Those may be added only if real use shows the conversational approach is unreliable.

**Finding disposition:** CON-02, UND-13 through UND-19, DEC-01, ASM-04, ACC-09, and much of the approval-related cross-cutting guidance are **narrowed by accepted risk**, not erased. The minimum six behaviors above replace the stronger implication that a deterministic approval mechanism is required before implementation. The separate-classifier question remains an implementation research item.

#### Gateway reliability and event delivery

The intended reliability target is **best effort with simple durability**, not lossless delivery. Occasional duplicate, delayed, collapsed, or missed notifications in tiny edge cases are acceptable. The system should be robust against ordinary transient failures without adding infrastructure whose complexity is disproportionate to a toy project.

The minimum Gateway facts needed before implementing send-before-save are:

1. Whether `chat.send` acknowledges that the Gateway accepted the request, rather than that Telegram delivery or model processing completed.
2. Whether a caller-provided idempotency key is supported, what duplicate calls return, and whether deduplication survives a normal Gateway restart.
3. Which error classes are safe to retry and whether request timeouts can have an unknown accepted/not-accepted result.
4. Whether the target session and `queueMode: "steer"` fields work as assumed in the pinned release.

These are compatibility facts needed to implement the proposed simple algorithm, not demands for strong distributed-systems guarantees. If the Gateway does not provide durable deduplication, the acceptable fallback is bounded retry with possible duplicate notifications. If acknowledgement only means request acceptance, source advancement may still occur at acknowledgement; later model or Telegram failure is an accepted best-effort gap.

The initial design may explicitly tolerate:

- a duplicate notification after a crash or ambiguous timeout;
- intermediate snapshot transitions being collapsed during an outage;
- a notification accepted by OpenClaw but not ultimately processed or delivered;
- loss caused by rare corruption or simultaneous failures outside the normal retry path.

It should still avoid easy failure modes: unchanged polls should be quiet, ordinary connection failures should retry, authentication failure should be visible when notification is possible, and a permanently malformed event should not block the watcher forever. A transactional outbox, strict cross-source ordering, delivery receipts, and elaborate poison-event infrastructure remain deferred unless experience demonstrates a need.

**Finding disposition:** CON-05 and CON-06, UND-22 through UND-27, DEC-02, DEC-10, ASM-02, ASM-03, ASM-20, ACC-16, and related cross-cutting findings are **re-scoped to best effort**. Verification of the four minimum Gateway facts remains required. Exactly-once or guaranteed Telegram delivery is not a requirement.

#### ESPN credential topology

Both `espn-fantasy-mcp` and `fantasy-events` need ESPN credentials if the event service polls ESPN directly as currently designed. The earlier statement that credentials are readable only by the ESPN MCP service is superseded.

The revised requirement is:

- ESPN credentials may be provisioned to both the ESPN MCP service and the event service.
- Each service receives them through secret files or environment configuration unavailable to the model and unrelated service users.
- Credentials must still be redacted from logs, fixtures, prompts, and tool results.
- Sharing one underlying encrypted secret definition or credential file is acceptable if filesystem group/ACL permissions are deliberate and no unrelated service can read it.
- The option for `fantasy-events` to call the ESPN MCP instead remains an architectural alternative, not a security requirement.

**Finding disposition:** CON-01 and DEC-03 are **resolved** by this clarification. DEC-05 remains open because direct library access versus MCP access still affects coupling, but it no longer blocks the credential policy.

#### Implementation sequence

The phase order in `original-design.md` is provisional and may be reordered when dependency problems are discovered. The design intent and deliverables must be preserved, but the numerical phase order is not itself a fixed decision.

The dependency-corrected framing in §13 of this audit is therefore the preferred basis for the future roadmap. In particular, a minimum deterministic legality/lock/fingerprint slice should precede production lineup writes, and a skill must not require an optimizer before that tool exists. A temporary read-only skill may omit optimization if clearly documented, but it must not claim deterministic optimizer support.

**Finding disposition:** CON-03 and CON-04 are **accepted for correction in the future roadmap**. No implementation phase was changed in `original-design.md`; the preservation ledger continues to treat it as historical.

#### Core domain semantics and implementation-time discovery

Detailed ESPN domain semantics may be discovered during implementation through endpoint research, sanitized fixtures, and controlled experimentation. They do not all need to be settled before repository scaffolding or read-only exploration.

The minimum rule is progressive definition:

- Before a read capability is declared complete, document the fields and states it actually supports and add representative fixtures/tests.
- Before a write capability is enabled, define and test the legality, lock, stale-state, success, failure, and ambiguous-result behavior relevant to that specific write.
- Unknown league configurations remain explicitly unsupported or experimental; they are not silently generalized from the owner's league.
- Research findings should update the domain contracts and ESPN capability matrix as part of the same change that implements the behavior.

This keeps discovery close to implementation without allowing production writes to precede an understood contract.

**Finding disposition:** UND-01 through UND-11 and much of ACC-01 through ACC-05 are **deferred progressively**, not required as a complete up-front specification. The supported slice must be documented before its release gate opens.

#### Evidence for previously verified assumptions

Claims already verified during design should be represented by a lightweight evidence record instead of repeated uncited assertions in normative architecture documents. For each time-sensitive or undocumented claim, record:

```text
Claim ID: CLM-...
Claim: The precise behavior being relied on
Status: verified | partially verified | unverified | stale
Product/component: OpenClaw, MCP, ESPN, nix-openclaw, model provider, etc.
Version/commit/season: What was actually checked
Verified on: Date
Method: Official documentation, source inspection, or controlled experiment
Evidence: Link, command/test name, sanitized capture, or concise observation
Limits: What the evidence does not establish
Revalidation trigger: Dependency upgrade, new ESPN season, failing contract test, etc.
Related decisions/requirements: IDs
```

Store product-level investigations under `docs/research/` and executable checks with the relevant integration/contract tests. Architecture documents should link to the claim ID and state the relied-upon behavior without embedding volatile research history. Evidence not yet transferred into the repository should be marked **previously verified; evidence pending**, not **unverified** and not fully **verified**.

**Finding disposition:** The assumptions in §6 remain in the register until evidence is attached. Their status may be changed to “previously verified; evidence pending” immediately, then to “verified” when the record is added.

#### Acceptance-criteria refinement

Acceptance criteria should be risk-proportionate and divided into three levels:

1. **First useful release outcomes:** a short user-visible definition of usefulness.
2. **Capability release gates:** focused criteria that must pass before each read, lineup write, transaction write, event source, or autonomous action is enabled.
3. **Operational smoke checks:** simple checks for reboot, backup, credentials, polling, and notification paths; these are not enterprise SLOs.

The revised first useful release should be phrased measurably:

- From the owner's authorized Telegram chat, the assistant answers fixture-backed and live questions about league settings, the owner's roster, all rosters, the current matchup, free agents, recent activity, and visible trades for the supported league.
- `/audit-lineup` reads fresh ESPN state, identifies the scoring period, produces a coherent recommendation, and distinguishes tool-derived facts/projections from model judgment.
- When a lineup change is recommended, the assistant describes the exact player/slot change and does not call the lineup-write tool until the owner gives a response it judges to be explicit approval.
- Immediately before the write, the system reloads relevant state; if locks, roster membership, or the intended move changed materially, it does not blindly apply the old recommendation.
- One reversible lineup change succeeds in a controlled live test and a verification read shows the intended lineup. A rejected or invalid move returns a clear failure without claiming success.
- A fixture-based or real league change produces at most one normal notification under ordinary retry-free operation; an unchanged poll produces none.
- When Gateway is temporarily unavailable, the watcher retains its prior source checkpoint and retries later. Duplicate or collapsed notifications in crash/timeout edge cases are acceptable.
- ESPN secrets do not appear in model-visible tool output, committed fixtures, or normal logs in an automated redaction test.
- After a normal host reboot, OpenClaw and required fantasy services return to a usable state without manual process startup.
- A documented backup can be created and inspected; a full restore drill may be a later operational gate rather than a first-release blocker.

Criteria that should move out of the first useful release and into later capability gates include full waiver/FAAB correctness, full trade lifecycle behavior, external news/projection sources, strict disaster recovery, long-term autonomy, and exhaustive supported-league variants.

**Finding disposition:** ACC-01 through ACC-24 remain useful as a completeness backlog, but they should not all be interpreted as first-release blockers. The ten criteria above are the proposed risk-proportionate replacement for §21 when the durable acceptance document is created.

### 1.2 Clarification log — round 2

**Recorded:** July 22, 2026

#### MCP is an agent-facing boundary

MCP is intended for communication between the OpenClaw agent and callable tool services. It is not the default internal service-to-service protocol.

The event service will access ESPN by importing and using the shared `espn-fantasy` library directly. It will not call the ESPN MCP service. This produces the intended dependency direction:

```text
espn-fantasy-mcp ──imports──> espn-fantasy
fantasy-events  ───imports──> espn-fantasy

fantasy-tools-mcp ─imports──> fantasy-engine

OpenClaw agent ──────MCP────> espn-fantasy-mcp
OpenClaw agent ──────MCP────> fantasy-tools-mcp
```

Consequences:

- The shared ESPN library owns ESPN authentication, HTTP behavior, response parsing, normalized ESPN models, rate limiting/retries, and upstream error normalization used by both callers.
- Both `espn-fantasy-mcp` and `fantasy-events` may receive ESPN credentials because both execute the shared library in separate processes.
- The MCP adapter owns agent-facing semantic tool schemas, tool descriptions, output shaping, and model-safe redaction; those concerns do not belong in the shared ESPN library.
- The event service owns polling, snapshots/cursors, diffs, event construction, and Gateway delivery. Those concerns do not belong in the ESPN library or MCP adapter.
- Internal code should not introduce MCP calls merely to cross a package boundary. A later independently deployed consumer may justify a different protocol through a new ADR.

**Finding disposition:** DEC-05 and ARC-02 are **resolved**. UND-34 is partially resolved: the principal dependency direction is now fixed, while a complete package dependency policy still belongs in `component-boundaries.md`.

#### Separate MCP servers from the start

The ESPN Fantasy MCP and Fantasy Tools MCP should be separate processes from the start, as originally designed. Their responsibilities, dependencies, ports, service configuration, and failure boundaries remain distinct.

This choice should be revisited only if implementation reveals a material obstacle to reaching a functional product—for example, disproportionate OpenClaw connection/configuration work, duplicated server infrastructure that cannot be shared cleanly, or deployment overhead that materially delays the first vertical slice. Ordinary overhead such as a second entry point, loopback port, systemd unit, health check, and MCP registration is accepted.

Shared server scaffolding may be implemented as reusable code, but it must not blur the tool namespaces or domain package boundaries.

This decision establishes separate processes but does not yet require separate Unix service users; credential and OS-identity separation should follow actual secret and privilege needs.

**Finding disposition:** ARC-01 is **resolved in favor of separate processes from day one**, subject to the explicit material-obstacle reconsideration trigger above. Original open decision 9 remains open only as to separate OS users, not separate logical services or processes.

#### Committed autonomous-write allowlist

The steady-state initial autonomy policy will include a non-empty, opinionated allowlist committed to the repository. During the earliest integration and live-write testing, all autonomous writes may temporarily remain disabled.

The exact allowlist entries remain to be selected by the owner. The durable policy must make the transition explicit:

```text
integration/testing mode:
  autonomous writes disabled

initial operational mode:
  only actions matching the committed allowlist may be autonomous
  all other writes require conversational approval
```

The allowlist should live in a clearly authoritative, version-controlled policy file rather than being duplicated across skills. Each entry should state the action category and any constraints the agent must judge, such as timing, player status, protected-player exclusions, FAAB limit, or reversibility. Consistent with the accepted approval model, this may initially be instruction-enforced rather than a deterministic policy engine.

Changes to the allowlist should be reviewed as behavior changes. The assistant should state when it acted autonomously and which policy entry it relied on.

**Finding disposition:** CON-10 is **resolved**: a non-empty operational allowlist is intended, with an all-disabled testing stage. Original open decision 7 and UND-19 remain **partially open only as to the actual entries and constraints**, not whether an allowlist will exist. ACC-24 remains a later capability gate rather than an up-front blocker.

### 1.3 Clarification log — round 3

**Recorded:** July 22, 2026

#### Generic repository language

Repository documentation should not contain the owner's personal name. Product and historical documents use role-based terms such as “the owner,” “authorized user,” and “operator.”

#### Periodic full-state reconciliation

Incremental event delivery is not the only mechanism for maintaining awareness. Independent periodic triggers will cause the agent to reload and analyze the complete relevant current league state. These comprehensive reviews backstop rare missed, collapsed, or undelivered event updates and eventually surface actionable current conditions.

This does not change the best-effort reliability posture and does not promise reconstruction of every missed historical transition. It reduces the practical consequence of an incremental miss by ensuring that current lineup, roster, transaction, waiver, and trade conditions are revisited on a schedule.

**Finding disposition:** UND-26 and related event-loss concerns are further **narrowed**: intermediate history may still be lost, but eventual current-state reconciliation is an explicit requirement. The exact reconciliation cadence and workflow breadth remain open with the scheduled-work policy.

#### Cloud provider candidates

The cloud provider choice is narrowed to AWS or Azure because the operator is familiar with both. The final provider, service shape, and region remain unresolved.

**Finding disposition:** Original open decision 1 and DEC-09 remain open only as to AWS versus Azure, region, backup integration, and provider-specific details; an unrestricted provider search is no longer required.

## 2. Audit method and classifications

Findings use these labels:

- **Critical:** A safe implementation cannot proceed without a decision or validated guarantee.
- **High:** Likely to cause incorrect behavior, rework, or an unsafe production path.
- **Medium:** Important implementation detail or acceptance gap that can be resolved within a bounded component.
- **Low:** Documentation precision, maintainability, or future-operability concern.

Finding types:

- **CON:** contradiction or incompatible statements.
- **UND:** underspecified behavior.
- **DEC:** unresolved decision, including decisions not listed in section 23.
- **ASM:** assumption requiring validation.
- **ACC:** requirement without adequate acceptance criteria.
- **ARC:** possibly unnecessary architectural complexity or unclear boundary.
- **XCT:** missing cross-cutting failure, security, testing, deployment, or observability concern.

References such as “§13.6” refer to sections of `original-design.md`.

## 3. Contradictions and internal inconsistencies

| ID | Severity | Source | Finding | Required resolution |
|---|---|---|---|---|
| CON-01 | Critical | §7.4, §17.2, Appendix B | ESPN cookies “must only be readable by the ESPN client/MCP service user,” but `fantasy-events` polls ESPN and is explicitly assigned ESPN read credentials. | Decide whether the event service calls the ESPN MCP, imports a shared client with separately provisioned credentials, or shares a service identity. Document the actual trust boundary and least-privilege model. |
| CON-02 | Critical | §3.3, §15.2–15.3, §22 | The design accepts conversational approval with no deterministic approval state, while also claiming narrow write tools and instructions mitigate unintended writes. A steered shared session can insert unrelated events between proposal and approval, so “immediately previous message” is not a stable action binding. | Define a concrete approval binding and expiry contract, or explicitly accept and test the risk. Do not describe instruction-only approval as exact unless exactness is enforceable. |
| CON-03 | High | §12.3, §20 phases 3 and 5 | `audit-lineup` is implemented in phase 3 and instructed to call `fantasy_optimize_current_lineup`, but that engine and MCP tool are not implemented until phase 5. | Reorder phases, define a temporary non-optimizer version of the skill, or move the minimum engine slice earlier. |
| CON-04 | High | §9.4–9.5, §11.2, §20 phases 4 and 5 | Live lineup writes are delivered before eligibility, locks, legal lineup enumeration, and transaction validation are implemented in the deterministic engine. Yet those facilities are described as pre-write safeguards. | Specify which validation exists in phase 4 and its owner, or move the minimum legality/lock engine before all writes. |
| CON-05 | High | §13.6, §13.3 | Snapshot delivery may collapse an outage into one transition from the last delivered state to the newest state, while activity entries are required to process oldest-unseen-first. A single save-after-all algorithm does not define how independent snapshot and cursor commits interact. | Define per-source ordering, atomicity, partial-success behavior, and whether intermediate state transitions may be intentionally lost. |
| CON-06 | High | §13.6, §21 | A repeated Gateway call with the same key is treated as avoiding duplicate sends, but “acknowledgement” is not defined as durable acceptance, session insertion, agent execution, or Telegram delivery. The acceptance criterion tests a mechanism without defining the promised outcome. | Specify the delivery guarantee and deduplication scope/retention of the pinned Gateway release; add a fallback if those guarantees are insufficient. |
| CON-07 | Medium | §7.3, §12, §16.1, §7.6 | Nix mode makes configuration immutable and Git is the source for skills/strategy, but backups include “locally edited workspace memory that is not committed.” It is unclear which workspace paths are immutable deployment artifacts versus mutable assistant memory. | Define a filesystem ownership map and the update path for each class of OpenClaw workspace data. |
| CON-08 | Medium | §10.2, §11.3, package layout | Transaction validation is assigned to the ESPN service, `fantasy-engine`, and Fantasy Tools MCP. This creates competing authorities for legality and payload validation. | Separate domain move legality, ESPN state/version checks, and ESPN wire validation into named owners with one-way dependencies. |
| CON-09 | Medium | §3.1, §9.4 | Core capability says “adjust lineups,” while the tool contract only describes assigning players to destination slots. Multi-player swaps, bench placement, IR moves, slot vacancies, and atomicity are not reconciled. | Define the semantic lineup-change command and examples for every supported move shape. |
| CON-10 | Medium | §3.3, §20 phase 10 | The default behavior permits a small configured set of autonomous writes “if any,” while limited autonomy is deferred until after a season of experience. | State whether the initial allowlist is definitively empty or is an implementation-time decision. |
| CON-11 | Medium | §8.2, §14 | Routine work should use one visible main session, but cron supports isolated work and all isolated output must report to main. The design does not say whether an isolated result creates a second assistant turn, a system event, or a forwarded transcript. | Define one supported routing contract for isolated jobs before using them. |
| CON-12 | Medium | §7.2, §7.6 | Infrastructure should create a persistent disk and snapshot/backup policy, while encrypted remote backups and provider snapshots are both optional/conditional. The recovery objective therefore has no committed durability mechanism. | Decide the minimum backup medium and whether provider snapshots are sufficient, supplemental, or excluded. |
| CON-13 | Low | §6, Appendix C | The persistence section names `pending_transaction_cursors`; the example schema consolidates all cursors into `source_cursors`. | Choose a logical schema and use consistent names. |
| CON-14 | Low | §13.4 | The sample event uses `STARTER_STATUS_CHANGED`, but the enumerated “other event types” omit it. | Establish a canonical versioned event-type registry. |
| CON-15 | Low | §7.3, Appendix B | NixOS should define health checks, but Appendix B only defines restart modes and §19 postpones health endpoints/watchdogs until “if useful.” | Define the phase-0/production health checks or remove them from the committed NixOS scope. |

## 4. Underspecified behavior

### 4.1 Product scope and league semantics

| ID | Severity | Gap | Questions the durable design must answer |
|---|---|---|---|
| UND-01 | High | Supported league envelope | Is this one league, one ESPN account, one team, one sport, and one season? Are keeper/dynasty, two-QB/superflex, divisions, two-week playoffs, IR, taxi, custom slots, acquisition limits, and multiple matchup periods supported or explicitly rejected? |
| UND-02 | High | Time and period authority | Which source determines current season, scoring period, matchup period, deadline, kickoff time, and timezone? What happens at DST changes and ESPN period rollovers? |
| UND-03 | High | Lock semantics | Is a player, slot, team, or transaction locked? How are postponed, suspended, rescheduled, London, Thursday, and stat-correction cases treated? |
| UND-04 | High | Transaction lifecycle | Define submitted, pending, accepted, veto/review, processed, failed, canceled, rejected, and expired states for waivers and trades, including transitions and terminal states. |
| UND-05 | High | Lineup mutation semantics | Define swaps, empty slots, multi-change atomicity, IR activation, locked occupants, same-player duplication, partial success, and ESPN response confirmation. |
| UND-06 | High | Add/drop and waiver semantics | Define free agency versus waiver status, priority and FAAB rules, conditional claims, claim ordering, tied bids, zero-dollar bids, drop constraints, and what a successful submission means. |
| UND-07 | High | Trade semantics | Define offer identity, multi-team support, draft picks, keepers, counters, roster legality after trade, review periods, cancelability, and stale-offer handling. |
| UND-08 | Medium | “All relevant” data | “All relevant settings,” player details, and trade information are open-ended. List required fields and behavior when ESPN omits them. |
| UND-09 | Medium | Recommendation objectives | “Material,” “floor,” “ceiling,” “risk,” “realistic,” and “mutually plausible” have no definitions or configurable thresholds. |
| UND-10 | Medium | Projection provenance | Optimizer outputs projected points before any projection source is selected. Define whether ESPN projections are acceptable initially and how source/as-of metadata appears. |
| UND-11 | Medium | Player identity | Canonical ID format, aliases, team changes, rookies, defenses, free agents, ambiguous names, and identity confidence are not specified. |
| UND-12 | Medium | User identity | One owner is assumed to be the only Telegram user, but chat type, bot/channel distinction, allowed user/chat IDs, group behavior, and unauthorized-message behavior are absent. |

### 4.2 Approval, autonomy, and conversation

| ID | Severity | Gap | Questions the durable design must answer |
|---|---|---|---|
| UND-13 | Critical | Approval binding | What immutable action description is approved? How is it associated with a user response or button? Does it include team, league, period, player IDs, slots, bid, and expected fingerprint? |
| UND-14 | Critical | Approval validity | How long does approval last? What invalidates it: state changes, a newer recommendation, a new user message, compaction, restart, model switch, or a relevant event? |
| UND-15 | Critical | Approval vocabulary | Are “yes,” “sure,” emoji, replies, edited messages, forwarded messages, voice transcription, and button callbacks approvals? What is explicitly not approval? |
| UND-16 | Critical | High-risk confirmation | Are dropping protected players, spending FAAB, accepting trades, and irreversible deadline-bound actions subject to stronger confirmation or hard runtime controls? |
| UND-17 | High | Competing input ordering | How do user messages, event steers, cron prompts, button callbacks, `/stop`, and tool results order within the main session? What happens if an approval arrives during a write tool call? |
| UND-18 | High | Tool-call cancellation | `steer` cannot interrupt an in-progress tool batch. There is no definition of whether writes may occur in a parallel batch or how `/stop` behaves once submission begins. |
| UND-19 | High | Autonomous action policy | Where is the allowlist schema, who edits it, what constraints can it express, and what audit record proves an action qualified? |
| UND-20 | Medium | Notification policy | “Actionable or interesting” and “notify only” lack severity rules, quiet hours, aggregation, rate limits, acknowledgement behavior, and escalation. |
| UND-21 | Medium | Conversation continuity | Retention, compaction, memory extraction, transcript sensitivity, and the effect of losing/restoring the main session are undefined. |

### 4.3 Event semantics and reliability

| ID | Severity | Gap | Questions the durable design must answer |
|---|---|---|---|
| UND-22 | Critical | Meaning of acknowledgement | Does Gateway ack mean accepted into durable storage, deduplicated, queued, inserted into a session, processed by a model, or delivered to Telegram? |
| UND-23 | Critical | Idempotency contract | What is the key scope, uniqueness rule, TTL, persistence across restarts/backups, response on duplicate, and behavior after retention expires? |
| UND-24 | High | Multi-event commits | If event 1 succeeds and event 2 fails, is event 1 resent? Can its key be deduplicated? Is current state saved only after all events? |
| UND-25 | High | Multi-source ordering | State, activity, richer transactions, and pending transactions can describe the same real-world action. Define correlation, precedence, ordering, and duplicate suppression across sources. |
| UND-26 | High | Snapshot loss model | Which intermediate changes may be collapsed during downtime, and which must be preserved through activity cursors or reconciliation events? |
| UND-27 | High | Poison events | What happens when one malformed or permanently rejected event prevents cursor advancement forever? |
| UND-28 | High | Initial baseline | On first start, restore, league/season change, or lost DB, does the watcher notify every existing fact, silently seed state, or run reconciliation? |
| UND-29 | High | State fingerprint | Canonicalization, included fields, ordering, hash algorithm, schema version, and compatibility behavior are unspecified. |
| UND-30 | Medium | Poll scheduling | Per-source intervals, jitter, timeouts, concurrency, adaptive game-window polling, rate limiting, and backoff are unresolved. |
| UND-31 | Medium | Event priority | Priority levels do not have routing, interruption, quiet-hour, or response-time semantics. |
| UND-32 | Medium | Schema evolution | `schema_version: 1` exists, but compatibility, migrations, unknown fields/types, and rolling deployment behavior do not. |
| UND-33 | Medium | Clock behavior | Event time versus observed time, clock skew, monotonic retry timing, and timezone serialization need contracts. |

### 4.4 APIs, process boundaries, and data

| ID | Severity | Gap | Questions the durable design must answer |
|---|---|---|---|
| UND-34 | High | Package dependency rules | Which packages may import which? Does `fantasy-events` call MCP or import `espn-fantasy`? Where do shared normalized models and schemas live? |
| UND-35 | High | Error contract | Define typed errors for authentication, authorization, not found, rate limit, upstream shape change, timeout, conflict, validation, partial/unknown outcome, and retryability. |
| UND-36 | High | Write result contract | A successful HTTP response is not necessarily a committed ESPN action. Define verification reads, status values, unknown outcomes, and safe retry behavior. |
| UND-37 | High | MCP authorization | Loopback binding does not authenticate local callers. Define service-to-service auth, origin validation, CSRF/DNS-rebinding protection, and which Unix users may connect. |
| UND-38 | Medium | Tool output budgets | “All rosters,” free agents, transactions, and legal lineups may be too large for model context. Define pagination, filters, limits, summaries, and truncation metadata. |
| UND-39 | Medium | MCP lifecycle | Startup ordering, capability negotiation, reconnect behavior, request cancellation, timeouts, concurrent calls, and graceful shutdown are unspecified. |
| UND-40 | Medium | SQLite behavior | Location, ownership, WAL mode, busy timeout, migrations, transactions, corruption recovery, retention, and maximum payload size are unspecified. |
| UND-41 | Medium | Data classification | League data, conversations, user preferences, fixtures, logs, and backups need classification and retention rules, not only secret redaction. |
| UND-42 | Medium | Schedule reconciliation | Define source of truth, job IDs, update/delete behavior, drift handling, startup timing, and preservation of one-off runtime reminders. |

## 5. Unresolved decisions

### 5.1 Decisions already acknowledged in the original design

The ten decisions in §23 must remain open until recorded in the decision register or an ADR:

1. Cloud provider and region.
2. Exact primary model.
3. API-key fallback and cost ceiling.
4. ESPN polling interval.
5. Scheduled workflow times.
6. Projection, injury, and news sources.
7. Initial autonomous-action allowlist.
8. Whether/when ESPN packages are published separately.
9. Whether Fantasy Tools MCP has its own OS user/process from day one.
10. Structured data versus Markdown for long-term manager behavior.

The statement that these “do not block the initial architecture” is itself too broad. Items 1, 2, and 9 affect deployment; item 6 affects recommendation and optimizer semantics; item 7 affects the safety policy. They may not block repository scaffolding, but they block different production milestones.

### 5.2 Additional decisions discovered by this audit

| ID | Severity | Decision needed |
|---|---|---|
| DEC-01 | Critical | Approval enforcement mechanism and exact action-binding semantics. |
| DEC-02 | Critical | The delivery guarantee promised to users: at-most-once, at-least-once, effectively-once Gateway insertion, or best effort. |
| DEC-03 | Critical | ESPN credential topology for MCP and event services. |
| DEC-04 | High | One owner for move legality, state conflict detection, and ESPN wire validation. |
| DEC-05 | High | Whether the event service calls the ESPN MCP or directly imports/uses the ESPN client. |
| DEC-06 | High | Minimum projection source and data freshness for the first lineup recommendation. |
| DEC-07 | High | Supported league configuration envelope for release 1. |
| DEC-08 | High | Whether phase 1 production deployment may precede read-only domain tests and security hardening. |
| DEC-09 | High | Backup provider, encryption/key custody, retention, restore target, and restore-test cadence. |
| DEC-10 | High | How to handle unknown write outcomes without unsafe retries. |
| DEC-11 | Medium | Python and Node version policy, dependency update policy, and supported architectures. |
| DEC-12 | Medium | Deployment mechanism from Git to NixOS: remote build, flake input, local checkout, artifact, or image. |
| DEC-13 | Medium | Environment model: local development, fixture/test, staging/sandbox league, and production. |
| DEC-14 | Medium | Whether the repository uses `justfile` or `Makefile`; the layout leaves this unresolved. |
| DEC-15 | Medium | Whether optional MCP resources are actually in initial scope. |
| DEC-16 | Medium | Event correlation policy across snapshot, activity, and transaction views. |
| DEC-17 | Medium | Initial notification/quiet-hours policy and event materiality thresholds. |
| DEC-18 | Medium | Canonical schema ownership and versioning approach for models, tools, events, and persisted state. |
| DEC-19 | Medium | Admin access method: SSH, Tailscale, or both, plus break-glass access. |
| DEC-20 | Medium | Whether conversation/auth backups are permitted by provider terms and acceptable to the user. |
| DEC-21 | Medium | Definition of a “low-risk league action” for live write testing and whether a dedicated test league is required. |
| DEC-22 | Low | License and privacy posture if ESPN packages or fixtures are published. |

## 6. Assumptions requiring validation

No item in this section should be converted into a durable architectural fact until verified against the pinned version, actual league, or a controlled test.

| ID | Severity | Assumption | Validation evidence required |
|---|---|---|---|
| ASM-01 | Critical | OpenClaw Gateway `chat.send` supports the shown fields and `queueMode: "steer"`. | Version-pinned protocol documentation plus an automated compatibility test. |
| ASM-02 | Critical | Gateway idempotency is durable enough to cover ack-then-crash-before-save. | Document key scope/TTL/persistence and run restart/duplicate tests. |
| ASM-03 | Critical | An acknowledgement is strong enough for source-state advancement. | Define and experimentally verify acknowledgement semantics. |
| ASM-04 | Critical | Conversational/button approvals appear in a form that reliably binds to the intended prior action. | Telegram/OpenClaw callback and concurrent-steering tests, including compaction and restart. |
| ASM-05 | High | One main session is shared across the intended Telegram surface exactly as assumed. | Verify session-key derivation for DM, bot/channel, commands, scheduled events, and callbacks. |
| ASM-06 | High | OpenClaw cron can declaratively reconcile stable jobs and route main-session work as described. | Pinned CLI/schema proof and create/update/delete/restart tests. |
| ASM-07 | High | Subscription-backed model authentication is supported, stable, and permitted for unattended VPS use. | Official provider/OpenClaw documentation, token-refresh test, quota/error behavior, and terms review. |
| ASM-08 | High | The named candidate models exist and are accessible through the assumed auth paths at implementation time. | Runtime model listing and a smoke test; do not hard-code this historical claim. |
| ASM-09 | High | `nix-openclaw` is first-party, compatible with the selected OpenClaw version, and exposes every required setting. | Current source/provenance review and a minimal deployment test. |
| ASM-10 | High | OpenClaw backup support can consistently capture mutable SQLite/auth state and restoration is permitted. | Documented backup contract plus destructive restore drill in a disposable environment. |
| ASM-11 | High | OpenClaw supports official Streamable HTTP MCP with the sample configuration and tool filters. | Pinned schema validation and end-to-end tool discovery/call tests. |
| ASM-12 | High | ESPN endpoints and views expose every planned read/write for this league and season. | Sanitized captures from the actual league with a capability matrix. |
| ASM-13 | High | `SWID` and `espn_s2` authorize the intended writes and fail in recognizable ways when expired. | Controlled read and low-risk write tests; characterize redirects, partial auth, and error bodies. |
| ASM-14 | High | ESPN activity IDs are stable, ordered, unique, and complete enough for cursors. | Multi-day capture across adds, drops, waivers, trades, corrections, and pagination. |
| ASM-15 | High | `mTransactions2`, pending views, and trade inbox statuses mean what the design assumes. | State-transition recordings from actual operations. |
| ASM-16 | High | ESPN writes can be safely retried or verified after a timeout/connection loss. | Fault-injection tests around submit and response boundaries. |
| ASM-17 | High | ESPN projections/statuses are sufficiently current for early lineup advice before external sources exist. | Compare displayed data, API data, timestamps, and known real-world updates. |
| ASM-18 | Medium | A 2–4 GB VPS can run OpenClaw, model/provider clients, three Python services, Nix operations, and backups reliably. | Resource measurements during build, idle, peak analysis, and backup. |
| ASM-19 | Medium | Loopback-only MCP plus local Unix-user separation provides an adequate threat boundary. | Threat model and local privilege/service compromise analysis. |
| ASM-20 | Medium | Source diffs plus activity feeds cover every meaningful event without an outbox. | Failure-mode simulation and outage/recovery tests using recorded timelines. |
| ASM-21 | Medium | No debounce will provide acceptable Telegram volume during waiver runs, mass roster changes, or status updates. | Replay realistic bursts and apply notification acceptance thresholds. |
| ASM-22 | Medium | The actual provider supports reliable snapshots, OpenTofu, required region, and remote encrypted backup. | Provider evaluation before ADR approval. |
| ASM-23 | Medium | Sanitized ESPN fixtures can be committed without retaining private league or account data. | Automated secret/PII scan plus manual fixture review. |
| ASM-24 | Medium | The chosen model uses deterministic tools consistently when instructed. | Evaluation suite over representative lineup, waiver, and trade prompts. |

## 7. Requirements lacking acceptance criteria

Section 21 supplies a useful release checklist, but many requirements elsewhere are not measurable. Each requirement below needs at least one example, observable result, and failure expectation.

| ID | Requirement | Missing acceptance criteria |
|---|---|---|
| ACC-01 | Read “all relevant” league settings and scoring rules. | Required field list, custom-rule fixtures, missing-field behavior, and comparison to ESPN UI. |
| ACC-02 | Read every roster, matchup, schedule, activity, transaction, pending transaction, and trade. | Pagination/completeness, freshness, historical window, and unsupported-field behavior. |
| ACC-03 | Adjust lineups legally. | Supported move matrix, lock edge cases, atomicity, post-write verification, and unknown-result handling. |
| ACC-04 | Add/drop and submit waivers/FAAB. | League-setting variants, claim order, bid constraints, roster legality, deadlines, and verification. |
| ACC-05 | Propose/cancel/accept/reject trades. | Offer types, stale offers, review states, destructive confirmations, and post-action state. |
| ACC-06 | “Understand football deeply.” | A bounded evaluation dataset and scoring rubric; otherwise this is an aspiration, not a testable requirement. |
| ACC-07 | Reload authoritative state before important analysis and writes. | Definition of important, exact reads, maximum data age, failure behavior, and evidence in logs/results. |
| ACC-08 | Use deterministic tools for calculations. | Which decisions mandate which tools and how compliance is tested. |
| ACC-09 | Ask again when approval is ambiguous. | Positive/negative language corpus, concurrent-message cases, and expiry/state-change cases. |
| ACC-10 | Notify autonomously and only when actionable/interesting. | Event-to-notification policy, latency SLO, quiet hours, maximum duplicate/noise rate, and missed-event tolerance. |
| ACC-11 | One continuous assistant experience. | Session routing tests across chat, cron, event, callback, restart, and backup restore. |
| ACC-12 | Reproducible/deletable VM. | Maximum recovery time/data loss, exact commands, clean-machine test, secret/bootstrap procedure, and restore drill. |
| ACC-13 | Credentials never enter prompts, model-visible files, logs, or fixtures. | Automated redaction tests, canary-secret scans, process permission tests, and incident response. |
| ACC-14 | Services are supervised and restart after reboot. | Dependency ordering, readiness, crash-loop behavior, state integrity, and notification after prolonged failure. |
| ACC-15 | Optimizer produces legal alternatives and quantitative evidence. | Oracle fixtures, exhaustive/brute-force comparisons for small rosters, objective definition, tie behavior, and performance bound. |
| ACC-16 | Stable event IDs and deduplication. | Canonicalization tests, retry/restart tests, retention-window tests, and cross-source collision tests. |
| ACC-17 | No notification on unchanged polls. | Canonical state fixture, irrelevant-field changes, ordering changes, and polling over a defined duration. |
| ACC-18 | Authentication failure sends a clear notification. | Detection latency, repeated-alert policy, delivery failure behavior, recovery notice, and no-secret proof. |
| ACC-19 | Structured logging and operational commands. | Required events/fields, schema validation, correlation, retention, query examples, and alert thresholds. |
| ACC-20 | Skills follow their workflow and approval rules. | Scenario-based agent evaluations including tool traces, stale-state conflicts, and adversarial event/user interleavings. |
| ACC-21 | Strategy and preferences are applied. | Precedence/conflict rules, version/as-of evidence, and representative behavioral evaluations. |
| ACC-22 | Backup and recovery paths are documented. | Successful scheduled backup is insufficient; require integrity verification and periodic full restore. |
| ACC-23 | Current football data improves decisions. | Source freshness, identity-match quality, outage fallback, provenance in recommendations, and measurable evaluation. |
| ACC-24 | Limited autonomous actions are bounded and auditable. | Machine-enforced predicates, simulation/canary period, rollback where possible, audit record, and kill switch. |

## 8. Architecture complexity and boundary review

These are review points, not automatic simplifications. Each should be resolved with an ADR or measured implementation spike.

### ARC-01 — Two MCP services on day one

The logical separation between ESPN access and deterministic fantasy calculations is sound. Separate HTTP processes, ports, health checks, users, deployments, and MCP connections may be unnecessary before an external consumer or isolation requirement exists. The original design already leaves the OS-user choice open but simultaneously commits to four primary services.

Consider preserving package boundaries while initially hosting tool namespaces in one process. Split processes only if independent failure isolation, credentials, scaling, release cadence, or publication requires it. Do not merge the domain packages merely to simplify deployment.

### ARC-02 — Event service independently integrating with ESPN

A second ESPN caller duplicates authentication, rate limiting, retries, normalized models, telemetry, and upstream compatibility behavior. Calling the ESPN MCP from the watcher would reuse a service boundary but couples background reliability to MCP and exposes potentially large polling calls as tools. Importing the `espn-fantasy` library avoids network duplication but requires the event service to hold credentials.

The design must choose deliberately among those tradeoffs; the current diagram and credential requirements conflict.

### ARC-03 — NixOS + Home Manager + nix-openclaw + OpenTofu + encrypted secrets

This stack can be durable, but Home Manager is named without a defined role and may add another configuration layer for system services. The design should say which tool owns infrastructure, OS services, OpenClaw config, user-level config, secrets, application releases, and mutable state. Remove any layer with no unique ownership.

### ARC-04 — Three overlapping instruction layers

`AGENTS.md`, `fantasy-policy.md`, and `preferences.md`, plus four strategy documents and seven skills, can create precedence and duplication problems. Keep them only with explicit ownership:

- global invariant policy;
- user preferences and protected-player data;
- domain strategy guidance;
- procedural skill workflows.

Define precedence and prohibit restating safety rules in a weaker form.

### ARC-05 — Version-controlled cron manifest plus runtime cron

Static reconciliation and conversational one-off reminders are two authorities over the same scheduler. They can coexist if declared jobs use a reserved ID namespace and reconciliation never deletes runtime jobs. Without that contract, this is accidental complexity and a data-loss risk.

### ARC-06 — Full trade-package enumeration

Enumerating packages across all rosters can be combinatorial and needlessly expensive. Define bounded candidate generation, pruning, package-size limits, and objectives before committing to “enumerate.” A ranked heuristic search may satisfy the product goal better.

### ARC-07 — Resources that are “optional and not central”

Optional MCP resources add schema and compatibility surface without satisfying an initial requirement. Keep them out of the delivery plan until an identified consumer needs them; preserve the decision that they are not used for event delivery.

### ARC-08 — State snapshots storing full payload JSON

Full snapshots are simple and useful for diffs, but can create privacy, storage, migration, and backup burdens. Specify retention and whether normalized minimal snapshots suffice before treating the Appendix C schema as canonical.

### ARC-09 — OpenClaw as host and direct Gateway coupling

The choice is coherent, but application reliability is now coupled to non-domain details such as session keys, queue modes, callback rendering, cron semantics, auth storage, and Gateway idempotency. Put these behind a narrow adapter and contract tests so an OpenClaw upgrade does not leak through every component.

## 9. Missing cross-cutting concerns

### 9.1 Failure handling

- **Unknown write outcomes:** A network timeout after ESPN accepts a write must not cause a blind retry. Require read-after-timeout reconciliation and an `UNKNOWN` result state.
- **Rate limiting and upstream bans:** Define request budgets, `Retry-After` handling, exponential backoff with jitter, and circuit breaking for ESPN, Telegram, model providers, news providers, and Gateway.
- **Poison data/events:** Add quarantine or bounded retry so one malformed response cannot permanently block a cursor.
- **Partial and malformed ESPN responses:** Specify last-known-good behavior and prevent incomplete data from being treated as a real roster removal or status change.
- **SQLite failures:** Cover lock contention, disk full, corruption, migration failure, and backup interaction.
- **Clock and timezone failures:** Handle clock skew, DST, and stale system time for deadlines and locks.
- **Dependency outage behavior:** Define degraded modes for ESPN, OpenClaw, Telegram, model provider, projections, DNS, and storage separately.
- **Crash recovery during writes:** Record enough non-secret intent/result metadata to reconcile without duplicating actions.
- **Season/league rollover:** Require explicit initialization and prevent last-season snapshots or schedules from generating false events.
- **Notification failure:** Separate “agent received event” from “the owner was notified”; define whether and how delivery is retried or surfaced.

### 9.2 Security and privacy

- Threat model for stolen Telegram account, leaked bot token, compromised model/session, prompt injection in league names/chat/player news, malicious MCP output, local-user compromise, and supply-chain compromise.
- Telegram allowlist and chat/user verification; reject group or unauthorized callbacks unless explicitly supported.
- Runtime enforcement for dangerous writes. Instruction-only controls are vulnerable to model error and prompt injection.
- Secret rotation, revocation, startup failure on insecure file permissions, and emergency credential replacement.
- Egress policy per service. The Fantasy Tools service should not need broad network access unless a source is explicitly added.
- Dependency pinning, vulnerability scanning, lockfile review, Nix input verification, and provenance for third-party OpenTofu providers/modules.
- SSH/Tailscale hardening, firewall defaults, patch cadence, unattended security updates versus pinned reproducibility, and break-glass access.
- Encryption at rest for VPS disks, SQLite, logs, and backups; key custody and recovery.
- Data retention/deletion for transcripts, league state, event payloads, logs, backups, and sanitized fixtures.
- Prompt/log injection prevention: treat all ESPN/news text as untrusted data and keep it out of instruction channels.
- Supply-chain and publication review before exposing packages or fixtures publicly.
- Audit-log integrity and access controls, especially for approvals and writes.

### 9.3 Testing and verification

- A supported-league configuration matrix and explicit unsupported cases.
- Property-based tests for lineup legality, scoring, fingerprints, and event canonicalization.
- Model-based/state-machine tests for waiver and trade lifecycles.
- Recorded timeline replay for multi-source event correlation and outage recovery.
- Contract tests pinned to OpenClaw Gateway/MCP behavior and ESPN response shapes.
- Fault injection at every send/save and submit/verify boundary.
- Security tests for unauthorized Telegram users, prompt injection, tool exposure, local MCP access, and secret redaction.
- Agent behavior evaluations for approvals, stale state, ambiguous replies, competing steers, tool use, and protected players.
- Backup restoration tests, not just backup creation tests.
- NixOS/OpenTofu tests from an empty environment and upgrade/rollback rehearsals.
- Load/performance bounds for free-agent queries, optimizer enumeration, trade candidate generation, and event bursts.
- Test-data generation and a test league policy. Live production actions should not be the primary integration test environment.
- Compatibility tests at season rollover and after an ESPN/OpenClaw upgrade.

### 9.4 Deployment and release engineering

- Define local, CI, staging/test-league, and production environments and their credentials/data boundaries.
- Define how application code is pinned and deployed through NixOS, including atomic activation and rollback.
- Define database and event-schema migration order for rolling or single-host upgrades.
- Add readiness/dependency ordering so OpenClaw does not call unavailable MCP services and the event service does not advance state before Gateway is ready.
- Define release gates for enabling each write tool independently; “phase complete” should not expose all writes automatically.
- Define configuration validation and a no-secret dry-run path before activation.
- Define rollback limitations: code can roll back, but ESPN actions and migrated runtime state may not.
- Establish resource/disk budgets, log rotation, backup windows, and capacity alerts.
- Document provider bootstrap, DNS/static IP necessity, host-key handling, and disaster recovery from loss of both VM and local workstation.
- Separate deployment success from application health and user-notification health.

### 9.5 Observability and operations

- Metrics: poll success/latency, upstream requests/errors/rate limits, last successful fetch, cursor lag, pending retries, Gateway ack latency, event-to-session latency, event-to-Telegram latency if observable, tool-call counts, write outcomes, SQLite size, CPU/memory/disk.
- Correlation IDs spanning source observation, event, Gateway request, agent turn, ESPN tool call, verification read, and user notification.
- Health semantics: liveness, readiness, dependency health, credential health, and data freshness must be distinct.
- Alerts and SLOs: stale watcher, repeated auth failure, crash loop, disk pressure, backup failure, restore-test failure, write unknown outcome, and prolonged notification failure.
- Audit records for exact proposal, approving user/message, approved action, source fingerprint, tool input, ESPN response classification, verification result, and timestamps—with secrets excluded.
- Log schema/versioning, retention, access, sampling, and redaction tests.
- Operator runbooks for expired cookies, API shape changes, stuck cursor, duplicated notifications, bad deployment, database corruption, lost Telegram access, quota exhaustion, and emergency write disablement.
- A global kill switch for all ESPN write tools and a way to prove it is active.

## 10. Recommended durable documentation structure

The original file mixes product requirements, current-product claims, architectural decisions, unresolved choices, examples, implementation sequencing, and operations. Split it by authority and change rate.

```text
README.md
docs/
├── index.md
├── product/
│   ├── vision-and-scope.md
│   ├── requirements.md
│   ├── supported-league-envelope.md
│   └── acceptance-criteria.md
├── architecture/
│   ├── system-context.md
│   ├── component-boundaries.md
│   ├── data-and-state.md
│   ├── event-delivery.md
│   ├── approval-and-write-safety.md
│   └── diagrams/
├── contracts/
│   ├── domain-model.md
│   ├── espn-capability-matrix.md
│   ├── tool-contracts.md
│   ├── event-schema.md
│   ├── error-model.md
│   └── state-fingerprints.md
├── agent/
│   ├── instruction-architecture.md
│   ├── notification-policy.md
│   ├── evaluation-plan.md
│   └── skills-catalog.md
├── operations/
│   ├── deployment.md
│   ├── security-and-threat-model.md
│   ├── observability.md
│   ├── backup-and-recovery.md
│   └── runbooks/
├── delivery/
│   ├── roadmap.md
│   ├── release-gates.md
│   └── test-strategy.md
├── decisions/
│   ├── README.md
│   ├── ADR-0001-openclaw-host.md
│   ├── ADR-0002-monorepo.md
│   ├── ADR-0003-native-nixos-vps.md
│   ├── ADR-0004-semantic-espn-tools.md
│   ├── ADR-0005-event-delivery-via-gateway.md
│   ├── ADR-0006-persistence.md
│   └── ...
├── registers/
│   ├── open-decisions.md
│   ├── assumptions.md
│   ├── risks.md
│   └── requirements-traceability.md
├── research/
│   ├── openclaw-version-validation.md
│   └── espn-endpoint-notes.md
├── original-design.md
└── design-audit.md
```

### 10.1 Document responsibilities

#### `docs/index.md`

Navigation, document status, owners, last-reviewed dates, and source-of-truth rules. It should say that `original-design.md` is historical and identify the documents that supersede each section.

#### `docs/product/vision-and-scope.md`

Preserve the executive summary, goals, autonomy posture at a policy level, non-goals, personal ESPN-first scope, and one-assistant user experience. Avoid implementation detail and product-version claims.

#### `docs/product/requirements.md`

Convert every “must,” “should,” and “will” into uniquely identified requirements such as `FR-READ-001`, `FR-WRITE-001`, `NFR-SEC-001`, and `NFR-REL-001`. Preserve modal strength; do not turn a “should” into a “must” or vice versa without an explicit decision.

#### `docs/product/supported-league-envelope.md`

State the exact league settings, transaction types, roster slots, season behavior, and edge cases supported by each release. Unknown cases remain marked `TBD`, not assumed supported.

#### `docs/product/acceptance-criteria.md`

Attach measurable Given/When/Then examples and operational SLOs to requirement IDs. Include negative and degraded-mode cases, not only happy paths.

#### `docs/architecture/system-context.md`

Preserve the system diagram, actors, external systems, trust boundaries, deployment topology, main-session concept, and explicit non-goals. Show data/control flows and identify untrusted inputs.

#### `docs/architecture/component-boundaries.md`

Define package/process ownership and allowed dependency directions. Resolve, through ADRs, whether two MCP logical domains require two processes and how events access ESPN. Include the repository layout only after those choices are approved.

#### `docs/architecture/data-and-state.md`

Own SQLite state, OpenClaw mutable state, Git-managed knowledge, schedule state, retention, migrations, filesystem ownership, and backup classification.

#### `docs/architecture/event-delivery.md`

Own sources, polling, diff/cursor semantics, correlation, ordering, thin event envelopes, schema evolution, acknowledgement, idempotency, retry, poison events, baseline/reconciliation, and the explicit decisions of Gateway delivery, `steer`, no debounce initially, and no outbox initially.

#### `docs/architecture/approval-and-write-safety.md`

Own proposal/action binding, approval vocabulary and expiry, user identity, state revalidation, tool policies, autonomy allowlist, protected players, unknown outcomes, audit records, and emergency kill switch. This must be approved before any write tool is production-enabled.

#### `docs/contracts/*`

Keep stable machine-facing semantics separate from architecture prose:

- domain entities and state machines;
- verified ESPN capability matrix by season/league configuration;
- MCP tool schemas and examples;
- versioned event registry;
- typed error and retry model;
- fingerprint canonicalization and compatibility.

Examples in the original appendices should move here only after validation and should be labelled illustrative until implemented.

#### `docs/agent/*`

Define instruction precedence, responsibilities of policy/preferences/strategy/skills, the skill catalog, notification style and thresholds, and model-behavior evaluations. Runtime skill files remain under `openclaw/workspace/skills`; documentation describes and tests them without becoming a duplicate prompt source.

#### `docs/operations/*`

Own OpenTofu/NixOS deployment, secrets, network policy, threat model, service identities, health, metrics/logging/alerts, backups, restore drills, upgrades, rollback, and incident runbooks.

#### `docs/delivery/*`

Replace the current phase list with dependency-ordered milestones, per-capability release gates, entry/exit criteria, and a test strategy. Keep implementation sequence out of architecture documents.

#### `docs/decisions/*`

One ADR per durable decision, recording status, context, decision, alternatives, consequences, validation dependencies, and supersession. Rejected approaches from §4 belong in the relevant ADRs so they are not lost.

#### `docs/registers/*`

Maintain open decisions, assumptions with validation owners/evidence, risks, and bidirectional traceability from requirements to design, contracts, tests, and release gates.

#### `docs/research/*`

Store time-sensitive findings about OpenClaw, MCP, Nix integrations, models, and undocumented ESPN behavior. Include version and verification date. Research is evidence, not a permanent requirement.

## 11. Requirement and decision preservation ledger

This ledger ensures every meaningful section of the original design has an explicit destination. Migration should copy semantics first, then deduplicate by linking to the authoritative document.

| Original section | Meaning to preserve | Durable destination |
|---|---|---|
| Header/status/purpose | Historical date, audience, and intent as a handoff | `original-design.md` historical banner; `docs/index.md` status map |
| §1 Executive Summary | Personal mobile-first ESPN manager; OpenClaw host; four logical components; NixOS/OpenTofu; send-before-save; deferred outbox | Vision, system context, ADRs, event-delivery design |
| §2 Decisions at a Glance | Every listed decision, including configurability and deferred features | ADR index and individual ADRs; unresolved ones in decision register |
| §3 Product Goals | Full read/write/workflow/notification capabilities; reasoning behavior; autonomy posture | Product requirements, acceptance criteria, approval safety, agent policy |
| §4 Non-Goals | All rejected approaches and initial exclusions | Vision scope plus “alternatives rejected” in relevant ADRs |
| §5 Architecture | Component topology, flows, service names, loopback MCP, direct Gateway events | System context and component-boundary docs |
| §6 Repository Layout | Monorepo, package names/responsibilities, workspace/infra/data/fixture layout, independent packageability | Component boundaries and repository README; ADR-0002 |
| §7 Infrastructure | VPS sizing target; provider criteria; OpenTofu ownership; NixOS ownership; secret list; rebuild model; backup contents | Deployment, security, backup/recovery, provider ADR/open decisions |
| §8 OpenClaw | Host rationale; main session; Telegram features; steering behavior; model/auth policy | OpenClaw ADR, system context, agent docs, versioned research |
| §9 ESPN Integration | Unsupported API status; `espn-api` inspiration only; credentials; read/write surfaces; capture strategy; stale-state guard; activity sources | ESPN ADR, capability matrix, tool contracts, security, endpoint research |
| §10 MCP Design | Streamable HTTP/loopback; separation rationale; tools-versus-skills; resources optional and not event transport | Component boundaries, MCP ADR, tool contracts |
| §11 Fantasy Engine | Deterministic responsibility; identity/scoring/eligibility/locks/fingerprints/scenarios; planned tool surface | Domain model, engine architecture, tool contracts, product acceptance |
| §12 Skills | Global instruction topics; four strategy domains; seven named skills and their workflow requirements; skill skeleton | Instruction architecture, skills catalog, runtime skill files, evaluations |
| §13 Events | Async watcher; four initial and later sources; diff/cursor rules; event fields/types; Gateway request; send-before-save; deferred outbox/debounce | Event-delivery architecture, event contract, ADRs, reliability tests |
| §14 Cron | Gateway-owned schedules; named recurring workflows; main-versus-isolated preference; versioned manifest/reconciliation; systemd only for infra | Scheduling subsection in agent/architecture docs, tool contract, operations |
| §15 Conversation/Approvals | One-assistant experience; no idle model; example buttons/typed approval; baseline tool guardrails | Vision, approval/write safety, notification policy, agent evaluations |
| §16 Persistence | Git-managed knowledge; OpenClaw-owned state; SQLite operational tables; no Postgres | Data/state architecture, persistence ADR, backup/recovery |
| §17 Security | Loopback/private network; credential isolation; narrow tools; ESPN instability mitigations | Threat model, deployment security, tool contracts, ESPN research |
| §18 Testing | Unit areas, fixture rules, integration scenarios, live-write rollout sequence | Test strategy, release gates, capability-specific acceptance tests |
| §19 Observability | Structured log fields, prohibited fields, operator commands, possible health endpoints | Observability spec and runbooks |
| §20 Phases | All deliverables and exit criteria from phases 0–10 | Dependency-corrected roadmap and release gates; preserve intent while flagging order changes |
| §21 Acceptance Criteria | Every first-useful-release criterion | Product acceptance criteria and traceability matrix |
| §22 Risks | Every risk/mitigation pair | Risk register, cross-linked to requirements/tests/ADRs |
| §23 Open Decisions | All ten open choices and their rationale | Open-decision register; ADR when resolved |
| §24 Implementing Instructions | Verification-before-pinning; boundary rules; read-before-write; fixtures; Gateway events; deferred mechanisms; loopback/secrets; vertical slice | Contributor guide, roadmap, release gates, ADR constraints |
| Appendix A | Illustrative MCP config and requirement to verify schema | Tool/deployment contract, marked version-specific and verified |
| Appendix B | Service users, ports, state, secrets, restart roles, identity decision | Deployment and security docs |
| Appendix C | Illustrative SQLite schema and no-outbox constraint | Data/state contract and persistence ADR |
| Appendix D | Illustrative semantic lineup tool and wire-detail isolation | Tool contracts and ESPN adapter ADR |
| References | Source claims and URLs | Research notes with accessed date, pinned version, and claim-to-evidence links |
| End State | Concise responsibility summary | `docs/index.md` and system context |

## 12. Proposed ADR set

Create ADRs in this order. A status of **Accepted** should mean the prerequisites have been validated; otherwise use **Proposed**.

1. OpenClaw as agent/Telegram/session/cron/MCP host.
2. Personal ESPN-first scope and explicit non-goals.
3. Monorepo with independently packageable domain packages.
4. Native NixOS VPS provisioned by OpenTofu; no Docker initially.
5. Semantic ESPN tools; no raw request or arbitrary transaction-payload tool.
6. Package/process boundaries and ESPN credential topology.
7. Streamable HTTP MCP on loopback and local caller controls.
8. Deterministic fantasy engine ownership and validation boundaries.
9. Main-session routing and `steer` semantics.
10. Approval binding and runtime write enforcement.
11. Direct Gateway event delivery and its verified acknowledgement/idempotency guarantee.
12. Snapshot/activity correlation and cursor commit model.
13. No debounce initially, with measurable reconsideration triggers.
14. No transactional outbox initially, with explicit loss/backlog tolerance and adoption triggers.
15. Git/OpenClaw/SQLite persistence ownership; no Postgres.
16. Version-controlled recurring schedules plus isolated runtime one-off jobs.
17. Secrets, network, service identities, and backup encryption.
18. Model/provider selection and fallback policy.
19. Projection/news data sources and identity mapping.
20. Limited autonomy policy and release gate.

## 13. Recommended dependency-corrected delivery framing

This is a proposal, not a silent replacement for §20. Approving it would change sequencing while preserving every deliverable.

1. **Specification and validation:** resolve the release-1 league envelope, approval contract, component/credential topology, OpenClaw contracts, and ESPN read capability matrix.
2. **Repository and test foundations:** create package boundaries, schemas, sanitized fixture process, CI, dependency policy, and local fixture-based development.
3. **Reproducible host and read-only channel:** deploy pinned OpenClaw/NixOS/OpenTofu and Telegram with authorization, backups, and baseline observability; keep ESPN writes disabled.
4. **ESPN reads and read-only skills:** implement verified reads, typed errors, data freshness/provenance, and useful non-writing workflows.
5. **Minimum deterministic safety engine:** implement scoring, eligibility, locks, legal lineup validation, fingerprints, and a bounded optimizer before enabling lineup writes.
6. **Approval and write-control vertical slice:** enforce action binding, expiry, revalidation, audit records, kill switch, unknown-outcome handling, dry-run, and one reversible test-league lineup write.
7. **Event delivery:** implement the verified event contract, per-source commit semantics, retries/quarantine/reconciliation, and notification policy.
8. **Scheduled workflows:** reconcile static schedules safely while preserving one-off reminders.
9. **Incremental transaction writes:** release add/drop, waivers/FAAB, and trade actions behind separate gates and league-specific tests.
10. **External football data and richer analysis:** add projection/news sources, identity confidence, scenario analysis, trade search, and performance bounds.
11. **Limited autonomy:** only after a measured recommendation/approval history, a machine-enforced allowlist, simulation period, auditability, and an emergency disable path.

This ordering resolves CON-03 and CON-04 only if explicitly accepted. Until then, retain the original phase order in the historical document and record the discrepancy in the roadmap.

## 14. Documentation quality rules for the migration

1. Give each normative requirement a stable ID and one authoritative home.
2. Use **must**, **should**, and **may** deliberately; preserve the original strength during migration.
3. Label examples as illustrative unless a contract test proves them.
4. Attach version and verification date to OpenClaw, MCP, model, Nix, OpenTofu, and ESPN behavior claims.
5. Keep unresolved text explicitly marked `TBD` with an owner, decision deadline/milestone, and blocked capabilities.
6. Never use an ADR to hide an unresolved prerequisite; keep it `Proposed` until evidence exists.
7. Cross-link every requirement to acceptance tests and every release gate to requirements.
8. Keep strategy guidance separate from current player/news facts and from safety invariants.
9. Treat the repository layout as a consequence of component decisions, not an immutable requirement where the original text explicitly leaves choices open.
10. Preserve rejected alternatives with reasons so later maintainers do not re-open them without new evidence.
11. Record supersession explicitly. Do not edit historical prose to make it appear that later decisions were always settled.
12. Require review of safety, security, recovery, and observability documents before production write tools are enabled.

## 15. Exit criteria for the design-documentation phase

Documentation is ready to guide implementation when:

- Every finding marked Critical or High is resolved, accepted as a documented risk, or assigned to a release gate that prevents unsafe activation.
- Every original requirement and decision is present in the traceability register with an authoritative destination.
- OpenClaw assumptions have pinned-version evidence and compatibility tests planned.
- The actual league has a capability/configuration matrix based on sanitized observations.
- Approval and write safety have concrete state, identity, expiry, conflict, audit, and unknown-outcome semantics.
- Event delivery has a precise guarantee and per-source commit/correlation model.
- Package and process dependencies, credentials, filesystem ownership, and network access are diagrammed.
- The roadmap is dependency-safe and each write capability has its own release gate.
- Acceptance criteria include failure and degraded-mode scenarios.
- Backup restoration, secret rotation, monitoring, alerting, and emergency write shutdown have owned runbooks.

Until those conditions are met, the design is suitable as a direction-setting record and discovery backlog, but not as a complete implementation contract.
