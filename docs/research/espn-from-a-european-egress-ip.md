# ESPN Fantasy Reads From a European Egress IP

**Research date:** August 19, 2026  
**Scope:** whether ESPN's Fantasy read host answers the repository's request
profile from a German datacenter address the way it answers from a US
residential one. Test league, ordinary manager account.

## Why this was taken

`docs/research/espn-api-traffic-policy.md` requires a low-volume smoke test from
the actual deployed region before release, and names region replacement as the
first response to a demonstrated false positive. ADR 0046 moved the deployment
to Nuremberg, so the question stopped being hypothetical.

## Method

A `cx23` in Nuremberg, created by `infra/ansible/provision.yml` and destroyed
afterwards. Requests carried request profile `2026-08-16` exactly: the four
headers it defines, and the `SWID` and `espn_s2` pair where the read is
authenticated.

The control is the same reads from a US residential connection minutes earlier,
through the repository's own client. The host used `curl`, because installing
the workspace on it was out of reach in the session that took this; the wire
headers are identical, the TLS and HTTP/2 fingerprints are not.

Two requests were sent from the host in total. Nothing here probes a rate.

## Observed

| Read | From | Status | Bytes | Time | Parsed |
|---|---|---|---|---|---|
| NFL season schedule, unauthenticated | Nuremberg | 200 | 109,163 | 0.66 s | top-level `settings` present |
| League schedule, authenticated | Nuremberg | 200 | 99,690 | 0.73 s | 28 matchups; keys `draftDetail`, `gameId`, `id`, `schedule`, `scoringPeriodId`, `seasonId` |
| NFL season schedule | US residential | 200 | not recorded | 0.21 s | 33 teams |
| League schedule | US residential | 200 | not recorded | 0.13 s | 28 matchups |
| Players, week 1 | US residential | 200 | not recorded | 0.17 s | 50 players |

The authenticated read returned the same matchup count from both addresses, so
the German request reached the same league state rather than a degraded or
anonymous view.

Had the opposite been true, this is what the run would have shown instead: a
`403` on the authenticated read while the unauthenticated one still succeeded, a
`451`, an HTML challenge body in place of JSON, or a cookie pair accepted from
one address and refused from the other. None of those appeared.

## Untested

- **The players read**, the only one of the three carrying `X-Fantasy-Filter`
  and the largest response. It was not reissued from the host.
- **The client that will actually run.** `httpx` presents a different TLS and
  HTTP/2 fingerprint than `curl`, and a control keying on that would not have
  been exercised by this.
- **Anything sustained.** Two requests say nothing about controls that trigger
  on volume, cadence, or a session over time, and the traffic policy prohibits
  searching for that threshold.
- **Writes, the commissioner account, and any real league.**

## What it does and does not settle

Observed: for a single authenticated low-volume read, a German datacenter
address was treated the same as a US residential one. That is the evidence ADR
0046 rests on.

Inferred, not observed: that the deployed client will see the same. The gap is
the fingerprint and the passage of time, and the first deployment closes it by
running the real path. The response to a false positive remains the one the
traffic policy already names, which is to replace the region rather than to
disguise the client.
