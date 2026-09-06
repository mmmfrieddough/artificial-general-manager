# Architecture Decision Records

ADRs preserve significant decisions and the rationale available when they were made. They do not record ordinary implementation details such as exact filenames, table names, helper libraries, or formatting tools.

Statuses:

- **Proposed:** under consideration or dependent on unresolved evidence.
- **Accepted:** authoritative unless superseded.
- **Superseded:** replaced by a later ADR.

Cross-references are two-way, and the backward edge is the load-bearing one. A record that supersedes, amends, or narrows an earlier one names it in its own status line, and the record it names gains the matching line. Superseding a decision therefore means editing the decision that was superseded: a reader who arrives at the older record has no other way to learn that a later one changed it, and would otherwise apply a stale rule confidently. Add the row to the table below at the same time.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-openclaw-agent-host.md) | OpenClaw as the agent host and one-assistant runtime | Accepted; verification obligations narrowed by ADR 0040 |
| [0002](0002-monorepo.md) | One monorepo with independently packageable components | Accepted; portable seam extended to an unsupported local run by ADR 0042 |
| [0003](0003-native-nixos-vps.md) | Native NixOS VPS provisioned with OpenTofu | Superseded by ADR 0030 |
| [0004](0004-custom-semantic-espn-integration.md) | Custom semantic ESPN integration hiding undocumented wire details | Accepted; fixture form amended by ADR 0044 |
| [0005](0005-agent-facing-mcp-boundaries.md) | Separate agent-facing MCP services; shared libraries internally | Superseded by ADR 0021 |
| [0006](0006-gateway-event-delivery.md) | Direct best-effort Gateway event delivery with simple checkpoints | Accepted; queue mode and delivery semantics amended by ADR 0032 |
| [0007](0007-storage-model.md) | Git/OpenClaw/SQLite storage split; no Postgres | Superseded by ADR 0014 |
| [0008](0008-conversational-approval-and-autonomy.md) | Conversational approval plus a committed autonomous-write allowlist | Accepted; conduct classification amended by ADR 0038 |
| [0009](0009-openclaw-scheduling.md) | OpenClaw cron for assistant work; long-running service for monitoring | Superseded by ADR 0016 |
| [0010](0010-configurable-flagship-model.md) | Configurable flagship model through OpenClaw | Superseded by ADR 0017 |
| [0011](0011-espn-projection-authority.md) | ESPN league-applied pregame projection as the sole numerical player forecast | Accepted; multi-game conversion carved out by ADR 0033 and widened by ADR 0035 |
| [0012](0012-replaceable-current-fantasy-reference.md) | Replaceable lower-trust current fantasy reference on every outer turn | Accepted |
| [0013](0013-curated-mechanics-context.md) | Curated modular mechanics handbook with full-first context inclusion and bounded file fallback | Accepted; verification obligations narrowed by ADR 0040 |
| [0014](0014-portable-baseline-and-installation-state.md) | Portable repository baseline separated from mutable owner/league installation state | Accepted; memory forms amended by ADR 0027 |
| [0015](0015-disable-deployed-agent-web-access.md) | No generic web-search or browser capability for the deployed fantasy agent | Accepted |
| [0016](0016-runtime-derived-phase-aware-scheduling.md) | Runtime-derived phase-aware OpenClaw scheduling with a non-exhaustive purpose catalog | Accepted; onboarding scope clarified by ADR 0028; reconciliation ownership amended by ADR 0029; direct-native-or-adapter question settled by ADR 0047 |
| [0017](0017-openai-gpt-openclaw-embedded-runtime.md) | OpenAI flagship GPT through the embedded OpenClaw runtime | Accepted |
| [0018](0018-early-boundary-compaction.md) | Completed-turn compaction with generous next-task headroom | Accepted; verification obligations narrowed by ADR 0040; memory flush disabled by ADR 0049 |
| [0019](0019-purpose-built-openclaw-workspace-and-curated-memory.md) | Purpose-built immutable OpenClaw workspace with one curated open-memory file | Accepted; memory layering amended by ADR 0027; the heartbeat and `HEARTBEAT.md` amended by ADR 0047; write path, workspace enforcement, and memory flush amended by ADR 0049 |
| [0020](0020-minimize-model-visible-capability-surface.md) | Minimal positive-allowlisted model-visible tools, skills, and plugins | Accepted; amended by ADR 0049 for the workspace-scoped memory write path; skill allowlist extended and the memory retrieval tools removed by ADR 0059 |
| [0021](0021-single-league-stdio-mcp.md) | Two single-league stdio MCP adapters over shared semantic libraries | Superseded by ADR 0024 |
| [0022](0022-telegram-espn-credential-rotation.md) | Owner-only Telegram ESPN setup and credential rotation | Accepted; setup flow extended by ADR 0028 |
| [0023](0023-conservative-browser-compatible-espn-client.md) | Conservative browser-compatible ESPN HTTP client; cache coordination amended by ADR 0024 | Accepted |
| [0024](0024-three-mcp-shared-source-state.md) | Three agent-facing stdio MCP domains over shared source state | Accepted |
| [0025](0025-zero-cost-football-status-sources.md) | ESPN Fantasy plus NFL.com weekly reports and optional ESPN NFL enrichment | Accepted; amended by ADR 0026 |
| [0026](0026-official-game-day-inactives.md) | Current official game-day inactives; social reporting feeds deferred | Accepted |
| [0027](0027-two-layer-agent-editable-memory.md) | Two-layer agent-editable memory split by directive versus observation | Accepted |
| [0028](0028-owner-setup-skill.md) | One resumable owner-setup skill covering connection and a minimal knowledge pass | Accepted |
| [0029](0029-declared-reconciliation-tick.md) | One declared reconciliation tick owns schedule correctness | Accepted; cadence default amended by ADR 0039; the declared entry made the heartbeat by ADR 0047 |
| [0030](0030-hetzner-vps-stateless-ansible-provisioning.md) | Hetzner VPS provisioned with stateless Ansible | Accepted; location and tier amended by ADR 0046; NixOS replaced by Ansible host configuration in ADR 0053 |
| [0031](0031-manual-github-actions-deployment.md) | Manual GitHub Actions deployment with externally-held secrets | Accepted; the install mechanism it names replaced by ADR 0053; the store for the owner's Telegram id amended by ADR 0057 |
| [0032](0032-telegram-delivery-and-turn-discipline.md) | Suppressed-by-default delivery, explicit notification, and short turns | Accepted; amends ADR 0006; notification threshold, priority assignment, and rate limits filled in by ADR 0056 |
| [0033](0033-multi-game-availability-conversion.md) | Published flat availability factor converts ESPN multi-game projections to expected points | Accepted, gated on `OQ-ESPN-03`; amends ADR 0011; factor source and values amended by ADR 0035 |
| [0034](0034-pre-approved-unattended-plans.md) | Expiring purpose-built artifacts carry pre-approved authority for unattended overnight work | Accepted; amends ADR 0019 and ADR 0027, narrows `FR-AUTO-009`; `memory/` lockdown mechanism amended by ADR 0049 |
| [0035](0035-measured-availability-factors.md) | Availability factor derived by measurement over public game logs rather than inherited from the publisher | Accepted; amends ADR 0033 |
| [0036](0036-pre-draft-board-drafted-manually.md) | Draft support is a pre-draft board on a VORP baseline; the owner drafts manually; live-draft agency deferred | Accepted; extended by ADR 0037 |
| [0037](0037-draft-day-schedule-and-post-draft-record.md) | Draft jobs derived live from a mutable schedule; tier sheet accepted; post-draft record with lineup-scored roster ranking and no grade | Accepted; extends ADR 0036 |
| [0038](0038-tiered-conduct-classification.md) | Tiered conduct classification with default permit and an unenumerated tier 1 | Accepted; amends ADR 0008, corrects `FR-AUTO-016` |
| [0039](0039-external-liveness-monitoring.md) | External dead-man's-switch liveness monitoring with an agent-unaware host collector | Accepted; narrows `FR-CONV-012`, amends ADR 0029's cadence default; the check's custody and identity amended by ADR 0060 |
| [0040](0040-verification-scoped-to-silent-failures.md) | Verification scoped to failures that are silent and expensive | Accepted; rewrites `docs/testing-strategy.md`, retires the `STR-EX-*` namespace; fixture form amended by ADR 0044, write-path safety list narrowed by ADR 0048 |
| [0041](0041-python-dependencies-in-the-nix-closure.md) | Python dependencies enter the Nix closure from the lockfile rather than being installed at deploy | Superseded by ADR 0053 |
| [0042](0042-portable-openclaw-configuration.md) | One portable OpenClaw configuration consumed by NixOS and by an unsupported local run | Accepted; extends ADR 0002, constrains ADR 0041, rewrites `NFR-OPS-002` and `NFR-OPS-008`, adds `NFR-OPS-011`; local run's support status amended by ADR 0052; the development shell and the closure it names replaced by ADR 0053 |
| [0043](0043-dependency-direction-reviewed-not-enforced.md) | Dependency direction is reviewed rather than enforced | Accepted; amends ADR 0002, removes a standing check from `docs/testing-strategy.md` §2.2 |
| [0044](0044-hand-written-fixtures.md) | Fixtures are written by hand from a capture that stays local | Accepted; amends ADR 0004 and ADR 0040, rewrites `docs/testing-strategy.md` §3.1 |
| [0045](0045-write-path-validation-ownership.md) | Write-path validation is input schema and upstream classification, with legality carried by candidate generation | Accepted; resolves `OQ-ARCH-01`, removes `FR-WRITE-009`; extended to runtime judgment by ADR 0048 |
| [0046](0046-eu-location-and-current-generation-tier.md) | Host runs in the EU on a current-generation shared tier | Accepted; amends ADR 0030; what fills the disk restated by ADR 0053 |
| [0047](0047-native-scheduler-and-heartbeat-tick.md) | Native scheduler used directly, with the heartbeat as the declared tick | Accepted; amends ADR 0016, ADR 0019, and ADR 0029, resolves `OQ-SCHED-02`; where the reconciliation procedure is carried amended by ADR 0059 |
| [0048](0048-agent-owns-runtime-write-judgment.md) | Runtime write judgment belongs to the agent, not the write path | Accepted; extends ADR 0045, narrows ADR 0040's write-path safety list, rewrites `NFR-REL-003`, narrows `FR-WRITE-008` and `FR-CONTEXT-016` |
| [0049](0049-workspace-scoped-edit-for-memory.md) | Agent memory files written with workspace-scoped `read` and `edit` | Accepted; amends ADR 0018, ADR 0019, ADR 0020, and ADR 0034; adds `FR-MEM-012` and `FR-MEM-013`; narrows `NFR-SEC-013`, `NFR-SEC-015`, `NFR-SEC-012`, `NFR-SEC-014`, `FR-MEM-009`, `FR-COMPACT-009`, and `FR-COMPACT-010`; supersedes the tool policy recorded under `OQ-OPENCLAW-03`; constrains `OQ-STATE-02` |
| [0050](0050-session-and-journal-retention.md) | Session and journal retention pinned as one disk budget | Accepted; rewrites `docs/architecture.md` §10.5's retention paragraph |
| [0051](0051-draft-board-write-is-autonomous.md) | The draft board write is the first autonomous-write allowlist entry | Accepted; rewrites `FR-AUTO-003`; partially resolves `OQ-AUTO-01` |
| [0052](0052-local-execution-is-documented.md) | Local execution is a documented way to run the installation | Accepted; amends ADR 0042; rewrites `NFR-OPS-011`, `docs/architecture.md` §9.5 and §12 item 30, and the local-run text in `docs/roadmap.md` §2 and `README.md`; removes a `docs/product-spec.md` §7 non-goal and the same claim from `docs/testing-strategy.md` §1 and `OQ-PUBLISH-01` |
| [0053](0053-remove-nix.md) | Nix removed: toolchain from the workspace lockfile and pinned hooks, OpenClaw from npm, host configured with Ansible | Accepted; supersedes ADR 0041; amends ADR 0030, ADR 0031, ADR 0042, and ADR 0046 |
| [0054](0054-hand-written-telegram-command-menu.md) | The Telegram command menu is written by hand rather than registered natively | Accepted; narrows `FR-SKILL-014`, rewrites `FR-CONV-004`, `docs/architecture.md` §7.2's interaction surface, `docs/product-spec.md` §8.1 item 21, and the Telegram bullet in `docs/roadmap.md` §2; partially resolves `OQ-TELEGRAM-03` |
| [0055](0055-post-turn-compaction-mode.md) | Compaction runs at the post-turn threshold, in the lighter mode that carries one | Accepted; amends ADR 0018; rewrites `FR-COMPACT-001` and `FR-COMPACT-002`, `docs/architecture.md` §3.11 and §12 item 24, `docs/product-spec.md` §8.1 item 18, the `CTX-HISTORY` row in `docs/context-plan.md`, and the compaction bullets in `docs/roadmap.md` |
| [0056](0056-notification-threshold-and-rate.md) | A changed action is the notification threshold, and a transition is the rate limit | Accepted; extends ADR 0032; resolves `OQ-EVENT-02`; rewrites `FR-EVENT-014` and the notification paragraph in `docs/strategy-spec.md` §8; extends `FR-CONV-013`, `FR-EVENT-011`, and `FR-EVENT-024`; removes the notification item from `docs/architecture.md` §14 and `docs/strategy-spec.md` §11 |
| [0057](0057-owner-telegram-id-held-as-a-secret.md) | The owner's Telegram id is held as a deployment secret rather than a variable | Accepted; amends ADR 0031's store table |
| [0058](0058-one-player-one-team-correlation.md) | A move is one player and one team, matched inside a window | Accepted; resolves `OQ-EVENT-03`; adds the correlation subsection to `docs/architecture.md` §3.6 |

| [0059](0059-wake-procedure-in-a-skill.md) | The wake's procedure is a skill, and the wake file leaves ordinary turns | Accepted; amends ADR 0047's placement of the reconciliation procedure; extends ADR 0020's skill allowlist and removes the two memory retrieval tools under it |
| [0060](0060-liveness-check-registered-by-the-deploy.md) | The liveness check is registered by the deploy, matched by the installation's name | Accepted; amends ADR 0039's custody of the ping URL and the check's identity |

Unresolved choices are not ADRs until decided; they remain in `docs/open-questions.md`.
