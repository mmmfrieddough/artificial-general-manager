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

The model credential is the one thing a deploy delivers and does not reinstall.
The host seeds its Codex home from it the first time and leaves that copy alone
afterwards, because the runtime refreshes the copy it reads and a converge that
overwrote it would revert the host to a staler credential with nothing said.

Rotating it is therefore three steps. Replace `CODEX_AUTH_JSON`; on the host,
`systemctl stop openclaw-gateway` and then delete
`/var/lib/openclaw/codex/auth.json`; then run the deploy. The stop is
load-bearing twice over: a Gateway left running can refresh the credential it
holds back into the path just emptied, after which the deploy copies nothing and
the rotation is a silent no-op, and a process already holding the old one is not
what the new file is for. The converge starts the unit again, since it starts
every active target and the unit is wanted by one, so the assistant is
unreachable only in between. The turn at the end of the run is what says whether
the credential now on the host authenticates.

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

| Name | Kind | What it is |
| --- | --- | --- |
| `HCLOUD_TOKEN` | Secret | Hetzner Cloud API token. Creates the resources and deletes them |
| `DEPLOY_SSH_PRIVATE_KEY` | Secret | Private half of a key registered in `HETZNER_HOST_SSH_KEYS`. Deploy installs and converges the host as root over it |
| `TELEGRAM_BOT_TOKEN` | Secret | The bot the assistant answers as. Written to the host, and a second installation must never share one |
| `CODEX_AUTH_JSON` | Secret | Contents of the Codex CLI's `auth.json`, which is what the model route authenticates with. Delivered on every run, installed once |
| `HEALTHCHECKS_API_KEY` | Secret | Management key for the external liveness check. Teardown deletes the check with it |
| `HEALTHCHECKS_PING_URL` | Secret | The check's ping URL, which is the bearer token that identifies it. Unset means no check exists yet |
| `HETZNER_HOST_NAME` | Variable | Names the server and its firewall, and is what teardown asks to have typed back |
| `HETZNER_HOST_SSH_KEYS` | Variable | JSON list of `{"name": ..., "public_key": ...}`, passed to the playbook as it stands |
