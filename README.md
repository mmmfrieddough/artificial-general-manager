<p align="center">
  <img src="tools/telegram-identity/photo.svg" alt="Artificial General Manager" width="160">
</p>

# Artificial General Manager

A self-hosted AI agent that manages your ESPN fantasy football team with you, over Telegram.

[![checks](https://github.com/mmmfrieddough/artificial-general-manager/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/mmmfrieddough/artificial-general-manager/actions/workflows/checks.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.14](https://img.shields.io/badge/python-3.14-blue.svg)](https://www.python.org/downloads/)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)

Artificial General Manager (AGM) runs on your own machine or a small server, and you talk to it in a private chat with a Telegram bot you create. It reads your league and the NFL's injury news, works out lineups, waiver claims, trades, and playoff odds with dedicated calculation tools, and makes moves on ESPN once you approve them. Between your messages it keeps watch on the league, schedules its own checks around kickoffs and waiver runs, and messages you only when something deserves your attention.

> [!NOTE]
> AGM is unfinished and changes often. See [Project status](#project-status) for what it does not do yet.

## What it does

- **Talks to you in Telegram.** One private chat with a bot of your own, which answers only your Telegram account. Slash commands run its main routines, such as `/audit_lineup` and `/weekly_roster`, and anything else is ordinary conversation.
- **Sees the whole league.** Settings, standings, matchups and box scores, every roster, the player pool, ESPN's projections, pending claims and trade offers, and the league's activity, plus the NFL's official injury report, game-day inactives, depth charts, headlines, and transactions.
- **Does the math instead of guessing.** Deterministic tools find the best legal lineup and the lineup most likely to win this week's matchup, price free agents against replacement, compile waiver claims, and evaluate trades over the rest of the season. ESPN's own projections are the only forecast it uses.
- **Plays out the season.** It simulates the rest of the season for every team's chance of making the playoffs, earning a bye, and winning the title, and reruns it with a hypothetical trade, pickup, or result.
- **Makes the moves, with your OK.** It can set your lineup, add and drop players, file waiver claims and FAAB bids, and propose or answer trades. Nearly every move waits for your approval, and ESPN writes stay off until you turn them on.
- **Keeps watch while you are away.** A background service checks the league every few minutes for adds and drops, waiver results, trade activity, and injury news about your players. The agent also plans its own week: waiver checks before each run, a lineup check before each group of kickoffs, and a trade search in time for offers to clear review.
- **Speaks up only when it matters.** It always answers you. Otherwise it writes when there is a decision for you, a recommendation has changed, it made a move, or something failed.
- **Prepares your draft.** It builds a value board from your league's scoring, writes it to ESPN as your draft list, and recaps the draft afterwards.

## How it works

```mermaid
flowchart LR
    owner(["You, on Telegram"]) <--> gateway["OpenClaw gateway"]
    gateway <--> model["OpenAI model,<br/>through your ChatGPT plan"]
    gateway --> espn["ESPN tools:<br/>reads and approved moves"]
    gateway --> calc["Calculation tools:<br/>lineups, trades, season odds"]
    gateway --> nfl["NFL data tools:<br/>injuries, inactives, news"]
    events["Events service"] -- "league changes" --> gateway
    recorder["Recorder"] --> history[("History")]
```

AGM runs on [OpenClaw](https://github.com/openclaw/openclaw), an open-source agent runtime. The gateway polls your Telegram bot over an outbound connection. On a dedicated host, the read-only dashboard uses HTTPS at the server's IPv4 address. Deployment handles the certificate, and no domain or database server is needed. Before every turn the agent receives a fresh briefing on your league (standings, season odds, your roster and matchup, pending moves, and the latest injury news) together with its fantasy strategy and a handbook of ESPN's rules. It then works through three tool servers: ESPN, calculations, and NFL data. Those tools are all it has: no web search, browser, or shell.

Three background services run beside it. The events service watches the league and sends each change into the conversation, where the agent decides whether it matters to you. The recorder keeps a history of ESPN's projections and its simulation of your league's season, the NFL's injury reports, each game's weather forecast, and ESPN's play-by-play. The reference service keeps the briefing ready, rewriting it whenever that history changes. Everything is stored in SQLite files on the machine running AGM.

## Requirements

- **macOS or Linux.** Windows is not supported.
- **git, Python 3, [uv](https://docs.astral.sh/uv/), and [Node.js](https://nodejs.org/) 24.22.1 or later in the 24 line, or 26.12.1 or later, with npm.** OpenClaw starts on older patch releases but warns that their TLS may trust certificates signed with compromised keys. uv installs the Python version AGM runs on.
- **The [Codex CLI](https://github.com/openai/codex), signed in with a ChatGPT account whose plan includes Codex.** The agent's model runs on that plan, and its turns, including the ones it starts on its own, count against the plan's usage limits. An OpenAI API key does not work.
- **A Telegram account**, and a bot of your own from [@BotFather](https://t.me/BotFather).
- **An ESPN account with a team in an ESPN fantasy football league.**

## Quick start

These steps run AGM on your own machine. To run it on a server instead, see [Running it on a server](#running-it-on-a-server).

1. **Create a bot.** Message [@BotFather](https://t.me/BotFather), send `/newbot`, and keep the token it answers with. Each running copy of AGM needs a bot of its own.

2. **Find your Telegram user id.** Send your new bot any message, then read your id back from the Bot API:

   ```console
   export TELEGRAM_BOT_TOKEN=<your bot token>
   curl -s "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/getUpdates" |
     python3 -c 'import json,sys; print(*{u["message"]["from"]["id"] for u in json.load(sys.stdin)["result"] if "message" in u})'
   ```

   Do this before the first start. Once AGM is running it polls the bot itself, and Telegram serves updates to one poller at a time.

3. **Sign in to Codex.**

   ```console
   codex login
   ```

4. **Install AGM.**

   ```console
   git clone https://github.com/mmmfrieddough/artificial-general-manager.git
   cd artificial-general-manager
   python3 infra/local/install.py
   ```

   This installs AGM in a directory of its own, which `--prefix` chooses, and ends by printing where it went and the command that starts it. Keep the clone: updating starts from it.

5. **Add your two values** to `secrets.env` in that directory:

   ```ini
   TELEGRAM_BOT_TOKEN=123456:ABC...
   AGM_OWNER_TELEGRAM_ID=123456789
   ```

6. **Start it** with the command the installer printed. It runs in the foreground until you stop it with Ctrl-C. In the default directory, that is:

   ```console
   "$HOME/Library/Application Support/agm/bin/agm"   # macOS
   ~/.local/share/agm/bin/agm                         # Linux
   ```

7. **Say hello to your bot**, then connect your league.

A local copy borrows the Codex CLI's login, so about every ten days it needs `codex` run and itself restarted, as [The model login](infra/local/README.md#the-model-login) explains. [infra/local/README.md](infra/local/README.md) also covers keeping it running, updating it, starting over, and troubleshooting.

## Connecting your ESPN league

ESPN has no public API for fantasy leagues, so AGM uses two cookies from your own browser session, `SWID` and `espn_s2`.

1. Send `/owner_setup` to your bot, or just ask it to connect ESPN. It explains what to fetch.
2. On a computer, sign in at [espn.com](https://www.espn.com/fantasy/), open your league, open the browser's developer tools, and copy the `SWID` (braces included) and `espn_s2` cookies stored for espn.com. On an iPhone this takes a cookie inspection extension for Safari.
3. Send both values to the bot in one message. AGM checks them with ESPN before the agent reads your message, lists the leagues the account has a team in, and asks which one to manage. That choice is permanent for the installation, and [infra/local/README.md](infra/local/README.md#binding-another-league) says how to start over.
4. It reads the league back to you and sets up its scheduled checks.

The two cookies are a full ESPN session for your account. They travel through Telegram and, for the turn that carries them, to the model, and AGM keeps them only on the machine it runs on. Its stored conversation holds a note in place of `espn_s2`. When ESPN stops accepting the pair, the agent tells you and asks for a fresh one.

## Usage

Most of the time you just talk to it: ask whether to start one player over another, what a trade offer is worth, who to pick up, or where your team stands. On a dedicated host, tap **Dashboard** beside the message field to see recorded league data without sending a message or starting an agent turn. Type `/` to see the bot’s commands, including these routines:

| Command | What it does |
| --- | --- |
| `/audit_lineup` | Check your lineup against ESPN's projections, say what the best legal one is worth, and what to watch before kickoff. |
| `/weekly_roster` | Go through the roster for the week: the lineup you need, the bench to hold, and the waiver claims that get there. |
| `/week_targets` | Who you need on the roster for this week's best lineup, who to fall back on for each one you cannot get, and the kicker and defense. |
| `/bench_review` | Review the bench against everyone you could get, and put injured reserve right. |
| `/acquisition` | Claim, add, or drop players: build the waiver claims and file them once you approve. |
| `/waiver_results` | What the last waiver run did with your claims, and the follow-ups you approved for after it. |
| `/draft_prep` | Build your draft board and put it on ESPN as your draft list, or get the tier sheet before the draft. |
| `/draft_recap` | Review the finished draft: final rosters and how the league compares. |
| `/owner_setup` | Connect it to your ESPN league, or hand it fresh cookies once the old ones stop working. |

It also keeps what you tell it to remember: standing instructions, such as always asking before it drops anyone, and approvals for later, such as "if he's ruled out Sunday morning, start Z", which expire on their own.

## Letting it make moves

Until you allow it, AGM only reads and recommends. `AGM_ESPN_WRITE_MODE` in `secrets.env` sets how far a move gets, and AGM reads it when it starts:

| Value | What happens |
| --- | --- |
| `disabled`, the default | ESPN writes are refused, and the agent recommends instead. |
| `dry-run` | Each write is built and reported exactly as it would be sent, without sending it. |
| `enabled` | Writes reach ESPN and change your team. |

Any other value counts as `disabled`. With writes enabled, every move still needs your approval in the chat, apart from a few narrow cases its [operating contract](openclaw/workspace/AGENTS.md) spells out. It plays to win, as its [conduct policy](docs/conduct-policy.md) describes, so tell it your league's house rules if they are stricter than ESPN's.

## Running it on a server

A local copy works only while your machine is awake and the launcher is running. For an agent that keeps watch around the clock, a GitHub Actions workflow, run from your own fork of this repository or from a private repository that calls it, creates a small [Hetzner Cloud](https://www.hetzner.com/cloud/) server, installs AGM on it with Ansible, checks that it answers, and registers a [Healthchecks.io](https://healthchecks.io/) check that alerts you if the server goes quiet.

It needs a Hetzner Cloud API token, a Healthchecks.io API key, and an SSH key, besides the bot, Telegram id, and Codex login above. [infra/README.md](infra/README.md) walks through it, and [infra/ansible/README.md](infra/ansible/README.md) covers running the playbooks yourself, including against an Ubuntu server you already have.

## Project status

AGM is under active development and has no releases: `main` is the current version. Today it:

- manages ESPN fantasy football only, one team in one league per installation;
- computes season odds for head-to-head points leagues only;
- writes your draft list ahead of the draft, but does not draft live;
- runs its model only through a ChatGPT plan's Codex access.

Planned work is tracked in [issues](https://github.com/mmmfrieddough/artificial-general-manager/issues) and [milestones](https://github.com/mmmfrieddough/artificial-general-manager/milestones).

## Documentation

| Document | What it covers |
| --- | --- |
| [infra/local/README.md](infra/local/README.md) | Running AGM on your own machine: updating, starting over, logs, and troubleshooting |
| [infra/README.md](infra/README.md) | Deploying to a server with the GitHub Actions workflow |
| [openclaw/workspace/AGENTS.md](openclaw/workspace/AGENTS.md) | The agent's operating contract: when it speaks, and which moves need your approval |
| [knowledge/strategy.md](knowledge/strategy.md) | The fantasy strategy the agent works from |
| [docs/conduct-policy.md](docs/conduct-policy.md) | Which competitive tactics it uses, and which it never does |
| [openclaw/config/README.md](openclaw/config/README.md) | The agent configuration, and the values an installation reads |
| [docs/product-spec.md](docs/product-spec.md) | What the product does, and what it deliberately does not |
| [docs/architecture.md](docs/architecture.md) | Components, data flows, and security boundaries |
| [docs/adr/](docs/adr/README.md) | Decision records, with the reasoning behind each choice |
| [docs/research/](docs/research/README.md) | Dated observations of ESPN's undocumented API, its draft protocol, and NFL data sources |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Developing AGM, and how to contribute |

## Development

Development needs git, uv, Node.js, [just](https://just.systems/), and a C++17 compiler.

```console
git clone https://github.com/mmmfrieddough/artificial-general-manager.git
cd artificial-general-manager
just install   # the workspace, its tools, and the commit hooks
just check     # everything CI runs
```

Neither needs an account, since the checks run against fixtures. [CONTRIBUTING.md](CONTRIBUTING.md) covers running the agent from a checkout against test accounts, and everything else about contributing.

## Security

Please report vulnerabilities privately, as [SECURITY.md](SECURITY.md) describes, rather than in a public issue.

## Disclaimer

AGM is an independent project. It is not affiliated with or endorsed by ESPN, The Walt Disney Company, the NFL, OpenAI, or Telegram. It relies on ESPN's undocumented fantasy API and on public ESPN and NFL.com pages, which can change or break without notice, and you are responsible for following ESPN's terms of use and your league's rules. With writes enabled it changes your real team, and like any AI system it can be wrong, so treat its recommendations as advice. Data files under `tools/` that were derived from ESPN, such as the player and projection snapshots kept as test fixtures, remain ESPN's.

## License

AGM is released under the [MIT License](LICENSE).

The NFL game models' fitted data in `nfl_model.json.xz` and `play_by_play/fit-*.npz` under `packages/fantasy-engine/src/fantasy_engine/` is adapted from the play-by-play data of [nflverse](https://github.com/nflverse/nflverse-data), which is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
