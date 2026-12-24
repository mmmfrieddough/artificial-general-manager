# Contributing

This project is early in development. Small, focused contributions that match
the current implementation stage are easiest to review.

Read `docs/product-spec.md` §7, "Explicit non-goals and rejected approaches",
before proposing a feature. A number of plausible additions have already been
considered and declined there, each with its reasoning.

## Issues

Bug reports and project ideas are welcome through the issue forms. Blank issues
are disabled, so the forms are the way in.

**An accepted issue is not queued work.** Submissions from outside the project
begin as intake: they arrive without labels and enter the implementation queue
only when they are placed there deliberately. If you would like to implement
something, say so in the issue and wait for it to be placed before investing in
a large change.

Implementation work is organised with milestones, tracker issues, dependencies,
and a label scheme. `AGENTS.md` documents that machinery; it is not something a
submission needs to supply.

## Pull requests

Keep each pull request cohesive and reviewable. In the description:

- explain what changed and why;
- link the relevant issue, using `Closes #123` when merging should close it;
- list the commands you ran and their results, rather than asserting that they
  passed;
- call out limitations and follow-up work.

**Each document under `docs/` says in its status line what it is,** and
`AGENTS.md` says what a change owes it: a living document has the sentence the
change made untrue fixed, a decision record ships with the change it justifies,
and an observation of an external system is a dated record under
`docs/research/`.

## Working locally

