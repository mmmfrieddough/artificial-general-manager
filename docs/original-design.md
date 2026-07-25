# ESPN Fantasy Football Agent
## Architecture, Deployment, and Implementation Plan

**Status:** Agreed design and implementation handoff  
**Prepared for:** Repository maintainers  
**Date:** July 21, 2026  
**Purpose:** Preserve the complete plan from the design session so another agent can begin implementation without reconstructing architectural decisions.

---

## 1. Executive Summary

Build a personal, mobile-first fantasy football manager that can fully interact with the owner's private ESPN Fantasy Football league. The assistant should read league state, reason about lineups, waivers and trades, monitor relevant changes, notify the owner in Telegram, and perform ESPN write actions after conversational approval in most cases.

The system will use **OpenClaw** as the maintained agent host, conversation runtime, Telegram adapter, scheduler, model runtime, skills host and MCP client. We will not build a custom Telegram bot or custom agent loop. OpenClaw's main session will make the system feel like one continuous assistant across normal chat, scheduled checks and event notifications. OpenClaw's default `steer` queue behavior will feed new messages and detected events into an active run at the next model boundary. [1][2]

The custom system will be a **single monorepo** with separately testable packages and separately deployed processes:

1. **ESPN Fantasy MCP service** - a clean, potentially publishable MCP server for semantic ESPN Fantasy reads and writes.
2. **Fantasy Tools MCP service** - deterministic calculations such as legal lineup enumeration, lineup optimization, scoring, scenario comparison and trade-package analysis.
3. **Fantasy Events service** - a long-running watcher that polls ESPN now and can later consume webhooks or WebSockets, computes diffs, reads activity feeds, and sends events directly to OpenClaw's main session using Gateway `chat.send` with `queueMode: "steer"`.
4. **OpenClaw configuration, workspace, skills and strategy documents** - declarative agent behavior and named workflows.

The system will run natively on a small NixOS VPS. **OpenTofu** will provision the infrastructure. NixOS and the first-party `nix-openclaw` integration will declaratively install and configure OpenClaw, packages and systemd services. Docker is intentionally not part of the initial design. [8][9][12]

The initial reliability model will remain simple: detect a diff, send it to OpenClaw with a stable idempotency key, wait for acknowledgement, and only then save the new source snapshot/cursor. If delivery fails, the state is not advanced and the next polling cycle retries. A transactional outbox is deliberately deferred until actual operating experience demonstrates a need.

---

## 2. Decisions at a Glance

| Area | Decision |
|---|---|
| Agent host | OpenClaw stable release, pinned declaratively |
| Mobile interface | Private Telegram bot/channel through OpenClaw |
| Conversation model | One primary OpenClaw main session for normal chat, scheduled notices and event notifications |
| Queue behavior | `steer` by default; no custom debounce initially |
| Model runtime | Subscription-backed flagship model where practical; exact primary model remains configurable |
| Infrastructure | Small native NixOS VPS |
| Provisioning | OpenTofu |
| Host configuration | NixOS/Home Manager, `nix-openclaw`, systemd |
| Containers | No Docker initially |
| Repository | One monorepo with multiple Python packages and executables |
| ESPN integration | Custom semantic MCP server, inspired by `espn-api`, with custom write support |
| MCP transport | Streamable HTTP on loopback for long-running MCP services |
| Event delivery | Direct OpenClaw Gateway `chat.send`, not MCP resource notifications |
| Event watcher | Long-running service, ready for polling, WebSockets or webhooks |
| Persistence | Markdown/YAML for human-editable knowledge; SQLite for operational state |
| Approvals | Natural-language or Telegram button approval in the same conversation; no custom approval-token workflow |
| Deterministic logic | Separate `fantasy-engine` library exposed through a Fantasy Tools MCP server |
| Scheduled assistant work | OpenClaw cron targeting the main session unless isolation is specifically useful |
| Fixed source monitoring | Long-running fantasy-events process, not cron pollers |
| Event coalescing | No custom debounce initially |
| Delivery guarantee | Send-before-save with stable Gateway idempotency keys; no outbox initially |
| ESPN activity | Use recent activity, richer transaction views, pending transactions and lightweight state diffs |

---

## 3. Product Goals

### 3.1 Core capabilities

The assistant must be able to:

- Read all relevant ESPN league settings and scoring rules.
- Read the owner's roster, every other roster, standings, matchups and schedules.
- Read available players, player details, recent league activity, transaction history and pending transactions.
- Read incoming and outgoing trade information when ESPN exposes it.
- Adjust lineups.
- Add and drop players.
- Submit waiver claims and FAAB bids when applicable.
- Propose, cancel, accept and reject trades.
- Discuss fantasy decisions conversationally at any time.
- Run named workflows such as lineup audit, waiver review and trade search.
- Run scheduled reviews.
- React to league changes and, later, external player/news updates.
- Notify the owner in Telegram.
- Ask follow-up questions and receive approvals in the same Telegram conversation.

### 3.2 Reasoning quality

The assistant should:

- Use a flagship reasoning model initially rather than prematurely optimizing model cost.
- Understand football and fantasy football deeply.
- Apply curated strategy documents and league-specific preferences.
- Use deterministic tools for calculations rather than manually enumerating combinations or doing arithmetic in the model.
- Reload current authoritative state before important analysis and immediately before ESPN writes.
- Distinguish between quantitative optimizer evidence and judgment-heavy considerations such as uncertainty, late-swap flexibility, risk, matchup context and negotiation strategy.

### 3.3 Autonomy posture

The project is intentionally willing to accept modest risk because this is a fantasy league rather than a high-stakes financial or safety system.

The default behavior should be:

- Read and analyze autonomously.
- Notify autonomously.
- Perform only a small, explicitly configured set of low-risk autonomous writes, if any.
- Ask for conversational approval before most lineup changes, all adds/drops, waiver claims, FAAB spending and trade actions.
- Treat a clear typed response such as "yes, do it" or a Telegram approval button as approval of the exact action described immediately beforehand.
- Ask again when approval is ambiguous.

No separate proposal database, approval token or deterministic approval state machine is required initially. Runtime permission classification or tool-approval features may be enabled as a secondary guard, but the primary policy is expressed in the assistant instructions.

---

## 4. Explicit Non-Goals and Rejected Approaches

The initial system will **not**:

- Build a custom Telegram adapter.
- Build a custom LLM reasoning loop.
- Use Claude Code or Codex Cloud instances as an always-on server.
- Depend on ephemeral hosted runners.
- Run OpenClaw in Docker.
- Use Postgres.
- Use a microservice platform, Kubernetes or Temporal.
- Let the model send arbitrary ESPN HTTP requests or construct raw transaction payloads.
- Use MCP resources or resource-subscription notifications as the primary event-delivery path.
- Implement a custom debounce or event-coalescing layer before a real need is observed.
- Implement an urgent parallel agent lane initially.
- Implement a transactional outbox initially.
- Abstract the project into a generic multi-platform fantasy manager before the personal ESPN use case works.
- Split the system across multiple Git repositories initially.

