# Projection source recorder

Keeps every public NFL projection source found in December 2026, in full, so their forecasts can be compared at the same moment: how often each one changes, when it first takes in a finished game, how it treats an injury, and how it does several weeks ahead. ESPN's own projections are recorded by an installation, and Yahoo's and Sleeper's by `tools/yahoo-recorder` and `tools/sleeper-recorder`. It is a research tool, connected to no account and to nothing in the installed agent.

Python standard library only, 3.11 or later, and no login.

```bash
python3 tools/projection-source-recorder/recorder.py ~/history.sqlite3 --weeks 16 17 18 --once
python3 tools/projection-source-recorder/recorder.py ~/history.sqlite3 --weeks 16 17 18
```

`--mfl-league` and `--fleaflicker-league` add FantasySharks and Fleaflicker, whose feeds need the number of any publicly viewable league. The weeks stay fixed across rollovers, so a finished week keeps being read and shows whether its forecast was later changed or withdrawn.

## What it reads

Every source is read every five minutes, each on its own clock, so a slow one delays only itself. "Ahead" says whether separate forecasts for later weeks were served on December 23, 2026.

| Source | What it holds | Ahead |
| --- | --- | --- |
| `cbs` | Full stat lines | Yes |
| `omnibus` | Full stat lines with distributions, one file per game | Yes |
| `fantasysharks` | Points, in the scoring of the league given | Yes |
| `draftsharks` | Yards, touchdowns, and catches, and its consensus column | Placeholders |
| `fantasydata` | Stat lines, three players per position | Partly placeholders |
| `edraft` | Stat lines, 60 players per position | Next week |
| `fanduel` | numberFire's full stat lines, and a rest-of-season total | Total only |
| `fantasypros` | Chance of playing, expert ranks, and ten projections per position | When published |
| `fftoday`, `footballguys` | Stat lines; `footballguys` has four forecasters, 15 players per position, and a rest-of-season total; the forecasters' own pages are read once a week is posted | When published |
| `4for4` | Stat lines, ten players per position | No: every week's address serves the current one |
| `subvertadown`, `hashtag`, `fantasytools`, `start-or-sit`, `haber` | Stat lines, partly free for `subvertadown` | No |
| `linestar`, `pfn`, `rtf`, `ffsimple`, `fleaflicker` | Points; `fleaflicker` adds headline stats | No |
| `alexandria` | Points side by side from FantasyData, CBS, Draft Sharks, FFToday, Fantasy Football Calculator, and StartWho | No |
| `propsims` | Points and chance of playing; it was a week behind on December 23 | No |
| `blitz` | THE BLITZ's six free rows, its update time, which teams were reviewed by hand, and which injured players it assumes active | No |
| `yahoo-vendors` | Which vendors Yahoo lists for each period | |
| `espn-ranks` | ESPN analysts' weekly ranks and written outlooks | When published |
| `sleeper-lines`, `espn-props`, `bovada`, `startwho` | Betting lines on players, including alternate lines at Bovada and several books at StartWho | Unstarted games |

Check the week a page says it holds before using it: several sites answer an address for another week with the current one, and FantasyPros' Week 18 projections page held the 2025 season's. FanDuel names no week, so use the opponent it gives.

These are the sites' own pages and feeds, mostly undocumented, and they can change or stop. Several sites' terms bar automated reading, among them CBS, FanDuel, Sleeper, ESPN, Footballguys, RotoGrinders, and StartWho. Run it only where you accept that, keep the database private, and do not republish what it holds. A site that answers 401, 403, or 429 is left alone for an hour while the others carry on. It requests nothing behind a login.

## What it records

`pages` names each address read, by source. `reads` has a row for every request: when it finished, its status, the body it returned, or why it failed. `bodies` holds each response as received, gzip-compressed, and stored again only when its data changed. A read can have both a body and a failure, where the response came but was not what the recorder expected. Reordered JSON, page tokens, and rotating advertisements do not count as a change, so a body can differ from an unrecorded later one in those parts. Times are Unix seconds.

```sql
SELECT source, count(DISTINCT page) AS pages, count(DISTINCT body) AS versions,
       sum(failure IS NOT NULL) AS failures, datetime(max(finished), 'unixepoch') AS last
FROM reads JOIN pages ON pages.id = page GROUP BY source;
```

To read a page as of a time, take the last row in `reads` with a body, for that page, that finished by then:

```python
import gzip

data = db.execute(
    """SELECT data FROM reads JOIN pages ON pages.id=page JOIN bodies ON bodies.id=body
       WHERE name=? AND finished<=? ORDER BY finished DESC LIMIT 1""",
    (name, cutoff),
).fetchone()[0]
page = gzip.decompress(data)
```

## Running it as a service

Copy `recorder.py` to `~/projection-source-recorder/` on a host that stays up, and allow several gigabytes for a month. With lingering enabled, this systemd user unit keeps it running. An optional private `env` file can set `PING_URL`, which is pinged every five minutes until some source has gone six hours without a complete read; the log names it.

```ini
[Unit]
Description=NFL projection source recorder
After=network-online.target

[Service]
EnvironmentFile=-%h/projection-source-recorder/env
ExecStart=/usr/bin/python3 %h/projection-source-recorder/recorder.py %h/projection-source-recorder/history.sqlite3 --weeks 16 17 18
Restart=on-failure
RestartSec=300
UMask=0077

[Install]
WantedBy=default.target
```
