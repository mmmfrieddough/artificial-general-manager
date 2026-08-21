# The host configuration

`flake.nix` exposes this as `nixosConfigurations.agm`, which is the name both
halves of the deploy install and converge by (`infra/README.md`).

`configuration.nix` holds the system-level half and says why each part of it is
there. What it does not hold is the agent's own configuration: it installs
`openclaw/config/openclaw.json` as it stands and points OpenClaw at it, which
is the division `docs/architecture.md` §9.3 draws.

Two files reach the host from outside the repository, because each carries a
value one installation holds: `/etc/ssh/authorized_keys.d/root`, which is how
anyone reaches the machine at all, and `/etc/openclaw/secrets.env`, which is
how the Gateway is given its bot token. The deploy writes both on every run.

## The agent's workspace

`agm-workspace.service` assembles `/var/lib/agm/workspace` before the Gateway
starts, and the Gateway requires it, because an assistant whose operating
contract failed to install does not fail: it answers as the general assistant
the runtime seeds for itself.

The directory is one namespace with two halves. Everything in
`openclaw/workspace/` is installed root-owned and carries the ext4 immutable
attribute, which refuses replacement, rename, and deletion. `USER.md` and
`MEMORY.md` are copied from `openclaw/memory-seed/` the first time only, owned
by the Gateway's user, and never made immutable. Every file directly in that
seed directory is copied, so nothing else belongs there.

The mixed permissions are the arrangement rather than a preference.
`infra/nixos/assemble-workspace.sh` carries why a read-only file mode is not
what protects a file here, and why the directory holding these files cannot be
closed instead. The two memory files also have to sit at the workspace root to
be injected at all, which is what rules out putting the writable half in a
subdirectory of its own.

A run installs the current set, then retires anything it finds carrying the
immutable attribute that it did not install, so a file dropped from
`openclaw/workspace/` leaves the host rather than lingering there and being
injected on every turn. The attribute is the record of what an earlier run put
there; nothing is stored beside the workspace.

Two things follow for whoever writes `installation.json`. Its workspace value
is this path, not a checkout, and the deploy asserts afterwards that the
runtime assembled the same one. And the two memory files are outside
`openclaw/workspace/` on purpose, so a checkout is not a workspace: pointing at
one leaves the agent unable to write its memory at all.

`USER.md` and `MEMORY.md` are seeded with a placeholder line rather than left
empty, because the agent edits files and cannot create them: a memory file that
reaches zero bytes stays unwritable until someone restores a line by hand.
Nothing here re-seeds one, since a run that did would overwrite what the agent
wrote.

## What a fresh installation does not do yet

It installs and converges. The assistant on it does not run: `openclaw.json`
includes an `installation.json` nothing writes yet, and the adapters it names
are console scripts no closure has put on `PATH`. Those arrive with the issues
that own them. Until they do, the deploy's last step has no turn to measure and
the run ends red (`infra/README.md`).

One consequence is worth knowing before it is met. The missing include stops
the Gateway on startup, and five restarts two seconds apart exhaust systemd's
start limit inside the first ten seconds of a boot. The unit is then `failed`
and stays that way, so whoever writes the include first needs
`systemctl reset-failed openclaw-gateway` before anything will start it.
