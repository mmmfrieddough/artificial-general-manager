# Stat correction recorder

Records every change ESPN makes to a played game's statistics, every thirty
minutes, and every change to one league's matchup results. ESPN's article gives
two limits on how late a correction can land, seven days after the game and the
Saturday after its week, which cannot both hold for a Monday game
(`knowledge/espn-mechanics/evidence/contradictions.md` C-09). Nothing recorded
the scores of played weeks over the days after them, so nothing could say which.

```bash
python3 recorder.py corrections.sqlite3 --once     # one poll
python3 recorder.py corrections.sqlite3            # poll every thirty minutes
ESPN_SWID=... ESPN_S2=... python3 recorder.py corrections.sqlite3 --league <id>
```

Python standard library only. The stat lines come from ESPN's PPR league
template, which needs no login. A read is about 1.3 MB compressed and carries
each player's four most recent games, so a correction to an older game than
that goes unseen. `--league`, or `LEAGUE` in the environment, adds one league's
matchup results, read with a member's `ESPN_SWID` and `ESPN_S2` cookies.

## What it records

- `polls`: a row for every read: the current scoring period, how many played
  lines the read carried, and how many differed from the last one kept.
- `lines`: a row only where a player's line for a game differs from the last
  one kept. `game` is ESPN's event id, `stats` the line's components as JSON
  keyed by ESPN stat id, and `applied_total` its points under the template's
  scoring. While a game is being played its lines change at every poll.
- `matchups`: a row only where a matchup's totals, points by scoring period or
  winner differ from the last one kept.

A correction is a change to a line after its game ended. Each game's changes,
latest first, with how long after the previous one each came:

```sql
SELECT scoring_period, game, player_id, datetime(seen_at, 'unixepoch') AS seen,
       applied_total,
       (seen_at - LAG(seen_at) OVER (PARTITION BY season, player_id, game
                                     ORDER BY seen_at)) / 3600.0 AS hours_since
FROM lines
ORDER BY seen_at DESC;
```

A change that follows the last by more than a few hours came after the game. A
league result moving with it is the `matchups` row of that week seen at the same
time or at the next nightly run.

## Running it as a service

Beside the other recorders, as a user unit on a Linux machine whose user has
lingering enabled:

```ini
# ~/.config/systemd/user/stat-correction-recorder.service
[Unit]
Description=ESPN stat correction recorder
After=network-online.target

[Service]
EnvironmentFile=%h/stat-correction-recorder/env
ExecStart=/usr/bin/python3 %h/stat-correction-recorder/recorder.py %h/stat-correction-recorder/corrections.sqlite3
Restart=always
RestartSec=30

[Install]
WantedBy=default.target
```

`env` holds `PING_URL=`, the ping URL of a Healthchecks check with a
thirty-minute period and a fifteen-minute grace, and, for a league's results,
`LEAGUE=`, `ESPN_SWID=` and `ESPN_S2=`. The recorder pings after every poll that
read the stat lines and, where a league is named, its results.
