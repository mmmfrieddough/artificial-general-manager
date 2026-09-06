# Healthchecks.io, as the deployment depends on it

**Research date:** September 6, 2026
**Scope:** the management API the deploy registers the liveness check with
and teardown retires it with, the pinging API the collector pushes to, and
the free plan's limits. Read from the service's own documentation and pricing
page, and exercised against a free account from a laptop, on that date,
against management API v3. Not a specification, and it authorizes no feature.

## Evidence state

Everything the deployment depends on is **Observed**: the shipped registration
and retirement tasks were run against a real project, with a check named
`agm-laptop-test` created, pinged, converged, and retired. The plan limits
below stay **Untested**, since nothing here approached them.

The exchange was driven by the shipped code rather than by hand, so what is
recorded is what the deployment will send and receive.

## Management API v3

Authentication is the `X-Api-Key` header. A read-write key reaches every
endpoint; a read-only key reaches only the listing endpoints and omits `uuid`,
`ping_url`, `update_url`, `pause_url`, `resume_url`, and `channels` from what
it returns, which is how a read-only key is told apart from a listing.

| Call | What the deployment relies on | Observed |
| --- | --- | --- |
| `POST /api/v3/checks/` | `unique: ["name"]` makes it an upsert. The answer is the check, with `ping_url` and `uuid`. `timeout` and `grace` are seconds, 60 to 31536000. `channels: "*"` attaches every integration the project holds | 201 on the first call, then 200 with the same `uuid` on two further calls with the same name, and one check in the project throughout. A converging call reset `timeout` and `grace` from 300 and 1200 to 600 and 1800, so a changed cadence reaches an existing check. `channels` came back non-empty |
| `GET /api/v3/checks/` | lists the project's checks with `name`, `uuid`, and `ping_url` under a read-write key | as described. An absent key answers 401, which is what the teardown's guard reads |
| `DELETE /api/v3/checks/<uuid>` | retires one check and answers 200 with it | 200, a later `GET` of the same id 404, and the project's other check untouched |

## Pinging API

A `POST` to the ping URL is a success; to the same URL with `/fail` appended,
a failure. `HEAD`, `GET`, and `POST` are accepted. A request body that reads
as UTF-8 is stored, limited to its first 100 kB, and a `Ping-Body-Limit`
header carries the retained size. More than five pings a minute to one check
may be rate limited.

Observed: a check with no pings reads `new`, a success ping takes it to `up`,
and a `/fail` ping takes it to `down`. Both transitions appear in
`GET /api/v3/checks/<uuid>/flips/`, and a transition is what a notification is
sent on. Each stored body came back in full from
`GET /api/v3/checks/<uuid>/pings/<n>/body`, `n` counting up from 1. The
listing at `GET /api/v3/checks/<uuid>/pings/` reported `body_size: null` for
pings whose body was present and readable, so that field is not the test for
whether a body was stored.

What the collector sends was read back verbatim, which is the reading that
matters for the body discipline: the status block and nothing else.

## Free plan

The free plan monitors twenty checks and keeps a hundred log entries per
check, neither of which this exercise approached. Telegram and email are both
configurable on a free project and were attached to the check by
`channels: "*"`. The terms were not reviewed.

Delivery is the half no API reports, and it was observed at the owner's phone:
each `down` transition produced a notification naming the check, its period,
its ping count, and the stored body in full, so the reason the collector wrote
is what the owner reads without reaching the host. A check created and never
pinged also alerted once its own grace passed, which is the dead-man's-switch
behaviour the design depends on and the reason an unused check is retired
rather than left standing.
