# The host configuration

`flake.nix` exposes this as `nixosConfigurations.agm`, and both halves of the
deploy reach it by that name. `nixos-anywhere` installs it over the provider's
bootstrap image the first time, partitioning against the disk `disk.nix`
declares, and `nixos-rebuild switch --target-host` converges it every time
after that. Both build on the runner and copy the closure, so nothing is ever
built on a server sized on the assumption that nothing is.

`configuration.nix` holds the system-level half and says why each part of it is
there. What it does not hold is the agent's own configuration: it installs
`openclaw/config/openclaw.json` as it stands and points OpenClaw at it, which
is what `docs/architecture.md` §9.3 divides between the two.

## Reaching it

Which keys may log in belongs to an installation, so none is declared here.
sshd reads `/etc/ssh/authorized_keys.d/root` already, no rebuild rewrites it,
and the deployment writes it on every run.

Host keys are not verified in the other direction either. A rebuild yields a
new address and the installation replaces whatever answered at it, so there is
nothing stable to pin.

## What the deployment writes

| Path | Mode | What it is |
| --- | --- | --- |
| `/etc/ssh/authorized_keys.d/root` | 0644 | The public keys registered with the provider, which the installation would otherwise leave behind with the image |
| `/etc/openclaw/secrets.env` | 0600 | The Gateway's environment file. systemd reads it as root before the service drops privileges |

## What a fresh installation still cannot do

The host installs and converges. The assistant on it does not run yet, and
four things are missing rather than broken:

- `/etc/openclaw/installation.json`, which `openclaw.json` includes and which
  carries the workspace path and the owner's Telegram identity;
- the workspace closure that puts the stdio MCP entry points on `PATH`, without
  which the Gateway finds none of the adapters it launches by command name;
- `OPENCLAW_GATEWAY_TOKEN` in the environment file, which the Gateway
  authenticates operator connections with;
- the health collector's timer, and the Fantasy Events unit, which waits on
  that service being released at all.

The first of those stops the Gateway on startup with a named error, and five
restarts two seconds apart exhaust systemd's start limit within the first ten
seconds of a fresh boot. The unit is then `failed` and stays that way: whoever
writes the include first needs `systemctl reset-failed openclaw-gateway` before
anything will start it.
