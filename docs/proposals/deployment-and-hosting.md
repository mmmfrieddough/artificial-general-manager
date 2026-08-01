# Proposal: Deployment and Hosting

**Status:** Approved and applied July 31, 2026
**Date:** July 31, 2026
**Scope:** Idea 1 of the post-decomposition feature discussion
**Applied to:** ADR 0030, ADR 0031, ADR 0003 (superseded), ADR 0002,
`docs/product-spec.md`, `docs/architecture.md`, `docs/testing-strategy.md`,
`docs/open-questions.md`, `docs/roadmap.md`

This document records the discussion that produced those changes. The living
documents are now authoritative; this is retained for the reasoning behind
each decision, which the living documents deliberately do not carry.

## 1. Decisions

### D-01 — VM sizing becomes a constraint, not a target

Replace the fixed 2 vCPU / 2–4 GB / 20–40 GB target with constraints:

- no GPU and no local model inference — all reasoning is remote;
- CPU is effectively irrelevant for an idle host with short-lived stdio
  children;
- RAM matters only if Nix derivations are built on the host;
- **disk is the binding constraint**, driven by the Nix store plus retained
  generations. Treat ~20 GB as a floor and prefer more.

Select the provider's cheapest tier that clears these and resize if
measurement disagrees. Avoid 1 GB RAM tiers.

### D-02 — Provider: Hetzner Cloud, CPX21-class, Ashburn

- **Provider:** Hetzner Cloud. Supersedes the AWS-or-Azure narrowing.
- **Tier:** CPX21-class (3 vCPU / 4 GB / 80 GB, ~$8/month). CPX11 at 2 GB is
  workable but tight for a Node gateway plus Python children; the ~$3 delta
  removes a memory-pressure risk.
- **Location:** Ashburn, Virginia (ASH). Hetzner's better-established US
  location, in the primary US East internet hub, adjacent to likely ESPN
  infrastructure.
- **Billing:** month-to-month, no commitment.

Rationale:

- At cheapest-viable tier the spread is roughly 2.5–4x, not the 4–5x an
  equal-specs comparison suggested. Hetzner ~$5–8, DigitalOcean ~$14,
  AWS ~$19, Azure ~$25+.
- Structural, not promotional: no hyperscaler margin, bundled disk/IPv4/
  traffic rather than separate line items, more aggressive oversubscription,
  less redundancy. We use none of what the premium buys.
- AWS's ~25% savings-plan discount requires a one-year commitment, which fits
  badly with wanting to take the deployment down at will. Even at full-year
  on-demand pricing Hetzner remains roughly 2.5x cheaper.
- No pre-existing personal AWS account, so the familiarity and
  account-standing advantage that originally favored AWS did not apply.
- For this stack specifically, Hetzner plus `nixos-anywhere` is among the
  best-documented NixOS deployment paths available.
- Azure ruled out independently: most expensive, weakest NixOS bootstrap
  story, offers nothing AWS does not for this workload.

Accepted tradeoffs: host failure means downtime until repair or
snapshot-restore rather than minutes-to-restart on decoupled storage; support
is email-only; shared vCPU carries noisy-neighbor variance.

Verify at signup: current pricing, CPX21 availability in ASH, and complete
account verification early — Hetzner's fraud screening is more likely to snag
a new signup than AWS's, and that is a schedule risk if hit late.

### D-03 — Downtime posture is unchanged by provider choice

A single VM carries single-instance exposure regardless of provider. AWS's
headline availability requires multiple instances across zones, which
[ADR 0003](../adr/0003-native-nixos-vps.md) declines by design. The only real
difference is storage coupling, worth perhaps 20 minutes on a rare host
failure.

Downtime consequences are already absorbed by existing design: missed
scheduled work is recovered by the reconciliation tick, missed events by
`FR-EVENT-015`/`FR-EVENT-016`, and Telegram retains undelivered messages. The
one genuine exposure is downtime inside a Sunday lineup-lock window, which
sits within the risk posture stated in `docs/product-spec.md` §1.

### D-04 — Discretionary teardown (owner practice, not product design)

The owner expects to tear the deployment down when the NFL season ends and
rebuild before the next one. **This is an operating habit, not a schedule the
repository plans for.** By ADR 0014's test it is installation behavior:
another installation might run continuously, so no season concept, calendar
assumption, scheduled teardown, or offseason mode belongs in the product.

What the product must support is narrower and already required: a rebuild from
Git must produce a working assistant without restored mutable state
(`NFR-OPS-003`), and teardown must be available on demand. Nothing beyond
that.

Incidental notes, not requirements:

- A rebuild yields a new IPv4. Never hardcode it — also a free egress-IP
  rotation if ESPN ever flags one.
