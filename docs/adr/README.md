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
| [0005](0005-agent-facing-mcp-boundaries.md) | Separate agent-facing MCP services; shared libraries internally | Accepted |
| [0006](0006-gateway-event-delivery.md) | Direct best-effort Gateway event delivery with simple checkpoints | Accepted |
| [0007](0007-storage-model.md) | Git/OpenClaw/SQLite storage split; no Postgres | Accepted |
| [0008](0008-conversational-approval-and-autonomy.md) | Conversational approval plus a committed autonomous-write allowlist | Accepted |
| [0009](0009-openclaw-scheduling.md) | OpenClaw cron for assistant work; long-running service for monitoring | Accepted |
| [0010](0010-configurable-flagship-model.md) | Configurable flagship model through OpenClaw | Accepted |
| [0011](0011-espn-projection-authority.md) | ESPN league-applied pregame projection as the sole numerical player forecast | Accepted |
| [0012](0012-replaceable-current-fantasy-reference.md) | Replaceable lower-trust current fantasy reference on every agent run | Accepted |

Unresolved choices are not ADRs until decided; they remain in `docs/open-questions.md`.
