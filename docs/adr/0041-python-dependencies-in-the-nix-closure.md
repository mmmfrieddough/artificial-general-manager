# ADR 0041: Python dependencies enter the Nix closure from the lockfile

**Status:** Superseded by ADR 0053

> Superseded August 29, 2026. There is no closure. The host installs the
> workspace's environment from the same lockfile a developer syncs, which puts
> a package index on the path of a rebuild. ADR 0053 pays that cost
> deliberately and says why.
**Date:** August 15, 2026
**Relates to:** ADR 0002 (monorepo), ADR 0030 (provisioning), ADR 0031 (deploy)
**Amended by:** ADR 0042, which constrained this while it stood

## Context

ADR 0031 deploys with `nixos-rebuild switch --target-host`, where Nix is the
state, and expects the interval between deployments to be long — potentially
months, if the owner tears the deployment down between seasons. `NFR-OPS-003`
turns that into a guarantee: a rebuild from infrastructure, Nix, Git, and
externally held secrets must yield a functioning fresh assistant, and the
guarantee is described as load-bearing rather than theoretical because nothing
on the host is required to survive a teardown.

How the project's own Python packages and their third-party dependencies reach
the host was left undecided. The deployment model said only that NixOS manages
a "packaged or checked-out monorepo release," which is not a decision, and it
is the one remaining gap in what a rebuild depends on.

The application layout is a Python workspace with a single root lockfile and
nine members, several of which expose console-script entry points that NixOS
must reference in the stdio MCP command definitions under `NFR-OPS-008`.

## Decision

**Python dependencies are built into the Nix closure from the workspace
lockfile, using `uv2nix`/`pyproject-nix`.** No package installation occurs at
activation time on the host.

The lockfile that produces the developer environment is the same one that
produces the deployed closure, so the two cannot drift.

This decision governs deployment only. Development happens in the flake's
development shell with the ordinary workspace tooling, and the closure is not
needed until the host-packaging portion of delivery step 2.

## Consequences

- A rebuild depends on Git, externally held secrets, and Nix. It does not
  depend on a package index being reachable or on a published version still
  existing, which is what `NFR-OPS-003` claims.
- Activation stays pure. No impure install step runs on the host, and no
  network access is required at build or activation.
- One additional flake input, and dependency updates flow through the lockfile
  rather than through a second mechanism.
- Whether this cleanly handles a nine-member workspace with console-script
  entry points and the pinned OpenClaw integration is **unverified**, and is
  recorded as `AS-NIX-01` rather than asserted. The risk is not outright
  failure but entry-point shapes needing adjustment to build.
- If that assumption fails, the fallback is building the environment in
  continuous integration and shipping it as a closure. That reintroduces a
  build artifact to transfer and should be treated as a real regression rather
  than an equivalent option.

## Alternatives rejected

- **Syncing from the frozen lockfile at deploy time.** Simplest to write, but
  it puts network access and continued package-index availability on the
  critical path of a rebuild that may happen months later, weakening
  `NFR-OPS-003` from "Git plus externally held secrets" to "Git, secrets, and
  a healthy package index." It also requires an impure activation step.
- **Hand-packaging through nixpkgs.** Loses lockfile fidelity and requires
  packaging every local member plus each third-party dependency not already
  present. Strictly more work, not less.

The choice between the first alternative and the decision depends on which
cost is minimized: syncing at deploy is simplest to write once, and the closure
is simplest to operate across infrequent rebuilds separated by months. Given
how this deployment is actually used, the second is the one that matters.
