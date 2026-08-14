# Positional availability factors

Derives the games-missed factor ADR 0033 uses to convert ESPN's 17-game
projection into expected points, by **measuring** it rather than inheriting
ESPN's published rule of thumb.

```bash
python3 derive.py                    # cached data, downloads what is missing
python3 derive.py --refresh          # re-pull every season
python3 derive.py --json factors.json
```

Python standard library only. Data comes from
[nflverse](https://github.com/nflverse/nflverse-data), which publishes
season-level player stats including games played.

## Result

Twelve seasons, eleven `Y-1 → Y` pairs, rescaled to a 17-game basis.

| position | games missed | `p = 1 − c/17` | ESPN publishes |
|---|---|---|---|
| QB (rank 1–16) | 2.51 | 0.8524 | 2 |
| QB (rank 17+) | 4.44 | 0.7388 | — |
| RB | 3.38 | 0.8012 | 3 |
| WR | 2.56 | 0.8494 | 2 |
| TE | 3.10 | 0.8176 | 2 |
| K | 3.15 | 0.8147 | — |
| D/ST | 0 | 1.0 | — |

**Only one effect here is statistically established: the QB tier split.**
Quarterbacks ranked 17th or worse miss 2.17 more games than the top eight, 95%
interval `[0.80, 3.52]`. It was a pre-specified hypothesis rather than something
found by scanning the table, so it owes no multiple-comparison correction.

Every pairwise *positional* difference has an interval spanning zero once
clustering is applied. The point estimates are still the best available
estimates — declining to use them means substituting a worse guess — but they
cannot support strong claims about which position is more fragile.

## Method, and why it is built this way

**Games played, not injury.** A quarterback benched for performance produces
nothing, exactly as an injured one does. For a points projection the relevant
quantity is availability broadly: injury, benching, holdout, suspension, job
loss. This is why these figures run higher than injury-only sources — a 2015
per-position injury analysis puts QB at about 1.2 games, against 2.51 here. Both
are correct about different things, and conflating them produces exactly the
wrong conclusion.

**Ranked on the prior season.** Ranking players by the *same* season's finish
would select for availability: a back who tore an ACL in week 2 cannot appear in
that year's top 12, so the surviving group is healthier than the population a
drafter chose from. `Y-1 → Y` also matches what a drafter actually knows.

**Cluster bootstrap.** Confidence intervals resample *players*, not
player-seasons. The same quarterback appears in the top band in nine separate
pairs, so those rows are correlated and `sd/√n` overstates precision. This is
not cosmetic — under naive standard errors three positional differences appeared
significant; under clustering none do.

**Absences are dropped, not zeroed.** A player ranked in a band in `Y-1` with no
row in `Y` is excluded. Retirement and a season-ending injury are
indistinguishable here, and counting them as zero games would treat leaving the
league as unavailability.

## Known limitations

- **Bands are assigned by prior-season finish; the factor is applied by
  projection rank.** These correlate but are not the same. For QB the band
  mixes permanent backups with starters who missed time.
- **Preseason only, as validated.** The QB tier rule rests on ESPN projecting
  every plausible starter at full time — QB20 projects at 70% of QB1, QB24 at
  64%, with the cliff only at QB32. That was checked against *preseason*
  projections. In-season rest-of-season projections may already encode role, in
  which case applying the tier factor would double-count. **Re-check before
  using the tier rule in-season.**
- **K rests on 105 rows from 31 players**, and its absences are lost jobs rather
  than injuries. Immaterial to a draft board under a waiver-based replacement
  baseline, where kickers sit around pick 130 regardless.
- **One measurement, one method.** No sensitivity analysis over band edges, and
  no comparison against an independent data source.

## Effect on a draft board

Small. Against ESPN's published factors, over the 128 draftable picks of an
8-team league: 52 players change rank, mean absolute move 0.55 places, maximum
4. The visible change is tight ends sliding about three places, since ESPN
groups them with QB and WR at 2 games where they measure closer to running
backs.

The QB tier rule is **inert in a shallow league** — only ten or so quarterbacks
are drafted, so rank 17+ never enters the draftable pool and replacement level
sits inside the flat band. It becomes material in 12–14 team leagues and
substantially so in superflex, where quarterback drafting runs far deeper.
