# The health collector

`collect.py` composes the deployment's health from facts the system left
behind by operating, and pushes the result to the external check. The host
role's timer runs it from the copied repository under its environment, as the
gateway's own user; `infra/host/README.md` covers the units, the ping URL,
and what the deploy registers.

Silence is this product's normal output, so a dead host, a wedged gateway,
and a quiet week look identical to the owner. The check turns absence into an
alert: it expects a push every period, and pages past its grace when none
arrives, or at once when one reports failure.

## What it reads

Nothing is asked and nothing is probed. A failing service cannot be asked, and
a synthetic ESPN read would spend the request budget on a question the last
real read already answered. The state files are found the way every other
process finds them, through `fantasy_state`, so the collector holds no copy of
that layout.

| Fact | Where it comes from |
| --- | --- |
| unit state, restart count, and how long each has been active | one `systemctl show` over the units named on the command line |
| disk | `statvfs` on the root filesystem |
| state file sizes | the read cache, the observations file, and the recorder's history, each with its write-ahead log |
| whether a league is bound with a credential pair | the ESPN profile names a league and the credential file is there. The pair is never opened; its presence is the only fact needed |
| last successful ESPN read per dataset | `cached_reads.retrieved_at` in the read cache, opened read-only. Both a new document and one ESPN confirmed still stands stamp the row |
| where each of the recorder's sources stands | `attempts` in the recorder's history, opened read-only: for each source the recorder reads, its latest attempt, its latest successful read, and its first attempt since it was last not due, which it has none of while its latest attempt found it not due. Any other source the history holds, such as a retired one, is left out. Where there is no attempt, the history file's own modification time stands in, since nothing but the recorder writes that file |
| last owner or channel turn | the newest `last_prompted_at` among the senders the runtime records against each session, counting only a sender that arrived through a channel the configuration enables. A session's own `lastInteractionAt` will not do: the owner's channel shares its session with the wake, jobs and events, which move that too, while an injection is no sender and the deploy's probe speaks as an operator |
| the reconciliation wake's last run | `lastRunAtMs` and `lastRunStatus` in the state of the scheduler's job declared as `agm.wake`, which the runtime keeps in the same shared state as the auth profiles, opened read-only. The scheduler records the run itself, so nothing on the agent's path reports it |
| whether the agent holds a model credential, and when it expires | the `provider` and `expires` of the matching profile in the runtime's shared auth store, which it keeps as one row of its shared state, opened read-only. The token material beside them is never read |
| what the context plugin's handlers did | the record the plugin keeps under the runtime's state directory: its latest twenty reference builds, one a turn, each with when it ended, how long the turn waited for it, the stop it was given, and whether it was built, and how many runs in a row each other handler has failed. Nothing else records either, since the release runs a turn without a handler that failed |
| the wake's cadence and the model's provider | `plugins.entries.agm-context.config.wakeEveryHours` and the provider half of `agents.defaults.model`, in the configuration named by `--config`, so neither alarm is measured against a second copy of the value |

## What it alarms on

Each names the owner action it implies, and none keys on the league being
quiet: quiet is normal on a bye and in February.

| Reason | Threshold | Owner action |
| --- | --- | --- |
| a named unit is not running | `ActiveState` outside active, activating, reloading, deactivating | read its journal on the host, then restart it or redeploy |
| a named unit is crash-looping | three or more automatic restarts, the latest under ten minutes ago | read its journal on the host, then redeploy |
| disk above threshold | 90 percent used | free space, or resize the host |
| no ESPN read has succeeded | six of the events service's polls since the newest read, or since the league was bound where nothing has been read yet. Only while a league is bound with a pair | check the events service; if ESPN refuses the pair, rotate the cookies through `owner_setup` |
| the read cache cannot be read | any error opening or querying it | read the collector's journal, then redeploy |
| the recorder has recorded no attempt | six of its polls since the newest attempt of any source, or since its history file was last written where it has none. Not while there is no history yet. Its unit stays active while it records nothing, so nothing else shows this, and this one alarm stands for every source | read the recorder's log on the host for why, then restart it or redeploy |
| a source has not been read | six of the source's own reads since its newest successful read, or since its first attempt since it was last not due where that is later, since the sources read at different paces. Never while its latest attempt found it not due, as the injury report is out of season. Its failed attempts are still recorded, so the alarm above stays quiet | read the recorder's log on the host for why, then restart it or redeploy |
| the recorder's history cannot be read | any error opening or querying it | read the collector's journal, then redeploy |
| the reconciliation wake is overdue | an hour past its configured cadence, measured from the later of its last run the scheduler recorded as `ok` and the gateway's own start | read the gateway's journal, then restart it or redeploy |
| the collector cannot read the wake's run record | any error opening or querying it | read the collector's journal, then redeploy |
| the agent holds no model credential | no profile for the configured provider, or no auth store, once a wake has been owed since the gateway started. The deploy adopts the seed while the gateway is stopped, and its probe turn is what reports a seed it could not adopt, so this waits rather than repeating that report | redeploy, which seeds one; if it stays absent, replace `CODEX_AUTH_JSON` and deploy again |
| the fantasy reference was not built | its last three builds were not, each turn receiving the plugin's notice in its place. The next build clears it | read the gateway's log on the host for why: `logs/gateway.log` under the runtime's state directory, which the gateway's unit appends to, not its journal |
| a context plugin handler keeps failing | its last three runs threw. A handler building the prompt that fails leaves that turn without what it adds. The next run that does not clears it | read the same log for which and why, then fix what it names |
| the collector cannot read the plugin's record | any error opening or parsing it. Not while the plugin has recorded nothing yet, which reads as no build recorded | read the collector's journal, then redeploy |
| the collector cannot read the auth store | any error opening or querying it | read the collector's journal, then redeploy. Never the remedy above: the credential may be perfectly good |
| the model credential is not being renewed | its stored expiry is past the same deadline, measured from the later of that expiry and the gateway's own start | read the gateway's journal for the refresh failure, then replace `CODEX_AUTH_JSON`, remove the stored profile as `infra/README.md` describes, and deploy again |

