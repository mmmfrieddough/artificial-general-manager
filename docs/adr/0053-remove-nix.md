# ADR 0053: Remove Nix, and configure the host with Ansible

**Status:** Accepted; supersedes ADR 0041, amends ADR 0030 and ADR 0031 (what
configures the host and how it is installed), amends ADR 0042 (the development
shell and the closure it names), amends ADR 0046 (what makes disk the binding
constraint); amended by ADR 0133 on where the pinned version is recorded  
**Date:** August 29, 2026

## Context

Nix arrived as a toolchain and spread. It became the deployment, then the Python
packaging, then a prerequisite for committing. Each step followed reasonably
from the one before, and no step is where the aggregate became visible. This
record is about the aggregate.

The commit hook is where the cost was clearest. It refused any commit issued
outside the development shell, which is every commit an agent makes, because
agents run each command in a fresh non-interactive shell. A control that exists
to stop a credential reaching a published history instead stopped the work.
Where something here only works from inside a particular environment, that is a
defect rather than a convention to document.

Nix did three separable jobs: the development toolchain, delivery of the pinned
OpenClaw release, and the deployed host. The three are removed together because
the flake's input graph tied them together. The host imported the OpenClaw
module and package from one flake input, and the toolchain's formatter and host
evaluation ran through the same file, so any two of the three left the flake
standing and the third holding it there.

Two facts made the timing cheap. The host has been stood up, but it has not
generally run, so no decision here was load-bearing on live state. And OpenClaw
ships through ordinary channels including npm, which is the one thing Nix
appeared uniquely necessary for.

## Decision

**Nix is removed. The toolchain comes from the workspace lockfile and pinned
commit hooks, the OpenClaw release comes from npm, and the host is configured
with Ansible.**

`uv` supplies the interpreter and every Python tool, resolved from the same
lockfile the application members are resolved from. `pre-commit` supplies the
tools that are not Python, pins each by revision, and provides the commit hook
that the tracked hooks path already pointed at. Three things are installed by
hand: `uv`, Node, and `just`. Node is not a new requirement; it is the OpenClaw
runtime and the draft harness's, and the shell was hiding that rather than
removing it.

The OpenClaw release is pinned in `package.json`, and the host reads that same
file rather than carrying a second pin. Renovate can move an npm dependency,
which a flake input pinned to a tag it could not, so the weekly signal that
existed only to compensate is retired and the revalidation it carried moves onto
the pull request that proposes the bump.

The host keeps the distribution image it was created from. There is one install
path rather than a first-install and a converge, nothing repartitions the disk,
and the keys the provider installed at creation are the ones that reach it. The
adapters' environment is built on the host from the tracked lockfile.

**The immutable-configuration posture is now set rather than inherited.** The
release treats its configuration as read-only when `OPENCLAW_NIX_MODE=1`, which
the Nix package set as a side effect. Nothing else sets it, and with it unset
the release rewrites the configuration in place and leaves a backup beside it.
The deployed unit and the local run both set it themselves.

## Consequences

- A commit made from an ordinary shell runs the credential scan, which is what
  the hook was for. Nothing has to be entered first and nothing has to be
  skipped.
- **A rebuild now depends on package indexes.** `NFR-OPS-003` said Git, secrets,
  and Nix; it now says Git, secrets, and the indexes the pinned versions are
  published on. This is the cost ADR 0041 declined to pay and it is paid here
  deliberately: the alternative was a second packaging system for a workspace
  whose lockfile already describes it, and whose closure had never been built.
- **Bit-identical rebuilds are given up, and atomic rollback with them.** What
  actually matters stays pinned: the application dependencies by the lockfile,
  the OpenClaw release by `package.json`, the commit hooks by revision. A bad
  change is fixed forward or the server is rebuilt, which is cheap because
  nothing on it is irreplaceable beyond two memory files.
- **Drift is no longer corrected.** Ansible enforces what its tasks name and
  reverts nothing else, where the previous system reverted every hand edit.
  `NFR-OPS-002` says so rather than implying a guarantee that is gone.
- The Python tools move to their currently published versions rather than a
  package set's. The linter's default rule set had grown from 59 rules to 413
  in a release the pinned set predated, and adopting it reported real findings.
  Receiving that is the point of preferring the maintainers' defaults, but a
  linter release can now add work to an unrelated pull request.
- The credential scanner is no longer on `PATH` for arbitrary commands, only
  inside the hook that pins it. The check asserting that its rules still match
  this project's credential shapes moved to where that hook can supply it.
- Node's version becomes a real prerequisite rather than something the shell
  supplied. The release refuses to start below its floor and names it, so the
  failure is loud.
- The disk pressure ADR 0046 sized against is different in kind: no store and
  no retained generations, and instead a Node install, a Python environment,
  and the activity record. The tier is unchanged and the constraint is still
  disk.

## Alternatives rejected

- **Removing the toolchain and leaving the host on Nix.** The first slice
  attempted here. It leaves the flake standing, so a contributor still installs
  Nix, and the doc and task-runner edits are paid twice.
- **Pinning the Python tools to the versions the package set carried.** Avoids
  the linter's expanded defaults by freezing a snapshot of someone else's
  expertise. The findings it would have suppressed were real.
- **Installing the two non-Python tools by hand.** Grows the prerequisite list
  and moves their versions out of the repository, where nothing then records
  what a green run was green against.
- **Keeping the closure and installing nothing on the host.** The decision ADR
  0041 made. It buys a rebuild that does not need a package index, at the cost
  of a second packaging system for a workspace already described by a lockfile,
  and it was never built.
- **`openclaw gateway install`.** Writes a systemd *user* service, which on a
  headless server fails outright because user-level systemd wants a session bus
  and an `XDG_RUNTIME_DIR` that SSH does not set. A system unit written directly
  avoids lingering and the bug, and gives the service a dedicated user and
  start-at-boot without a login.
