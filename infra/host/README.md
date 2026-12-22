# The host configuration

`infra/ansible/roles/agm_host/` holds it, and `infra/ansible/host.yml` is what
applies it. The role says why each part of it is there. What it does not hold
is the portable agent configuration: it installs `openclaw/config/openclaw.json`
as it stands and points OpenClaw at it, writing only the installation values
that file includes, which is the division `docs/architecture.md` §9.3 draws.

The server keeps the distribution image it was created from. Nothing repartitions
it, and the keys the provider installed at creation are what reach it, so the
only things delivered from outside the repository are the three the agent needs
and one the host needs for itself. The agent's three: the bot token, which
reaches the Gateway through `/etc/openclaw/secrets.env`; the owner's numeric
Telegram id, which the role renders into the `/etc/openclaw/installation.json`
the configuration includes; and the Codex credential the model route
authenticates with. The host's one is the ping URL of the external liveness
check, in `/etc/openclaw/health.env`, which only the collector below reads. The
deploy writes the bot token, the owner's id, and the ping URL on every run, and
the credential only where the agent's store holds none.

The model credential is delivered as a seed rather than as the thing that
authenticates. `secrets.env` is read by systemd as root before the service drops
privileges, so root may keep it; the credential is read by the agent's own
process and has to reach the `openclaw` user. So the token pair is written to
`agents/main/agent/auth-profiles.json` under the state directory the unit
already owns, in the release's own credential format. This release reads that
file only as a legacy import, which its doctor performs and which
`OPENCLAW_NIX_MODE` disables, so the deploy runs the doctor's repair itself with
the mode unset and the gateway stopped. It sets `OPENCLAW_CONFIG_READONLY`
instead, which keeps the repair to the state: the `openclaw` user cannot write
the configuration, and the repair fails where it tries. The seed is delivered
only where the store holds no profile for the provider, so the release owns the
renewal from then on. The seed and the copy the repair archives beside it are
both removed afterwards, since a seed left beside a stored profile makes the
release refuse every turn.

The same repair is also how the release migrates state an older release wrote,
which the gateway refuses to start on. Once a repair succeeds the deploy records
the release that ran it in `/var/lib/agm/repaired-release`, and on every run it
asks the release, with the gateway still running, whether the store holds a
credential. Only a pinned release that is not installed or that the record does
not name, or a store that is empty or does not answer, has the deploy stop the
gateway, install the release, and run the repair, seed or not, before starting
it again; the stopped gateway also keeps a new release from starting on the old
state by itself. Otherwise the gateway keeps running until the play restarts it
at the end. The repair writes a backup of each database it migrates beside it,
and an older release refuses a database a newer one has migrated, so going back
means the pin and those backups together.

Handing over the Codex CLI's `auth.json` itself does not work here. The release
no longer reads that file on its own, and a profile pointed at the access token
in it is never renewed, so a host with no Codex CLI of its own to rewrite the
file reports an authentication failure once the token lapses.
`infra/README.md` carries what replacing the seed takes.

## The configuration and its include

`openclaw.json` is installed as it stands and includes `./installation.json`
beside it, which holds what belongs to one installation. Its workspace value is
rendered from the same variable the assembly unit is given, so the configuration
cannot name a directory nothing assembles; the owner's numeric Telegram id is
the only half the deployment carries. It is rendered twice, as the one sender
the bot admits and as the one sender treated as the owner, and a wrong or
absent one presents as a bot that does not answer.

Both files are 0644 in a directory that is 0755, which is load-bearing rather
than incidental. The Gateway opens its configuration as its own user, and a
directory it cannot enter reads to the release as a configuration that is not
there. The Gateway refuses to start on that and names it. A command run as that
user does not refuse: it proceeds on the release's own defaults, so the context
probe validates the configuration before it asks the Gateway for a turn, and an
unreadable one is named there rather than reported as a Gateway it cannot
reach. The bot token beside them keeps its own 0600, since systemd is
what reads that one.

## The agent's workspace

