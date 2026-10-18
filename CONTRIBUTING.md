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
and [`just`](https://just.systems/). Nothing else is a prerequisite. Node has to
clear the floor the OpenClaw release states in its own `engines`, which is above
what some distributions ship; `just agent` fails naming the version it wants. `uv`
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

This runs what CI checks a change against: the Python formatting, the `ruff`
lint, the `mypy` type check, the workflow lint, the planning-reference check,
the documentation cross-reference check, a credential scan of the whole history
and a check that its rules still match, the Python test suite, and `verify`, a
fidelity suite asserting that the bundled ESPN draft simulator still matches the
behaviour recorded in `docs/research/espn-draft-api.md`:

```console
just check
```

The remaining tools under `tools/` use the Python standard library only. They
resolve their own paths, so they run from any directory, and each carries a
README with a worked invocation naming anything else it needs, which for all but
the credential-scan rule check is nothing.

`just fmt` formats the repository's Python files.

With `direnv` installed, `direnv allow` loads the test credentials below on
arrival in the repository. It does nothing else.

### Running the agent

`just agent` runs the development installation from this checkout and
`just message "..."` sends it one turn from a second terminal, printing the
reply. `README.md` carries the rest. It reads nothing but the test credentials
below, and the Gateway's token and port are settled per checkout so that several
run at once without contending.

### Deploying

Ansible is a dependency group rather than part of the default sync, so it stays
off every check run:

```console
uv sync --group deploy
```

`infra/ansible/README.md` carries the worked invocations, and `infra/README.md`
the two workflows that run them in anger.

### Test credentials

Development runs against test credentials and nothing else: a test Telegram
bot, and test ESPN accounts holding teams in test leagues. They are throwaway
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
arranging the league an experiment needs. `SWID` and `espn_s2` are browser
cookies: sign in as the account, open any ESPN fantasy page, and copy both from
that session. No published lifetime exists for them, so work that suddenly fails to
authenticate usually needs them refreshed rather than debugged.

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

The pool lives outside the repository beside the credentials, at
`${XDG_CONFIG_HOME:-$HOME/.config}/agm/test-leagues/`: a file per league named
by its number and holding its ESPN league id, and a `<number>.claim` file naming
the checkout that holds it. Claims are therefore per machine, and each machine
working on the project needs a pool of its own. `tools/test-league-pool/README.md`
covers how the tool creates a league.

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
