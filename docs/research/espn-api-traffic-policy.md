# ESPN API Traffic and Client-Behavior Research

**Research date:** July 29, 2026  
**Scope:** ESPN Fantasy bot controls, rate limiting, browser request behavior,
community clients, and a proportionate client policy for one personal league.

## Executive conclusion

ESPN publishes neither a supported Fantasy API contract nor a quota for these
browser-internal endpoints. The evidence does not justify assuming that ESPN
has no automation controls, that CloudFront implies a particular control, or
that a specific request rate is safe. It does support a deliberately quiet,
browser-compatible client that uses normal HTTP caching, respects server
pacing signals, and stops escalating when ESPN resists.

For this project, browser compatibility means the small set of application
headers the current ESPN Fantasy web client meaningfully sends, under the HTTP
library's own `User-Agent` (amended October 18, 2026; see the last section). It does not mean reproducing an entire
browser fingerprint, rotating identities or proxies, solving challenges, or
trying to discover a blocking threshold.

## What is known

### ESPN policy and enforcement signals

- Disney's current U.S. terms cover ESPN-branded products and prohibit
  automated access or extraction without permission. Personal,
  noncommercial use is not an explicit exception. This is a product-policy
  risk, not proof of how aggressively the Fantasy endpoints are enforced.
- ESPN's identity flow uses reCAPTCHA. Stronger anti-automation therefore
  exists around login even though the observed data API does not present a
  login challenge.
- The current Fantasy read endpoint is delivered through CloudFront.
  CloudFront by itself does not establish that AWS WAF, Bot Control,
  rate-based rules, or challenges are enabled. Those are separately
  configurable services and rules.
- CloudFront and WAF can both produce `403` responses. An April 2024
  community-wide Fantasy `403` was resolved by changing the read endpoint to
  `lm-api-reads.fantasy.espn.com`, demonstrating that `403` is not sufficient
  evidence of bad credentials, a rate limit, or bot detection.

The project accepts the terms/unsupported-interface risk for a low-volume
personal game project. It will not turn that acceptance into permission for
aggressive extraction or evasion.

### Direct endpoint observations

Read-only observations against a public league on July 28–29, 2026 found:

- an `ETag` on an ordinary league response;
- `304 Not Modified` when the exact request was repeated with
  `If-None-Match`;
- `Cache-Control: must-revalidate`;
- no published quota, remaining-request, or reset headers on the successful
  league read; and
- `Polling-Interval` exposed through CORS but absent from that ordinary league
  response.

These observations validate conditional requests as normal server-supported
behavior. They do not establish a rate limit or guarantee that every view has
the same cache semantics.

### First-party ESPN web-client behavior

The current Fantasy web bundle contains:

- ETag middleware that caches by request URL, sends `If-None-Match`, and
  handles `304`;
- dynamic polling middleware that reads `Polling-Interval`; and
- concrete presence/chat polling code.

For the observed presence and chat paths, `Polling-Interval` is expressed in
seconds. The frontend uses a 30-second default, clamps a successful parsed
value to 10–60 seconds for the relevant loop, and grows the interval by 1.25
after errors. Unauthenticated observations returned `Polling-Interval: 10`
from the presence heartbeat with `401` and `Polling-Interval: 300` from a
communications path with `409`. Those error responses do not establish the
successful authenticated value, and the discovered cadence must not be
generalized to league-state reads.

The durable rule is therefore endpoint-local: parse and honor a valid
`Polling-Interval` when a supported operation actually receives it. Do not
invent one for endpoints that omit it.

The meaningful request profile observed in the current first-party client is:

```text
Accept: application/json
X-Fantasy-Source: kona
X-Fantasy-Platform: espn-fantasy-web
X-Fantasy-Filter: <only when the operation requires it>
Content-Type: application/json  # only for a JSON body
If-None-Match: <cached ETag>    # only for the exact cached request
Cookie: SWID=...; espn_s2=...   # only the required ESPN credentials
```

`Accept-Encoding` should be left to the HTTP library. The current frontend
also sends a volatile build identifier as `platformVersion` on some requests;
it should not be hard-coded unless a required endpoint proves that it needs
one.

Browser-generated or navigation-context headers such as `Origin`, `Referer`,
`Sec-Fetch-*`, `Sec-CH-UA*`, `Priority`, `Host`, `Content-Length`, and
`Connection` should not be fabricated. Copying all visible browser headers
would create a brittle, internally inconsistent fingerprint without adding
known compatibility.

### Community clients

Reviewed Fantasy clients generally make ordinary HTTP requests with the two
ESPN cookies and have low natural request volume. More developed clients add
some combination of sessions, retry handling, caching, or a limiter; none
provides an authoritative ESPN quota. This is evidence that elaborate browser
automation is unnecessary for common personal use, not a guarantee against
future enforcement.

## Approved client policy

All ESPN callers use one shared HTTP adapter inside `espn-fantasy`. ESPN
Fantasy MCP, Fantasy Events, and current-reference preparation do not
independently construct wire headers, cookies, retry policy, or transport
errors.

The adapter will:

- send the HTTP library's own `User-Agent`, never a browser's string, and
  never rotate it per request;
- send the meaningful ESPN application headers above and no whole browser
  cookie jar;
- use explicit connection and response timeouts;
- impose a conservative sustained request budget and bounded concurrency;
- cache safe reads and use `If-None-Match` only for the same normalized
  request whose ETag was stored;
- honor a valid endpoint-local `Polling-Interval` and standard `Retry-After`;
- otherwise use capped exponential backoff with jitter for bounded retries of
  retry-safe transient failures;
- enter a shared per-process cooldown after repeated `429`, ambiguous `403`,
  or service failures rather than repeatedly probing;
