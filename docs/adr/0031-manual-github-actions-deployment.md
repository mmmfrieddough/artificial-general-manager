# ADR 0031: Deploy from manual GitHub Actions with externally-held secrets

**Status:** Accepted; the install mechanism it names replaced by ADR 0053,
which leaves the two manual workflows and the externally held secrets standing;
the store for the owner's Telegram id amended by ADR 0056  
**Date:** July 31, 2026

## Context

ADR 0030 settles what is provisioned and with what tool. This ADR settles who
runs the deployment, where secrets live, and how the operator reaches the
host.

The repository is intended to become public. ADR 0014 already separates the
portable product baseline from installation state; applying its test to
deployment artifacts puts playbook shape, NixOS modules, service definitions,
and sensible defaults such as region and tier on the portable side, and API
tokens, keys, hostname, and Telegram identity on the installation side.

An earlier decision selected `agenix` for static bootstrap secrets. That was
sound for a long-lived machine with a private repository and unsound here.
agenix commits ciphertext to the repository, which on a public repository is
permanently archived and retroactively exposed if a key ever leaks. It also
encrypts to the machine's SSH host key, which is regenerated on every fresh
machine, so every rebuild would require rekeying all secrets behind a
two-phase bootstrap.

Two secret categories exist for structural reasons rather than by choice.
Provisioning secrets create the machine and therefore cannot live on it.
Application secrets must reach the machine. Any deployment model has this
split; only the store differs.

Deployment frequency is low, and the interval between deployments may be
long — potentially months, if the owner tears the deployment down between NFL
seasons.

## Decision

Deploy through **two manually triggered GitHub Actions workflows**, both using
`workflow_dispatch`. Automatic deployment on push is not enabled.

The deploy workflow performs the whole path: ensure the SSH key, firewall, and
server exist by name; install NixOS with `nixos-anywhere` on first creation;
write application secrets to the host over SSH; and run
`nixos-rebuild switch --target-host`. The teardown workflow deletes the server
and firewall and releases the IP. It destroys and does not archive.

`nixos-rebuild --target-host` is itself stateless and idempotent — Nix is the
state — so no persistent state exists in the deployment path either.

**Withdraw `agenix`.** Hold all installation-specific values in GitHub:

| Category | Examples | Store |
|---|---|---|
| Provisioning | Hetzner API token, deploy SSH private key | GitHub secrets |
| Application | Telegram bot token, OpenAI credential | GitHub secrets, written to the host at deploy |
| Installation, non-secret | SSH public keys, Telegram user ID, hostname | GitHub variables |

The repository therefore contains no installation-specific values and no
secret material of any kind.

Use a dedicated deploy keypair rather than the owner's personal key. Operator
access is **key-only SSH** with password authentication disabled. Tailscale is
not used. Source-IP firewall restriction is not required.

Continuous integration — tests, `nix flake check`, linting — remains separate
from deployment and is unaffected.

## Consequences

- One action builds everything and one destroys it, from anywhere including a
  phone, which suits a mobile-first product.
- A committed workflow is documentation that executes. This matters most for
  an infrequent rebuild performed long after the details were fresh.
- Application secrets transit GitHub. This is accepted at this project's
  stakes and is the main cost of withdrawing agenix.
- The public repository can be published without disentangling secrets or
  personal values from history.
- SSH is reachable from the internet with key-only authentication. This is a
  deliberate relaxation of the earlier source-restricted posture, taken
  because restricting to GitHub's published runner ranges is close to no
  restriction at all.
- Whether the OpenAI subscription credential is portable between machines is
  unverified. If it is device- or session-bound, or if provider terms
  disallow placing it on a server, each rebuild needs an interactive login and
  the single-action rebuild acquires an asterisk. This extends
  `AS-OPENCLAW-04`.
- The runner and the CPX target are both x86_64, so no cross-compilation is
  required.

## Alternatives rejected

- **Retaining `agenix` or `sops-nix`.** Both commit ciphertext, which is
  permanent once published, and both require rekeying to a regenerated host
  key on every rebuild.
- **Automatic deployment on push.** Deployment frequency does not justify it,
  and it removes a deliberate confirmation step from an action that can
  destroy or replace the running assistant.
- **Deploying from the operator's workstation.** Viable and briefly preferred,
  but it splits the path across two machines, cannot be triggered from a
  phone, and leaves the procedure recorded only in shell history.
- **A self-hosted runner, or Tailscale in CI, to preserve source-restricted
  SSH.** Both add a component to avoid an exposure that key-only SSH already
  addresses.
- **A long-lived personal deployment branch.** Diverges, generates permanent
  merge pain, and eventually gets force-pushed.
