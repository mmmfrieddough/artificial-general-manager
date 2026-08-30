# The host configuration

`infra/ansible/roles/agm_host/` holds it, and `infra/ansible/host.yml` is what
applies it. The role says why each part of it is there. What it does not hold
is the agent's own configuration: it installs `openclaw/config/openclaw.json`
as it stands and points OpenClaw at it, which is the division
`docs/architecture.md` §9.3 draws.

The server keeps the distribution image it was created from. Nothing repartitions
it, and the keys the provider installed at creation are what reach it, so the
only things delivered from outside the repository are the two the agent needs:
`/etc/openclaw/secrets.env`, which is how the Gateway is given its bot token,
and the Codex credential the model route authenticates with. The deploy writes
both on every run.

The second is delivered rather than installed. `secrets.env` is read by systemd
as root before the service drops privileges, so root may keep it; the credential
is read by the agent's own process and has to reach the `openclaw` user. So it
is copied into a Codex home under the state directory the unit already owns, and
only where none is there. That suits a file the release reads and never writes
back: the copy stays what the deployment delivered until someone deletes it, and
`infra/README.md` carries what rotating it takes.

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
`infra/host/assemble-workspace.sh` carries why a read-only file mode is not
what protects a file here, and why the directory holding these files cannot be
closed instead. The two memory files also have to sit at the workspace root to
be injected at all, which is what rules out putting the writable half in a
subdirectory of its own.

A run installs the current set, then retires anything it finds carrying the
immutable attribute that it did not install, so a file dropped from
`openclaw/workspace/` leaves the host rather than lingering there and being
injected on every turn. The attribute is the record of what an earlier run put
there; nothing is stored beside the workspace.

A local run calls the same script with no owner and no group, so it gets no
retirement either and a dropped file lingers there. `README.md` covers that
path.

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

## Where the adapters come from

The repository is copied to `/opt/agm` and its environment built there from the
tracked lockfile, so the console scripts `openclaw.json` names as bare commands
resolve on the unit's `PATH`. That puts a package index on the path of a
rebuild, which a closure did not: a deploy needs the index reachable and the
locked versions still published.

## What a fresh installation does not do yet

It installs and converges. The assistant on it does not run: `openclaw.json`
includes an `installation.json` nothing writes yet, so the Gateway stops on
startup. Five restarts two seconds apart exhaust systemd's start limit inside
the first ten seconds of a boot, and the unit is then `failed` and stays that
way, so whoever writes the include first needs
`systemctl reset-failed openclaw-gateway` before anything will start it. Until
then the deploy's last step has no turn to measure and the run ends red
(`infra/README.md`).
