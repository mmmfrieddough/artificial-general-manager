# Season-end probe

Records what ESPN lets a team and its league manager do through the playoffs
and after the last week, which no ESPN article says: whether an eliminated team
can still add, claim, set a lineup or trade, how the waiver order moves, and
what is left to a league manager once the season is over.

It cannot be staged on demand, because the playoffs come once. So every team in
a test league tries one of each ordinary move every day, from before the
playoffs until after the season, and the answers are read back against what
each team's standing was that day.

```bash
python3 probe.py season-end-probe.sqlite3 --league <id> --once --act-now   # one poll, acting unless today's round is done
python3 probe.py season-end-probe.sqlite3 --league <id>                    # poll every five minutes
```

Python standard library only. It reads the three test accounts' cookies from
the `AGM_TEST_*` variables `test.env` holds, and `LEAGUE` and `PING_URL` from
the environment.

## What it does

Every five minutes it reads the league and records each change to a team's
standing fields, to the league's status and trade and acquisition settings, and
to the transaction history each account can see. Once a day, at 10 a.m.
Eastern, each team's owner:

1. Drops whoever unlocked is in its IR slots, and bench players down to 15, so
   a healthy IR occupant never blocks it and a claim has room.
2. Moves an unlocked starter to the bench and back.
3. Adds an unlocked free agent, dropping its least-owned droppable bench
   player.
4. Files a waiver claim with no drop, if it has room and none pending.
5. Offers a one-for-one trade to a team another account owns, a different one
   each day, and withdraws it at once.

Before the teams, a full read of settings, teams, standings, status and matchup
scores is kept. After them, the league manager adds a free agent to another
team and drops him again, changes the league's minimum bid between 1 and 2,
which nothing uses while the league has no budget, and reads it back.

A team whose moves fail in the script, or draw a 5xx from ESPN, is tried again
on the next poll, three times at most, without repeating the teams already
finished. A claim with no outcome seen eight days after it was filed stops
holding its team back, as `NO_OUTCOME_SEEN`.

## What it records

- `writes`: every write, the account that sent it, and ESPN's status and
  answer, refusals included. `kind` names the move: `clear-ir`, `trim`,
  `lineup-out`, `lineup-back`, `add`, `claim`, `offer`, `offer-withdraw`,
  `lm-add`, `lm-drop`, `lm-setting`, and `lm-setting-read-back`.
- `teams`: a row wherever a team's `playoffSeed`, `rankCalculatedFinal`,
  `rankFinal`, `eliminated`, `eliminationMatchupPeriod`, `isTransactionLocked`,
  `waiverRank`, record or transaction counter differs from the last one kept.
- `league`: a row wherever the league's `status` block, scoring period, or
  trade or acquisition settings differ from the last one kept.
- `records`: every transaction record each account could see in this scoring
  period's history and the last one's, kept each time it differs. A claim's
  outcome is the `WAIVER` record naming it in `relatedTransactionId`.
- `claims`: each claim filed, and its outcome once the run wrote one.
- `snapshots`: the day's full read, gzipped JSON, with `dropped`: the 200 players
  the probe dropped most recently, where each is now, and whether ESPN marks him
  `droppedByEliminatedTeam`.
- `attempts` and `acted`: which teams finished each day, and whether the day
  ended clean.

What each kind of move drew, day by day:

```sql
SELECT date(at, 'unixepoch', '-5 hours') AS day, kind, status,
       CASE WHEN json_valid(answer) THEN json_extract(answer, '$.details[0].type') END
         AS refusal,
       COUNT(DISTINCT team) AS teams
FROM writes
GROUP BY day, kind, status, refusal
ORDER BY day, kind;
```

and a team's standing at the time of a write is its latest `teams` row before it.

## The leagues

Two instances run, one per league, the same in everything but the league and
its playoff transaction lock.

`AGM Test League 4`: 12 teams, six of them in the playoffs, which are weeks 15
to 17, with ESPN's default of no transaction lock. Its rosters are churned
daily. Its trade deadline was moved as late as ESPN accepts, so that an offer
is refused for the team's state or not at all. The league is held in the pool
by a checkout kept for the purpose, `agm-worktrees/season-end-probe-league`;
removing that checkout gives it back. Issue #582 reads its record.

`AGM Playoff Test: Lock` (league `352282561`): eight teams, six of them in the
playoffs in weeks 15 to 17, with Lock Transactions for Eliminated Teams During
Playoffs on and Lock Teams Not Eligible for 3rd Place, and the same trade
deadline. It is outside the pool, so no checkout claims it. The commissioner
holds seven of its teams and the manager one, since the third account is at
ESPN's limit of 25 teams and owns none, which is why each account's history is
read only where it holds a team. Its instance is the unit
`season-end-probe-lock`, run from `~/season-end-probe-lock/`. Issue #637 reads
its record, with what `docs/research/espn-playoff-brackets.md` §5 set it up
for.

## Running it as a service

Beside the recorders, as a user unit on a Linux machine whose user has
lingering enabled:

```ini
# ~/.config/systemd/user/season-end-probe.service
[Unit]
Description=Season-end probe in an ESPN test league
After=network-online.target

[Service]
EnvironmentFile=%h/season-end-probe/env
ExecStart=/usr/bin/python3 %h/season-end-probe/probe.py %h/season-end-probe/season-end-probe.sqlite3
Restart=always
RestartSec=30

[Install]
WantedBy=default.target
```

`env` holds `LEAGUE=`, the six `AGM_TEST_*` cookie variables, and `PING_URL=`,
the ping URL of a Healthchecks check with a five-minute period and a
fifteen-minute grace. It pings after every poll that read the league as every
account holding a team in it, except while a day's moves are being retried, and
after a day that ended with a team unfinished, until a day ends clean. The
second instance's unit, env and check are the same with `season-end-probe-lock`
in place of `season-end-probe`.