---

## 5. System Architecture

```text
                                   Telegram
                                      |
                                      v
+-------------------------------------------------------------------+
|                        OpenClaw Gateway                            |
|                                                                   |
|  - Main assistant session                                         |
|  - Telegram channel                                               |
|  - Skills and strategy context                                    |
|  - Model/runtime selection                                        |
|  - OpenClaw cron                                                  |
|  - Queue mode: steer                                              |
|  - MCP client                                                     |
+----------------------+--------------------------+-----------------+
                       |                          ^
        MCP Streamable | HTTP                     | Gateway chat.send
                       |                          | queueMode=steer
                       v                          |
+----------------------------------+   +------------------------------+
| ESPN Fantasy MCP Service         |   | Fantasy Events Service       |
|                                  |   |                              |
| - ESPN reads                     |   | - ESPN polling               |
| - ESPN writes                    |   | - State diffs                |
| - Private league auth            |   | - Recent activity cursor     |
| - Transaction validation         |   | - Pending transaction changes|
| - localhost only                 |   | - Future WebSockets/webhooks |
+----------------+-----------------+   | - Gateway event delivery     |
                 |                     +---------------+--------------+
                 |                                     |
                 v                                     |
         ESPN undocumented APIs <----------------------+

                       MCP Streamable HTTP
                                |
                                v
                 +------------------------------+
                 | Fantasy Tools MCP Service    |
                 |                              |
                 | - Legal lineup enumeration   |
                 | - Lineup optimization        |
                 | - Scoring calculations       |
                 | - Scenario comparison        |
                 | - Trade package analysis     |
                 | - Transaction validation     |
                 +---------------+--------------+
                                 |
                                 v
                    Pure fantasy-engine library
```

### 5.1 Process boundaries

The VM will run these primary systemd services:

```text
openclaw-gateway.service
espn-fantasy-mcp.service
fantasy-tools-mcp.service
fantasy-events.service
```

The MCP services will bind only to loopback. Streamable HTTP is an official MCP transport in which an independently running server exposes one HTTP endpoint supporting MCP JSON-RPC over POST/GET and optional server streaming. [4][10]

The event service does not deliver events through MCP. It calls the OpenClaw Gateway directly because Gateway `chat.send` selects the target session and supports a per-request `queueMode`, including `steer`. [7]

---

## 6. Repository and Package Layout

Keep everything in one monorepo initially. The ESPN MCP remains cleanly packaged so it can be extracted or published later without paying multi-repository coordination costs now.

```text
fantasy-gm/
├── packages/
│   ├── espn-fantasy/
│   │   ├── pyproject.toml
│   │   ├── src/espn_fantasy/
│   │   │   ├── auth.py
│   │   │   ├── client.py
│   │   │   ├── endpoints.py
│   │   │   ├── models.py
│   │   │   ├── reads.py
│   │   │   ├── writes.py
│   │   │   ├── transactions.py
│   │   │   └── validation.py
│   │   └── tests/
│   │
│   ├── fantasy-engine/
│   │   ├── pyproject.toml
│   │   ├── src/fantasy_engine/
│   │   │   ├── identity.py
│   │   │   ├── scoring.py
│   │   │   ├── eligibility.py
│   │   │   ├── locks.py
│   │   │   ├── lineup_enumeration.py
│   │   │   ├── lineup_optimizer.py
│   │   │   ├── scenarios.py
│   │   │   ├── waivers.py
│   │   │   ├── trade_analysis.py
│   │   │   └── state_fingerprint.py
│   │   └── tests/
│   │
│   ├── espn-fantasy-mcp/
│   │   ├── pyproject.toml
│   │   ├── src/espn_fantasy_mcp/
│   │   │   ├── server.py
│   │   │   ├── read_tools.py
│   │   │   ├── write_tools.py
│   │   │   └── schemas.py
│   │   └── tests/
│   │
│   └── fantasy-tools-mcp/
│       ├── pyproject.toml
│       ├── src/fantasy_tools_mcp/
│       │   ├── server.py
│       │   ├── lineup_tools.py
│       │   ├── trade_tools.py
│       │   └── schemas.py
│       └── tests/
│
├── services/
│   └── fantasy-events/
│       ├── pyproject.toml
│       ├── src/fantasy_events/
│       │   ├── main.py
│       │   ├── config.py
│       │   ├── storage.py
│       │   ├── espn_watcher.py
│       │   ├── activity_watcher.py
│       │   ├── pending_watcher.py
│       │   ├── news_watcher.py
│       │   ├── diff.py
│       │   ├── events.py
│       │   └── openclaw_gateway.py
│       └── tests/
│
├── openclaw/
│   ├── config/
│   │   ├── openclaw.json5
│   │   ├── mcp.json5
│   │   └── schedules.yaml
│   └── workspace/
│       ├── AGENTS.md
│       ├── USER.md
│       ├── fantasy-policy.md
│       ├── preferences.md
│       ├── strategy/
│       │   ├── lineup.md
│       │   ├── waivers.md
│       │   ├── trades.md
│       │   └── roster-construction.md
│       └── skills/
│           ├── audit-lineup/SKILL.md
│           ├── emergency-lineup/SKILL.md
│           ├── waiver-review/SKILL.md
│           ├── find-trades/SKILL.md
│           ├── evaluate-trade/SKILL.md
│           ├── weekly-plan/SKILL.md
│           └── league-event-review/SKILL.md
│
├── infra/
│   ├── opentofu/
│   │   ├── versions.tf
│   │   ├── providers.tf
│   │   ├── main.tf
│   │   ├── variables.tf
│   │   ├── outputs.tf
│   │   └── backend.tf
│   └── nixos/
│       ├── flake.nix
│       ├── flake.lock
│       ├── hosts/fantasy-gm.nix
│       ├── modules/openclaw.nix
│       ├── modules/fantasy-services.nix
│       ├── modules/backups.nix
│       └── secrets/
│
├── data/                 # runtime only; gitignored
├── fixtures/             # sanitized ESPN request/response fixtures
├── docs/
├── pyproject.toml        # uv workspace/root tooling
├── uv.lock
├── justfile or Makefile
└── README.md
```

### 6.1 Why one repository

A monorepo allows one atomic change when:

- ESPN response models change.
- An MCP tool schema changes.
- A skill needs updated tool instructions.
- The event watcher needs the same normalized model.
- A deterministic calculation needs to be exposed through the tools server.
- Integration fixtures and tests need to evolve together.

Each subproject should still be independently packageable and testable. Extraction of `espn-fantasy` and `espn-fantasy-mcp` into a public repository is deferred until there is an actual external consumer.

