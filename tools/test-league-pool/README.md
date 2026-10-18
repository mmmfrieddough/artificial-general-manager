# Test league pool

Claims a test league for a checkout and adds leagues to the pool. `just league`
runs it with the test credentials loaded, and `CONTRIBUTING.md` ("Test
leagues") says how the pool is used.

```bash
python3 pool.py --checkout <dir> status
python3 pool.py --checkout <dir> claim [number]
python3 pool.py --checkout <dir> release
python3 pool.py create [teams]
```

Python standard library only. Claiming and releasing touch nothing but the pool
directory; `create` needs all three test accounts' cookies in the environment.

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

An autopick draft needs every team owned: a league with an unowned team loses
its schedule rather than drafting. Four teams drafted in under four minutes.

## The claim files

A claim is created with `O_EXCL`, so of two checkouts claiming one league at
once exactly one succeeds. A claim whose checkout directory is gone counts as
free, and is cleared by renaming it aside first, so two claimers clearing the
same stale claim cannot both go on to take it.
