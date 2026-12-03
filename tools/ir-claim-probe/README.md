# IR claim probe

Answers one question ESPN's own articles disagree on: does a waiver claim filed
while a team's IR occupant is eligible still process if he turns healthy before
the run? (`knowledge/espn-mechanics/evidence/contradictions.md` C-13.) A
designation clearing inside that window cannot be arranged, so the probe keeps
many claims standing over many occupants and waits for it to happen.

It ran from November 24 to December 2, 2026 and caught two such claims, both
executed. `docs/research/espn-rule-probes.md` §9 has them.

```bash
python3 probe.py ir-claim-probe.sqlite3 --league <id> --once --act-now   # set up now, one poll
python3 probe.py ir-claim-probe.sqlite3 --league <id>                    # poll every five minutes
```

Python standard library only. It reads the three test accounts' cookies from
the `AGM_TEST_*` variables `test.env` holds, and `LEAGUE` and `PING_URL` from
the environment.

## What it does

Every five minutes it reads the league's rosters and records each change to an
IR occupant, and each change to a claim it filed. Once a day, at 6 a.m. Eastern
after the night's run, it acts on every team with no claim pending:

1. Drops any IR occupant no longer allowed to stay, once he is unlocked.
2. Drops the least-owned unlocked bench players until 15 remain outside the IR
   slots, which leaves one spot open.
3. Fills each empty IR slot: the commissioner adds an unlocked unrostered player
   designated `OUT`, or failing that `INJURY_RESERVE`, as league manager, which
   takes him off waivers at once, and the team's owner moves him into the slot.
4. Files the owner's claim, with no drop, for a player on waivers, if every
   occupant is still allowed in the slot.

A team with a claim pending is left alone until ESPN decides it, so an occupant
whose designation clears in the meantime is still in the slot at the run.

Three things about ESPN this depends on. A claim's own record never changes:
the run writes a new `WAIVER` record naming it in `relatedTransactionId`,
readable by every account, and that record carries the outcome and when the
run reached it. A pending claim is listed only to its own team's owner. And a
roster read straight after a write can miss it.

## What it records

- `occupants`: a row wherever an IR occupant's `injuryStatus` or lock differs
  from the last one kept for that team and player, and a row with `in_slot` 0
  when he leaves the slot.
- `claims`: each claim filed, with its occupants and their designations when it
  was filed. `status`, `process_date` and `record` are null until the run
  decides it, then come from the record the run wrote: `EXECUTED` or a
  `FAILED_` reason, and the moment it was processed.
- `writes`: every write and ESPN's answer, refusals included.
- `acted`: the days it has acted.

The answer is every claim decided while one of its team's occupants, eligible
when it was filed, held a designation that may not stay in the slot. That is
each occupant's last recorded state before the run reached the claim:

```sql
SELECT c.id, c.team, c.status, datetime(c.process_date, 'unixepoch') AS processed,
       o.player_id, o.injury_status, datetime(o.seen_at, 'unixepoch') AS changed
FROM claims c
JOIN occupants o ON o.team = c.team
WHERE c.process_date IS NOT NULL
  AND o.seen_at = (SELECT MAX(seen_at) FROM occupants
                    WHERE team = o.team AND player_id = o.player_id
                      AND seen_at < c.process_date)
  AND o.seen_at > c.filed_at
  AND o.in_slot = 1
  AND COALESCE(o.injury_status, '') NOT IN
      ('OUT', 'INJURY_RESERVE', 'QUESTIONABLE', 'DOUBTFUL');
```

## The league

It ran in `AGM Test League 4`, whose 12 teams it rearranged daily. Its IR slot
count was raised to three for the probe, and ESPN's article says it cannot be
lowered in season. While it ran, the league was held in the pool by a checkout
kept for the purpose, so no other checkout claimed it.

## Running it as a service

Beside the recorders, as a user unit on a Linux machine whose user has
lingering enabled:

```ini
# ~/.config/systemd/user/ir-claim-probe.service
[Unit]
Description=IR claim probe in an ESPN test league
After=network-online.target

[Service]
EnvironmentFile=%h/ir-claim-probe/env
ExecStart=/usr/bin/python3 %h/ir-claim-probe/probe.py %h/ir-claim-probe/ir-claim-probe.sqlite3
Restart=always
RestartSec=30

[Install]
WantedBy=default.target
```

`env` holds `LEAGUE=`, the six `AGM_TEST_*` cookie variables, and `PING_URL=`,
the ping URL of a Healthchecks check with a five-minute period and a
fifteen-minute grace. It pings after every poll that read the league, except
while the day's action is failing, including on an account ESPN no longer
accepts; it retries that action every poll.
