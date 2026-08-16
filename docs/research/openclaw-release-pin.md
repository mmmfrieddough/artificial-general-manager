# OpenClaw release pin

**Status:** Observation against the pinned release  
**Checked:** August 16, 2026  
**Related:** `NFR-SEC-019`, `FR-CONV-015`, `NFR-OPS-002`, `NFR-OPS-011`,
ADR 0042, `OQ-OPENCLAW-01`, and `AS-NIX-01`

This records what release the repository pins, and what that release does with
the Telegram transport. The effective capability catalog and MCP behavior are a
separate investigation.

## 1. What is pinned

`flake.nix` takes `github:openclaw/nix-openclaw/v2026.7.1` as an input. That tag
is a mirrored release tag: a `nix-openclaw` commit whose package state builds one
named upstream OpenClaw version, published after its own continuous integration
passed. It builds **OpenClaw 2026.7.1**, upstream revision `2d2ddc4`, released
July 13, 2026.

```console
$ nix develop .#openclaw --command openclaw --version
OpenClaw 2026.7.1 (2d2ddc4)
```

That shell carries `openclaw-gateway` rather than the `openclaw` bundle, which
adds an extended tool set the deployment does not run. It is separate from the
default development shell because the gateway is a 700 MiB source build that no
substituter reachable from here carries, and only OpenClaw work needs it.

2026.7.1 clears the `NFR-SEC-019` floor. The advisory behind that floor is
recorded with its source in
`docs/research/openclaw-telegram-delivery-and-interaction.md` §6.

Two currency notes, neither of which changes the pin:

- `nix-openclaw`'s `main` pins upstream 2026.7.1-2 and no mirrored tag exists for
  it yet. Both 2026.7.1-1 and 2026.7.1-2 are bug-fix releases — npm plugin
  metadata, Codex progress replies, Memory Core startup repair — with no
  security content, and plugin installation is disabled under Nix anyway.
- `nixpkgs` also carries an `openclaw` package (2026.5.7 on `nixos-26.05`), which
  would clear the floor without a new input. It is not used, because the host
  needs the module `nix-openclaw` ships, and taking the package from one source
  and the module from another is two pins that have to agree.

## 2. Telegram transport: long polling, no webhook

The pinned release satisfies `FR-CONV-015` by default rather than by
suppression. Its own shipped documentation, at
`lib/openclaw/docs/channels/telegram.md` inside the package:

> Production-ready for bot DMs and groups via grammY. Long polling is the
> default transport; webhook mode is optional.

Webhook mode is entered by setting `channels.telegram.webhookUrl` and
`channels.telegram.webhookSecret`; the four remaining webhook keys tune a
listener that defaults to `127.0.0.1:8787` and expects a reverse proxy in front,
so even that mode is not itself public ingress.

The configuration schema the binary emits agrees, and adds that nothing selects
webhook mode implicitly. Reading `.properties.channels.properties.telegram` out
of `nix develop .#openclaw --command openclaw config schema` gives:

```json
{
  "webhookProperties": [
    "webhookUrl",
    "webhookSecret",
    "webhookPath",
    "webhookHost",
    "webhookPort",
    "webhookCertPath"
  ],
  "withDefault": [],
  "required": [
    "dmPolicy",
    "groupPolicy"
  ]
}
```

A configuration that never mentions webhooks therefore polls, and there is no
webhook default to override. The same six properties, also without defaults,
repeat under `accounts.*` for the multi-account form.

Two further observations:

- Polling startup calls `deleteWebhook` before it begins, so starting a polling
  account clears a webhook registration rather than racing one. A transient
  failure there is not retried pre-poll; a surviving webhook surfaces as a
  `getUpdates` conflict, after which the transport is rebuilt and cleanup
  retried.
- The shipped documentation puts `pollingStallThresholdMs` at 120000 by default —
  milliseconds without a completed `getUpdates` before the polling watchdog
  restarts the runner. The schema carries the 30000–600000 bounds but no default
  value. This confirms the 120-second figure in
  `docs/research/openclaw-telegram-delivery-and-interaction.md` §1 against the
  pinned release.

This is step 1 of the revalidation procedure in
`docs/research/openclaw-telegram-delivery-and-interaction.md` §8, carried out as
far as a bot-less check reaches. **Not confirmed here:** an observed `getUpdates`
cycle against a live bot token, which needs a bot and arrives with first-owner
pairing. The remaining steps of that procedure are untouched.

## 3. Packaging facts observed at this pin

All of these come from the flake and module source at `v2026.7.1`, and none has
been exercised on a host.

- **The integration ships a NixOS module.** `nixosModules.openclaw-gateway`
  exists alongside `homeManagerModules.openclaw` and `darwinModules.openclaw`,
  so Home Manager is not required to run the gateway.
- **The NixOS module accepts an existing configuration file.**
  `services.openclaw-gateway.configFile` installs a file at `configPath` through
  `environment.etc` and points the unit at it with `OPENCLAW_CONFIG_PATH`,
  generating an `openclaw.json` from its own option surface only when that option
  is null. ADR 0042's fallback — rendering the portable file through the module's
  options — is therefore not needed on this path.
- **`services.openclaw-gateway.package` does not default to the pinned build.**
  Its default is `if pkgs ? openclaw then pkgs.openclaw else pkgs.openclaw-gateway`,
  which resolves against the host's `pkgs` rather than this input. `nixos-26.05`
  already carries `openclaw` at 2026.5.7, and applying `nix-openclaw`'s overlay
  makes `pkgs.openclaw` the batteries bundle instead — an extended tool set on
  the service `PATH` that `NFR-SEC-015` and ADR 0020 exist to keep off it.
  Neither is the pin, and both clear `NFR-SEC-019`, so a host that leaves
  `package` unset would diverge from the pin without announcing it.
- **Supported systems are `x86_64-linux` and `aarch64-darwin`.** The CPX21
  deployment target is x86_64 (ADR 0031), so the host is covered, and these are
  the two systems `flake.nix` now declares.
