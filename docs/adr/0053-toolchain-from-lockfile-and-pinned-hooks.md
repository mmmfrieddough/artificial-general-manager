# ADR 0053: The development toolchain comes from the workspace lockfile and pinned hooks

**Status:** Accepted; amends ADR 0041 and ADR 0042 where they place development
in the Nix development shell  
**Date:** August 29, 2026  
**Relates to:** ADR 0030 and ADR 0031 (the host, which keeps Nix for now)

## Context

Nix arrived as a toolchain and spread. It became the deployment, then the
Python packaging, then a prerequisite for committing. Each step followed
reasonably from the one before, and no step is where the aggregate became
visible.

The commit hook is where the cost is clearest. It refuses any commit issued
outside the development shell, which is every commit an agent makes, because
agents run each command in a fresh non-interactive shell. A control that exists
to stop a credential reaching a published history instead stops the work, and
the way around it is to skip the hook. Where something here only works from
inside a particular environment, that is a defect rather than a convention to
document.

Nix does three separable jobs in this repository: the development toolchain,
delivery of the pinned OpenClaw release, and the deployed host. Only the first
is settled here, and the other two are what hold the flake in place.

Nothing about the toolchain needed Nix specifically. The Python half was always
a workspace with a single lockfile, and the shell added an interpreter and a
handful of binaries around it. Most of those binaries are themselves Python
packages. The two that are not are Go binaries whose projects publish
revision-pinned hooks.

## Decision

**The development toolchain comes from the workspace lockfile and from pinned
commit hooks.** `uv` supplies the interpreter and every Python tool, resolved
from the same lockfile the application members are resolved from. `pre-commit`
supplies the tools that are not Python, pins each one by revision, and owns the
commit hook.

Three things are installed by hand: `uv`, Node, and `just`. Node is not a new
requirement. It is the OpenClaw runtime and the draft harness's, and the shell
was hiding that rather than removing it.

The repository's checks run without Nix. What still requires it is the deployed
host, which is checked on its own and in its own continuous-integration job, so
that nothing else waits on a Nix installation.

## Consequences

- A commit made from an ordinary shell runs the credential scan, which is what
  the hook was for. Nothing has to be entered first and nothing has to be
  skipped.
- The Python tools move from the versions a package set carried to the
  currently published ones. This is not a neutral swap. The linter's default
  rule set had grown from 59 rules to 413 in a release the pinned set predated,
  and adopting it reported real findings across the standalone tools. Receiving
  that expansion is the point of preferring the maintainers' defaults rather
  than a side effect of the change, but it does mean a linter release can add
  work to an unrelated pull request.
- Interpreter management moves to `uv`, which fetches the pinned version rather
  than requiring it to be installed. A second machine no longer needs that
  interpreter to exist in a package set for the version this project targets.
  The pin stays because the members declare a floor, and a floor would let two
  machines run the checks on different interpreters.
- The credential scanner is no longer on `PATH` for arbitrary commands, only
  inside the hook that pins it. The check asserting that the scanner's rules
  still match this project's own credential shapes had to move to where that
  hook can supply it, which took it out of the test suite and into the standing
  checks. It runs on every change either way.
- A bit-identical toolchain across machines is given up. What actually matters
  stays pinned: application dependencies by the lockfile, the two non-Python
  tools by revision, and the OpenClaw release by the flake that still carries
  it.
- Two toolchains exist for as long as the host does, and a contributor who
  touches the host still installs Nix. That is the cost of settling one of the
  three jobs rather than all three, and it is bounded by the host being the
  only thing left on the other side.

## Alternatives rejected

- **Fixing the commit hook and keeping the shell.** Treats the symptom. The
  hook refuses commits because the toolchain is only reachable from inside an
  environment, and every other command in the repository has the same
  precondition.
- **Pinning the Python tools to the versions the package set carried.** Avoids
  the linter's expanded defaults by freezing a snapshot of someone else's
  expertise. The findings it would have suppressed were real, and the same
  expansion would have arrived the next time the package set moved.
- **Installing the two non-Python tools by hand as well.** Simpler to describe
  and it would have left the existing checks untouched, but it grows the list
  of prerequisites and moves their versions out of the repository, where
  nothing records what a green run was green against.
- **Removing Nix from the host in the same change.** The host has never been
  deployed, so replacing it carries little risk, but it cannot be demonstrated
  by running anything until a server exists. Bundling an undemonstrable rewrite
  with a change that runs here would obscure both.
