# The host configuration

`flake.nix` exposes this as `nixosConfigurations.agm`, and both halves of the
deploy reach it by that name. `nixos-anywhere` installs it over the provider's
bootstrap image the first time, partitioning against the declared disk, and
`nixos-rebuild switch --target-host` converges it every time after that. Both
build on the runner and copy the closure, so nothing is ever built on a server
sized on the assumption that nothing is.

## What is declared here

The system-level half: the disk and the boot loader, key-only SSH, the service
identity and state directory the Gateway runs under, the file the Gateway is
given its secrets through, and what bounds the store and the logs.

The agent's own configuration is not. `openclaw/config/openclaw.json` is
installed as it stands and OpenClaw is pointed at it, rather than an equivalent
being generated from the module's Nix options. That is what keeps the file in
the repository the one that runs, and the capability surface it declares
reviewable in a pull request instead of observable only after a deploy.

The gateway package is set rather than left to the module, whose default
resolves against the host's own package set. That set carries a different
OpenClaw release under the same name, and every observation the repository
records was made against the pinned one.

## The disk

One GPT table: a 1 MiB partition for GRUB to embed itself in, and the rest as a
single ext4 root. The tier's 40 GB is the narrowest margin the deployment has
chosen, and a boundary drawn anywhere in it is capacity that cannot move to
whichever side fills first. The Nix store is the only thing here that grows
without an operator, so it is what the whole disk is left to.

Two things keep it from filling. Superseded system generations are collected
after thirty days, which is long enough to roll a bad deploy back. Journald is
held to 512 MB rather than the tenth of the filesystem it would otherwise take,
and the Gateway's own log file is rotated weekly, because the unit appends to a
file instead of the journal and nothing else would ever bound it.

## Reaching it

Which keys may log in belongs to an installation, so none is declared here.
sshd reads `/etc/ssh/authorized_keys.d/root` already, no rebuild rewrites it,
and the deployment writes it on every run. Password and keyboard-interactive
authentication are both off, and the firewall admits nothing but SSH.

Host keys are not verified. A rebuild yields a new address and the installation
replaces whatever answered at it, so there is nothing stable to pin.

## What the deployment writes

| Path | Mode | What it is |
| --- | --- | --- |
| `/etc/ssh/authorized_keys.d/root` | 0644 | The public keys registered with the provider, which the installation would otherwise leave behind with the image |
| `/etc/openclaw/secrets.env` | 0600 | The Gateway's environment file. systemd reads it as root before the service drops privileges |

The Gateway unit names that file without a leading `-`, so a host that never
received it fails the unit rather than starting a Gateway with no bot token and
nothing to poll.

## What is not here yet

- `/etc/openclaw/installation.json`, which `openclaw.json` includes and which
  carries the workspace path and the owner's Telegram identity. Until it is
  written the Gateway starts and stops with a named error about the missing
  include.
- The workspace closure that puts the stdio MCP entry points on `PATH`. The
  Gateway launches each adapter by command name, and finds none of them.
- The health collector's timer, and the Fantasy Events unit, which waits on the
  service being released at all.
