# Deployment

Two workflows drive the deployment, both triggered by hand from the Actions tab.
`deploy` provisions the server and installs the host configuration onto it.
`teardown` destroys the installation.

`infra/ansible/README.md` documents the playbooks themselves and the variables
that have defaults, which are not set here.

## Deploy

Everything a server has to be given is checked, and the configuration is built,
before one is created. Then `deploy` provisions, reports the address in the run
summary, and installs.

Which install depends on what answers. A server still running the bootstrap
image is installed onto with `nixos-anywhere`, which partitions the declared
disk and carries the host's own files in with it. One that already runs NixOS
is given those files over SSH and converged with `nixos-rebuild switch
--target-host`. Either way the closure is built on the runner, and converging
an existing host replaces no data.

`infra/nixos/README.md` covers the configuration those two paths install.

Then the deploy asks the installed assistant for one turn and reads what the
runtime assembled for it: the component boundaries, the size against the
route's budget, whether any workspace file was injected short of what is on
disk, and whether a credential reached the prompt. The run summary carries the
measurements and which assertions held; the assembled text itself stays on the
host, under `/var/lib/agm/assembled-context/` and readable only by root, since
it is prompt material rather than a log. `infra/assembled-context/README.md`
covers the mechanism and what it does not establish.

A host whose assistant cannot yet run a turn fails that step, and the deploy
ends red having installed and converged everything before it.

### Rotating the model credential

The model credential is delivered on every run and installed by the host once.
The deploy cannot write it where the runtime reads it: its transport is a tar
unpacked as root at `/`, and a Codex home inside that tree would take root's
ownership with it. So the credential lands in `/etc`, and the host copies it
into place under the agent's own user, which it does only into a path that has
none (`infra/nixos/README.md`).

Rotating it is therefore two acts: replace `CODEX_AUTH_JSON`, then delete
`/var/lib/openclaw/codex/auth.json` on the host so the next deploy seeds the
replacement. No restart belongs in that sequence. The pinned release reads this
file rather than persisting what it holds, through a cache keyed on the file's
own modification time, so a replacement is picked up on the next read. The turn
at the end of the run is what says whether it authenticates.

## Teardown

`teardown` asks for the host name to be typed back before it does anything, and
then destroys rather than archives. `USER.md` and `MEMORY.md`, which sit in the
workspace under `/var/lib/agm/`, and the activity record are the owner's to copy
off over SSH first; nothing here does it for them.

Its last step retires the external liveness check, which the playbook does not
touch. A dead man's switch that outlives what it watches alerts forever, and an
owner trained to dismiss it will dismiss the real one. Until a ping URL is
configured there is no check to retire, and the run says so in its summary.

Retiring it leaves `HEALTHCHECKS_PING_URL` naming a check that no longer exists,
so a later deploy needs a fresh check and that secret replaced. Left as it is,
the host pings a URL nothing answers and the deployment runs unmonitored.

## Secrets and variables

Set these on the repository. Secrets hold anything that grants access; variables
hold the rest, and are readable in run logs.

| Name | Kind | What it is | Where it comes from |
| --- | --- | --- | --- |
| `HCLOUD_TOKEN` | Secret | Hetzner Cloud API token. Creates the resources and deletes them | A read and write API token for the project, from the Hetzner Cloud console |
| `DEPLOY_SSH_PRIVATE_KEY` | Secret | Private half of a key registered in `HETZNER_HOST_SSH_KEYS`. Deploy installs and converges the host as root over it | `ssh-keygen -t ed25519`, kept out of the working tree. Its public half goes in `HETZNER_HOST_SSH_KEYS` |
| `TELEGRAM_BOT_TOKEN` | Secret | The bot the assistant answers as. Written to the host, and a second installation must never share one | BotFather's `/newbot`, which answers with the token |
| `CODEX_AUTH_JSON` | Secret | Contents of the Codex CLI's `auth.json`, which is what the model route authenticates with. Delivered on every run, installed once | `codex login` on a machine with a browser, then the contents of `~/.codex/auth.json`. That file is rewritten whenever the CLI refreshes, so a copy taken here goes stale on its own schedule |
| `HEALTHCHECKS_API_KEY` | Secret | Management key for the external liveness check. Teardown deletes the check with it | The project's API key on Healthchecks.io |
| `HEALTHCHECKS_PING_URL` | Secret | The check's ping URL, which is the bearer token that identifies it. Unset means no check exists yet | The check's own ping URL on Healthchecks.io, once a check exists |
| `HETZNER_HOST_NAME` | Variable | Names the server and its firewall, and is what teardown asks to have typed back | Chosen here. Nothing outside the deployment cares what it is |
| `HETZNER_HOST_SSH_KEYS` | Variable | JSON list of `{"name": ..., "public_key": ...}`, passed to the playbook as it stands | Written by hand, pairing a name with each public key that should reach the host |

Everything but the two Healthchecks values has to be set before the first deploy
is dispatched. Those two belong to teardown, which retires the check the host
pings, and stay unset until a check exists.
