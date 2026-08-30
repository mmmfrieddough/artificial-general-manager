# ADR 0030: Provision one Hetzner NixOS VPS with stateless Ansible

**Status:** Accepted; location and tier amended by ADR 0046; NixOS replaced by
Ansible host configuration in ADR 0053, which leaves the provider, the sizing
constraints, and the stateless name matching standing  
**Date:** July 31, 2026  
**Supersedes:** ADR 0003

## Context

ADR 0003 chose a native NixOS VPS provisioned with OpenTofu, narrowed the
provider to AWS or Azure on operator familiarity, and set a 2 vCPU / 2–4 GB /
20–40 GB sizing target. Three of those four elements did not survive scrutiny.

The sizing figures were never measured; they were carried forward from the
historical design. All reasoning is remote, so the host runs an idle gateway,
a small poller, and short-lived stdio children. Disk is the only genuinely
binding constraint, driven by the Nix store and retained generations.

The AWS-or-Azure narrowing rested entirely on operator familiarity, which
turned out to mean workplace familiarity — no personal account existed, so the
established-account advantage did not apply. At cheapest-viable tier the cost
spread is roughly 2.5–4x rather than the 4–5x an equal-specs comparison
suggested, but it remains material for a personal project.

OpenTofu requires persistent state, which conflicts with running provisioning
from an ephemeral CI runner. State cannot be made optional: it maps
configuration to real resource IDs and tracks resources removed from
configuration. Every workaround is poor — CI artifacts expire and are publicly
downloadable from a public repository, and committing state is leaky and
conflict-prone.

The infrastructure surface is three resources: a server, a firewall, and an
SSH key.

## Decision

Run one small stateful NixOS VPS on **Hetzner Cloud**, CPX21-class, in
**Ashburn, Virginia**, billed month-to-month. Continue to run OpenClaw and
custom services natively rather than in Docker.

Replace the sizing target with constraints: no GPU and no local model
inference; CPU effectively unconstrained; RAM relevant only if derivations are
built on the host; disk the binding constraint, with roughly 20 GB as a floor
and more preferred. Select the cheapest tier clearing these and resize if
measurement disagrees.

Provision with **Ansible** and the `hetzner.hcloud` collection instead of
OpenTofu. Ansible matches resources by name and therefore needs no state file,
which is viable precisely because the resource count is three. NixOS continues
to own everything above the machine.

Teardown is available on demand. The owner's expectation of tearing down
between NFL seasons is installation behavior, not product design: no season
concept, calendar assumption, scheduled teardown, or offseason mode belongs in
the repository. By ADR 0014's test another installation might run
continuously.

Backups are minimal. Enable Hetzner's automatic backups while the deployment
runs, justified by protecting operator time rather than the value of the data.
The repository carries no retention policy, snapshot lifecycle, archival step,
or scheduled extraction. `USER.md` and `MEMORY.md` are the only non-regenerable
state and total a few kilobytes; the owner may copy them off over existing SSH
access, and that is deliberately not integrated into any workflow.

## Consequences

- Hosting cost falls to roughly $8/month plus backups, on flat-rate billing
  with disk, IPv4, and traffic bundled rather than separately metered.
- No state file exists anywhere in the provisioning path.
- Drift detection, a dependency graph, and plan previews are given up. All are
  low-value at three resources.
- Infrastructure-shape changes require a playbook edit and possibly a one-off
  manual command. Because nothing on the host is irreplaceable,
  teardown-and-redeploy remains a legitimate response to an awkward change.
- Host failure means downtime until repair or snapshot-restore, rather than
  restart on decoupled storage. This is a genuine difference from a
  hyperscaler, worth roughly twenty minutes on a rare event, and does not
  change the availability class: a single VM carries single-instance exposure
  everywhere, and multi-instance redundancy remains an explicit non-goal.
- Support is email-only and shared vCPU carries noisy-neighbor variance.
- A rebuild yields a new IPv4, which must never be hardcoded and incidentally
  provides an egress-IP rotation if ESPN ever flags one.
- `NFR-OPS-003`'s guarantee — that a rebuild from Git produces a working
  assistant without restored mutable state — becomes load-bearing rather than
  theoretical.
- Current pricing and CPX21 availability in Ashburn must be verified at
  signup, and account verification completed early, since Hetzner's fraud
  screening is more likely to delay a new signup than a hyperscaler's.

## Alternatives rejected

- **AWS.** Best NixOS AMI support and the most mature provisioning provider,
  but roughly 2.5x the cost, no pre-existing personal account, and an
  ecosystem advantage that is near-zero for one box. Its discount path
  requires a one-year commitment that fits badly with on-demand teardown.
- **Azure.** Ruled out independently: most expensive of the four evaluated,
  weakest NixOS bootstrap story, and nothing AWS does not do better here.
- **DigitalOcean.** Nearly AWS's cost without the ecosystem depth.
- **Retaining OpenTofu with a remote state backend.** Rejected to avoid
  object storage, an additional SaaS account, and a chicken-and-egg bootstrap.
- **Retaining OpenTofu with local state.** Workable, but splits deployment
  into a local step and a CI step, which conflicts with a single deploy
  action.
- **A shell script over the `hcloud` CLI.** Equally stateless; Ansible was
  preferred for declarative shape, error handling, and because it can also own
  secret delivery.
- **Provider snapshots retained across teardown, or custom backup tooling.**
  Rejected as disproportionate: everything except two small text files
  regenerates from Git, ESPN, or the reconciliation tick.
