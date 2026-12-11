# artificial-general-manager
An agent for managing fantasy sports rosters.

This repository develops the agent. Anyone can install it, and every
installation is its own: it answers one person, in one ESPN league, over its own
Telegram bot. An installation comes up in one of three ways, and none of them is
the project's:

- **on a dedicated host**, through the `deploy` workflow;
- **on a machine of its own**, installed to a prefix outside any checkout;
- **as the development installation**, run from a checkout to develop the
  agent.

`uv`, Node, and `just` are the toolchain, and
[CONTRIBUTING.md](CONTRIBUTING.md) covers them.

## The agent and its suite

The agent is a fantasy football expert who is also a power user, and everything
else this repository builds is the suite of tools it works through. The
baseline is a person on ESPN's fantasy site and app who watches the games and
reads the news, and the suite gives that person far more to see and do. Its
owner talks to it as an assistant, a collaborator, a sounding board, or a
plain-language way to work the system, and it often stands in for them: it
makes the moves they would make, keeps the team on course while they are away,
tells them about every event that matters, reminds them of what is coming, and
asks before anything risky.

The tools are meant to be plain instruments that show every state a manager
might need and take every action a manager can, with no opinions or
procedures. Those belong to the agent, in its skills and operating guidance,
because putting a model's reasoning where brittle hard-coded rules would
otherwise go is the reason to build an agent. Before every turn it is also
given what a manager would see on a homepage and carry in their head, and
anything there is meant to be retrievable in full.

Its decisions are meant to rest on a simulation of the rest of the league's
season: a move is worth what it does to the team's chance of the title, set
beside what a simpler calculation says, and the agent explains why the two
agree or differ, or says that it cannot.

The project is unfinished: much of this is not built yet, and parts built
before it was written down do not all follow it.

## Running an installation

An installation needs a Telegram bot of its own, the numeric Telegram user id of
the person it answers, and a model credential.

BotFather's `/newbot` answers with the bot's token. A bot is polled by one
installation at a time, so two installations never share one. To find the user
id, message the new bot once and read the sender back:

```console
curl -s "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/getUpdates" |
  python3 -c 'import json,sys; print(*{u["message"]["from"]["id"] for u in json.load(sys.stdin)["result"] if "message" in u})'
```

ESPN is supplied once the installation is running: its owner sends the
two browser cookies in the conversation, which installs them before the
agent's turn, and the agent then binds the league. Until then every ESPN
read reports that nothing is connected. How far an ESPN write may get is
the installation's own setting, `AGM_ESPN_WRITE_MODE`, which is `disabled`
unless it says otherwise. [openclaw/config/README.md](openclaw/config/README.md)
carries every value the Gateway reads.

### On a dedicated host

[infra/README.md](infra/README.md) covers the `deploy` workflow, which
provisions a server and installs the agent on it, and the secrets it is given.

### On a machine of its own

```console
python3 infra/local/install.py
```

That installs to a prefix of its own (`~/Library/Application Support/agm` on
macOS, `$XDG_DATA_HOME/agm` elsewhere, or `--prefix`): a copy of the files the
checkout tracks, its environment built from the lockfile, the pinned OpenClaw
release, and a launcher. Write the bot token and the user id into
`secrets.env` under the prefix, then start it:

```console
<prefix>/bin/agm
```

The launcher refuses to start without both values, since Telegram is the only
way anyone reaches the installation. It runs the Gateway, the events service,
and the recorder in the foreground and stops them together. `<prefix>/bin/agm openclaw ...` runs an `openclaw` command
against the installation. The checkout it was installed from plays no part in
running it; running the installer again replaces the source and keeps the
secrets, the state, and the memory files. Nothing keeps it running past the
terminal it was started in, and `openclaw daemon install` is there for anyone
who wants that.

The model credential is the Codex CLI's login, which `codex login` writes to
`~/.codex/auth.json`, or under `CODEX_HOME`. The installation points at the
access token in that file rather than copying it, which leaves the refresh to
the Codex CLI: running `codex` for anything at all and then restarting the
installation keeps it working, and a machine that has not used `codex` in about
ten days needs `codex login` again. A dedicated host is given its credential
differently, and [infra/host/README.md](infra/host/README.md) says how.

