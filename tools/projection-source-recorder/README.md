# Projection source recorder

Keeps every public NFL projection source found in December 2026, in full, so their forecasts can be compared at the same moment: how often each one changes, when it first takes in a finished game, how it treats an injury, and how it does several weeks ahead. ESPN's own projections are recorded by an installation, and Yahoo's and Sleeper's by `tools/yahoo-recorder` and `tools/sleeper-recorder`. It is a research tool, connected to no account and to nothing in the installed agent.

Python standard library only, 3.11 or later, and no login.

```bash
python3 tools/projection-source-recorder/recorder.py ~/history.sqlite3 --weeks 16 17 18 --once
python3 tools/projection-source-recorder/recorder.py ~/history.sqlite3 --weeks 16 17 18
```

`--mfl-league` and `--fleaflicker-league` add FantasySharks and Fleaflicker, whose feeds need the number of any publicly viewable league. Choose a Fleaflicker league that starts defenses, or its feed leaves them out. The weeks stay fixed across rollovers, so a finished week keeps being read and shows whether its forecast was later changed or withdrawn.

## What it reads

Every source is read every five minutes, each on its own clock, so a slow one delays only itself. A source's requests are spaced evenly, since some sites refuse a burst, and its largest round so far takes about four minutes. That also keeps to the five seconds between requests FantasyPros asks for, for up to three weeks. A source's pages are therefore not all from one moment: where a site changes in between, one round holds both old and new, and a player who moves between two pages of a list can be missing or repeated until the next. `--once` takes as long as one such round. "Ahead" says whether separate forecasts for later weeks were served on December 23, 2026.

| Source | What it holds | Read from | Ahead |
| --- | --- | --- | --- |
| `cbs` | Full stat lines | Data feed, as XML, which the site compresses and its JSON it does not | Yes |
| `omnibus` | Full stat lines with distributions, one file per game | Data files | Yes |
| `fantasysharks` | Points, in the scoring of the league given | Data feed | Yes |
| `draftsharks` | Yards, touchdowns, and catches, and its consensus column | Table rows as HTML | Placeholders |
| `fantasydata` | Stat lines, three players per position | Pages | Partly placeholders |
| `edraft` | Stat lines, 100 players per position | Data feed | Next week |
| `fanduel` | numberFire's full stat lines, and a rest-of-season total | One GraphQL query | Total only |
| `fantasypros` | Chance of playing, expert ranks, and ten projections per position | Data feeds; the projections from pages | When published |
| `pfn` | Stat lines with ranges and a chance of playing | Data feed | When published |
| `fantasytools` | Stat lines, and a rest-of-season total | Data files; kickers and defenses from a page | Total only |
| `fftoday` | Stat lines | Pages | When published |
| `footballguys` | Stat lines, four forecasters, 15 players per position, and a rest-of-season total | Table fragments | When published |
| `4for4` | Stat lines, ten players per position | Pages | No |
| `start-or-sit`, `haber` | Stat lines | Data feeds | No |
| `subvertadown`, `hashtag` | Stat lines, partly free for `subvertadown` | Pages | No |
| `linestar`, `rtf`, `fleaflicker` | Points; `fleaflicker` adds headline stats | Data feeds | No |
| `alexandria` | Points side by side from FantasyData, CBS, Draft Sharks, FFToday, Fantasy Football Calculator, and StartWho | Page data | No |
| `ffsimple`, `propsims` | Points; `propsims` was a week behind on December 23 | Pages | No |
| `blitz` | THE BLITZ's six free rows, its update time, which teams were reviewed by hand, and which injured players it assumes active | Pages | No |
| `yahoo-vendors` | Which vendors Yahoo lists for each period | Data feed | |
| `espn-ranks` | ESPN analysts' weekly ranks and written outlooks | Data feed | When published |
| `sleeper-lines`, `espn-props`, `bovada`, `startwho` | Betting lines on players, including alternate lines at Bovada and several books at StartWho | Data feeds; `startwho` from its page | Unstarted games |

Three things keep the traffic down. A site that offers an ETag is asked only for what changed. The later pages of a list, and the pages of a week not yet posted, are read only once an earlier page shows they exist. And `omnibus`, `haber`, `fantasytools`, and `propsims` publish a small file that changes with each run, so their data is read when it changes and once an hour regardless.

Check the week a page says it holds before using it: `4for4` answers an address for another week with the current one, and FantasyPros' Week 18 projections page held the 2025 season's. FanDuel names no week, so use the opponent it gives. Footballguys answers for a forecaster who does not cover a position with the consensus.

These are the sites' own pages and feeds, mostly undocumented, and they can change or stop. Several sites' terms or robots files bar automated reading, among them CBS, FanDuel, FantasyPros' data feeds, Sleeper, ESPN, Footballguys, RotoGrinders, PropSims, and StartWho. Run it only where you accept that, keep the database private, and do not republish what it holds. A site that answers 401, 403, or 429 is left alone for an hour while the others carry on. It requests nothing behind a login, and nothing a site keeps for subscribers.

## What it records

`pages` names each address read, by source. `reads` has a row for every request: when it finished, its status, the body it returned, or why it failed. Status 304 repeats the body already held. Pages skipped because their small file had not changed have no row, so take their freshness from that file. `bodies` holds each response as received, gzip-compressed, and stored again only when its data changed. `espn-ranks`, `sleeper-lines`, and `bovada` are large pages of which a few parts change at a time, so they are kept in `items` instead: one row for each rank, outlook, or price, added when it changes, with a null value once it leaves the page. The rows for a player, line, market, or event hold everything else the page says about it. Their reads have no body, unless the page could not be split, which keeps it whole and is printed to the log. A read can have both a body and a failure, where the response came but was not what the recorder expected. Reordered records, page tokens, clocks, rotating advertisements, Sleeper's pick counts, LineStar's news and vote counts, the ownership beside ESPN's ranks, the ranks beside `alexandria`'s points, and everything on ESPN's scoreboard but games, their state, spread, and total do not count as a change, so a body or an item can differ from an unrecorded later one in those parts. Times are Unix seconds.

```sql
SELECT source, count(DISTINCT page) AS pages, count(DISTINCT body) AS bodies,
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

For `espn-ranks`, `sleeper-lines`, and `bovada`, first take the page's last read by then with status 200 or 304. If it has a body, the page was kept whole that time: use the body. If not, take each item's last row by then and leave out the null ones:

```sql
SELECT item, value FROM (
    SELECT item, value, max(items.finished) FROM items JOIN pages ON pages.id=page
    WHERE name=? AND items.finished<=? GROUP BY item
) WHERE value IS NOT NULL;
```

An item's name leads from the whole to the part: player, `rank` or `outlook`, week, and the analyst's rank type, slot, and source for `espn-ranks`; game, player, wager, and side for `sleeper-lines`; event, group, market, and outcome for `bovada`.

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