The two transitions are not failures because they are what a restart looks
like for a few seconds, and a deploy restarts the gateway. A crash loop is
alarmed separately because it never reaches `failed`: a process that runs for
more than a moment before dying stays under the start limit, and reads as
active or restarting on every sample. Restarting the unit resets the count,
so the owner action clears the alarm.

The wake is the one job the agent did not ask for, and it promises a run every
cadence. Unit state says a process is up; only the wake's run says the
scheduler is still firing what was declared and the gateway is still accepting
it. A scheduler that drops the job, or a gateway wedged after startup, stays
`active` and shows nothing else, so without this alarm either is invisible
until the owner asks.

A run is the scheduler handing the wake to the gateway, and it ends once the
gateway has accepted it. Whether the turn that follows
reaches the model and finishes is not part of it, and nothing here alarms on
that: a turn has no promised cadence of its own, and the wake runs in the
owner's conversation, whose history already carries token counts, so they
cannot tell a turn that completed from one that failed. The credential alarms
below cover the cause of a failing turn that has actually been seen.

Only a run recorded as `ok` counts. The scheduler records a run that could not
hand the wake over just as it records one that did, so a failed latest run
leaves the deadline measured from the gateway's start alone, which pages at
once on a gateway that has been up a while and lets the restart the remedy
names clear it.

Its floor is the later of the wake's last `ok` run and the gateway's start,
because a gateway that has only just started has not yet run the wake it owes.
Without that, a deploy or reboot after an outage would page before the wake had
a chance to run. A wake declared in the configuration but missing from the
scheduler reads as never run, and pages once a cadence and its grace have
passed since that start. Nothing here raises the cadence to shorten detection:
the wake does real work, and what it costs is a scheduling decision rather than
a monitoring one.

Both credential alarms are measured against the wake's own deadline rather than
against a window of their own. The runtime writes that store on a turn, so the
question each of them is really asking is whether a turn should have happened by
now, which is the question the cadence already answers. A second window here
would be a copy of the cadence that nothing keeps in step with it.

The plugin alarms read the plugin's own record because nothing else records
those failures: the release survives a plugin handler that throws by running
the turn without it, and the agent answers as usual. A single failure is a
degraded turn, which the agent works around, so it is carried in the body and
not alarmed; three in a row is a handler that is broken. The alarm holds until
the next run succeeds, and nothing ages out of it, so a quiet stretch with no
turns neither clears a broken handler nor raises one. Only the outcome reaches
the body: why is in the gateway's log, whose text can carry what the body must
not.

The owner-or-channel turn line is carried but never alarmed: those turns follow
the owner and have no promised cadence, so any window wide enough to avoid a
false alarm would prove nothing.

## What the body carries

The push carries the compact status the dashboard shows, so it answers "is it
alive and working" from a phone:

```text
status: ok
host: up 3d 4h
disk: 41% used, 22.1G free
state: state.sqlite3 21.6M, observations.sqlite3 5.8M, history.sqlite3 208.4M
unit agm-workspace.service: active (exited), 0 restarts
unit openclaw-gateway.service: active (running), 0 restarts
unit fantasy-events.service: active (running), 0 restarts
unit fantasy-recorder.service: active (running), 0 restarts
unit fantasy-reference.service: active (running), 0 restarts
unit fantasy-model.service: active (running), 0 restarts
espn: bound, last read 2m ago; league 2m, teams 2m, transactions 2m
recorder: template read 3m ago
model: openai, renews in 8d 3h
tick: last run 1h 47m ago, ok, cadence 6h 0m
reference: built 4m ago in 0.0s of 29s, 1 of the last 20 not built
plugin: no handler failing
agent: last owner or channel turn 3h 12m ago
collected: 2026-09-06T14:00:00Z
```

A failing push carries the same lines with `status: failing` and one line per
reason above it. The body reaches a third party, so it holds status facts only:
no credential value or fragment, no session, and nothing that names the league
or the owner. The ping URL is a bearer token and never appears in the body, in
the collector's output, or in an error it reports.

What the design also asks for and the system does not yet produce is left out
rather than invented: event cursor lag arrives when the component that writes
it does.

## Running it

The timer runs it with the runtime's state directory, the installed
configuration, the gateway's unit name, and one `--unit` for each unit the role
installs; `systemctl cat agm-health.service` on the host shows the line. It prints the body, which the journal keeps, and pushes it
once: to the check's own URL when nothing is failing, to its `/fail`
otherwise. It exits 1 when the push did not arrive and 2 when no ping URL was
in the environment. A lost push is what the check's grace is for, so nothing
here retries.

`--no-ping` prints the body and pushes nothing, which is how to read the status
by hand or run it from a checkout against the development installation's state:

```console
$ AGM_STATE_DIR=.run/state uv run python infra/health/collect.py \
    --state-dir .run/state/openclaw \
    --config openclaw/config/openclaw.json --no-ping
```

With no `--unit` it asks systemd nothing, so that runs anywhere. With no
`--config` no wake, no model, and no channel is configured as far as it knows,
so all three go unreported and unalarmed rather than reading as missing. The
credential alarm in particular would otherwise print a remedy that removes a
working credential, for a flag that is optional.
