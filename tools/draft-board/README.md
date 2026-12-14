# Draft board

Builds a league-aware value board from ESPN's own projections, ordered for a
human to draft from.

`fantasy-engine` carries this calculation now. What is here is the prototype it
was ported from, kept as the evidence ADR 0036 and ADR 0037 cite, and it is
still the only runnable board until the product writes one.

```bash
python3 build.py --projections sample-projections-2026.json --teams 8 \
    --qb 1 --rb 2 --wr 2 --te 1 --flex 1 --k 1 --dst 1 --bench 7 \
    --top 32 --compare
python3 build.py ... --emit board.json     # ordered playerIds for draftStrategy
```

Standard library only. Consumes `../nfl-availability/factors.json`.

## What it is for

The board is a **display artifact**. Written to ESPN as a pre-draft ranking, it
becomes the default sort in the live draft room, so the owner drafts manually
against it (`espn-draft-api.md` §5.6). It therefore encodes **value only** —
roster need comes from the person looking at their own roster, and baking need
in as well would double-count it.

It is deliberately *not* designed around autopick. ESPN's autopick consumes the
stored list as a per-position preference pool rather than a ranking, filling
starting slots in an order it chooses (§5.4.2), so a board optimised for it
would be optimised for something nobody intends to use.

## Pipeline

```
ESPN appliedTotal        league-applied to exact per-stat scoring (§8.1)
  × availability factor  ADR 0033, measured — see ../nfl-availability
  − replacement baseline VORP: best player expected to go undrafted
  = board value
```

## Why VORP

Of the three conventions, VORP is the only one that prices the alternative you
actually have — the waiver wire. That shows up most clearly where it matters
most: it puts kickers and defences around pick 130 with no override at all,
because the best undrafted kicker is nearly as good as the best drafted one.
VOLS and BEER both surface a kicker inside the top 45, which on a board read
live is actively misleading.

VORP also self-adjusts with depth. A deeper league thins the waiver pool, raises
the baseline, and converges toward VOLS on its own — so the same formula travels
between leagues and only the numbers change.

Draft depth is estimated from ESPN's own rank, which behaves like a consensus or
ADP ordering (§9.3). That is a market observation, not a forecast.

**Known branch:** superflex/2QB leagues change quarterback drafting completely,
and the depth estimate should read `draftRanksByRankType.SUPERFLEX` rather than
PPR. Not yet implemented.

## What the board cannot carry

ESPN's list gives **order and nothing else**. Two adjacent players may differ by
sixty points or by half a point and the display looks identical. So the board
cannot show where the tier cliffs are — which is the question that actually
drives good drafting, and the one a human can act on.

A companion tier sheet, delivered outside ESPN, is the other half of this. ADR
0037 accepts it and fixes its contents — tier boundaries, the owner's own pick
numbers, which tiers cannot survive to the next pick, and the largest
board-versus-ESPN-rank disagreements. `fantasy-engine` builds the complete
sheet. Only the break detection exists here, and the rule below is where it was
measured.

```bash
python3 build.py ... --tiers            # k=4.0, window=10
```

## Where a tier breaks

Break where a gap exceeds **k times the median gap in a ±W neighbourhood**,
computed **within position**. Defaults are `k=4.0`, `W=10`.

The neighbourhood is the load-bearing part, and the naive version was measured
wrong before it was fixed: normalizing against the median gap across the *whole*
position puts 8 breaks in the top 12, because a positional tail is nearly flat
and drags the median toward zero. Almost any early gap then clears any plausible
threshold.

Against a rolling window the threshold stops mattering much, which is the point:

```
breaks in top 16 by k: k=3.0 -> 5  k=4.0 -> 5  k=6.0 -> 4
```

Doubling `k` moves one break. Cliffs that survive that are structure in the value
curve rather than an artifact of a chosen constant, so `--tiers` prints this line
on every run — a cut worth trusting should be able to show it. `W` is now the
sensitive parameter and has not been swept; see `OQ-DRAFT-D`.

Each break also prints its own gap in points, so a bad cut is visible rather than
authoritative.

## Two currencies, and they are not interchangeable

VORP prices a **pick**. It is the right number for deciding who to take, because
what a selection is worth is what it gains you over the alternative you'd
otherwise have.

It is the wrong number for comparing **teams**. A roster is not the sum of its
picks — only starters score, so summed VORP pays full price for a third elite
back filling two slots, and systematically flatters exactly the position-hoarded
roster shape a value-only board encourages. Comparing teams means scoring each
one's optimal starting lineup in availability-adjusted projected points, with
bench at a discount and no replacement subtraction at all (it is a per-position
constant that cancels between teams). See ADR 0037.

## Inputs

`--projections` takes a JSON list of `{i, n, p, r, j}`:

| field | meaning |
|---|---|
| `i` | ESPN player id (negative for D/ST) |
| `n` | name |
| `p` | `QB` `RB` `WR` `TE` `K` `DST` |
| `r` | ESPN draft rank for the league's scoring archetype |
| `j` | `appliedTotal` — season projection under the league's exact scoring |

Pull it from the league-scoped `kona_player_info_edit_draft_strategy` view.
Projections are league-applied, so they must come from the league being drafted;
ranks are only format-keyed and are used solely as the price signal.

The committed `sample-projections-2026.json` is a 2026 preseason snapshot of
ESPN's projections from an eight-team league, kept as a fixture. It is not
authoritative and the product reads live.
