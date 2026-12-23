# Running AGM on your own machine

`install.py` installs AGM to a directory of its own, and the launcher it writes there runs it. The [README](../../README.md#quick-start) walks through a first install; this page covers the rest.

## Installing

```console
python3 infra/local/install.py [--prefix <directory>]
```

Run it from a git clone: it copies the files git tracks, so a downloaded source archive will not do. The default directory is `~/Library/Application Support/agm` on macOS and `$XDG_DATA_HOME/agm` elsewhere, which is usually `~/.local/share/agm`. The macOS path contains a space, so quote it in commands. AGM runs from its own copy, and updating it starts from the clone.

The directory holds:

| Path | What it is |
| --- | --- |
| `bin/agm` | The launcher |
| `source/` | A copy of the repository, its Python environment built from the lockfile, and the pinned OpenClaw release |
| `secrets.env` | This installation's own values, written once and never overwritten |
| `config/` | The configuration the launcher writes on every start |
| `workspace/` | The agent's instructions, reinstalled on every start, and the files the agent writes itself: `USER.md`, `MEMORY.md`, and `APPROVALS.md` |
| `state/` | Everything AGM keeps: the ESPN connection, the conversation and scheduled jobs, the recorded history, and the logs |

## secrets.env

One value per line, as `NAME=value`:

| Name | What it is |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | The token BotFather gave you for this installation's bot |
| `AGM_OWNER_TELEGRAM_ID` | Your numeric Telegram user id. The bot answers no one else |
| `AGM_ESPN_WRITE_MODE` | How far an ESPN write may get, as the [README](../../README.md#letting-it-make-moves) describes. Empty means `disabled` |

The launcher reads the file when it starts, so restart AGM after changing it.

## The model login

AGM uses the Codex CLI's ChatGPT login, from `auth.json` in `~/.codex`, or in `$CODEX_HOME` when that is set. It points at the file rather than copying it, and reads the access token when it starts. The token lasts about ten days, and the Codex CLI renews it whenever you use `codex`, so use `codex` for anything at all and restart AGM at least that often. If `codex` itself asks you to sign in again, run `codex login`.

A Codex CLI that keeps its login in the system keyring writes no `auth.json`. Set `cli_auth_credentials_store = "file"` in `~/.codex/config.toml` and run `codex login` again.

## Starting and stopping

```console
"<directory>/bin/agm"
```

The launcher writes the configuration, reinstalls the agent's instructions, and starts four processes in the foreground: the OpenClaw gateway, which talks to Telegram and the model, the events service, which watches your league, the recorder, which keeps the history, and the reference service, which keeps the agent's briefing on your league ready. A first start can take half a minute before the gateway listens. Ctrl-C stops all four, and if any one of them exits, the launcher stops the others.

`"<directory>/bin/agm" openclaw ...` runs an `openclaw` command against this installation, for example `openclaw --version`. A bare `openclaw` command reaches `~/.openclaw` instead, which is not this installation.

## Keeping it running

Nothing restarts AGM for you. It runs while the launcher runs and the machine is awake, so a terminal multiplexer such as tmux, or your system's service manager, can hold it if you want it to outlive the terminal. For an agent that keeps watch around the clock, [run it on a server](../README.md) instead.

## Logs

The gateway prints to the terminal and writes its log to `state/openclaw.log`. The events service, the recorder, the reference service, and the tool servers write JSON lines to `state/logs/<service>.jsonl`.

## Updating

Stop AGM, update the clone, run the installer again with the same `--prefix`, and start AGM:

```console
git pull
python3 infra/local/install.py
```

Installing over an existing directory replaces `source/` and keeps `secrets.env`, `state/`, and the agent's own files in `workspace/`.

## Binding another league

The agent binds one league, for one season, and will not move that binding itself. To manage a different league, or your league in a new season, stop AGM, delete `state/espn-profile.json`, start it again, and send `/owner_setup`. Your ESPN cookies stay installed, so the agent goes straight to listing your leagues. What the agent noted about the old league stays in its memory files; start over instead if you want those gone.

## Starting over

Stop AGM and delete `state/` and `workspace/`. The next start is a first start, with an empty conversation, nothing bound, and no ESPN cookies, and `secrets.env` is kept.

## Uninstalling

Stop AGM and delete its directory. If you are done with the bot as well, delete it with BotFather's `/deletebot`.

## Troubleshooting

- **`no AGM_OWNER_TELEGRAM_ID or TELEGRAM_BOT_TOKEN in .../secrets.env`.** Fill in both values.
- **`no model credential at .../auth.json; run: codex login`.** Sign the Codex CLI in with ChatGPT. If you have, see the keyring note under [The model login](#the-model-login).
- **The bot never answers.** The id in `AGM_OWNER_TELEGRAM_ID` is not yours: the bot ignores every other sender without a word. Read your id again with the `getUpdates` command from the README, with AGM stopped.
- **It answers with an authentication error.** The model login's access token expired; see [The model login](#the-model-login).
- **`the Gateway stopped before it listened`.** The gateway's own error is printed above that line, and `state/openclaw.log` has the detail. An unsupported Node.js version is one cause, and its error names the versions the pinned OpenClaw release accepts.

## The bot's profile

Out of the box your bot has the name you gave it in BotFather and no description or picture. [tools/telegram-identity](../../tools/telegram-identity/README.md) gives it AGM's name, descriptions, and picture, which the server deploy applies on every run.