---

## 7. Infrastructure and Reproducible Deployment

### 7.1 Hosting model

Use one small, stateful VPS rather than a dedicated physical machine or ephemeral runner.

Initial sizing target:

```text
2 vCPU
2-4 GB RAM
20-40 GB persistent disk
No GPU
```

The exact cloud provider is not yet selected. Any provider with reliable snapshots, a supported OpenTofu provider and basic Linux VPS offerings is acceptable.

### 7.2 OpenTofu

OpenTofu is a community-governed Terraform fork. It retains broad Terraform configuration compatibility, so existing Terraform experience transfers directly, while retaining open-source governance. [12]

OpenTofu should manage:

- VPS instance.
- Persistent disk/volume.
- Network and firewall rules.
- Static IP if useful.
- DNS only if later required.
- Snapshot or backup policy.
- Object-storage bucket for encrypted backups if selected.
- Provider-specific IAM or service identity.

Expected workflow:

```bash
tofu init
tofu plan
tofu apply
```

### 7.3 NixOS and nix-openclaw

Use NixOS plus the first-party `nix-openclaw` integration to make host setup declarative and pinned. Nix mode makes OpenClaw configuration immutable from the runtime, disables self-mutating install/update flows and expects changes to come through Nix configuration. [9]

NixOS should define:

- OS version and packages.
- OpenClaw pinned release.
- Node/runtime dependencies.
- Python and `uv` environment.
- Checkout or packaged build of the monorepo.
- Service users and groups.
- The four systemd services.
- Service environment and secret-file paths.
- Loopback ports.
- Restart policy and health checks.
- Backup timers.
- Log retention.

### 7.4 Secrets

Use an encrypted declarative secret mechanism such as `sops-nix` or `agenix`.

Secrets include:

- Telegram bot token.
- ESPN `SWID`.
- ESPN `espn_s2`.
- OpenClaw Gateway token/credentials.
- Projection/news API keys added later.
- Optional API-key fallback credentials.

The ESPN cookies must only be readable by the ESPN client/MCP service user. They must never be inserted into prompts, model-visible files or logs.

Subscription OAuth/CLI credentials are mutable runtime state. Rebuild options:

1. Restore encrypted OpenClaw/auth state from backup.
2. Reauthenticate after rebuild.

### 7.5 Recovery objective

The VM should be deletable and reproducible quickly:

```text
OpenTofu recreates infrastructure.
NixOS restores software and configuration.
Git restores project code, skills and strategy.
Secret management restores static credentials.
Optional backup restores OpenClaw conversation/auth/runtime state.
```

A rebuild without mutable backup should still produce a functioning new assistant, but it may lack prior conversation memory, runtime cron history and subscription-auth state.

### 7.6 Backups

Nightly encrypted backups should include:

- OpenClaw mutable state directory and its SQLite state.
- OpenClaw auth profiles if permitted by the chosen backup method.
- Fantasy-events SQLite state.
- Any locally edited workspace memory that is not committed.

OpenClaw provides backup support for consistent state capture; integrate it with a systemd timer and remote encrypted storage. Mutable state is backup/restore data, not declarative configuration.

---

## 8. OpenClaw Runtime Configuration

### 8.1 Why OpenClaw

OpenClaw provides the maintained host layer that otherwise would require substantial custom work:

- Telegram adapter.
- One rolling main conversation across direct-message surfaces.
- Persistent sessions and memory layers.
- Background tasks and result routing.
- Queue steering.
- Skills and slash commands.
- MCP client support, including Streamable HTTP.
- Cron scheduling.
- Subscription-backed OpenAI Codex auth and Anthropic Claude CLI reuse. [1][3][4][5][6][8]

### 8.2 Main session

Use one main assistant session, expected key:

```text
agent:main:main
```

All normal Telegram DMs, scheduled notices and fantasy event notifications should flow into or report to this main session. This preserves the appearance and reality of talking to one assistant. [1]

Do not create separate visible sessions for routine lineup, waiver or event workflows initially.

Isolated sessions remain an optional future optimization for unusually large background tasks, such as exhaustively generating trade ideas across the entire league. Any such result should be announced back to the main session.

### 8.3 Telegram behavior

Telegram should support:

- Ordinary natural conversation.
- Native skill commands.
- Status and model commands.
- Approval buttons where useful.
- Typed approvals such as "yes, do it."
- `/stop` for active work.
- `/queue` or explicit steering controls when desired.
- Notifications from scheduled and event-driven workflows.

OpenClaw registers user-invocable skills as commands on Telegram when native skill commands are enabled. [5][6]

### 8.4 Queue mode

Use `steer` as the default queue mode for Telegram and event delivery.

When a new prompt arrives during an active run, OpenClaw does not interrupt a tool call already in progress. It completes the current tool-call batch, drains queued steering messages, appends them before the next LLM call and lets the model reconsider with the latest input. [2]

This directly addresses cases such as:

```text
Agent begins evaluating a trade.
The owner says not to include a certain player.
A league event arrives showing that the target manager made a roster move.
The next model decision sees both updates.
```

No custom debounce will be implemented initially. The event service emits meaningful state transitions immediately. Repeated identical polls generate no new events because the saved source state has not changed.

### 8.5 Models and subscription auth

OpenClaw supports ChatGPT/Codex subscription OAuth and Anthropic Claude CLI reuse. [8]

Initial policy:

- Use a flagship reasoning model for substantive fantasy work.
- Keep provider/model selectable through OpenClaw configuration and `/model`.
- Do not build provider-neutral custom orchestration.
- Instrument usage before considering smaller models.
- Prefer subscription usage initially if reliable enough, with an optional API-key fallback later.

Candidate initial models:

```text
OpenAI GPT-5.6 Sol through Codex subscription auth
Anthropic Claude Opus 4.8 through Claude CLI/subscription auth
```

The exact primary model remains an implementation-time decision. The architecture supports switching without changing ESPN or event code.

---

## 9. ESPN Fantasy Integration

### 9.1 API status

ESPN does not provide a stable, public, supported Fantasy developer API. Its website and app use undocumented JSON endpoints. The established `espn-api` Python library demonstrates private-league access using `SWID` and `espn_s2`, and exposes many read operations. [13]

The project should use `espn-api` as:

- Reference implementation.
- Endpoint/view discovery aid.
- Behavioral comparison target.
- Source of test ideas.

Do not tightly couple the domain model to the library. Implement only the required functionality in a custom `espn-fantasy` package.

### 9.2 Authentication

Private league requests use:

```text
SWID
espn_s2
```

Treat `espn_s2` as a bearer-like account credential and `SWID` as sensitive account metadata. The credentials are not scoped read-only keys; the same authenticated session can potentially authorize writes.

Requirements:

- Store credentials in secret files/environment visible only to the ESPN service.
- Redact them from all logs.
- Add a credential-health tool/check.
- Notify the owner when authentication fails or appears expired.
- Provide a documented manual replacement process.

### 9.3 Read surface

Planned semantic tools:

```text
espn_get_league_overview
espn_get_league_settings
espn_get_standings
espn_get_team
espn_get_roster
espn_get_all_rosters
espn_get_matchups
espn_get_schedule
espn_get_free_agents
espn_get_player
espn_get_recent_activity
espn_get_transactions
espn_get_pending_transactions
espn_get_trade_inbox
espn_get_draft_results
espn_get_auth_status
```

The model should not receive a generic `send_espn_request` tool.

### 9.4 Write surface

Planned semantic write tools:

```text
espn_set_lineup
espn_add_free_agent
espn_drop_player
espn_add_drop
espn_submit_waiver_claim
espn_submit_faab_claim
espn_propose_trade
espn_cancel_trade
espn_accept_trade
espn_reject_trade
```

Potential later additions:

```text
espn_reorder_waiver_claims
espn_modify_trade
espn_cancel_waiver_claim
```

Write implementation strategy:

1. Use browser developer tools to capture the exact ESPN web requests for each operation.
2. Store sanitized request/response fixtures.
3. Model the payload with typed schemas.
4. Implement deterministic validation.
5. Add dry-run tests.
6. Test against a low-risk league action.
7. Keep endpoint-specific wire details hidden from the model.

### 9.5 State/version validation

Write tools should reload relevant state immediately before submission. Where practical, accept expected state identifiers:

```json
{
  "scoring_period": 7,
  "expected_roster_fingerprint": "...",
  "changes": [
    {"player_id": 123, "to_slot": "FLEX"}
  ]
}
```

If the current state differs materially, return a conflict result and let the model reconsider.

This is a lightweight stale-state guard, not a formal approval workflow.

### 9.6 League activity and transactions

The established wrapper exposes a real chronological activity surface and richer transaction views:

- Recent communication activity for completed additions, drops, successful waivers and trades.
- `mTransactions2` for richer transaction status/details.
- Pending transaction views for accepted-but-not-completed or otherwise pending activity. [14]

Use three complementary sources:

```text
Recent activity feed
    completed adds, drops, waiver wins and completed trades

Pending transactions
    pending or review-stage trades and related state

State snapshots
    lineups, current rosters, trade inbox and anything not represented in activity
```

The exact ESPN behavior must be verified against the current league and season because the endpoints are undocumented.

---

## 10. MCP Design

### 10.1 Transport

Run both MCP services as independent localhost services using official MCP Streamable HTTP transport:

```text
ESPN MCP:         http://127.0.0.1:8765/mcp
Fantasy Tools:    http://127.0.0.1:8766/mcp
```

Streamable HTTP is official MCP, not a custom API. It allows an independent process to serve MCP requests and optional server-to-client protocol traffic. Bind only to loopback and validate origins as required by the protocol guidance. [4][10]

OpenClaw MCP configuration should use tool filters so the fantasy agent receives only intended tools.

### 10.2 Why separate ESPN and Fantasy Tools MCP services

**ESPN Fantasy MCP** has a clear, reusable purpose:

- Authenticate to ESPN Fantasy.
- Read ESPN Fantasy state.
- Perform ESPN Fantasy actions.

**Fantasy Tools MCP** contains generic deterministic calculations:

- Lineup optimization.
- Scoring.
- Scenario comparison.
- Trade/waiver analysis.

This split makes the ESPN service plausibly publishable without bundling owner-specific strategy or event behavior.

The two services remain in one repository and may share libraries, development tooling and CI.

### 10.3 Tools versus skills

A tool is executable code exposed to the model with a name, description and typed input schema. The model chooses a tool and supplies structured arguments. OpenClaw executes it and returns the result.

A skill is a Markdown workflow explaining:

- When the workflow applies.
- Which tools to call.
- In what sequence.
- What judgments to make.
- What approval rules apply.

OpenClaw describes tools as callable actions and skills as instruction packs that teach repeatable workflows. [5]

### 10.4 MCP resources

Resources may be exposed for interoperability, for example:

```text
fantasy://league/current
fantasy://team/owner
fantasy://activity/recent
```

They are optional and not central to the design.

MCP resource subscriptions only notify a connected client that a subscribed resource changed and may need to be reread. They do not inherently choose an OpenClaw session, start an agent turn, deliver to Telegram or select `steer`. [11]

Therefore, resource notifications will not be used for league event delivery.

---

## 11. Deterministic Fantasy Engine

### 11.1 Purpose

The `fantasy-engine` package handles calculations that code can perform more reliably and cheaply than an LLM.

The model remains responsible for judgment and synthesis; the engine provides legal alternatives and quantitative evidence.

### 11.2 Shared logic examples

#### Player identity normalization

Map ESPN player IDs, external projection IDs and news-source identities to a canonical player record.

Used by:

- ESPN MCP output.
- Event watcher player matching.
- Projection imports.
- Lineup and trade tools.

#### League scoring

```python
score_projection(stats, league_scoring_rules)
```

Used by:

- Lineup optimization.
- Waiver ranking.
- Trade analysis.
- Materiality checks for news/events.

#### Eligibility and legal lineup enumeration

```python
enumerate_legal_lineups(
    roster,
    slot_rules,
    locked_players,
    eligibility,
)
```

Used by:

- Lineup optimizer.
- Lineup validation.
- Empty/invalid lineup event detection.
- Pre-write validation.

#### Player lock and game-time rules

```python
is_player_locked(player, scoring_period, now)
```

Used by:

- Lineup tools.
- Transaction validation.
- Pre-kickoff checks.
- Candidate lineup generation.

#### State fingerprints

```python
fingerprint_roster_state(league_state)
```

Used by:

- Event diffing.
- Stale write detection.
- Reasoning/tool result metadata.

#### Scenario comparison

```python
compare_lineups(
    lineups,
    projections,
    injury_scenarios,
)
```

Used by:

- Lineup audits.
- Floor/ceiling decisions.
- Late-swap planning.
- Trade/waiver roster impact.

### 11.3 Planned Fantasy Tools MCP surface

```text
fantasy_optimize_current_lineup
fantasy_enumerate_legal_lineups
fantasy_compare_lineup_scenarios
fantasy_validate_lineup_change
fantasy_score_projection
fantasy_rank_available_players
fantasy_evaluate_trade
fantasy_enumerate_trade_packages
fantasy_calculate_roster_surplus
fantasy_validate_transaction
```

Example output:

```json
{
  "current_projected_points": 118.4,
  "candidate_lineups": [
    {
      "rank": 1,
      "projected_points": 122.1,
      "floor": 103.2,
      "ceiling": 146.8,
      "changes": [
        {
          "bench_player_id": 111,
          "start_player_id": 222,
          "slot": "FLEX"
        }
      ]
    }
  ],
  "constraints": {
    "locked_players_preserved": true,
    "eligibility_validated": true
  },
  "source_state_fingerprint": "..."
}
```

