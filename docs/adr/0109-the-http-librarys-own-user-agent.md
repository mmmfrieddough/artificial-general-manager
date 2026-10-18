# ADR 0109: Every ESPN and NFL.com read sends the HTTP library's own User-Agent

**Status:** Accepted; amends ADR 0023 and ADR 0093  
**Date:** October 18, 2026

## Context

ADR 0023 pinned one mainstream browser `User-Agent` for every ESPN read, as a
precaution: look like the traffic ESPN's browser-internal endpoints expect.
Nothing at the time said the library's default would be refused. The NFL.com
reader borrowed the same string.

The evidence since points the other way. ESPN's edge serves a real browser
that says it is one, and a client-library name it recognizes, and refuses a
non-browser claiming to be a browser, which is what the pinned string sent
through this project's HTTP library is. ESPN's Site host refused it outright,
so ADR 0093 read that host with the library's own `User-Agent` as an
exception.

On October 18, 2026, the library's default `User-Agent`, with the application
headers and cookies unchanged, was served from a residential address and from
a deployed server alike by a public and a cookie-authenticated Fantasy read,
the Site host, ESPN's headline feed, and NFL.com's weekly injury report. From
the residential address it was also served by the credential heartbeat, the
fan profile, and a Fantasy write.

## Decision

Every ESPN request and every NFL.com read the product makes sends the HTTP
library's own `User-Agent`. The ESPN request profile keeps the Fantasy application headers
and cookies ADR 0023 sets, and no longer carries a `User-Agent` at all.

The Site host stops being an exception: it is sent the same `User-Agent` as
every other host, and is still read without credentials, which it does not
need.

## Consequences

- The client no longer claims to be something it is not, which narrows ADR
  0023 rather than reversing it: its rejected alternatives already exclude
  impersonating a browser fingerprint.
- There is no browser string to refresh as browser versions move.
- The general NFL endpoints on the Site host need no per-host identity.
- The library's name is on ESPN's recognized list by observation, not by any
  promise. If it is ever refused, the answer is not a browser string from a
  non-browser client, which is the combination observed refused.

## Alternatives rejected

- Keep the browser string and add per-host exceptions: each new host would
  need its own, and the string is the refused combination.
- A `User-Agent` naming this project: such a name was refused on its first
  request.