## Developing

```console
just install
```

`just` is for developing the agent, and every recipe that runs it runs the
**development installation**: the agent started from this checkout and
configured only from the test credentials that
[CONTRIBUTING.md](CONTRIBUTING.md#test-credentials) describes. Its bot is the
test bot and its league is a test league claimed for the checkout, and both
exist only to be tested against. Anything may be done to them at any time, with
nothing to confirm, restore, or report afterwards. The development installation
has no means of reaching a real league, and a real credential found in its
configuration is a setup error to fix.

```console
just agent
```

That claims a test league for this checkout the first time, as
[CONTRIBUTING.md](CONTRIBUTING.md#test-leagues) describes, and binds it with the
test manager's cookies on every start, then runs the same launcher an
installation on a machine of its own runs, with `.run/` as its prefix and the
checkout as its source: it assembles the workspace and the configuration and
starts the Gateway, the events service, and the recorder, holding the
terminal until it is stopped. ESPN writes are enabled. `AGM_GATEWAY_ONLY=1`
leaves both services out for a faster loop.

The Gateway needs a token to authenticate operator connections against, and a
port to listen on. The launcher settles both: the token is minted into
`.run/state/gateway-token` on the first start and kept afterwards, and the port
is chosen free, recorded in `.run/state/gateway-port`, and reused while it stays
free. Both are per checkout, so any number of checkouts run at once and none can
reach another's Gateway.

A turn goes to it from a second terminal:

```console
just message "what does my roster look like?"
```

That sends one turn as the owner, into the same conversation a Telegram message
from them joins, and prints the reply without sending it to Telegram. It talks
only to the Gateway this checkout started, and refuses when there is none.

An event reaches that conversation the way the events service delivers one,
naming the latest move in this checkout's test league, or the latest few given
a count:

```console
just event
just event 3
```

It prints the message it delivered. The service keys a repeat on the moves the
message names, so the same ones again within a few minutes answer with the
earlier turn rather than starting another.

Telegram is off unless the run asks for it, because every checkout on a machine
shares the one test bot and Telegram allows one poller per bot. Turn it on when
the change under test is Telegram's own behaviour, the one thing `just message`
cannot show:

```console
AGM_LOCAL_TELEGRAM=1 just agent
```

`just openclaw ...` runs an `openclaw` command against this checkout's
development installation. A bare `npx openclaw` in the checkout reaches
`~/.openclaw` instead, which belongs to whatever else on the machine uses
OpenClaw.

The workspace is assembled rather than pointed at, because the agent writes
`USER.md`, `MEMORY.md`, and `APPROVALS.md`, and `openclaw/memory-seed/` is
only where those start. Pointing the configuration at either directory in the checkout is silent
rather than an error. The shipped half is reinstalled on every run and the
agent's own files are left alone once they exist.

`.run/` is everything the development installation keeps, and it is ignored by
git: its `secrets.env`, written from the test credentials on every start, its
configuration, its workspace, and under `state/` the test league
binding and cookies, the Gateway's sessions, trajectories, and scheduled jobs,
the ESPN read cache, the record of what ESPN returned, the recorder's history,
the services' logs, and the Gateway's own log in `openclaw.log`. None of it carries into another
checkout, and removing the directory resets the installation to a first run.

A checkout that needs a long history to test against can start from a backup of
any installation's history, which holds no credentials: what ESPN, NFL.com and
Open-Meteo published, and ESPN's simulations of the bound league's season. Take the backup
where that installation runs, then restore it with the development installation
stopped; its recorder carries on from it as an installation does after downtime:

```console
$ sqlite3 history.sqlite3 ".backup history-backup.sqlite3"
$ rm -f .run/state/history.sqlite3 .run/state/history.sqlite3-wal .run/state/history.sqlite3-shm
$ sqlite3 .run/state/history.sqlite3 ".restore history-backup.sqlite3"
```

The model credential is shared with the Codex CLI the same way an installation
on a machine of its own shares it, so a Gateway left up past the access token's
expiry answers with an authentication error until it is restarted.
