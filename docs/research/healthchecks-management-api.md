# Healthchecks.io, as the deployment depends on it

**Research date:** September 6, 2026
**Scope:** the management API the deploy registers the liveness check with
and teardown retires it with, the pinging API the collector pushes to, and
the free plan's limits. Read from the service's own documentation and pricing
page on that date, against management API v3. Not a specification, and it
authorizes no feature.

## Evidence state

No project key existed when this was written, so nothing here was exercised
against the service. Every claim below is **Untested**: taken from the
service's published documentation, which is a stronger source than memory and
a weaker one than a captured exchange. The first deploy is where each becomes
**Observed**, and the response shapes it sees belong here with the date.

What was exercised is this side of the exchange: the playbooks' tasks against
a stand-in that records what it is asked, which showed the registration
sending `{"name", "timeout", "grace", "channels": "*", "unique": ["name"]}`
with the two durations as integers, and the retirement listing, matching by
name, and deleting only the matched check.

## Management API v3

Authentication is the `X-Api-Key` header. A read-write key reaches every
endpoint; a read-only key reaches only the listing endpoints and omits `uuid`,
`ping_url`, `update_url`, `pause_url`, `resume_url`, and `channels` from what
it returns, which is how a read-only key is told apart from a listing.

| Call | What the deployment relies on |
| --- | --- |
| `POST /api/v3/checks/` | `unique: ["name"]` makes it an upsert: a check with that name is updated and answered with 200, otherwise created and answered with 201. The answer is the check, with `ping_url` and `uuid`. `timeout` and `grace` are seconds, 60 to 31536000. `channels: "*"` attaches every integration the project holds |
| `GET /api/v3/checks/` | lists the project's checks with `name`, `uuid`, and `ping_url` under a read-write key |
| `DELETE /api/v3/checks/<uuid>` | retires one check and answers 200 with it |

## Pinging API

A `POST` to the ping URL is a success; to the same URL with `/fail` appended,
a failure. `HEAD`, `GET`, and `POST` are accepted. A request body that reads
as UTF-8 is stored, limited to its first 100 kB, and a `Ping-Body-Limit`
header carries the retained size. More than five pings a minute to one check
may be rate limited.

## Free plan

The free plan monitors twenty checks and keeps a hundred log entries per
check. Telegram and email are among the listed integrations. Whether every
integration is on the free plan is not stated on the pricing page, and the
terms were not reviewed; both wait on the first deployment to alert.
