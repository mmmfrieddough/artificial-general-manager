# Provisioning, the host, and teardown

One playbook creates the three Hetzner Cloud resources the deployment stands
on: the SSH keys that may reach the host, a firewall, and the server itself.
Every resource is matched by name, so there is no state file anywhere and a
rerun converges rather than duplicating.

A second playbook, `host.yml`, configures what runs on the machine through the
`agm_host` role. The server keeps the distribution image it was created from,
so there is one install path rather than a first-install and a converge:
`infra/host/README.md` covers what it puts there.

Nothing here identifies an installation. The API token and the owner's Telegram
id come from the environment, the deploy key's public half is derived from the
private half the caller already holds, and everything else ships with the
default any installation would want, overridable one `-e` at a time.

## Running it

Ansible is a deploy-only dependency group, and the collections are pinned
separately from it:

```console
uv sync --group deploy
uv run ansible-galaxy collection install -r infra/ansible/requirements.yml
```

`HCLOUD_TOKEN` carries the API token, which is why no task names it. The public
half goes over as JSON, since `-e key=value` splits on whitespace:

```console
HCLOUD_TOKEN=... uv run ansible-playbook infra/ansible/provision.yml \
  -e "$(jq -n --arg key "$(ssh-keygen -y -f ~/.ssh/deploy)" \
          '{hetzner_host_deploy_public_key: $key}')"
```

The play ends by printing the server's public IPv4 address, or, where a caller
names `hetzner_host_address_file`, by writing it there instead, which is how
the workflow keeps it out of a run log that may be public. A rebuild yields a
new address, so nothing may record one.

Configuring the host is the separate step, against the address that came back.
`TELEGRAM_BOT_TOKEN`, `CODEX_AUTH_JSON`, `AGM_OWNER_TELEGRAM_ID`, and
`HEALTHCHECKS_API_KEY` are read from the environment rather than passed with
`-e`, which would put them in each task's process arguments. The gateway token
is deliberately not among them: both ends of it run on the host, so the play
mints one there on its first converge and keeps that one afterwards. The
external liveness check is matched by the server's name, which this playbook
resolves the same way provisioning does:

```console
TELEGRAM_BOT_TOKEN=... CODEX_AUTH_JSON="$(cat ~/.codex/auth.json)" AGM_OWNER_TELEGRAM_ID=... \
  HEALTHCHECKS_API_KEY=... \
  uv run ansible-playbook infra/ansible/host.yml -i "1.2.3.4," \
  --private-key ~/.ssh/deploy
```

`AGM_ESPN_WRITE_MODE` is read from the environment too, and unset means
`disabled`.

The play's first act is registering that check from the machine running it,
so a key the service refuses stops the run before the host has changed. The
tasks that register, find, and retire it are files of the `agm_host` role, so
both playbooks share the role's defaults for the check.

Run `host.yml` from a fresh clone. The role copies the tree it runs from onto
the host, leaving out only a fixed list of paths, so anything else a working
checkout holds, ignored files included, lands there too.

`host.yml` configures whatever address it is given, though the `deploy`
workflow only ever runs it against the server it provisions. Another host has
to run the image `hetzner_host_image` names, which the role is written against,
and be reachable as root over SSH by key. The inventory address must be the public
IPv4 address or the play must receive it as `-e agm_dashboard_ipv4=...`. Allow
inbound IPv4 TCP 80 and 443 there for the certificate challenge and dashboard.
It has to be a virtual or dedicated machine rather than
an unprivileged container: the workspace is held down with `chattr`, and the
role changes settings for the whole host, such as refusing password SSH and
capping the journal. The Healthchecks.io key is required all the same, and
`-e agm_check_name=<name>` names the check. `teardown.yml` retires the check
only after deleting the Hetzner server, so another host is torn down, and its
check retired, by hand.

## Tearing it down

`teardown.yml` refuses unless `AGM_TEARDOWN_CONFIRM` is the name it resolved,
then deletes the server and the firewall, matched by that name. The order is the
provider's: a firewall attached to a server cannot be deleted, and the server
task waits for the deletion to finish before the next one starts. The registered SSH keys are left alone, so the next provisioning run
starts from the keys it already has.

