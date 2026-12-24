# Sleeper NFL recorder

This standalone research tool preserves public Sleeper feeds for comparing forecasts, injury updates, and workloads at the same decision time. It uses Python 3.11 or later and its standard library. It has no connection to a fantasy account or the installed agent. Use a private database outside the checkout and one writer.

```bash
python3 tools/sleeper-recorder/recorder.py ~/history.sqlite3 --season 2026 --weeks 15 16 17 18 --once
python3 tools/sleeper-recorder/recorder.py ~/history.sqlite3 --season 2026 --weeks 15 16 17 18
```

Choose a fixed set of regular-season weeks, including a completed week for revisions. The tool follows those targets across rollovers. Stop it after the last corrections or set new targets. The [Sleeper API](https://docs.sleeper.com/) documents NFL state, trends, and the player directory. The other routes below were observed on December 23, 2026. They can change or disappear.

| Interval | Reads on `https://api.sleeper.app` |
| --- | --- |
| Five minutes | `/projections/nfl/{season}/{week}?season_type=regular` and `/stats/nfl/{season}/{week}?season_type=regular`, plus each season aggregate with the week segment omitted |
| Five minutes | `/v1/state/nfl`, `/schedule/nfl/regular/{season}`, and `/players/nfl/research/regular/{season}/{week}` for ownership and starts |
| Five minutes | `/v1/players/nfl/trending/{add,drop}?lookback_hours=24&limit=100` from Sleeper |
| Hourly | `/players/nfl/{team}/depth_chart` for all 32 clubs |
| Daily | `/v1/players/nfl` with cross-provider IDs where available |

**Observed, December 23.** Week 16 returned 9,420 rows marked `company=rotowire`, including 1,109 with `stats.pts_ppr`. Keep ADP-only rows separate from zero-point forecasts. The embedded player includes current injury information even on past weeks. Results marked `sportradar` included `off_snp` and `tm_off_snp`, useful alongside `rush_att` and `rec_tgt` for studying playing time. Before games the actuals can be an empty list, and future ownership can be null. Neither establishes zero usage. A vendor name alone cannot establish which forecast another service uses. Check IDs against team and player details before joining providers.

## Read the history

Each read commits independently. An incomplete poll leaves successful reads available. Use the last successful read finished by the cutoff for each path and check the age, gaps, and failures separately. Times are Unix seconds. Response age can exceed a poll interval. A provider's update time may predate the first observation. A week read after a game cannot reconstruct what a manager saw before it.

```sql
SELECT path, datetime(finished, 'unixepoch') AS utc, status, age, bytes, failure
FROM reads ORDER BY id DESC LIMIT 20;
```

Conditional requests use the previous valid ETag for that path. A failed read has no hash, and equal hashes are identical responses.

Projections and stats are kept in `records`, one row for each line that changed: `path` is the file, `subject` the player, `read` the read that showed it, and `updated` Sleeper's own stamp on the line then, in milliseconds. A line that left the file has a null value. The player described beside each line, with his injury status, is kept once for all files, under the path `player`. The files are cached apart and can be a poll or more behind one another, so his latest row may come from a stale file and briefly go back to an earlier status. For the player as one file showed him, take his last row up to the read that first returned that file's `hash`. Stamps that move while a line stands still are dropped. To see a file at a Unix timestamp `cutoff`, with an open SQLite connection `db`:

```sql
SELECT subject, value FROM records AS r
WHERE path = :path AND value IS NOT NULL AND read = (
    SELECT max(read) FROM records JOIN reads ON reads.id = read
    WHERE records.path = r.path AND subject = r.subject AND finished <= :cutoff);
```

Everything else is kept whole in `bodies`, gzip-compressed and shared across identical responses. So are projections and stats read before `records` existed:

```python
import gzip
import json

path = "v1/players/nfl/trending/add?lookback_hours=24&limit=100"
row = db.execute(
    """SELECT data FROM reads JOIN bodies USING(hash)
       WHERE path=? AND finished<=? ORDER BY id DESC LIMIT 1""",
    (path, cutoff),
).fetchone()
snapshot = json.loads(gzip.decompress(row[0])) if row else None
```

## Running as a service

Copy `recorder.py` to `~/sleeper-recorder/`. A systemd user unit with lingering enabled can run independently of the installation. An optional private `env` file can set `PING_URL` for successful polls. A 401, 403, or 429 stops the poll for at least an hour. The recorder honors a longer Retry-After and persists the next poll time across restarts. A single poll exits unsuccessfully on failure or if it is too early.

```ini
[Unit]
Description=Sleeper NFL forecast recorder
After=network-online.target

[Service]
EnvironmentFile=-%h/sleeper-recorder/env
ExecStart=/usr/bin/python3 %h/sleeper-recorder/recorder.py %h/sleeper-recorder/history.sqlite3 --season 2026 --weeks 15 16 17 18
Restart=on-failure
RestartSec=300
UMask=0077

[Install]
WantedBy=default.target
```
