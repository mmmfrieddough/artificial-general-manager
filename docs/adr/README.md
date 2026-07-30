# Architecture Decision Records

ADRs preserve significant decisions and the rationale available when they were made. They do not record ordinary implementation details such as exact filenames, table names, helper libraries, or formatting tools.

Statuses:

- **Proposed:** under consideration or dependent on unresolved evidence.
- **Accepted:** authoritative unless superseded.
- **Superseded:** replaced by a later ADR.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-openclaw-agent-host.md) | OpenClaw as the agent host and one-assistant runtime | Accepted |
| [0002](0002-monorepo.md) | One monorepo with independently packageable components | Accepted |
| [0003](0003-native-nixos-vps.md) | Native NixOS VPS provisioned with OpenTofu | Accepted |
| [0004](0004-custom-semantic-espn-integration.md) | Custom semantic ESPN integration hiding undocumented wire details | Accepted |
| [0005](0005-agent-facing-mcp-boundaries.md) | Separate agent-facing MCP services; shared libraries internally | Superseded by ADR 0021 |
| [0006](0006-gateway-event-delivery.md) | Direct best-effort Gateway event delivery with simple checkpoints | Accepted |
| [0007](0007-storage-model.md) | Git/OpenClaw/SQLite storage split; no Postgres | Superseded by ADR 0014 |
| [0008](0008-conversational-approval-and-autonomy.md) | Conversational approval plus a committed autonomous-write allowlist | Accepted |
| [0009](0009-openclaw-scheduling.md) | OpenClaw cron for assistant work; long-running service for monitoring | Superseded by ADR 0016 |
| [0010](0010-configurable-flagship-model.md) | Configurable flagship model through OpenClaw | Superseded by ADR 0017 |
| [0011](0011-espn-projection-authority.md) | ESPN league-applied pregame projection as the sole numerical player forecast | Accepted |
| [0012](0012-replaceable-current-fantasy-reference.md) | Replaceable lower-trust current fantasy reference on every outer turn | Accepted |
| [0013](0013-curated-mechanics-context.md) | Curated modular mechanics handbook with full-first context inclusion and bounded file fallback | Accepted |
| [0014](0014-portable-baseline-and-installation-state.md) | Portable repository baseline separated from mutable owner/league installation state | Accepted |
| [0015](0015-disable-deployed-agent-web-access.md) | No generic web-search or browser capability for the deployed fantasy agent | Accepted |
| [0016](0016-runtime-derived-phase-aware-scheduling.md) | Runtime-derived phase-aware OpenClaw scheduling with a non-exhaustive purpose catalog | Accepted |
| [0017](0017-openai-gpt-openclaw-embedded-runtime.md) | OpenAI flagship GPT through the embedded OpenClaw runtime | Accepted |
| [0018](0018-early-boundary-compaction.md) | Completed-turn compaction with generous next-task headroom | Accepted |
| [0019](0019-purpose-built-openclaw-workspace-and-curated-memory.md) | Purpose-built immutable OpenClaw workspace with one curated open-memory file | Accepted |
| [0020](0020-minimize-model-visible-capability-surface.md) | Minimal positive-allowlisted model-visible tools, skills, and plugins | Accepted |
| [0021](0021-single-league-stdio-mcp.md) | Two single-league stdio MCP adapters over shared semantic libraries | Superseded by ADR 0024 |
| [0022](0022-telegram-espn-credential-rotation.md) | Owner-only Telegram ESPN setup and credential rotation | Accepted |
| [0023](0023-conservative-browser-compatible-espn-client.md) | Conservative browser-compatible ESPN HTTP client; cache coordination amended by ADR 0024 | Accepted |
| [0024](0024-three-mcp-shared-source-state.md) | Three agent-facing stdio MCP domains over shared source state | Accepted |
| [0025](0025-zero-cost-football-status-sources.md) | ESPN Fantasy plus NFL.com weekly reports and optional ESPN NFL enrichment | Accepted; amended by ADR 0026 |
| [0026](0026-official-game-day-inactives.md) | Current official game-day inactives; social reporting feeds deferred | Accepted |

Unresolved choices are not ADRs until decided; they remain in `docs/open-questions.md`.
