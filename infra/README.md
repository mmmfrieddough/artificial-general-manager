# Deployment

Two workflows drive the deployment, both triggered by hand from the Actions tab.
`deploy` provisions the server and installs the host configuration onto it.
`teardown` destroys the installation.

`infra/ansible/README.md` documents the playbooks themselves and the variables
that have defaults, which are not set here.

## What it needs

The workflows run in your own fork of this repository, whose run logs are
public as this repository's are, or in a private repository of yours that calls
them, as [From a private repository](#from-a-private-repository) shows, whose
logs stay private. They need a Hetzner Cloud project, a Healthchecks.io project,
a Telegram bot and the owner's numeric id, the Codex CLI's ChatGPT login, and an
SSH key, which the table under [Secrets and variables](#secrets-and-variables)
covers with where each comes from. Setting up is then four steps:

1. Fork this repository, or make a private one that calls its workflows.
2. On a fork, enable workflows in its Actions tab, since GitHub leaves a fork's
   workflows off until they are.
3. Set the secrets and variables there.
4. Dispatch `deploy` from its Actions tab.

## From a private repository

A private repository can run both workflows from here, which keeps the
installation's secrets, variables, runs, and logs in it. It needs the secrets
and variables in the table below and two workflows that call these, passing
this repository's name, since a called workflow cannot see where it came from:

```yaml
# .github/workflows/deploy.yml
name: deploy
on:
  workflow_dispatch:
jobs:
  deploy:
    uses: mmmfrieddough/artificial-general-manager/.github/workflows/deploy.yml@main
    with:
      repository: mmmfrieddough/artificial-general-manager
    secrets:
      HCLOUD_TOKEN: ${{ secrets.HCLOUD_TOKEN }}
      DEPLOY_SSH_PRIVATE_KEY: ${{ secrets.DEPLOY_SSH_PRIVATE_KEY }}
      TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
      AGM_OWNER_TELEGRAM_ID: ${{ secrets.AGM_OWNER_TELEGRAM_ID }}
      CODEX_AUTH_JSON: ${{ secrets.CODEX_AUTH_JSON }}
      HEALTHCHECKS_API_KEY: ${{ secrets.HEALTHCHECKS_API_KEY }}
```

```yaml
# .github/workflows/teardown.yml
name: teardown
on:
  workflow_dispatch:
    inputs:
      confirm:
        description: Type the host name. Everything on the host is destroyed, not archived.
        required: true
jobs:
  teardown:
    uses: mmmfrieddough/artificial-general-manager/.github/workflows/teardown.yml@main
    with:
      confirm: ${{ inputs.confirm }}
      repository: mmmfrieddough/artificial-general-manager
    secrets:
      HCLOUD_TOKEN: ${{ secrets.HCLOUD_TOKEN }}
      TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
      AGM_OWNER_TELEGRAM_ID: ${{ secrets.AGM_OWNER_TELEGRAM_ID }}
      HEALTHCHECKS_API_KEY: ${{ secrets.HEALTHCHECKS_API_KEY }}
```

`@main` runs whatever the default branch holds when the run starts. A commit
in its place, passed as `ref` as well, pins one.

## Deploy

Everything a server has to be given is checked before one is created. Then
`deploy` provisions and configures. A run in a private repository reports the
server's address in its log and summary. A public repository's run logs are
readable by anyone, so there the address is masked, and the Hetzner Cloud
console shows it, as does `hcloud server ip <name>`.

There is one install path rather than two. The server keeps the distribution
image it was created from, so a first run and a converge are the same playbook
against a host that either already has what it asks for or does not. Converging
an existing host replaces no data.

The dashboard uses HTTPS at the server's public IPv4 address. Deployment
opens TCP 443 for the dashboard and TCP 80 for certificate validation, and
renews the certificate automatically. No DNS name or extra secret is needed.
A direct browser visit can load the page shell. Reading the league requires
a launch from the owner's Telegram account. After HTTPS passes its check,
deployment sets the Dashboard button in that account's private chat.
Redeploying updates the button if the address changes.

Configuring starts by registering the external liveness check the host will
ping, by the server's name and before anything on the host changes. Every
integration the Healthchecks.io project holds is attached, so the alert
channels are configured once on the project and reach the check on the next
deploy.

`infra/host/README.md` covers the configuration that playbook applies, the
check, and the collector that pushes to it.

Then the deploy checks that the installed configuration loads as the user the
assistant runs as, asks that assistant for one turn, and reads what the runtime
assembled for it: the component boundaries, the size against the route's
budget, whether any workspace file was injected short of what is on disk, and
whether a credential reached the prompt. The run summary carries the
measurements and which assertions held; the assembled text itself stays on the
host, under `/var/lib/agm/assembled-context/` and readable only by root, since
it is prompt material rather than a log. `infra/assembled-context/README.md`
covers the mechanism and what it does not establish.

A host whose assistant cannot yet run a turn fails that step, and the deploy
ends red having installed and converged everything before it.

The last step sets the bot's name, descriptions, and photo to the copies in
`tools/telegram-identity/`, replacing whatever BotFather was given.

### Rotating the model credential

The model credential reaches the host only when its store holds none, which is
a first build or a host whose profile has been retired by hand. Every converge
asks the release whether the store holds a profile, with the gateway still
running. Where it holds none, or where the pinned release has not yet repaired
the host's state, the converge stops the gateway and runs the release's state
repair, writing the credential first as a seed for that repair to adopt where
the store is empty, then removing the seed. The gateway starts again with the
rest of the converge. The repair refuses to run while the gateway holds the
state, which is why the stop comes first.

From that adoption the store is what authenticates, and the release refreshes
the access token, rotates the refresh token, and writes both back to the store
on its own, so nothing here has to be replaced on a schedule.

Never leave a seed on disk beside a store that already holds a profile. The
release reads it as a migration still pending and refuses every turn until it
is gone, and the repair that would consume it declines to displace the stored
profile.

An `openclaw` command on the host has to run as the gateway's own user and with
its environment, or it reads another store. The `as_agent` function in
`/usr/local/bin/agm-context-probe` is that invocation, with the host's values.

Replacing the credential is therefore needed only when the refresh token itself
stops working. It is three acts, in this order: replace
`CODEX_AUTH_JSON`; remove the stored profile on the host, as the gateway's own
user and with its environment, since a stored profile is what the release reads
and the delivered seed does not displace it. Both commands refuse to run while
the gateway holds the state, so stop it first, as root, and the health timer
with it so the stop is not reported:

```console
# systemctl stop agm-health.timer openclaw-gateway.service
$ openclaw models auth --agent main list
$ openclaw models auth --agent main logout openai:default --yes
```

then dispatch `deploy`, which is the only thing that writes the replacement to
the host and adopts it, and which starts the gateway and the timer again.
Replacing the secret on its own achieves nothing. The turn at the end of that
run is what says whether the replacement authenticates.

Where a replacement seed is refused as well, logging in on the host is the way
back. Over SSH, as the gateway's own user and with its environment:

```console
$ openclaw models auth --agent main login --provider openai --device-code
```

It prints a URL and a short code to enter in a browser anywhere, and waits
fifteen minutes. It persists the credential and then exits non-zero, because the
last thing it tries is to record the provider in `openclaw.json`, which
`OPENCLAW_NIX_MODE=1` refuses. That failure is after the write, so check the
auth store rather than the exit status.

## Teardown

`teardown` asks for the host name to be typed back before it does anything, and
then destroys rather than archives. `USER.md`, `MEMORY.md`, and `APPROVALS.md`
in the workspace under `/var/lib/agm/`, the activity record, and the recorder's
history in `/var/lib/openclaw/.local/state/agm/` are the owner's to copy off
over SSH first; nothing here does it for them.

The bot token and owner id are optional for teardown. Passing both lets
teardown restore the Telegram command button if Dashboard still points to
this host. A failed reset warns and teardown continues. If cleanup was
skipped or failed, avoid the old button until the next deployment updates it.

It also retires the external liveness check. A dead man's switch that outlives
what it watches alerts forever, and an owner trained to dismiss it will dismiss
the real one. `infra/ansible/README.md` covers the order it does that in.

## Secrets and variables

Set these on the repository. Secrets hold anything that grants access and
anything that identifies the owner; variables hold the rest, and are readable
in run logs.

| Name | Kind | What it is | Where it comes from |
| --- | --- | --- | --- |
| `HCLOUD_TOKEN` | Secret | Hetzner Cloud API token. Creates the resources and deletes them | A read and write API token for the project, from the Hetzner Cloud console |
| `DEPLOY_SSH_PRIVATE_KEY` | Secret | The key deploy installs and converges the host as root over. Its public half is derived from this on every run and registered with the provider, so there is no second copy to drift from it | `ssh-keygen -t ed25519 -N "" -f <path>`, then the contents of `<path>`, kept out of the working tree. It must have no passphrase, since the workflow derives the public half with `ssh-keygen -y` on a runner with no terminal to enter one at |
| `TELEGRAM_BOT_TOKEN` | Secret | The bot the assistant answers as. Written to the host, and a second installation must never share one | BotFather's `/newbot`, which answers with the token |
| `AGM_OWNER_TELEGRAM_ID` | Secret | The owner's numeric Telegram user id, which is the only account the assistant answers and the one sender it treats as the owner. Written into the host's `installation.json` on every run | Message the bot once and read the sender back from the Bot API, which `openclaw/config/README.md` covers. Held as a secret rather than a variable so that a run log on a public repository does not carry it (ADR 0057) |
| `CODEX_AUTH_JSON` | Secret | Contents of the Codex CLI's `auth.json`. The deploy takes the token pair out of it and delivers them in the release's own credential format, which the release then adopts and keeps renewed | `codex login` on a machine with a browser, then the contents of `~/.codex/auth.json`. Only the refresh token in it has to still work; the access token beside it is allowed to be stale |
| `HEALTHCHECKS_API_KEY` | Secret | Read-write key for the Healthchecks.io project. Deploy registers the check with it and teardown retires it; the host never holds it | The project's API key under its settings on Healthchecks.io. The project's own integrations are what the check alerts through, so Telegram and email are added there before the first deploy |
| `AGM_ESPN_WRITE_MODE` | Variable, optional | How far an ESPN write may get, as the root `README.md` describes. Written into the host's `installation.json` on every run | Set by hand. Unset means `disabled` |
| `DEPLOY_OVERRIDES` | Variable, optional | JSON object of Ansible variables, passed to every playbook as extra vars, which outrank the defaults `infra/ansible/README.md` documents | Written by hand where an installation wants something other than what ships. Unset means the defaults |

Every secret has to be set before the first deploy is dispatched.

The owner's own key is the usual reason to set the overrides, since the deploy
key is the only one the defaults put on the host. Every run's log prints the
overrides, so remove the key's comment, or make it generic, before pasting the
key in:

```json
{"hetzner_host_extra_ssh_keys": [{"name": "owner", "public_key": "ssh-ed25519 AAAA..."}]}
```

Keys reach a server only when it is created, so adding one here converges
nothing on a host that already exists; it takes effect on the next rebuild.
