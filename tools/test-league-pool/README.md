# Test league pool

Claims a test league for a checkout and adds leagues to the pool. `just league`
runs it with the test credentials loaded, and `CONTRIBUTING.md` ("Test
leagues") says how the pool is used.

```bash
python3 pool.py status
python3 pool.py claim [number]
python3 pool.py release
python3 pool.py create [teams]
```

Python standard library only. A claim or release is for the checkout holding
the working directory, and touches nothing but the pool directory; `create`
needs all three test accounts' cookies in the environment.

## How `create` builds a league

Every step is the ESPN Fantasy API, as `docs/research/espn-draft-api.md` §3.4
and §3.6 record it:

1. The commissioner creates the league with `createAsTypeId=1`, which a new
   league needs. ESPN refuses fewer than four teams.
2. The league comes with a `COPY_TO_CLIPBOARD` invitation, ESPN's shareable
   link. The manager joins through it once and the third account once per
   remaining team: ESPN lets one member hold several teams.
3. The commissioner sets an autopick draft on the next quarter hour at least
   fifteen minutes out. ESPN answers success even when it keeps a schedule the
   league already had, so the time printed is the one read back.

If any step after creation fails, the league is deleted rather than left
holding the next league's name outside the pool. Late in the season ESPN
refuses the first step: from December 13, 2026 it answered
`409 SEASON_LEAGUE_CREATION_NOT_ALLOWED`, "League creation is not allowed at
this time", so work that needs a league then takes one from the pool. An autopick draft needs every
team owned: in a league with an unowned team, one lost its schedule at its start
rather than drafting (`docs/research/espn-rule-probes.md` §4). Four teams drafted
in under four minutes.

## The claim files

Every claim and release, and the moment a creation reserves its number, holds
an exclusive lock on the pool directory's `.lock` file, so two checkouts never
act on the same reading of the pool. A claim is written aside and renamed into
place, and one naming a directory that no longer exists counts as free.
