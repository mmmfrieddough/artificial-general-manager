# Projection recorder

Records when ESPN changes each player's weekly projections, for the current
scoring period and every one after it, their season and rest-of-season
projections, and their injury status, every five minutes, in one read. ADR 0081 is why it runs off the
host and reads without credentials.

```bash
python3 recorder.py projections.sqlite3 --once   # one poll
python3 recorder.py projections.sqlite3          # poll every five minutes
PING_URL=https://hc-ping.com/<uuid> python3 recorder.py projections.sqlite3
python3 recorder.py projections.sqlite3 --league <id> --cookies cookies.json
```

Python standard library only. It reads ESPN's PPR league template, which
serves the same projections as a league scored the same way, and the current
season and week from the game endpoint; neither needs a login. Opponent
ratings come only from a league, read as one of its members: `--league` names
it and `--cookies` is a JSON file holding that member's `swid` and `espn_s2`.
Any league serves for when the ratings change, whatever its scoring.
`docs/research/espn-read-capability-matrix.md` §4.4 and §11.10 have the
observations.

## What it records

- `polls`: a row for each period recorded, every poll, with the time and how
  many players the read returned. A gap in these is time nothing was observed.
- `projections`: a row only where a player's projection for a week differs
  from the last one kept, in its points or any projected stat. `points` is null
  where ESPN withdrew a projection; a player never projected gets no row.
  `stats` is the projection's stat components as JSON, keyed by ESPN stat id
  (`23` carries, `58` targets, `53` receptions), and `pro_team_id` is the
  player's NFL team at that read. A team change alone adds no row. Scoring
  period `-1` is the season projection, `statSplitTypeId` 0, the total of the
  weekly projections for the weeks still to come, and period `0` is ESPN's
  rest-of-season record, `statSplitTypeId` 2, which ESPN has left unchanged
  for weeks at a time.
- `statuses`: a row only where a player's `injuryStatus` differs from the last
  one kept, such as `QUESTIONABLE` or `OUT`; null where ESPN carries none.
- `ratings`: with `--league`, the league's `positionAgainstOpponent` block as
  JSON, for the current week and the three after it, kept wherever it differs
  from the last one kept for that week.

A change row stamped `seen_at` happened after the latest poll of the same week
before it:

```sql
SELECT p.*, (SELECT MAX(q.polled_at) FROM polls q
              WHERE q.season = p.season AND q.scoring_period = p.scoring_period
                AND q.polled_at < p.seen_at) AS not_before
FROM projections p;
```

## Whether a projection has absorbed its game

`staleness.py` decides whether each game's players' coming-week projections
already account for that game. Given a snapshot of the coming weeks read
within an hour of a game's final whistle, it asks whether each player's share
of his team's targets and carries has moved since then in line with how far
his own share beat his projected one; until ESPN absorbs the game those shares
barely move. Without one, it falls back on a single read: whether the coming
weeks' shares follow the shares each player was projected and actually saw.
ESPN absorbs every game already over when it runs a batch, so the verdict
places one cut in the games' finish order that best explains every game's
evidence at once, whichever source each game's evidence came from. A game not
yet started has no result to absorb, one in play is stale, and one over whose
evidence says it is not absorbed is likely stale. A game whose first update has
landed is likely fresh rather than fresh, since ESPN has sometimes added to
that update in a later pass; once the week's last game is absorbed too, every
game is settled. A game whose own snapshot says a batch passed it over is
unclear, whatever the games around it say. A kicker's projection follows his
team's projected offense, which ESPN has updated in a later pass, so
`kicker_verdicts` calls him likely fresh only once most kickers whose games are
over have moved since their snapshots, and unclear until the week settles
where there are no snapshots to show it.

`backtest.py` replays those verdicts every half hour over one played week of
this recorder's log, beside the first pass in which each game's players
visibly moved with their own results and the first by which its kickers had
moved. The log's first poll after each final whistle stands in for the game's
snapshot, and `--drop-snapshots` judges a share of games, chosen at random,
without one. It reads the schedule, each game's final whistle and the week's
results from ESPN, so it needs the network but no login:

```bash
python3 backtest.py projections.sqlite3 5
python3 backtest.py projections.sqlite3 5 --drop-snapshots 0.5
```

## Running it as a service

On a Linux machine whose user has lingering enabled, a user unit starts at
boot and restarts after a failure:

```ini
# ~/.config/systemd/user/projection-recorder.service
[Unit]
Description=ESPN projection recorder
After=network-online.target

[Service]
EnvironmentFile=%h/projection-recorder/env
ExecStart=/usr/bin/python3 %h/projection-recorder/recorder.py %h/projection-recorder/projections.sqlite3 --league <id> --cookies %h/projection-recorder/espn-cookies.json
Restart=always
RestartSec=30

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now projection-recorder.service
journalctl --user -u projection-recorder -f
```

`env` holds `PING_URL=`, the ping URL of a Healthchecks check with a
five-minute period and a fifteen-minute grace. The recorder pings it after
every poll that read every week and their ratings, so the check alerts
once polls stop succeeding, including when ESPN stops accepting the cookies.
