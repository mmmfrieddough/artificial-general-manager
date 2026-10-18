# ADR 0023: Use a conservative browser-compatible ESPN HTTP client

**Status:** Accepted  
**Date:** July 29, 2026  
**Amended by:** [ADR 0024](0024-three-mcp-shared-source-state.md) for shared
cross-process cache/freshness coordination,
[ADR 0093](0093-final-whistle-projection-snapshots.md) for ESPN's Site host, and
[ADR 0104](0104-polling-interval-paces-a-repeated-request.md) for what a
`Polling-Interval` holds back, and
[ADR 0109](0109-the-http-librarys-own-user-agent.md) for the `User-Agent`

## Context

The project calls unsupported browser-internal ESPN Fantasy endpoints for one
personal league. ESPN publishes no quota or supported client contract. Current
responses are delivered through CloudFront, but that fact does not reveal
whether optional WAF, bot, rate, or anomaly controls are enabled.

Current observations and the first-party Fantasy web client support ordinary
ETag revalidation and endpoint-specific pacing signals. Community clients
also succeed with conventional low-volume HTTP behavior. Conversely, a past
broad `403` was caused by endpoint migration, so status codes cannot safely be
treated as a single-purpose signal.

The client should minimize load and operational surprises without building an
evasion system or pretending to be a complete browser.

## Decision

The shared `espn-fantasy` HTTP adapter owns all ESPN transport policy for the
ESPN Fantasy MCP, Fantasy Events, and current-reference preparation.

It will:

- use one pinned, centrally configurable mainstream browser `User-Agent`,
  stable across requests and refreshed during normal maintenance;
- send the small set of meaningful current ESPN Fantasy application headers,
  including JSON accept/content headers and `X-Fantasy-Source` /
  `X-Fantasy-Platform`, plus an operation-specific filter where required;
- send only the required `SWID` and `espn_s2` cookies;
- omit fabricated browser navigation, client-hint, fetch-metadata, priority,
  and transport headers;
- use explicit timeouts, a conservative request budget, and bounded
  concurrency;
- cache eligible reads and use `If-None-Match` only for the exact normalized
  request associated with the cached ETag;
- honor valid `Retry-After` and endpoint-local `Polling-Interval` values;
- use capped exponential backoff with jitter and bounded retries only for
  retry-safe transient failures;
- cool down after repeated `429`, ambiguous `403`, or service failures;
- reconcile state rather than blindly retrying an unknown-outcome write; and
- expose secret-safe transport health and telemetry.

A `403` is ambiguous. Credential invalidation requires the separate
credential-health evidence in ADR 0022.

The initial deployment uses its stable VPS egress IP and validates the
required low-volume calls from that actual environment. It does not rotate
proxies or identities. Client behavior is vendor-neutral; no logic depends on
CloudFront-specific headers or products.

Each process may keep a short-lived hot cache and conservative local budget,
but eligible ESPN reads also use the shared persistent cache, freshness
contract, and expiring per-key refresh coordination selected by ADR 0024.
This prevents the ESPN MCP, Events, and reference preparation from performing
avoidable simultaneous refreshes without introducing an outbound broker.

## Consequences

- ESPN wire behavior remains consistent across interactive tools and the
  event watcher.
- Conditional requests reduce transferred data and are consistent with the
  current first-party client.
- A browser `User-Agent` is a compatibility choice, not a promise that the
  client reproduces a browser fingerprint.
- Exact request and polling limits remain empirical configuration rather than
  invented ESPN guarantees.
- The current header profile and cache behavior become seasonal/versioned
  contract evidence.
- Separate processes share successful state and coordinate refreshes through
  the local repository while retaining conservative budgets and schedule
  offsets.
- ESPN's terms and unsupported-interface risk remain consciously accepted for
  this low-volume personal project.

## Alternatives rejected

- Send unbounded plain requests and react only after blocking.
- Copy every header from one captured browser request.
- Rotate browser identities, cloud IPs, or residential proxies.
- Emulate TLS/device fingerprints, solve challenges, or bypass bot controls.
- Hard-code an undocumented ESPN quota or apply chat/presence polling values
  globally to league-state reads.
- Treat every `403` as credential expiration.
- Add a cross-process HTTP broker or distributed coordination service before
  the SQLite-backed cache and refresh lease prove insufficient.

Supporting evidence and revalidation triggers are in
`docs/research/espn-api-traffic-policy.md`.