Three things are installed by hand: [`uv`](https://docs.astral.sh/uv/), Node,
and [`just`](https://just.systems/). Nothing else is a prerequisite for building
and checking a change, and no account is either, since the checks run against
fixtures. Node has to fall in the range the OpenClaw release states in its own `engines`, which is above what some
distributions ship; `just agent` fails naming the versions it accepts. `uv`
resolves the Python toolchain from the workspace lockfile, and `pre-commit`
supplies the tools that are not Python, each pinned by the `rev` that names it
in `.pre-commit-config.yaml`.

`just` is the task entry point, and CI runs the same recipes, so a green local
run and a green CI run mean the same thing. `just --list` shows all of them.

The application packages form one `uv` workspace and the draft harness carries
its own Node dependencies. This installs both, and installs the commit hook that
scans a change for credentials before it becomes a commit:

```console
just install
```

This runs everything CI checks a change against, from the formatting and type
checks to a credential scan of the whole history and a fidelity suite asserting
that the bundled ESPN draft simulator still matches the behaviour recorded in
`docs/research/espn-draft-api.md`:

```console
just check
```

The Python tools under `tools/` use the standard library only, and the draft
harness, the live capture, and the compaction check run on Node. Each resolves
its own paths, so it runs from any directory, and carries a README with a worked
invocation naming anything else it needs.

`just fmt` formats the repository's Python files.

With `direnv` installed, `direnv allow` loads the test credentials below on
arrival in the repository. It does nothing else.

### Running the agent

Every recipe that runs the agent runs the **development installation**: the
agent started from this checkout and configured from the test credentials below
alone, with its model reached through your own Codex CLI login, as any
installation's is (`README.md`, "Requirements"). Its bot is the test bot and its
league is a test league claimed for the checkout, which "Test credentials" says
may take anything. A real credential found in its configuration is a setup
error to fix.

```console
just agent
```

That claims a test league for this checkout the first time, as "Test leagues"
below describes, and binds it with the test manager's cookies on every start.
It then runs the launcher an installation on a machine of its own runs
(`infra/local/README.md`), with `.run/` as its prefix and the checkout as its
source, holding the terminal until it is stopped. ESPN writes are enabled.
`AGM_GATEWAY_ONLY=1` leaves the events service, recorder, reference service, and
dashboard out for a faster loop. Without the recorder the reference has no
league, which it reads from the recorder's history.

The launcher prints a local dashboard URL. Open it to see the current
matchup, compare saved season odds from AGM and ESPN, and check when the
recorder last read each source. Stopping the agent also stops its dashboard.

```console
just dashboard
```

This starts only the read-only preview on a free loopback port. It needs no
credentials and can run before the first agent start, when there is no history
yet. Refreshing reads this checkout's history and saved model runs without
contacting ESPN or running a simulation. Ctrl-C stops it.

Both local launchers use the unauthenticated loopback preview, even when
Telegram messaging is enabled. They share the dashboard application with the
authenticated backend. Its tests use signed fixtures, so local development
needs no HTTPS tunnel or Telegram launch.

To test reply buttons, run `just agent configured` with `AGM_LOCAL_TELEGRAM=1` and `AGM_TEST_DASHBOARD_IPV4` set to the public IPv4 address of a disposable dashboard serving the same test league for the test bot. Stop the disposable Gateway first so only this checkout polls the bot. The local preview stays on loopback.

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
only to the Gateway this checkout started, and refuses when there is none. Only
a message that arrives over Telegram passes through the plugin's cookie
install, so ESPN cookies sent this way are not installed.

`just message "/new"` starts a fresh conversation instead, and returns once the
Gateway has taken it, so a turn sent after it answers from nothing earlier
turns said.

An event reaches that conversation the way the events service delivers one,
naming what the recorder kept over its latest poll of this checkout's test
league, or over its latest few given a count:

```console
just event
just event 3
```

It prints the message it delivered. The service keys a repeat on the polls the
message covers, so the same ones again within a few minutes answer with the
earlier turn rather than starting another.

Telegram is off unless the run asks for it, because every checkout on a machine
shares the one test bot and Telegram allows one poller per bot. Turn it on when
the change under test is Telegram's own behaviour, the one thing `just message`
cannot show:

```console
AGM_LOCAL_TELEGRAM=1 just agent
```

To save credits on turns that do not need the larger model, the conversation
runs on the model the configuration aliases as `dev` rather than the one every
installation runs. A change's final demonstration, and any run whose answer
depends on how well the model reasons, or on its context budget, compaction, or
caching, runs the configured model instead; any other model can be named too:

```console
just agent configured
just agent <provider>/<model>
```

`just openclaw ...` runs an `openclaw` command against this checkout's
development installation. A bare `npx openclaw` in the checkout reaches
`~/.openclaw` instead, which belongs to whatever else on the machine uses
OpenClaw.

The workspace is assembled rather than pointed at, because the agent writes
`USER.md`, `MEMORY.md`, and `APPROVALS.md`, and `openclaw/memory-seed/` is only
where those start. Pointing the configuration at either directory in the
checkout is silent rather than an error. The shipped half is reinstalled on
every run and the agent's own files are left alone once they exist.

`.run/` is laid out as any installation's directory is, and it is ignored by
git. Its `secrets.env` is written from the test credentials on every start.
None of it carries into another checkout, and removing the directory resets the
installation to a first run.

A checkout that needs a long history to test against can start from a backup of
any installation's history, which holds no credentials: what ESPN, NFL.com, and
Open-Meteo published, and ESPN's simulations of the bound league's season. Take the backup
where that installation runs, then restore it with the development installation
stopped; its recorder carries on from it as an installation does after downtime:

```console
$ sqlite3 history.sqlite3 ".backup history-backup.sqlite3"
$ rm -f .run/state/history.sqlite3 .run/state/history.sqlite3-wal .run/state/history.sqlite3-shm
$ sqlite3 .run/state/history.sqlite3 ".restore history-backup.sqlite3"
```

The model login is borrowed from the Codex CLI as any local installation's is
(`infra/local/README.md`, "The model login"), so a Gateway left up past the
access token's expiry answers with an authentication error until it is
restarted.

### Deploying

Ansible is a dependency group rather than part of the default sync, so it stays
off every check run:

```console
uv sync --group deploy
```

`infra/ansible/README.md` carries the worked invocations, and `infra/README.md`
the two workflows that run them in anger.

### Test credentials

Development reaches ESPN and Telegram through test credentials and nothing
else: a test Telegram bot, and test ESPN accounts holding teams in test leagues. They are throwaway
by definition, and so is everything they reach. Any write, any league setting,
and any message to the test bot is fair game at any time, however destructive
it would be elsewhere, with nothing to confirm beforehand, restore afterwards,
or report. No work in this repository connects to a real league or a real bot,
and no capability may depend on a particular league's configured values.

They live in one file outside the repository, at
`${XDG_CONFIG_HOME:-$HOME/.config}/agm/test.env`, which `just agent` reads and
`.envrc` sources by absolute path:

```console
export AGM_TEST_MANAGER_SWID=...
export AGM_TEST_MANAGER_ESPN_S2=...
export AGM_TEST_COMMISSIONER_SWID=...
export AGM_TEST_COMMISSIONER_ESPN_S2=...
export AGM_TEST_THIRD_SWID=...
export AGM_TEST_THIRD_ESPN_S2=...
export AGM_TEST_TELEGRAM_BOT_TOKEN=...
export AGM_TEST_TELEGRAM_USER_ID=...
```

Outside the repository because a gitignored file inside it exists only in the
checkout where it was written. Work happens in one worktree per task, and a
relative path resolves to a file that is not there, exporting empty strings
rather than failing. `direnv` prints a status line when the file is missing;
without `direnv`, source it in the shell that runs the work.

Three test accounts hold teams in each test league: an ordinary manager, the
league commissioner, and a third manager, which is what reading a pending trade
from a team not party to it takes. The development installation is the
manager's, so it sees what an installation's owner sees; the commissioner is for
arranging the league an experiment needs. `just agent` needs only the manager's
pair, the bot token, and the user id; the other two pairs are for `just league
create` and the research tools that work a league from those seats. `SWID` and
`espn_s2` are browser cookies: sign in as the account, open any ESPN fantasy
page, and copy both from that session. No published lifetime exists for them, so
work that suddenly fails to authenticate usually needs them refreshed rather
than debugged.

The bot token comes from BotFather and the user id is the Telegram account that
messages the test bot, found the way `README.md` describes for any bot.

### Test leagues

The test leagues are a pool, so that checkouts working at once each write to a
league no other checkout is writing to. `just league` lists it and who holds
each league:

```console
$ just league
AGM Test League 1  1234567890  held by /path/to/worktrees/some-task
AGM Test League 2  2345678901  free
```

**A league is claimed for a checkout, and the claim ends when that checkout's
directory is removed.** `just agent` claims one the first time it starts in a
checkout and binds the same one on every start after, so removing a finished
worktree is what returns its league. Claiming refuses a directory outside a git
checkout, so work that needs a league starts by making a worktree. The rest of
the claim's lifecycle is `just league claim`, which prints the checkout's
league and takes the lowest-numbered free one if it has none, `just league
claim <number>` for a particular one, and `just league release` to give one
back early. A running agent keeps the league it started with, so stop it before
changing the claim and start it again after.

League 1 is the oldest and so carries the most history: settled weeks,
standings, and transactions accumulate only as NFL weeks pass with the league
in existence. Work that depends on that history claims it by number. Everything
else takes whichever league is free.

`just league create [teams]` adds a league: it creates `AGM Test League <n>`
with four teams unless told otherwise, gives the commissioner and the manager
one team each and the third account the rest, schedules an autopick draft on
the next quarter hour at least fifteen minutes out, and adds the league to the
pool. The league is usable once that draft has run, a few minutes after it
starts. A league created mid-season plays from the current week, and the weeks
before it are on its schedule unscored.

**ESPN stops creating leagues late in the season.** In 2026 one was created on
December 3, and every attempt since December 13 has been refused with
`SEASON_LEAGUE_CREATION_NOT_ALLOWED`. From then until ESPN opens the next
season, do not try `create`. When every league is held, remove a checkout whose
pull request has merged, once it holds nothing uncommitted and nothing is
running from it, and claim the league it returns.

The pool lives outside the repository beside the credentials, at
`${XDG_CONFIG_HOME:-$HOME/.config}/agm/test-leagues/`: a file per league named
by its number and holding its ESPN league id, and a `<number>.claim` file naming
the checkout that holds it. Claims are therefore per machine, and each machine
working on the project needs a pool of its own. `tools/test-league-pool/README.md`
covers how the tool creates a league. A league made some other way joins the
pool when its ESPN league id is written to the next numbered file, which is how
a machine with only the manager's account starts one. The manager has to hold a
team in it, and since the development installation writes to it, it has to be a
league made for testing.

Absent variables mean the access is unavailable, not that it failed. Work
needing it stops and says so.

**Never commit credentials or league data.** Raw ESPN captures and browser
profiles carry account and league identifiers. Keep them in `captures/`, which
is gitignored along with browser profile directories, and write a committed
fixture by hand from what is there rather than committing the capture itself.

A capture saved under some other name is what the credential scanning is for:
`just secrets` reads the whole history, and the pre-commit hook `just install`
enables reads what is staged. The hook carries its own pinned `gitleaks` and
fails rather than passing without one. Issue and pull request text is covered by
no gitignore, so the same care applies when quoting output.

## Where things live

`AGENTS.md` is the entry point: it routes to the documents by the kind
of change you are making, and records the traps worth knowing before you start.

`docs/` holds the specifications, `docs/adr/` the decisions and their
reasoning, and `docs/research/` dated observations of the systems this project
does not control. Unresolved questions are issues.
