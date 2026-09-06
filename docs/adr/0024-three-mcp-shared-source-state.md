# ADR 0024: Use three agent-facing stdio MCP adapters over shared source state

**Status:** Accepted  
**Date:** July 29, 2026  
**Supersedes:** [ADR 0021](0021-single-league-stdio-mcp.md)  
**Amends:** The cross-process cache/coalescing decision in
[ADR 0023](0023-conservative-browser-compatible-espn-client.md)  
**Amended by:** [ADR 0062](0062-composed-tools-read-their-own-sources.md), for
which layer performs source reads on the agent's behalf  
**Source selection:** [ADR 0025](0025-zero-cost-football-status-sources.md)

## Context

The agent needs three materially different capability domains:

- ESPN Fantasy league data and actions;
- non-ESPN-Fantasy current football data; and
- pure deterministic fantasy calculations.

The current fantasy reference and Fantasy Events both need ESPN Fantasy and
later non-ESPN-Fantasy source data. Making them call MCP would turn a
model-facing protocol into the internal application API. Keeping separate
provider implementations in MCP, Events, and reference assembly would instead
duplicate parsing, authority, caching, rate policy, and failure behavior.

Continuous event monitoring and agent-owned stdio MCP children also have
different lifecycles. Events must remain alive while the agent is idle;
OpenClaw may cache or reap an MCP child. Converting the MCP servers to HTTP
solely for internal reuse would add ports, authentication, service discovery,
startup ordering, and serialization without a remote consumer.

Finally, ESPN Fantasy traffic now has several possible callers: the ESPN MCP,
Fantasy Events, and on-demand current-reference preparation. Per-process
caches alone would allow avoidable duplicate requests.

## Decision

Use three distinct agent-facing MCP adapters:

- **ESPN Fantasy MCP** uses only the ESPN Fantasy league API, exposes
  `espn_*` semantic reads/writes and connection maintenance, and imports
  `espn-fantasy`.
- **Fantasy Data MCP** exposes bounded semantic reads and explicit refreshes
  for approved current football data not sourced from the ESPN Fantasy league
  API, and imports `fantasy-data`.
- **Fantasy Tools MCP** exposes pure deterministic `fantasy_*` calculations,
  imports `fantasy-engine`, performs no source reads, and receives all input
  data from the agent.

The boundary follows the data product, not the corporate hostname. A general
NFL status or news source operated by ESPN but outside the ESPN Fantasy league
API belongs behind Fantasy Data MCP.

All three adapters use local stdio under OpenClaw ownership. They expose no
listening sockets and are not the internal service-to-service protocol. Only
servers and tools required by the released capability are visible to the
agent; Fantasy Data MCP need not be enabled before its NFL.com weekly-report
capability is released.

Provider integrations live in reusable application libraries:

- `espn-fantasy` owns ESPN Fantasy transport, parsing, semantic operations,
  and writes;
- `fantasy-data` owns approved non-ESPN-Fantasy provider adapters, normalized
  source records, and semantic source operations;
- `fantasy-engine` remains source-free and computational; and
- a shared project state/repository layer owns canonical current records,
  source health, cache metadata, identity joins, and refresh coordination.

Fantasy Events and current-reference preparation import the same application
libraries; they never call MCP. Fantasy Events monitors only fields needed by
defined event logic, persists normalized changes and event checkpoints, and
delivers thin events. The reference builder runs on demand before each outer
turn, reads canonical state locally, refreshes only missing or unacceptably
stale datasets, and renders the ephemeral reference. It does not continuously
rewrite a rendered reference file initially.

Every source fact rendered in the current reference must also be independently
retrievable through ESPN Fantasy MCP or Fantasy Data MCP. This is enforced at
the shared semantic-operation/canonical-record level rather than by making the
renderer call MCP.

Use a shared persistent cache and freshness contract to minimize ESPN Fantasy
traffic across processes. Cache identity includes the source, confirmed
league/season, semantic dataset, and relevant normalized parameters. Records
carry successful retrieval, provider update/ETag where available, observed
change, health, and freshness metadata. A short expiring per-key refresh lease
or equivalent SQLite coordination prevents simultaneous duplicate refreshes.
Callers state a maximum acceptable age; sufficiently fresh state is returned
locally, stale eligible state uses exact-request conditional revalidation,
and writes invalidate affected records.

`espn-fantasy` accepts an optional cache/repository interface so its ESPN
package and MCP adapter remain independently packageable. The AGM deployment
provides the shared SQLite-backed implementation; a future standalone consumer
may use another implementation or no persistent cache.

## Consequences

- The agent gets explicit, source-appropriate on-demand access to every
  retained current-reference fact.
- ESPN Fantasy MCP retains a clean potentially extractable identity.
- Fantasy Tools stays deterministic, reusable, credential-free, and easy to
  test.
- Events, reference assembly, and MCP reuse typed application behavior without
  protocol hops or duplicated provider integrations.
- Reference rendering is cheap and on demand; network work is freshness-aware
  and reuses persistent state rather than running continuously for the sake of
  a file.
- Shared cache coordination replaces the earlier per-process-cache-only
  assumption because multiple designed callers now exist.
- SQLite ownership and permissions must distinguish shared canonical
  source/cache state from Events-owned cursors and delivery checkpoints.
- The exact canonical schema, freshness ages, lease timing, and renderer hook
  remain implementation contracts and open questions.
- A future remote, multi-host, or multi-tenant deployment would require a new
  transport, authentication, coordination, and threat-model decision.

## Alternatives rejected

- Make Events or the reference builder call MCP.
- Convert the MCP adapters to Streamable HTTP merely to reuse them internally.
- Implement provider clients independently in MCP, Events, and reference
  assembly.
- Merge source retrieval and deterministic calculations into one server.
- Run continuous source refresh solely to keep a rendered reference file
  current.
- Put the continuous event watcher inside an OpenClaw-owned MCP child.
- Add a separate internal network broker before the SQLite-backed shared cache
  and refresh lease prove insufficient.
