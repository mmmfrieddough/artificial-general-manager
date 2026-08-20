# Deployment

Two workflows drive the deployment, both triggered by hand from the Actions tab.
`deploy` provisions the server and installs the host configuration onto it.
`teardown` destroys the installation.

`infra/ansible/README.md` documents the playbooks themselves and the variables
that have defaults, which are not set here.

## Deploy

`deploy` refuses before it creates anything if it has no deploy key or bot
token, because a server created without what it takes to install onto it is a
billed machine the run cannot finish with. Then it runs the provisioning
playbook, reports the server's address in the run summary, and installs.

Which install depends on what answers. A server still running the bootstrap
image is installed onto with `nixos-anywhere`, which partitions the declared
disk and carries the host's own files in with it. One that already runs NixOS
is given those files over SSH and converged with `nixos-rebuild switch
--target-host`. Either way the closure is built on the runner, and a rebuild
of an existing host is idempotent rather than destructive.

`infra/nixos/README.md` covers what the configuration declares, what the deploy
writes onto the host, and what a fresh installation still cannot do.

## Teardown

`teardown` asks for the host name to be typed back before it does anything, and
then destroys rather than archives. `USER.md`, `MEMORY.md`, and the activity
record are the owner's to copy off over SSH first; nothing here does it for
them.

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
| `HEALTHCHECKS_API_KEY` | Secret | Management key for the external liveness check. Teardown deletes the check with it |
| `HEALTHCHECKS_PING_URL` | Secret | The check's ping URL, which is the bearer token that identifies it. Unset means no check exists yet |
| `HETZNER_HOST_NAME` | Variable | Names the server and its firewall, and is what teardown asks to have typed back |
| `HETZNER_HOST_SSH_KEYS` | Variable | JSON list of `{"name": ..., "public_key": ...}`, passed to the playbook as it stands |
