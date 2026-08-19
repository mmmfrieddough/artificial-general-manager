# Provisioning

One playbook creates the three Hetzner Cloud resources the deployment stands
on: the SSH keys that may reach the host, a firewall, and the server itself.
Every resource is matched by name, so there is no state file anywhere and a
rerun converges rather than duplicating.

Everything above the machine belongs to NixOS. The server is created from a
stock Ubuntu image that the NixOS installation replaces, and nothing about the
running assistant comes from it.

Nothing here identifies an installation. The server name, the SSH keys, and the
API token are supplied at the command line and by the environment; the
defaults that ship are the ones any installation would want.

## Running it

Provisioning has a development shell of its own:

```console
nix develop .#infra
```

The collection is pinned outside the Nix closure, so install it once per
machine:

```console
ansible-galaxy collection install -r infra/ansible/requirements.yml
```

`HCLOUD_TOKEN` carries the API token, which is why no task names it:

```console
HCLOUD_TOKEN=... ansible-playbook infra/ansible/provision.yml \
  -e hetzner_host_name=agm \
  -e '{"hetzner_host_ssh_keys": [{"name": "deploy", "public_key": "ssh-ed25519 AAAA..."}]}'
```

The last task prints the public IPv4 address. Installing NixOS onto it is a
separate step, and a rebuild yields a new address, so nothing may record one.

## Variables

| Variable | Default | What it is |
| --- | --- | --- |
| `hetzner_host_name` | required | Names the server and its firewall, and is therefore the key both are matched by |
| `hetzner_host_ssh_keys` | required | List of `{name, public_key}`. Registered with the provider, and installed on the server at creation. Dropping one does not revoke it; the server keeps the keys it was built with |
| `hetzner_host_location` | `nbg1` | Nuremberg, Germany. Falkenstein and Helsinki price the same tier identically |
| `hetzner_host_server_type` | `cx23` | 2 vCPU, 4 GB, 40 GB disk. Disk is the constraint that binds; CPU and RAM are not expected to |
| `hetzner_host_image` | `ubuntu-26.04` | Bootstrap image, replaced by the NixOS installation |
| `hetzner_host_backups` | `true` | Provider-native backups, which protect operator time rather than the data |
| `hetzner_host_firewall_rules` | inbound SSH | Rules as the collection's `firewall` module takes them. No outbound rule means all egress is allowed |

Neither required variable has a default. An absent one stops the run with the
variable named, and before the server is created, which is the point: a server
created with no SSH key is unreachable and still billed.

## Why it looks like this

`docs/adr/0030-hetzner-vps-stateless-ansible-provisioning.md` covers the
provider, the sizing constraints, and why name matching replaced a state file.
`docs/adr/0031-manual-github-actions-deployment.md` covers where the token and
the installation values are held.
