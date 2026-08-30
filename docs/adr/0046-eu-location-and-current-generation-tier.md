# ADR 0046: Run the host in the EU on a current-generation shared tier

**Status:** Accepted; amends ADR 0030 (location and tier); what fills the disk
restated by ADR 0053, which leaves the location, the tier, and the cost figure
standing  
**Date:** August 19, 2026  
**Amends:** ADR 0030 (location, tier, and the cost figure in its consequences)  
**Evidence:** the provider's own catalog, read with an account token on August 19, 2026;
`docs/research/espn-from-a-european-egress-ip.md`

## Context

ADR 0030 placed the host in Ashburn, Virginia, on a CPX21-class server, and
recorded the cost as roughly $8 per month. `AS-INFRA-01` routed pricing and
Ashburn availability to confirmation at signup. That confirmation has now
happened, against the provider's catalog rather than its marketing pages, and
two of those three figures do not survive it.

| Type | ash / hil | fsn1 / nbg1 / hel1 | Specs |
| --- | --- | --- | --- |
| cx23 | not offered | $6.49 | 2 vCPU, 4 GB, 40 GB |
| cx33 | not offered | $9.99 | 4 vCPU, 8 GB, 80 GB |
| cpx11 | $20.49 | $5.99 | 2 vCPU, 2 GB, 40 GB |
| cpx21 | $37.49 | $10.99 | 3 vCPU, 4 GB, 80 GB |

The US locations sell only the previous AMD shared generation and the dedicated
line above it. The generation introduced in October 2025 and the ARM line are
European. US prices then rose sharply in June 2026, and the two effects
compound: the server ADR 0030 names costs $450 a year in Ashburn and $132 in
Nuremberg, for identical hardware.

Nothing in the record argues for Ashburn. ADR 0003, which ADR 0030 superseded,
left region explicitly open. ADR 0030 states the location in its decision and
touches it in neither its context, its consequences, nor its rejected
alternatives. The one region-adjacent judgement anywhere is in
`docs/research/espn-api-traffic-policy.md`: there is no current evidence that
ESPN blocks the required low-volume Fantasy requests for coming from hosting
address space, a low-volume smoke test from the actual deployed region is
required before release, and provider, region, or IP replacement is the first
response to a demonstrated false positive. That treats location as replaceable
and asks for the same validation wherever the host lands.

Tier is not a separate question. ADR 0030 replaced the sizing target with
constraints and said to select the cheapest tier clearing them, so the tier
follows the location once the catalog for that location is known.

## Decision

Run in **Nuremberg** on **cx23**: 2 vCPU, 4 GB, 40 GB disk, at $6.49 per month.

The three European locations are interchangeable at this price and the location
is a variable, not a constant in code. Nuremberg is named because the tier was
orderable there when this was decided; Falkenstein was not.

Everything else in ADR 0030 stands unchanged: Hetzner Cloud, one stateful VPS,
stateless Ansible matching resources by name, native NixOS rather than Docker,
month-to-month billing, provider-native backups while the deployment runs, and
teardown on demand.

Disk remains the binding constraint and 40 GB is the narrowest margin the
project has chosen against a floor of roughly 20 GB. Resizing on measurement is
what `NFR-PERF-001` already prescribes, and cx33 doubles both disk and memory
for $3.50 more if the Nix store and its retained generations outgrow this.

## Consequences

- Hosting falls to roughly $78 a year, against the $450 the previous location
  would now cost. This is the first cost figure in the project taken from the
  provider rather than estimated.
- The egress IP is European. The smoke test the traffic research required was
  taken before this record landed: an authenticated test-league read from a
  Nuremberg host returned the same league state as the same read from a US
  residential connection, with no refusal on either. What that leaves open is
  the deployed client's own fingerprint and anything that turns on sustained
  traffic, which the first deployment settles by running the real path. A false
  positive later is answered by replacing the region, as the traffic policy
  already directs, rather than by disguising the client.
- Included traffic rises from 1 TB to 22 TB. Nothing in this workload notices,
  and it is recorded only so the move is not read as a reduction.
- Every ESPN, Telegram, and model-provider request gains a transatlantic leg.
  All reasoning was already remote and turns are dominated by model latency, so
  this is not expected to bind, but it is unmeasured and it is the kind of thing
  the performance constraint asks to be measured rather than assumed.
- The target stays x86_64, so ADR 0031's statement that the runner and the
  target need no cross-compilation continues to hold.
- League data and the two small memory files now rest in Germany rather than the
  United States. No requirement in this project speaks to data residency.
- `AS-INFRA-01` loses its pricing and availability clause, which is now
  observed. What remains assumed is only that this tier clears the performance
  constraint.

## Alternatives rejected

- **Staying in Ashburn on cpx21.** The literal prior decision, at $450 a year
  for hardware that costs $132 in Europe.
- **Staying in Ashburn on cpx11**, the cheapest US tier clearing the disk floor.
  Still three times the European price, gives up half the memory, and buys a US
  egress address that no record in this project asks for.
- **cax11, the ARM tier, at $6.99.** More expensive than cx23 for the same
  memory, and it would break the single-architecture assumption ADR 0031 relies
  on. Nothing is gained for the trouble.
- **cx33 at $9.99.** The closest match to the superseded sizing, with 80 GB of
  disk and 8 GB of memory. Rejected under ADR 0030's own rule: take the cheapest
  tier clearing the constraints, and resize when measurement disagrees.
- **Reopening the provider comparison.** ADR 0030 rejected AWS, Azure, and
  DigitalOcean against a Hetzner figure of roughly $8 per month. In Europe that
  figure is real again, so the comparison stands as written. Only a requirement
  for US placement would invalidate it, and none exists.