- Release the IP at teardown so a reserved address is not billed.
- Starting clean has an upside worth knowing: last season's manager knowledge
  is partly stale, and re-running `owner-setup` refreshes it against the
  actual current league. That is a reason not to fear teardown, not a reason
  to schedule one.
- Any rebuild the owner happens to perform exercises the bare-rebuild path.
  That is a convenience, not a substitute for the roadmap's restore-drill
  gate, since no cadence is guaranteed.

### D-05 — Backups are minimal

- **While running:** Hetzner automatic backups on (~20% surcharge,
  ~$1.60/month). Justified by protecting *operator time*, not by the value of
  the data.
- **No retention policy in the repository.** No snapshot lifecycle, no
  archival step, no scheduled extraction.
- **`USER.md` and `MEMORY.md` are the only non-regenerable state**, totalling a
  few kilobytes. The owner may copy them off over the SSH access that already
  exists, or not. This is deliberately not integrated into any workflow and
  needs no tooling.

Everything else regenerates: repository baseline from Git, ESPN cookies via
Telegram in under a minute, canonical cache from ESPN, event checkpoints via
the reconciliation tick, provider auth by re-authentication.

Selective backup is not justified on cost (~$1.60 vs ~$0.25/month). It is
justified by portability (text files survive a provider change; a Hetzner
snapshot does not), inspectability, download size (~10 KB vs ~20 GB), a
smaller sensitive footprint, and keeping the bare-rebuild path honestly
tested.

No systemd backup timers, no restic/borg, no encrypted object storage, no key
custody, no restore-cadence gate.

### D-06 — Access: SSH only

Key-only SSH, password authentication disabled. No Tailscale — its value
(no public ingress, private overlay reachability) is not a current
requirement, since Telegram is the entire user surface and the Gateway is
loopback-bound. Source-IP firewall restriction dropped at owner discretion.

### D-07 — Home Manager not used

No configuration target requires it; all are system-level. Conditional
exception: if the pinned `nix-openclaw` integration ships only a Home Manager
module, revisit. Verify when pinning, as part of `OQ-OPENCLAW-01`.

### D-08 — Secrets live in GitHub, injected at deploy (reverses agenix)

`agenix` was selected earlier and is **withdrawn**. It was the right choice
for a long-lived machine with a private repo, and the wrong one here:

- **The repository will become public.** agenix ciphertext committed publicly
  is permanently archived and retroactively exposed if a key ever leaks. This
  reason stands on its own.
- agenix encrypts to the machine's SSH host key, which is regenerated on every
  fresh machine. Every rebuild would require rekeying all secrets behind a
  two-phase bootstrap — friction proportional to how often the machine is
  replaced, and unwelcome at any frequency.

Instead, three categories:

| Category | Examples | Location |
|---|---|---|
| Provisioning | Hetzner API token, deploy SSH private key | GitHub secrets |
| Application | Telegram bot token, OpenAI credential | GitHub secrets, written to host at deploy |
| Installation, non-secret | SSH public keys, Telegram user ID, hostname | GitHub variables |

The repository then contains **zero installation-specific values**.

Accepted tradeoff: secrets transit GitHub. Acceptable at this project's
stakes. The two-store split is not redundancy — provisioning secrets create
the machine and cannot live on it, and a local-deploy model has the same
split with the laptop as the store.

### D-09 — Repository disposition

**One repository, eventually public**, with the portable/installation seam
maintained internally.

Position: *a product with one installation, not a framework with one user.* No
compatibility owed to anyone; the seam is maintained anyway.

The seam's value is present-tense rather than hypothetical — it is data
lifecycle discipline that keeps mutable league knowledge out of Git so it
never becomes a stale committed artifact. That benefit accrues with zero other
users, so the discipline is not speculative over-engineering.

Applying [ADR 0014](../adr/0014-portable-baseline-and-installation-state.md)'s
test to deployment artifacts:

- portable: the Ansible role/playbook shape, NixOS modules, service
  definitions, firewall shape, sensible defaults such as location and tier;
- installation: API tokens, keys, hostname, Telegram identity, and anything
  else listed in D-08.

Rejected: a long-lived personal deployment branch. It diverges, generates
permanent merge pain, and eventually gets force-pushed.

`OQ-PUBLISH-01` now has a direction — publication is intended, timing
unresolved.

### D-10 — Provisioning: Ansible, not OpenTofu

**Drop OpenTofu.** Use Ansible with the `hetzner.hcloud` collection.

Terraform/OpenTofu cannot be made stateless; state is the core of its model,
mapping config resources to real IDs and tracking resources removed from
config. In an ephemeral Actions runner that requires a backend, and every
workaround is bad: Actions artifacts expire and are publicly downloadable on a
public repo; committing state is leaky and conflict-prone.