The model should treat optimizer output as strong evidence, not an unquestionable final answer.

---

## 12. Skills and Prompt Architecture

### 12.1 Global instructions

`AGENTS.md`, `fantasy-policy.md` and `preferences.md` define persistent behavior:

- Identity and role: personal fantasy GM.
- League and owner context.
- Approval policy.
- Risk tolerance.
- Preferred communication style.
- Requirement to reload current state before important decisions.
- Requirement to revalidate immediately before writes.
- Requirement to use deterministic tools for lineup enumeration and calculations.
- Protected-player and autonomy policies.
- How to respond to thin event payloads.

### 12.2 Strategy documents

Curated strategy belongs in versioned Markdown, not one giant system prompt:

```text
strategy/lineup.md
strategy/waivers.md
strategy/trades.md
strategy/roster-construction.md
```

These should eventually synthesize selected fantasy guides and the owner's preferences. Keep stable principles separate from current player/news data.

### 12.3 Skills

Skills are reusable procedures, not events. The same skill can be invoked manually, by a scheduled event or by a detected league change.

Initial skills:

#### `audit-lineup`

- Read current scoring period, settings, roster, lineup, locks and opponent.
- Call deterministic lineup optimizer.
- Investigate meaningful differences.
- Consider injury uncertainty, floor/ceiling, late-swap flexibility and game times.
- Recommend only material changes.
- Ask for approval before writing unless explicitly allowed.

#### `emergency-lineup`

- Handle out/inactive/late-breaking starter concerns.
- Reload state immediately.
- Check locks and candidate replacements.
- Favor speed and clear exact recommendations.
- Ask for approval unless a narrow emergency autonomy rule applies.

#### `waiver-review`

- Read scoring/settings, roster needs, free agents, waiver rules and FAAB.
- Rank candidate acquisitions.
- Construct ordered claims and possible drops.
- Discuss budget and roster strategy.
- Require approval before submitting.

#### `find-trades`

- Inspect all rosters and team needs.
- Identify realistic counterparties.
- Use trade-package analysis.
- Prefer mutually plausible offers rather than one-sided value extraction.
- Present options and negotiate with the owner before submitting.

#### `evaluate-trade`

- Read exact offer and both rosters.
- Compare short-term, rest-of-season and playoff impact.
- Consider positional replacement, schedule and risk.
- Require approval before accepting/rejecting/countering.

#### `weekly-plan`

- Review lineup, waivers, upcoming byes, roster weaknesses and trades.
- Produce a prioritized action plan.

#### `league-event-review`

- Interpret a thin event envelope.
- Reload current authoritative state.
- Select or invoke the appropriate more specific workflow.
- Notify only when actionable or interesting under configured policy.

### 12.4 Example skill skeleton

```markdown
---
name: audit-lineup
description: Review the owner's current ESPN lineup and identify beneficial changes.
user-invocable: true
---

# Lineup audit

1. Call `espn_get_league_settings`, `espn_get_roster`, and the relevant
   matchup/lock tools for the current scoring period.
2. Call `fantasy_optimize_current_lineup`.
3. Investigate material disagreements between the current lineup and the
   top candidates.
4. Consider injury uncertainty, game timing, floor, ceiling and late-swap
   flexibility.
5. Explain the recommendation concisely.
6. Before calling `espn_set_lineup`, describe the exact action and obtain
   the owner's explicit approval unless the current autonomy policy permits it.
7. Reload state and validate immediately before the write.
```

OpenClaw loads workspace skills and exposes user-invocable skills through slash commands, including on Telegram. [5][6]

---

## 13. Event and Trigger System

### 13.1 Long-running service

Use one async long-running `fantasy-events` process rather than infrastructure-level pollers. This gives flexibility for future WebSockets, webhooks and streaming sources.

Conceptual main loop:

```python
async def main() -> None:
    await asyncio.gather(
        watch_espn_state(),
        watch_espn_activity(),
        watch_pending_transactions(),
        watch_external_news_when_added(),
    )
```

The service is supervised by systemd and restarts automatically.

### 13.2 Event sources

Initial ESPN sources:

1. **Relevant state snapshot**
   - Rosters.
   - Lineups.
   - Matchups.
   - Trade inbox/pending state.
   - Player/status fields ESPN exposes.

2. **Recent activity feed**
   - Adds.
   - Drops.
   - Successful waiver activity.
   - Completed trades.

3. **Richer transaction view**
   - Transaction type/status/details.
   - Useful diagnostic data.

4. **Pending transactions**
   - Pending/review-stage trade state.

Later sources:

- Player news/injury APIs.
- Official practice reports.
- Depth-chart sources.
- Projection providers.
- Weather/odds if useful.
- WebSockets or webhooks where available.

### 13.3 Diff behavior

The state watcher naturally deduplicates by comparing current state to the last successfully delivered snapshot.

```python
previous = load_snapshot()
current = await fetch_current_state()
events = diff(previous, current)
```

No event is emitted when nothing changed.

Activity entries should be processed oldest-unseen-first using the ESPN topic/transaction ID when available, or a stable normalized hash when not.

### 13.4 Event payloads

Events should be thin. They describe what happened, not the entire reasoning procedure.

```text
FANTASY_EVENT
schema_version: 1
type: STARTER_STATUS_CHANGED
priority: high
event_id: espn:123456:week7:player4427366:status:OUT
observed_at: 2026-10-18T11:43:02-04:00
league_id: 123456
scoring_period: 7
player_id: 4427366
previous_status: QUESTIONABLE
current_status: OUT
requested_workflow: emergency-lineup

Reload current ESPN state before reasoning. This event may supersede an
older observation about the same player.
```

Other event types:

```text
ROSTER_CHANGED
LINEUP_CHANGED
TRADE_RECEIVED
TRADE_STATUS_CHANGED
PLAYER_ADDED
PLAYER_DROPPED
WAIVER_PROCESSED
TRADE_COMPLETED
AUTH_FAILED
RECONCILE_LINEUP_STATE
```

### 13.5 Delivery to OpenClaw

The event service calls OpenClaw Gateway `chat.send`:

```json
{
  "sessionKey": "agent:main:main",
  "message": "FANTASY_EVENT ...",
  "queueMode": "steer",
  "idempotencyKey": "espn:123456:week7:player4427366:status:OUT"
}
```

Gateway side-effecting calls require idempotency keys, and `chat.send` supports `steer`, `followup`, `collect` and `interrupt`. [7]

### 13.6 Reliability: send before save

Initial delivery algorithm:

```python
previous = load_snapshot()
current = await fetch_current_state()
events = diff(previous, current)

for event in events:
    await send_to_openclaw(
        event,
        queue_mode="steer",
        idempotency_key=event.id,
    )

save_snapshot(current)
```

Behavior:

- If Gateway delivery fails, do not save the new snapshot/cursor. Retry on the next loop.
- If Gateway acknowledges and the process crashes before save, the next loop resends the same stable idempotency key; Gateway should deduplicate the side effect.
- If OpenClaw is unavailable for a period, the watcher will eventually send the transition from last delivered state to newest state.

No transactional outbox initially.

Add an outbox only if experience shows a need for:

- Persisting a large backlog while OpenClaw is down.
- Inspecting/replaying individual pending events.
- Continuing source-cursor advancement independently of delivery.
- Strict ordering across several independent sources.

### 13.7 No debounce

Do not add latency or a custom debounce initially.

Use:

- Source-state diffs for deduplication.
- Activity cursors for individual transactions.
- Stable event IDs for retry idempotency.
- OpenClaw `steer` for mid-run relevance updates.
- Narrow tools and pre-write state refresh to limit stale actions.

---

## 14. OpenClaw Cron and Scheduled Work

OpenClaw cron runs inside the Gateway, persists jobs and run history, and supports main, isolated, current and named sessions. Main-session jobs can enqueue a system event and wake the agent; isolated jobs run a fresh agent turn. [3]

Use OpenClaw cron for assistant-level schedules such as:

```text
Tuesday waiver review
Thursday lineup audit
Sunday morning lineup audit
Pre-kickoff lineup check
Weekly recap and forward plan
One-off reminders created during chat
```

Preference:

- Target the main session for normal fantasy workflows so follow-up conversation remains coherent.
- Use isolated runs only for intentionally large background analyses.
- Deliver all user-facing output to the main Telegram chat.

Keep static recurring jobs declared in version control through a schedule manifest and an idempotent reconciliation step, rather than relying solely on manual runtime creation.

Example manifest:

```yaml
jobs:
  - id: thursday-lineup
    schedule: "0 19 * * 4"
    timezone: America/New_York
    session: main
    message: >
      Run the audit-lineup skill for the current scoring period. Notify the owner
      only when there is an actionable concern or meaningful decision.
```

The exact schedule should be finalized when the league's waiver and kickoff timing are known.

Systemd timers remain appropriate for infrastructure tasks such as backups, not for core fantasy event monitoring.

---

## 15. Conversation, Notifications and Approvals

### 15.1 One-assistant experience

The owner should perceive one assistant:

- Normal Telegram messages enter the main session.
- Scheduled work targets or reports into the main session.
- Detected events are steered into the main session.
- Button approvals become normal user messages in the same session.
- Background/isolated work, if later used, reports back to the main session.

There is no permanently consuming model process while idle. OpenClaw Gateway and the custom services remain alive; model turns occur only when messages/events/tasks require them.

### 15.2 Approval interaction

Example:

```text
Assistant:
I recommend starting Player A over Player B in FLEX. Player A is the top legal
lineup by 2.7 projected points and keeps the later game in the bench slot.
Should I make that exact change?

[Make change] [Leave lineup] [Discuss]
```

Button callback message:

```text
The authorized user selected "Make change." This approves the exact lineup change described
in the assistant's immediately previous message.
```

Typed approval is also valid:

```text
Yeah, do it.
```

Instructions must require re-asking when the action is not clearly identified.

### 15.3 Runtime guardrails

Use OpenClaw tool policy/runtime approval facilities where useful, but do not depend on a fantasy-specific approval classifier.

Recommended baseline:

- Read tools allowed.
- Write tools visible only to the fantasy agent.
- Raw shell/browser access minimized or disabled for normal operation.
- ESPN write tools require the model to follow the explicit-approval instruction.
- Drop, trade acceptance and FAAB actions remain particularly conservative.

---

## 16. Persistence and Memory

### 16.1 Human-editable knowledge

Use Markdown/YAML for:

- Strategy.
- Preferences.
- Protected-player rules.
- Autonomy policy.
- League-specific notes.
- Skill instructions.
- Static cron manifest.

These live in Git.

### 16.2 OpenClaw state

OpenClaw manages:

- Conversation transcripts.
- Main session state.
- Compaction/memory layers.
- Cron runtime history.
- Auth profiles.
- Background task records.

Back up this state; do not attempt to reproduce conversation history declaratively.

### 16.3 Fantasy-events SQLite

Use a small SQLite file for operational source state:

```text
state_snapshots
activity_cursors
pending_transaction_cursors
source_health
```

An initial schema can remain very small. SQLite is preferable to ad hoc JSON because it provides atomic updates and queryability without operating a database server.

No Postgres is needed.

---

## 17. Security Model

### 17.1 Network

- Bind MCP endpoints to `127.0.0.1` only.
- Bind OpenClaw control/Gateway interfaces to loopback or a private overlay unless external access is specifically required.
- Access administration through SSH or Tailscale.
- Do not expose ESPN MCP publicly.

### 17.2 Credential isolation

- ESPN cookies are available only to the ESPN client/MCP service.
- The model receives semantic tool access, not cookie values.
- Event service may use a read-only or same internal ESPN client credential depending on implementation, but never model-visible secrets.
- Redact authorization headers and cookies from logs and fixtures.

### 17.3 Tool surface

- No generic arbitrary ESPN HTTP tool.
- No generic arbitrary transaction payload tool.
- Prefer narrow semantic write tools.
- Filter OpenClaw's MCP tool exposure.
- Keep system shell/elevated tools out of normal fantasy workflows.

### 17.4 ESPN instability

The ESPN API is undocumented and may change without notice. Mitigations:

- Isolate ESPN behavior in one package.
- Maintain sanitized fixtures.
- Add contract tests.
- Detect authentication/API shape failures clearly.
- Keep write operations small and observable.
- Pin the current season/year explicitly.

---

## 18. Testing Strategy

### 18.1 Unit tests

`espn-fantasy`:

- Response parsing.
- Auth/cookie handling without exposing values.
- Transaction payload generation.
- Error normalization.
- Activity parsing.

`fantasy-engine`:

- Scoring rules.
- Eligibility.
- Locked players.
- Legal lineup enumeration.
- Optimizer objective modes.
- Scenario comparison.
- State fingerprints.

`fantasy-events`:

- Snapshot diffs.
- Activity cursors.
- Stable event IDs.
- Send-before-save behavior.
- Retry behavior.
- Gateway payloads.

### 18.2 Fixtures

Capture and sanitize:

- League settings.
- Rosters.
- Matchups.
- Free-agent search responses.
- Recent activity.
- Transactions and pending transactions.
- Every supported write request and response.

No credentials, personal email addresses or private league chat content should enter committed fixtures.

### 18.3 Integration tests