- never blindly retry a write whose outcome is unknown; reconcile current
  state first; and
- log safe operation category, status, latency, response size, cache outcome,
  retry reason, and cooldown state without secrets.

A `403` follows the ambiguous-upstream diagnostic path. Authentication
rotation begins only when the separate credential-health evidence supports
it.

Exact numerical budgets remain implementation defaults to validate against
the real workload. Testing must not deliberately search for ESPN's blocking
threshold.

## Deployment and coordination

Use the selected VPS's stable egress IP. An AWS or Azure address could be
classified as hosting traffic, but there is no current evidence that ESPN
blocks the required low-volume Fantasy requests solely for that reason.
Perform a low-volume smoke test from the actual deployed region before
release, retain provider portability, and treat provider/region/IP replacement
as the first response to a demonstrated false positive.

This research initially concluded that independent conservative budgets,
short-lived caches, and offset schedules were sufficient. The later accepted
topology added current-reference preparation as a third designed ESPN caller
alongside ESPN Fantasy MCP and Events. ADR 0024 therefore supersedes that
conclusion: eligible reads share persistent cache/freshness metadata and a
short expiring per-key refresh lease or equivalent local coordination. A
network broker or distributed coalescer remains unjustified unless that local
mechanism proves insufficient.

Residential proxy services, proxy rotation, CAPTCHA solving, TLS/device
fingerprint emulation, and challenge bypass are rejected. A private home
WireGuard/Tailscale egress path could be reconsidered only as a manual
contingency after a demonstrated cloud-IP false positive; it is not part of
the initial architecture or delivery plan.

## Revalidation triggers

Revisit this policy when:

- ESPN publishes a supported API, quota, or automation policy;
- the first-party web request profile materially changes;
- a required view stops honoring its recorded cache contract;
- sustained `403` or `429` responses occur under the conservative workload;
- a second independent high-volume caller is introduced; or
- the project expands beyond one owner and one league.

## A later observation: the Site host refuses this policy's User-Agent

September 5, 2026. `site.api.espn.com` returns `403` to the pinned mainstream
browser `User-Agent` this policy mandates, and `200` to an honest tool string
such as `Python-urllib/3.12` or `curl/8.7.1`, from the same address and client
within the same minute. The refusal is uniform across `teams`, `scoreboard`,
`teams/{team}/roster`, and `injuries`, and the body is an Akamai `Access Denied`
page. `lm-api-reads.fantasy.espn.com`, `sports.core.api.espn.com`,
`site.web.api.espn.com`, and `www.espn.com` all answer normally from that
address, so nothing is blocked and the discriminator is the string alone.

**"The string alone" is wrong, and the correction below retracts it.** A browser
sending one of the refused strings, byte for byte, is served. So is a request
whose `User-Agent` is one of the client-library names the edge recognizes, which
`Python-urllib/3.12` and `curl/8.7.1` happen to be and an honest name of this
project's own does not.

The Fantasy read path this policy governs is unaffected. What the observation
reaches is the `FR-DATA-008` general NFL enrichments, which are all on the
refused host and would inherit the browser string from the shared adapter.
Whether the browser `User-Agent` should vary per host is a policy change rather
than an implementation default, and it is not decided here.

Full evidence, including the one-variable-at-a-time table:
`docs/research/nfl-com-source-review.md` §4.7.

**Corrected September 19, 2026.** Every probe behind the paragraph above came
from a command-line HTTP client, and varying the client instead of the string
inverts the conclusion. `docs/research/nfl-com-source-review.md` §4.7.1 carries
the table and the rule it supports.

The operational consequence for this policy is unchanged: the pinned browser
`User-Agent` sent over `httpx` is precisely the combination that host refuses,
so `FR-DATA-008`'s enrichments on it still fail deterministically. The repair is
narrower than it looks. A name of this project's own is refused, so what is
served is one the edge already recognizes, and `httpx`'s own default is one of
them (`docs/research/nfl-com-source-review.md` §4.7.1). Fabricating `sec-ch-ua`
to pass as a browser is rejected under this policy's own rule against inventing browser-generated headers.

## Amended October 18, 2026: the library's own User-Agent

The approved policy above now sends `httpx`'s own `User-Agent` in place of the
pinned browser string, for every ESPN host and for NFL.com, and ADR 0109
records the decision. It was confirmed from a deployed server before the
change: `python-httpx/0.28.1`, with nothing else altered, was served `200` by
a public and a cookie-authenticated `lm-api-reads.fantasy.espn.com` read,
`site.api.espn.com`, `now.core.api.espn.com`, and NFL.com's weekly injury
report (`docs/research/nfl-com-source-review.md` §4.7.1). The application
headers and cookies are unchanged.

## Sources

- [Disney U.S. Terms of Use](https://disneytermsofuse.com/)
- [AWS: Enable WAF and optional Bot Control for CloudFront](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/WAF-one-click.html)
- [AWS: WAF Bot Control](https://docs.aws.amazon.com/waf/latest/developerguide/waf-bot-control.html)
- [AWS: CloudFront/WAF rate limiting](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/WAF-one-click-rate-limiting.html)
- [AWS: WAF blocking can return `403`](https://docs.aws.amazon.com/waf/latest/developerguide/cloudfront-waf-use-cases.html)
- [MDN: `Retry-After`](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Retry-After)
- [MDN: HTTP conditional requests](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Conditional_requests)
- [`espn-api`: broad 2024 `403` resolved by endpoint migration](https://github.com/cwendt94/espn-api/issues/539)
- [`espn-api` reference client](https://github.com/cwendt94/espn-api)
- [ESPN Fantasy web application](https://fantasy.espn.com/)

Direct endpoint and bundle observations above are dated empirical evidence,
not an ESPN-supported contract.
