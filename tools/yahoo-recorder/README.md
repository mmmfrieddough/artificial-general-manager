# Yahoo Fantasy Football recorder

This standalone research tool keeps the changes a final box score cannot explain. It records Yahoo's player forecasts as they were available for each target week, the underlying stat lines, actual scores, injury designations, eligible positions, ownership percentages, and ranks. A publicly viewable league can be followed too, in a database of its own that keeps only what is particular to it: its standings, scoreboard, transactions, waiver pool, lineups, locks, and points under its scoring. Nothing in the installed agent runs it.

Use only where automated access and retention are permitted. The reader uses the public football site's read-only JSON responses and league settings page without credentials. Their format and availability can change. Keep the database private and outside the checkout. [Yahoo terms](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html) and [Yahoo Fantasy](https://football.fantasysports.yahoo.com/).

## Run

Use Python 3.11 or later. Only the standard library is needed. The league key selects the scoring context. The numeric game key changes each season. For 2026 football, `470.l.public` selects the default rules without following a manager's league. Follow it first: it holds the stats, projections, and player details, individual defenders included. A league number in place of `public` follows that publicly viewable league and leaves those out, because Yahoo answers them alike for every league.

```bash
python3 tools/yahoo-recorder/recorder.py ~/yahoo.sqlite3 --league 470.l.public --once
python3 tools/yahoo-recorder/recorder.py ~/yahoo.sqlite3 --league 470.l.public
```

Use `--league-only` with a numeric league for additional formats. It keeps the whole ownership pool and the rostered players' points and locks, and skips the points of players nobody has. The poll's `weeks` list is then empty. This mode is mutually exclusive with `--weeks`. Stagger the processes and keep each league in a separate database.

Every five minutes the recorder reads the scoring settings, the pool, then the weekly lines in groups of up to three target weeks. By default it follows the previous week for corrections, the current week, and upcoming weeks through the league's final week, up to Week 18. Use `--weeks 16 17` to keep checking the same weeks across a rollover. After the final week, the default keeps following that last week while the NFL regular season continues. Explicit weeks must fall within the league's season. The optional roster follows the current week within the league's season and the nearest league week outside it, regardless of that selection.

Run one process per database. A restart respects the last poll's due time. A single poll exits unsuccessfully on a failure or if it is too early. Yahoo sometimes reports that a player key does not exist, then returns it on an identical request. For that error the recorder retries the failed JSON read after 10, 20, and 30 seconds, with at most four retries across the poll. Other HTTP 400 responses and HTTP 500, 502, 503, or 504 can use only the first retry. A Retry-After header on an error always stops the poll. The request log includes retry delays and any player key recognized in a missing-player error. Other failures stop the poll. The recorder waits at least an hour on HTTP 401, 403, 429, or 999 and honors a longer Retry-After. Only successful polls ping the optional `PING_URL` health check.

## Read the history

`polls` records every completed attempt. Times are Unix seconds. Use `finished` for what was known by a cutoff. `reads` gives each request's timing, response status, cache age where supplied, and wire and decoded body sizes. A cached response can predate the poll. Response validators apply only to the same request and are kept in memory. No version is published from a failed poll.

`versions` records a value the first time it is seen and again whenever it changes, including a return to an earlier value. Keys are scoped to the requested league. Week zero marks observations without a target NFL week. The `rules` record includes the resolved league and scoring settings. `members` lists the players in scope. Check membership and the poll's target weeks before carrying an older value forward. If a player leaves the pool or a week ages out, its last observation stays in the record.

A `player` row describes the player when observed. `ranks` holds his places by season points, by this week's and the remaining weeks' projected points, and in Yahoo's preseason order, all under the default rules. The first three follow each league's own points, and only the last is the same everywhere. A league's own places are not kept, and individual defenders have none here. A `week` row separates `player_projected_points` from `player_points` and the two stat dictionaries keyed by Yahoo stat ID. An individual defender has no points there, since the default rules do not score him. Keep the published total alongside the components because the latter can be rounded. A zero is a number, an explicit blank is JSON null, and a field Yahoo omitted is absent. Later readings of past weeks may revise even the projections.

```sql
SELECT id, datetime(finished, 'unixepoch') AS utc, players, weeks, changes, failure
FROM polls ORDER BY id DESC LIMIT 10;

SELECT datetime(p.finished, 'unixepoch') AS utc, v.subject, v.week,
       json_extract(v.value, '$.player_projected_points') AS projected,
       json_extract(v.value, '$.player_points') AS scored
FROM versions v JOIN polls p ON p.id = v.poll
WHERE v.kind = 'week' AND v.subject = '470.p.40030' AND v.week = 16
ORDER BY v.poll;
```

The default pool adds the [extra stat categories](../../docs/research/yahoo-projection-precision.md), player note headlines and publication times, matchup ratings, and opponents. `moves` holds each player's adds, drops, and trades across Yahoo this season, in that order, apart from his profile because they move at nearly every poll. `schedule` stores one observation per defense and NFL week, including kickoff time, game status, and remaining minutes when supplied. Each game can appear from both teams' perspectives. Keep byes separate. Compare the response age and request time with lock observations before inferring when a change occurred.

For a specific league, a `player` row holds only his eligibility, ownership, and restrictions there, and a `week` row only his points under its scoring. Find his stats in the public history at the same time. It lacks one a league can score, a touchdown an individual defender scores on a return, and it follows the NFL's weeks, so give it `--weeks` to keep a finished league's last week. `standing` and `roster` are keyed by team. A `roster` row lists the player keys on it, and a `slot` row, keyed by team and player with a space between, holds his position, points, lock, and what his opponent allows his position under the league's scoring. A `slot` row outlives his stay, so read the roster first. `scoreboard` holds the matchups, and `transactions` is the visible feed at that time. A move leaving the feed does not mean it was undone. Pending private claims, manager accounts, and messages are outside this observer's view.

The scoreboard follows the current and preceding league weeks for corrections. A new week's row is an empty list until Yahoo creates its matchups, up to about 15 minutes after the week changes. `roster_state` holds team-level editability, `draft` keeps pick order, and player rows track keeper flags, costs, waiver dates, and visible action restrictions. A denial for a spectator says nothing about whether a manager could perform the action. Live projection fields are separate from the original projection and actual score. They may be absent before kickoff.

On the first league poll after startup and once a day thereafter, the recorder also checks the settings page for rules such as bench locks, keeper deadlines, and playoff seeding. `site_rules` contains selected labels from the matching league only. Missing labels are unknown. A page that cannot be matched is flagged in `reads`. Existing databases need no migration, but their earlier `player` rows hold the counts and ranks themselves, their earlier `roster` rows hold the players in full, and a league's earlier rows repeat the public history. They also keep the page size they were created with, which wastes more than half of the file.

## Running it as a service

Copy `recorder.py` to `~/yahoo-recorder/` on a Linux host. With lingering enabled, a systemd user unit at `~/.config/systemd/user/yahoo-recorder.service` can run it independently of an installation. An optional private `env` file can supply `PING_URL`.

```ini
[Unit]
Description=Yahoo Fantasy Football recorder
After=network-online.target

[Service]
EnvironmentFile=-%h/yahoo-recorder/env
ExecStart=/usr/bin/python3 %h/yahoo-recorder/recorder.py %h/yahoo-recorder/history.sqlite3 --league 470.l.public
Restart=on-failure
RestartSec=300
UMask=0077

[Install]
WantedBy=default.target
```