Ansible matches resources **by name** and needs no state. This is viable
because the infrastructure is three resources: a server, a firewall, and an
SSH key.

Given up: drift detection, dependency graph, and `plan` previews. All are
low-value at this scale.

A shell script over the `hcloud` CLI would also work; Ansible was chosen for
declarative shape, error handling, and because it can also own the
secret-writing step.

### D-11 — Deploy: two manual GitHub Actions workflows

**Deploy** (`workflow_dispatch`), doing everything:

1. ensure SSH key exists in Hetzner (by name, idempotent);
2. ensure firewall exists (by name, idempotent);
3. ensure server exists (by name); on first creation `nixos-anywhere` installs
   NixOS;
4. write secrets to the host over SSH;
5. `nixos-rebuild switch --target-host`.

**Teardown** (`workflow_dispatch`): delete server and firewall, release the
IP. It destroys; it does not archive.

No automatic deploy on push. Manual trigger preserves the value — a committed
workflow is documentation that executes, which matters most for an infrequent
rebuild performed long after the details were fresh, and it allows redeploy
from a phone, fitting a mobile-first product.

CI (tests, `nix flake check`, lint) remains separate and unambiguously
worthwhile.

`nixos-rebuild --target-host` is stateless and idempotent — Nix is the state.
Runner and CPX target are both x86_64, so no cross-compilation.

### D-12 — Mid-season infrastructure changes

Handled case by case at owner discretion. Nix-owned changes are free (re-run
deploy). Infrastructure-shape changes need a playbook edit and possibly a
one-off manual command.

Because nothing on the host is irreplaceable, teardown-and-redeploy is always
a legitimate response to an awkward change — roughly twenty minutes. That
holds regardless of how often the owner actually does it. Caveat: it discards
the two memory files unless they are copied off first.

## 2. Verification items

| Item | Why | When |
|---|---|---|
| OpenAI subscription credential portability | Determines whether "one button rebuilds everything" is literal or has an interactive asterisk | Early |
| Hetzner CPX21 availability in ASH; current pricing | Figures here are approximate, cutoff-limited | At signup |
| `nix-openclaw` NixOS vs Home Manager module | Governs D-07 | At version pin |

On OpenAI credentials specifically: subscription auth likely uses an
interactive browser or device-code flow producing tokens on disk. If that
credential can be captured and stored as a secret, one interactive login is
needed **ever**. Three things could break that: tokens may be device- or
session-bound; provider terms may not permit placing subscription credentials
on a server; and tokens die on password change or session revocation. This is
unverified and should extend `AS-OPENCLAW-04` rather than be assumed.

## 3. Anticipated living-document impact

Recorded for the change report; not yet applied.

**ADRs**

- `ADR 0003` — superseded or substantially amended: provider, provisioning
  tool, sizing, and backup all change.
- **New ADR** — operational posture: Hetzner/Ashburn, seasonal lifecycle,
  Ansible provisioning, GitHub Actions deploy, secrets model, SSH access.

**`docs/product-spec.md`**

- `NFR-PERF-001` — sizing loosened to constraints (D-01).
- `NFR-SEC-003` — SSH only (D-06).
- `NFR-SEC-005` — secret mechanism changed (D-08).
- `NFR-OPS-001` — OpenTofu replaced (D-10).
- `NFR-OPS-002` — backup timers leave NixOS's ownership list.
- `NFR-OPS-004`, `NFR-OPS-005`, `NFR-OPS-007` — backup scope reduced (D-05).
- §7 non-goals — possibly add the rejected deployment-branch pattern.

**`docs/architecture.md`**

- §9.1–9.4 — rewritten: infrastructure, provisioning ownership (§9.2 is
  currently "OpenTofu ownership"), NixOS ownership, recovery.
- §4.3 — `infra/opentofu/` replaced; portable-vs-installation layout.
- §14 — AWS-versus-Azure item removed.

**`docs/testing-strategy.md`**

- §2.6 — `tofu fmt`/validate replaced by Ansible lint and check-mode.

**`docs/open-questions.md`**

- Close: `OQ-DEPLOY-01`, `OQ-DEPLOY-02`, `OQ-RECOVERY-01`, `OQ-BACKUP-01`,
  `OQ-OPS-02`, `OQ-OPS-03`.
- Loosen: `AS-INFRA-01`.
- Extend: `AS-OPENCLAW-04` to cover credential portability.
- Update: `OQ-PUBLISH-01` with the intent-to-publish direction.
- Possible new item: repository publication timing and licensing.

**`docs/roadmap.md`**

- First vertical slice unaffected. The restore-drill gate stands as written —
  no guaranteed rebuild cadence exists to satisfy it.
