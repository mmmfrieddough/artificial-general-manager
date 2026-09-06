# The health collector

`collect.py` composes the deployment's health from facts the system left
behind by operating, and pushes the result to the external check. The host
role installs it and a systemd timer runs it every five minutes as the
gateway's own user; `infra/host/README.md` covers the units, the ping URL,
and what the deploy registers.

Silence is this product's normal output, so a dead host, a wedged gateway,
and a quiet week look identical to the owner. The check turns absence into an
alert: it expects a push every period, and pages past its grace when none
arrives, or at once when one reports failure.

## What it reads

Nothing is asked and nothing is probed. A failing service cannot be asked, and
a synthetic ESPN read would spend the request budget on a question the last
real read already answered.

| Fact | Where it comes from |
| --- | --- |
| unit state and restart counts | one `systemctl show` over the units named on the command line |
| disk | `statvfs` on the filesystem named by `--disk`, root by default |
| state file sizes | `state.sqlite3` and `observations.sqlite3` under `--agm-state`, each with its write-ahead log |
| whether a league is bound with a credential pair | the ESPN profile parses and names a league, and the credential file is there. The pair is never opened; its presence is the only fact needed |
| last successful ESPN read per dataset | `cached_reads.retrieved_at` in `state.sqlite3`, opened read-only. Both a new document and one ESPN confirmed still stands stamp the row |
| last agent turn | the newest `updatedAt` in the runtime's session index under `--state-dir` |

## What it alarms on

Each names the owner action it implies, and none keys on the league being
quiet: quiet is normal on a bye and in February.

| Reason | Threshold | Owner action |
| --- | --- | --- |
| a named unit is not running | `ActiveState` outside active, activating, reloading | read its journal on the host, then restart it or redeploy |
| disk above threshold | 90 percent used | free space, or resize the host |
| no ESPN read has succeeded | 30 minutes since the newest read, or since the league was bound where nothing has been read yet. Only while a league is bound with a pair | check the events service; if ESPN refuses the pair, rotate the cookies through `owner_setup` |

`activating` is not a failure because it is what a restart looks like for a few
seconds, and a deploy restarts the gateway. The events service reads the league
every five minutes, so thirty minutes is six polls lost in a row.

Last agent turn is carried but never alarmed: turns follow the owner and the
schedule and have no promised cadence, so any window wide enough to avoid a
false alarm would prove nothing.

## What the body carries

The push carries the compact status the dashboard shows, so it answers "is it
alive and working" from a phone:

```text
status: ok
host: up 3d 4h
disk: 41% used, 22.1G free
state: state.sqlite3 21.6M, observations.sqlite3 5.8M
unit agm-workspace.service: active (exited), 0 restarts
unit openclaw-gateway.service: active (running), 0 restarts
unit fantasy-events.service: active (running), 0 restarts
espn: bound, last read 2m ago; league 2m, teams 2m, transactions 2m
agent: last turn 3h 12m ago
collected: 2026-09-06T14:00:00Z
```

A failing push carries the same lines with `status: failing` and one line per
reason above it. The body reaches a third party, so it holds status facts only:
no credential value or fragment, no session, and nothing that names the league
or the owner. The ping URL is a bearer token and never appears in the body, in
the collector's output, or in an error it reports.

What the design also asks for and the system does not yet produce is left out
rather than invented: event cursor lag and the last reconciliation tick arrive
when the components that write them do.

## Running it

The timer runs it as:

```console
$ HEALTHCHECKS_PING_URL=... python3 /usr/local/lib/agm/collect-health.py \
    --state-dir /var/lib/openclaw \
    --agm-state /var/lib/openclaw/.local/state/agm \
    --agent main \
    --unit agm-workspace.service \
    --unit openclaw-gateway.service \
    --unit fantasy-events.service
```

It prints the body, which the journal keeps, and pushes it: to the check's own
URL when nothing is failing, to its `/fail` otherwise. It exits 1 when three
attempts to reach the check all failed and 2 when no ping URL was in the
environment. It is deliberately not supervised into a retry loop; a push that
never arrives is the signal.

`--no-ping` prints the body and pushes nothing, which is how to read the status
by hand or run it from a checkout:

```console
$ python3 infra/health/collect.py --state-dir ~/.openclaw \
    --agm-state ~/.local/state/agm --no-ping
```

With no `--unit` it asks systemd nothing, so that runs anywhere.