```console
TELEGRAM_BOT_TOKEN=... AGM_OWNER_TELEGRAM_ID=... \
  HCLOUD_TOKEN=... HEALTHCHECKS_API_KEY=... AGM_TEARDOWN_CONFIRM=agm \
  uv run ansible-playbook infra/ansible/teardown.yml
```

Before deleting a server, the play checks the owner's private chat and
restores the command button only if Dashboard still points to that server.
If the Telegram check or update fails, the server keeps its address. Supply
the same bot token, owner id, and any address override used to deploy.

It finds the external liveness check matched by the same name before it
destroys anything, which is what proves the key can retire one, and retires it
last, after the host is gone, so that a failure there leaves an alerting check
over a dead deployment rather than a live one with no monitoring. Where no
check by that name exists there is nothing to retire, and the run says so.

## Variables

Every value below is a default, and `-e` outranks all of them, which is how the
workflows carry one installation's overrides (`infra/README.md`).

| Variable | Default | What it is |
| --- | --- | --- |
| `hetzner_host_name` | `agm` | Names the server, its firewall, and the external liveness check, and is therefore the key all three are matched by. Held in `group_vars/all.yml`, since all three playbooks resolve it. Arbitrary, but changing it once a server exists provisions a second one beside the first |
| `hetzner_host_deploy_public_key` | unset | The deploy key's public half, derived from the private half the caller holds rather than stored beside it |
| `hetzner_host_extra_ssh_keys` | `[]` | Keys beyond the deploy key's, as `{name, public_key}`. Where the owner's own break-glass key goes |
| `hetzner_host_ssh_keys` | the two above, the deploy key named `deploy` | Registered with the provider, which matches a key by name and refuses a second one holding the same material, so a name changed here is not a rename. Installed on the server at creation; dropping one does not revoke it |
| `hetzner_host_location` | `nbg1` | Nuremberg, Germany. Falkenstein and Helsinki price the same tier identically |
| `hetzner_host_server_type` | `cx23` | 2 vCPU, 4 GB, 40 GB disk. Memory binds first: at their peaks the agent's processes outgrow the 4 GB, and the host role adds a 2 GB swap file out of the disk. Changing it rescales a server that already exists in place: the run powers it off for a few minutes, and its disk keeps the size it has, so a smaller type stays possible later |
| `hetzner_host_image` | `ubuntu-26.04` | The image the server keeps. The host role is written against its package set |
| `hetzner_host_backups` | `true` | Provider-native backups, which protect operator time rather than the data |
| `hetzner_host_firewall_rules` | SSH, IPv4 HTTP validation, and IPv4 HTTPS | Rules as the collection's `firewall` module takes them. No outbound rule means all egress is allowed |
| `hetzner_host_address_file` | unset | Where to write the server's public IPv4. Nothing is written when it is unset |

`host.yml` also takes these. It renders the period into both the timer and the
check, so the two cannot disagree:

| Variable | Default | What it is |
| --- | --- | --- |
| `agm_dashboard_ipv4` | `inventory_hostname` | Public IPv4 address validated by the certificate authority |
| `agm_check_name` | `hetzner_host_name` | Names the external liveness check, and is therefore the key it is matched by. Resolved in `group_vars/all.yml` from the server's name, so that one name matches every resource |
| `agm_health_period` | `300` | Seconds between pushes, and the period the check expects one in |
| `agm_health_grace` | `1200` | Seconds the check waits past the period before it alerts. Longer than a reboot and than a deploy onto a bare server |
| `agm_healthchecks_api` | `https://healthchecks.io/api/v3` | The management API the check is registered with. The self-hosted build answers the same API at its own address |
| `agm_gateway_unit` | `openclaw-gateway.service` | The unit the reconciliation wake runs inside. Its start is what the wake is given an interval from, so a deploy that restarts it does not page |

## Why it looks like this

`docs/adr/0030-hetzner-vps-stateless-ansible-provisioning.md` covers the
provider, the sizing constraints, and why name matching replaced a state file.
`docs/adr/0053-remove-nix.md` covers why the host is configured here rather than
declared as an operating system.
`docs/adr/0031-manual-github-actions-deployment.md` covers where the token and
the installation values are held, and `infra/README.md` covers the two workflows
that run these playbooks in anger.
