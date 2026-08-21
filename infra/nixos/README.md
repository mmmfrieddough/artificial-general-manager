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
