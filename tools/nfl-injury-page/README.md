# NFL.com weekly injury page

Measures the identity evidence the weekly injury report carries, and the
ambiguity a join to canonical ESPN players has to survive. This is the
instrument behind `docs/research/nfl-com-source-review.md` §3 and §4, which is
where the figures and what they mean both live.

```bash
python3 measure.py                            # 2025, all 18 weeks, cached
python3 measure.py --season 2026 --weeks 1    # one week
python3 measure.py --refresh                  # re-fetch every page
python3 measure.py --probe                    # access surface only
python3 measure.py --json rows.json           # parsed rows
```

Python standard library only. Pages are cached under `pages/`, and both that
and `*.json` are ignored: the NFL.com terms permit no redistribution, so a
capture stays on the machine that made it, the way ADR 0044 already requires
of every capture here.

## Why it is built this way

**It reports the scaffold separately from the rows.** The page renders every
game and team heading before any report is filed, so a run that finds 16 games,
32 team headings and zero tables has found a page that is not yet published
rather than a week nobody is hurt in. A count of team headings alone cannot
tell those apart, which is why the table count and the headings that lack one
are reported next to it. Run `--season 2026 --weeks 1` before the 2026 season
opened to see that case.

**It counts collisions rather than asserting a match rate.** The end-to-end
rate at which these rows resolve to ESPN players is not measured here, because
ESPN's unauthenticated roster surfaces serve only the current roster. Matching
a 2025 row against a 2026 roster would report roster churn as join failure, and
that number would be worse than no number. Both sides describe the same week
from Week 1 of 2026 onward, which is when that measurement becomes honest.

**The fetch is paced and unconditional.** The page offers no `ETag` and no
`Last-Modified` and ignores `If-Modified-Since`, so there is no conditional
request to make and each page costs its full 400 KB or so. `--probe` prints
that surface, using the same request `fetch` makes. Cached pages are reused by
default for the same reason.
