# Provisioning, the host, and teardown

One playbook creates the three Hetzner Cloud resources the deployment stands
on: the SSH keys that may reach the host, a firewall, and the server itself.
Every resource is matched by name, so there is no state file anywhere and a
rerun converges rather than duplicating.

A second playbook, `host.yml`, configures what runs on the machine through the
`agm_host` role. The server keeps the distribution image it was created from,
so there is one install path rather than a first-install and a converge:
`infra/host/README.md` covers what it puts there.

Nothing here identifies an installation. The server name, the SSH keys, the API
token, and the owner's Telegram id are supplied at the command line and by the
environment; the defaults that ship are the ones any installation would want.

## Running it

Ansible is a deploy-only dependency group, and the collections are pinned
separately from it:

```console
uv sync --group deploy
uv run ansible-galaxy collection install -r infra/ansible/requirements.yml
```

`HCLOUD_TOKEN` carries the API token, which is why no task names it:

```console
HCLOUD_TOKEN=... uv run ansible-playbook infra/ansible/provision.yml \
  -e hetzner_host_name=agm \
  -e '{"hetzner_host_ssh_keys": [{"name": "deploy", "public_key": "ssh-ed25519 AAAA..."}]}'
```

The last task prints the public IPv4 address, and writes it to
`hetzner_host_address_file` when a caller names one. A rebuild yields a new
address, so nothing may record one.

Configuring the host is the separate step, against the address that came back.
`TELEGRAM_BOT_TOKEN`, `CODEX_AUTH_JSON`, `AGM_OWNER_TELEGRAM_ID`, and
`HEALTHCHECKS_API_KEY` are read from the environment rather than passed with
`-e`, which would put them in each task's process arguments. The name is what
the external liveness check is matched by, and the server's name is the one to
give it:

```console
TELEGRAM_BOT_TOKEN=... CODEX_AUTH_JSON="$(cat auth.json)" AGM_OWNER_TELEGRAM_ID=... \
  HEALTHCHECKS_API_KEY=... \
  uv run ansible-playbook infra/ansible/host.yml -i "1.2.3.4," \
  --private-key ~/.ssh/deploy -e agm_check_name=agm
```

The play's first act is registering that check from the machine running it,
so a key the service refuses stops the run before the host has changed. The
tasks that register, find, and retire it are files of the `agm_host` role, so
both playbooks share the role's defaults for the check.

## Tearing it down

`teardown.yml` deletes the server and then the firewall, matched by the same
name. The order is the provider's: a firewall attached to a server cannot be
deleted, and the server task waits for the deletion to finish before the next
one starts. The registered SSH keys are left alone, so the next provisioning run
starts from the keys it already has.

```console
HCLOUD_TOKEN=... HEALTHCHECKS_API_KEY=... \
  uv run ansible-playbook infra/ansible/teardown.yml -e hetzner_host_name=agm
```

It finds the external liveness check matched by the same name before it
destroys anything, which is what proves the key can retire one, and retires it
last, after the host is gone, so that a failure there leaves an alerting check
over a dead deployment rather than a live one with no monitoring. Where no
check by that name exists there is nothing to retire, and the run says so.

## Variables

| Variable | Default | What it is |
| --- | --- | --- |
| `hetzner_host_name` | required | Names the server and its firewall, and is therefore the key both are matched by |
| `hetzner_host_ssh_keys` | required | List of `{name, public_key}`. Registered with the provider, and installed on the server at creation. Dropping one does not revoke it; the server keeps the keys it was built with |
| `hetzner_host_location` | `nbg1` | Nuremberg, Germany. Falkenstein and Helsinki price the same tier identically |
| `hetzner_host_server_type` | `cx23` | 2 vCPU, 4 GB, 40 GB disk. Disk is the constraint that binds; CPU and RAM are not expected to |
| `hetzner_host_image` | `ubuntu-26.04` | The image the server keeps. The host role is written against its package set |
| `hetzner_host_backups` | `true` | Provider-native backups, which protect operator time rather than the data |
| `hetzner_host_firewall_rules` | inbound SSH | Rules as the collection's `firewall` module takes them. No outbound rule means all egress is allowed |
| `hetzner_host_address_file` | unset | Where to write the server's public IPv4. Nothing is written when it is unset |

`host.yml` takes one more, and the two below it are defaults it renders into
both the timer and the check, so the two cannot disagree:

| Variable | Default | What it is |
| --- | --- | --- |
| `agm_check_name` | required | Names the external liveness check, and is therefore the key it is matched by. Give it the server's name |
| `agm_health_period` | `300` | Seconds between pushes, and the period the check expects one in |
| `agm_health_grace` | `1200` | Seconds the check waits past the period before it alerts. Longer than a reboot and than a deploy onto a bare server |
| `agm_healthchecks_api` | `https://healthchecks.io/api/v3` | The management API the check is registered with. The self-hosted build answers the same API at its own address |
| `agm_gateway_unit` | `openclaw-gateway.service` | The unit the reconciliation wake runs inside. Its start is what the wake is given an interval from, so a deploy that restarts it does not page |

Neither required provisioning variable has a default. An empty or absent one stops the run
with the variable named, and before the server is created, which is the point: a
server created with no SSH key is unreachable and still billed.

## Why it looks like this

`docs/adr/0030-hetzner-vps-stateless-ansible-provisioning.md` covers the
provider, the sizing constraints, and why name matching replaced a state file.
`docs/adr/0053-remove-nix.md` covers why the host is configured here rather than
declared as an operating system.
`docs/adr/0031-manual-github-actions-deployment.md` covers where the token and
the installation values are held, and `infra/README.md` covers the two workflows
that run these playbooks in anger.