`agm-workspace.service` assembles `/var/lib/agm/workspace` before the Gateway
starts, and the Gateway requires it, because an assistant whose operating
contract failed to install does not fail: it answers as the general assistant
the runtime seeds for itself.

The directory is one namespace with two halves. Everything in
`openclaw/workspace/` is installed root-owned and carries the ext4 immutable
attribute, which refuses replacement, rename, and deletion. `USER.md`,
`MEMORY.md`, and `APPROVALS.md` are copied from `openclaw/memory-seed/` the
first time only, owned by the Gateway's user, and never made immutable. Every file directly in that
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

An installation off a dedicated host calls the same script with no owner and
no group, so it gets no retirement either and a dropped file lingers there.
`infra/local/README.md` covers an installation on a machine of its own, and
`CONTRIBUTING.md` the development installation.

This path is what `installation.json` names, and the deploy asserts afterwards
that the runtime assembled the one it named. The agent's own files are outside
`openclaw/workspace/` on purpose, so a checkout is not a workspace: pointing at
one leaves the agent unable to write them at all.

The agent's own files are seeded with a placeholder line rather than left
empty, because the agent edits files and cannot create them: one that
reaches zero bytes stays unwritable until someone restores a line by hand.
Nothing here re-seeds one, since a run that did would overwrite what the agent
wrote.

## Where the adapters come from

The repository is copied to `/opt/agm` and its environment built there from the
tracked lockfile, so the console scripts `openclaw.json` names as bare commands
resolve on the unit's `PATH`. That puts a package index on the path of a
rebuild: a deploy needs the index reachable and the locked versions still
published.

## The read-only dashboard

Nginx serves only the ACME challenge on port 80. It limits requests,
connections, and body size on HTTPS and proxies to `127.0.0.1:8000`. The
dashboard receives the numeric bot id derived from the token and the owner
id. Its account cannot enter the agent's home. A separate reader runs under
the agent account without network access and answers only the two recorded
views over a Unix socket. AppArmor limits its access to agent state to the
binding and the history and saved model runs. SQLite opens the stores read-only
and may create the auxiliary files for a database in write-ahead log mode.

The host requests a [short-lived IP certificate](https://letsencrypt.org/2026/03/11/shorter-certs-certbot)
and checks for renewal twice daily. Certbot reloads nginx after a successful
renewal. Check `systemctl status agm-certbot.timer` and
`journalctl -u agm-certbot.service` if renewal fails. A failed dashboard
deploy leaves the agent, recorder, and their health timer running.

## The liveness signal

`agm-health.timer` runs `agm-health.service` on the period the role's defaults
name, and from two minutes after a boot. The service is a oneshot that runs
`infra/health/collect.py` from the copied repository under its environment, as
the Gateway's user, over the units the role installs, with the ping URL in its
environment from `/etc/openclaw/health.env`, which systemd reads as root before
the service drops privileges. `infra/health/README.md` covers what the
collector reads, what it alarms on, and what the body it pushes carries. The
cadence it holds the reconciliation wake to comes from the installed
configuration rather than from anything here, so the wake and the alarm that
watches it cannot disagree.

The check it pushes to is registered by the deploy, from the runner, before
anything on the host changes: matched by the server's name and converged on
every run, with its period set to the timer's cadence and its grace from the
same defaults, so the two cannot disagree. The grace is what stops a reboot or
a deploy onto a bare server from paging the owner; a host that stays silent
past it is what does.
`docs/adr/0061-liveness-check-registered-by-the-deploy.md` is why the deploy
does this rather than the owner.

The service is deliberately not supervised into a retry loop and the timer is
not persistent: a push that never arrives is the signal, and the check is what
notices. The timer is enabled last, once the units it reports on are up, so the
first push after a deploy does not report a gateway the run had not started
yet. A deploy that stops the gateway stops the timer, and any push under way,
first, so no push reports a gateway stopped on purpose. If the deploy fails
before starting the timer again, it starts it anyway, and the next push reports
what the failure left.

Nothing about this reaches the agent. No unit, file, or tool here is in its
workspace or its catalog, and a failing agent is never asked to report on
itself.