- OpenClaw can list tools from both MCP services.
- Read-only league queries work end-to-end.
- Skill invocation calls expected tools.
- Event service can steer a test session.
- Stable idempotency key avoids duplicate sends.
- Lineup write works in dry-run and then low-risk live test.
- Authentication failure sends a clear notification.

### 18.4 Live-write rollout

Recommended order:

1. Read-only.
2. Lineup change dry-run.
3. One reversible lineup change.
4. Add without drop if league allows.
5. Add/drop.
6. Waiver/FAAB.
7. Trade proposal.
8. Trade response.

---

## 19. Observability and Operations

Use structured logs for all custom services.

Log fields should include:

```text
timestamp
service
operation
event_id
league_id
scoring_period
ESPN request category (not secret URL/query if sensitive)
source state fingerprint
OpenClaw session key
Gateway acknowledgement/error
write action result
```

Never log:

```text
espn_s2
SWID in full
Authorization headers
OpenClaw auth tokens
subscription refresh tokens
```

Operational commands/checks should include:

```text
openclaw status
openclaw mcp status --verbose
openclaw mcp doctor --probe
systemctl status openclaw-gateway
systemctl status espn-fantasy-mcp
systemctl status fantasy-tools-mcp
systemctl status fantasy-events
journalctl -u <service>
```

Add simple health endpoints or systemd watchdog behavior if useful after the basic deployment works.

---

## 20. Implementation Phases

### Phase 0 - Repository and infrastructure skeleton

- Create monorepo and Python workspace.
- Create OpenTofu configuration.
- Create NixOS flake/modules.
- Add encrypted secret scaffolding.
- Provision the VPS.
- Install pinned OpenClaw through nix-openclaw.

**Exit criteria:** Reproducible VM with OpenClaw Gateway running.

### Phase 1 - Telegram and main session

- Configure private Telegram channel/bot.
- Configure one main session.
- Configure a flagship subscription-backed model.
- Verify normal conversation, `/model`, `/status`, `/stop` and `steer` behavior.
- Add baseline global fantasy instructions.

**Exit criteria:** The owner can reliably talk to one OpenClaw assistant from Telegram.

### Phase 2 - ESPN read package and MCP

- Implement auth and league client.
- Implement settings, teams, rosters, matchups, free agents and players.
- Implement activity, transactions and pending transaction reads.
- Expose read tools via Streamable HTTP MCP.
- Add fixtures and tests.

**Exit criteria:** OpenClaw can answer detailed live questions about the private league.

### Phase 3 - Initial skills and read-only assistant

- Implement `audit-lineup`, `waiver-review`, `find-trades` and `evaluate-trade` skills.
- Add strategy documents.
- Verify native Telegram skill commands.
- Refine prompts based on real conversations.

**Exit criteria:** Useful read-only fantasy GM experience.

### Phase 4 - ESPN lineup writes

- Capture lineup-change requests.
- Implement typed payloads and validation.
- Add dry-run mode.
- Implement conversational approval instructions.
- Test reversible live lineup changes.

**Exit criteria:** Assistant can safely perform approved lineup changes.

### Phase 5 - Deterministic fantasy engine

- Implement identity, scoring, eligibility and locks.
- Implement legal lineup enumeration and optimization.
- Expose through Fantasy Tools MCP.
- Update lineup skill to use optimizer.

**Exit criteria:** Lineup recommendations are backed by deterministic legal permutation analysis.

### Phase 6 - Long-running fantasy events

- Implement state snapshots and diffs.
- Implement recent activity and pending transaction cursors.
- Implement Gateway client with `queueMode: steer` and stable idempotency keys.
- Implement send-before-save retry behavior.
- Add authentication health notification.

**Exit criteria:** League changes appear in the main Telegram conversation without duplicate polling noise.

### Phase 7 - Transactions and trades

- Add/drop.
- Waiver claims and FAAB.
- Trade proposal/cancel/accept/reject.
- Expand transaction validation and audit logging.

**Exit criteria:** Full approved ESPN management capability.

### Phase 8 - Scheduled workflows

- Declare/reconcile OpenClaw cron jobs.
- Add Tuesday/Thursday/Sunday workflows.
- Tune notification thresholds.

**Exit criteria:** Regular league management happens proactively.

### Phase 9 - Current football data

- Select projection and news/injury sources.
- Implement canonical player identity mapping.
- Add current-status watcher(s).
- Extend optimizer and trade analysis.

**Exit criteria:** Decisions use current football information, not only ESPN league state.

### Phase 10 - Limited autonomy

- Review a season of recommendations and approvals.
- Define only narrow autonomous policies that have proven reliable.
- Example: replace an officially inactive starter shortly before kickoff under explicit constraints.

**Exit criteria:** Small, bounded autonomous actions with clear auditability.

---

## 21. Acceptance Criteria for the First Useful Release

The first useful release should satisfy all of the following:

- The VM is reproducibly provisioned with OpenTofu and NixOS.
- OpenClaw runs as a supervised service.
- Telegram conversation lands in one main session.
- A flagship subscription-backed model is operational.
- ESPN credentials are isolated from the model.
- OpenClaw can list and call ESPN MCP read tools.
- The owner can ask about league settings, all rosters, current matchup, free agents, activity and trades.
- `/audit-lineup` produces a live, coherent recommendation.
- The assistant requests natural-language approval before writes.
- At least one approved lineup change works end-to-end.
- The event service detects a real or fixture-based league change and steers the main session.
- Repeated unchanged polls produce no notifications.
- A failed Gateway send does not advance the source snapshot.
- A repeated send uses the same idempotency key.
- Services restart after reboot.
- State and secrets have documented backup/recovery paths.

---

## 22. Risks and Mitigations

| Risk | Mitigation |
|---|---|
| ESPN changes undocumented endpoints | Isolated client package, fixtures, health checks and contract tests |
| ESPN cookies expire | Auth-health checks and Telegram alert with replacement instructions |
| Write payload behaves differently by league settings | Capture from the actual league, typed schemas, dry-run and incremental rollout |
| Model acts without intended approval | Strong global/skill instructions, narrow write tools, runtime approval policy where available |
| Stale reasoning during rapid changes | `steer`, narrow tool calls, reload before analysis and revalidate before writes |
| Duplicate event after crash | Stable Gateway idempotency key and send-before-save |
| Event lost in a pure state diff | Read ESPN activity/transactions in addition to snapshots |
| OpenClaw unavailable | Do not advance source snapshot/cursor; retry next cycle |
| Subscription quota exhausted | Configurable provider/model and optional API-key fallback |
| Rebuild loses conversation memory | Encrypted OpenClaw-state backups; system still functions fresh without them |
| Over-generalization slows implementation | Personal ESPN-first scope; no generic platform abstraction yet |

---

## 23. Open Decisions

These choices were intentionally not finalized:

