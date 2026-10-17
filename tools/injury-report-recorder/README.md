# Injury report recorder

Records when NFL.com's weekly injury report changes, row by row, every five
minutes, for every week with a game kicking off in the next seven days. It is the
instrument behind the publication timing in
`docs/research/nfl-injury-information.md`, run beside the projection recorder,
which keeps every change to ESPN's `injuryStatus` on the same five-minute clock.

```bash
python3 recorder.py injury-report.sqlite3 --once   # one poll
python3 recorder.py injury-report.sqlite3          # poll every five minutes
PING_URL=https://hc-ping.com/<uuid> python3 recorder.py injury-report.sqlite3
```

Python standard library only, and no login anywhere. Kickoffs come from ESPN's
season schedule. A page costs about 77 KB compressed, 400 KB uncompressed; it
offers no conditional request, so a poll always transfers the whole page. Seven
days is past any club's first filing for its next game, and until NFL.com moves
on to a week its address costs only a redirect.

The NFL.com terms permit no redistribution, so the database stays on the
machine that recorded it, as `nfl-injury-page` keeps its pages.

## What it records

- `polls`: a row for every page read. `served` is the week the page carries,
  read off its own week selector: until NFL.com moves on to a week, that week's
  address redirects to the current one, so a `served` other than the week asked
  for is another week's page, and null is a page that did not parse. A
  redirect is recorded from its target without downloading the page again, and
  with no counts. `games` and `tables` count the matchup strips and the club
  tables, and `awaited` lists the clubs whose heading rendered with no table
  under it, which is a filing still to come.
- `entries`: a row only where a club's row for a player differs from the last
  one kept for the week: position, injury, practice participation, or
  designation, as printed. `listed` is 0 where the row left the page, with the
  rest null. Rows are compared only on a page carrying the week asked for, so
  another week's page removes nothing. `club` is the abbreviation the page's
  matchup strip pairs with the club's heading, and players are keyed by their
  profile slug, or by name where the page links no profile.

A club's filing time is when its rows changed, after the latest poll before it:

```sql
SELECT e.season, e.week, e.club, e.seen_at, COUNT(*) AS rows,
       (SELECT MAX(q.polled_at) FROM polls q
         WHERE q.season = e.season AND q.week = e.week
           AND q.served = '/injuries/league/' || e.season || '/reg' || e.week
           AND q.polled_at < e.seen_at) AS not_before
FROM entries e
GROUP BY e.season, e.week, e.club, e.seen_at
ORDER BY e.seen_at;
```

ESPN's side is the projection recorder's `statuses` table, which keeps only
ESPN's player id. Joining the two takes each player's name, team, and position
from ESPN's player pool; `nfl-injury-page` measured a normalized name alone as
unambiguous within one week of this page. On October 17, 2026 the page spelled
two clubs differently from ESPN: its `AZ` and `WAS` are ESPN's `ARI` and `WSH`.

## Running it as a service

Beside the projection recorder, as a user unit on a Linux machine whose user
has lingering enabled:

```ini
# ~/.config/systemd/user/injury-report-recorder.service
[Unit]
Description=NFL.com injury report recorder
After=network-online.target

[Service]
EnvironmentFile=%h/injury-report-recorder/env
ExecStart=/usr/bin/python3 %h/injury-report-recorder/recorder.py %h/injury-report-recorder/injury-report.sqlite3
Restart=always
RestartSec=30

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now injury-report-recorder.service
journalctl --user -u injury-report-recorder -f
```

`env` holds `PING_URL=`, the ping URL of a Healthchecks check with a five-minute
period and a fifteen-minute grace. The recorder pings it after every poll that
read every week due.
