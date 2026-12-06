# Game feed recorder

Keeps every version of each played game's public data: ESPN's game feed (the
game summary with its drive chart, play-by-play and box score) and nflverse's
play by play. A game's data is revised after it ends, mostly in ESPN's
Wednesday batch, and an installation's history shows when ESPN's projections
took in each game. Recording both lets one compare a projection pass with the
public data as it stood at that moment, rather than with the final version
read weeks later. It supplies evidence for how ESPN's projections take in a
played game (`docs/research/espn-projection-movement.md`) and for the forward
tests of the recovered projection model in issue #617.

```bash
python3 recorder.py feeds.sqlite3 --once   # one poll
python3 recorder.py feeds.sqlite3          # poll every five minutes
PING_URL=https://hc-ping.com/<uuid> python3 recorder.py feeds.sqlite3
```

Python standard library only, and no login. ESPN's scoreboard and game
summaries come from its public site API; nflverse's play by play from the
`pbp` release of `nflverse/nflverse-data` on GitHub, whose asset update time is
checked every fifteen minutes, inside GitHub's unauthenticated limit.

## What it reads, and how often

- It records regular-season and playoff games, and reads the feeds of the
  latest season's.
- Every poll reads the current and previous week's scoreboards; every six hours
  it reads every earlier week's, to list older games.
- A finished game's feed is read every 15 minutes on its first day, hourly to
  day 4, every 6 hours to day 14, then daily for the rest of the season; in the
  offseason only games under 14 days old are read. During ESPN's Wednesday
  batch, 3 PM to 8 PM US Eastern, when most corrected games are republished,
  every game under 14 days old is read hourly. A game the recorder saw in
  progress counts its age from when it saw it final, any other game from four
  hours after kickoff.
- At most 60 feeds are read a poll, most urgent first. A failed read is tried
  again after 30 minutes, or sooner where the game's own interval is shorter,
  and a poll stops reading after 5 failures.
- nflverse's file is downloaded only when the release's update time changes.

## What it records

- `polls`: a row for every poll that read the scoreboard, with how many games
  are recorded, how many feeds it read, how many had changed and how many
  failed, whether it checked nflverse (1), had no check due (0) or failed the
  check (-1), and in how many games nflverse's rows changed.
- `games`: one row per game, keyed by ESPN's event id, with its season, season
  type, week, kickoff (updated while the game is still to be played), whether
  ESPN shows it final and, for a game the recorder saw in progress and then
  final, when it saw it final.
- `feed_reads`: a row for every read of a game's feed, with the digest of its
  box score, drives and scoring plays. Consecutive reads with the same digest
  bound when a revision landed.
- `feed_versions`: the full game summary, gzip-compressed JSON, whenever that
  digest changes. Team records, odds, news and injury lists are kept but left
  out of the digest, since they move for reasons unrelated to the game.
- `pbp_releases`: a row whenever nflverse's release asset changes.
- `pbp_versions`: a game's rows from nflverse's file, every column, as
  gzip-compressed CSV with its header, whenever the game's rows change outside
  nflverse's model columns (expected points, win probability, completion
  probability and the like, which change at every rebuild with no stat
  changing). These rows are keyed by nflverse's game id, such as
  `2026_13_KC_LA`, rather than ESPN's event id.

Each stored version of one game's feed:

```sql
SELECT game, datetime(seen_at, 'unixepoch') AS seen, length(summary)
FROM feed_versions WHERE game = '401873009' ORDER BY seen_at;
```

## Running it as a service

Beside the other recorders, as a user unit on a Linux machine whose user has
lingering enabled:

```ini
# ~/.config/systemd/user/game-feed-recorder.service
[Unit]
Description=Game feed recorder
After=network-online.target

[Service]
EnvironmentFile=%h/game-feed-recorder/env
ExecStart=/usr/bin/python3 %h/game-feed-recorder/recorder.py %h/game-feed-recorder/feeds.sqlite3
Restart=always
RestartSec=30

[Install]
WantedBy=default.target
```

`env` holds `PING_URL=`, the ping URL of a Healthchecks check with a
five-minute period and a fifteen-minute grace. The recorder pings after every
poll that read the scoreboard and, when due, nflverse, unless every feed read it
attempted failed; one game's feed or one week's scoreboard failing does not stop
the poll, and `polls` counts the feed failures.