1. **Cloud provider and region.**
2. **Exact primary model:** GPT-5.6 Sol versus Claude Opus 4.8 or another available flagship.
3. **API-key fallback policy and monthly cost ceiling.**
4. **Exact ESPN polling interval.** Likely a few minutes, tuned around game windows.
5. **Exact scheduled workflow times.** Depends on league waivers and kickoff habits.
6. **Projection, injury and news sources.**
7. **Initial autonomous-action allowlist.** Probably none or extremely narrow.
8. **Whether/when to publish the ESPN packages separately.**
9. **Whether Fantasy Tools MCP needs its own OS user/process from day one or only a separate logical service/package.**
10. **How much long-term league-manager behavior should be kept as structured data versus Markdown notes.**

These do not block the initial architecture.

---

## 24. First Instructions for the Implementing Agent

The next agent should begin with the following sequence:

1. Read this document in full and preserve the explicit rejected approaches.
2. Verify the latest stable OpenClaw, nix-openclaw, OpenTofu and MCP SDK versions before pinning them.
3. Create the monorepo skeleton and dependency boundaries exactly enough to prevent ESPN wire details from leaking into skills or events.
4. Build the OpenTofu/NixOS infrastructure skeleton and prove a reproducible OpenClaw + Telegram deployment before writing substantial fantasy logic.
5. Implement ESPN reads before writes.
6. Use `espn-api` as inspiration and comparison, not as the permanent domain model.
7. Capture sanitized live fixtures from the owner's actual league.
8. Keep event delivery through OpenClaw Gateway `chat.send(queueMode=steer)`, not MCP resources.
9. Do not add a debounce or outbox unless a demonstrated failure mode requires one.
10. Keep all services on loopback and all secrets outside model-visible context.
11. Add tests as endpoint behavior is discovered, especially for writes.
12. Deliver the first useful vertical slice: Telegram -> OpenClaw -> ESPN read MCP -> `/audit-lineup` -> approved lineup write.

---

## Appendix A - Example OpenClaw MCP Configuration

```json5
{
  mcp: {
    servers: {
      "espn-fantasy": {
        url: "http://127.0.0.1:8765/mcp",
        transport: "streamable-http",
        connectionTimeoutMs: 5000,
        requestTimeoutMs: 30000,
        supportsParallelToolCalls: true,
        toolFilter: {
          include: ["espn_*"],
          exclude: []
        }
      },
      "fantasy-tools": {
        url: "http://127.0.0.1:8766/mcp",
        transport: "streamable-http",
        connectionTimeoutMs: 5000,
        requestTimeoutMs: 30000,
        supportsParallelToolCalls: true,
        toolFilter: {
          include: ["fantasy_*"],
          exclude: []
        }
      }
    }
  }
}
```

The exact OpenClaw schema should be verified against the pinned release.

---

## Appendix B - Example Systemd Service Roles

```text
openclaw-gateway.service
  User: openclaw
  State: /var/lib/openclaw
  Network: outbound Telegram/model providers; local MCP clients

espn-fantasy-mcp.service
  User: espn-mcp
  Listen: 127.0.0.1:8765
  Secrets: ESPN_SWID, ESPN_S2
  Restart: on-failure

fantasy-tools-mcp.service
  User: fantasy-tools
  Listen: 127.0.0.1:8766
  Secrets: projection keys only when later required
  Restart: on-failure

fantasy-events.service
  User: fantasy-events
  State: /var/lib/fantasy-events/events.sqlite
  Secrets: ESPN read credentials, OpenClaw Gateway credential
  Network: ESPN and future news sources; local Gateway
  Restart: always
```

Whether ESPN MCP and events share a service user/credential file is an implementation choice. Strict separation is preferable if it remains easy under NixOS.

---

## Appendix C - Example Event State Schema

```sql
CREATE TABLE state_snapshots (
    source TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE source_cursors (
    source TEXT PRIMARY KEY,
    cursor TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE source_health (
    source TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    detail TEXT,
    checked_at TEXT NOT NULL
);
```

No event-outbox table initially.

---

## Appendix D - Example ESPN Tool Contract

```json
{
  "name": "espn_set_lineup",
  "description": "Apply one or more legal lineup slot changes to the owner's ESPN team after explicit approval.",
  "inputSchema": {
    "type": "object",
    "properties": {
      "scoring_period": {"type": "integer"},
      "expected_roster_fingerprint": {"type": "string"},
      "changes": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "player_id": {"type": "integer"},
            "to_slot": {"type": "string"}
          },
          "required": ["player_id", "to_slot"]
        }
      }
    },
    "required": ["scoring_period", "changes"]
  }
}
```

The tool implementation, not the model, converts this semantic operation into ESPN's internal transaction payload.

---

## References

[1] OpenClaw, "The main session." https://docs.openclaw.ai/concepts/main-session  
[2] OpenClaw, "Steering queue." https://docs.openclaw.ai/concepts/queue-steering  
[3] OpenClaw, "Scheduled tasks" and cron CLI. https://docs.openclaw.ai/automation/cron-jobs and https://docs.openclaw.ai/cli/cron  
[4] OpenClaw, "MCP." https://docs.openclaw.ai/cli/mcp  
[5] OpenClaw, "Skills" and "Creating skills." https://docs.openclaw.ai/tools/skills and https://docs.openclaw.ai/tools/creating-skills  
[6] OpenClaw, "Slash commands." https://docs.openclaw.ai/tools/slash-commands  
[7] OpenClaw, "Gateway protocol." https://docs.openclaw.ai/gateway/protocol  
[8] OpenClaw, "OAuth" and provider authentication. https://docs.openclaw.ai/concepts/oauth  
[9] OpenClaw, "Nix." https://docs.openclaw.ai/nix  
[10] Model Context Protocol, "Transports." https://modelcontextprotocol.io/specification/2025-11-25/basic/transports  
[11] Model Context Protocol, "Resources." https://modelcontextprotocol.io/specification/2025-06-18/server/resources  
[12] OpenTofu, "Migrating to OpenTofu from Terraform." https://opentofu.org/docs/intro/migration/  
[13] cwendt94, `espn-api` repository. https://github.com/cwendt94/espn-api  
[14] cwendt94, `espn-api` football league transaction implementation (`mTransactions2` and related methods). https://github.com/cwendt94/espn-api/blob/master/espn_api/football/league.py

---

## End State

The intended end state is a maintained, reproducible personal fantasy football operating system:

```text
OpenClaw supplies the assistant, Telegram, sessions, steering, cron and MCP host.
The ESPN MCP supplies semantic league access and writes.
The Fantasy Tools MCP supplies deterministic calculations.
The event service observes the world and steers the same assistant when it changes.
Skills and strategy documents teach that assistant how the owner wants the team managed.
OpenTofu and NixOS make the machine disposable and reproducible.
```
