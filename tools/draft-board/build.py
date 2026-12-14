#!/usr/bin/env python3
"""Build a league-aware draft board from ESPN's projections.

The board is a *display artifact*. The owner drafts manually with it loaded as
their ESPN pre-draft ranking, which the live draft room shows as the default
sort (espn-draft-api.md 5.6). It therefore encodes value only -- roster need is
supplied by the person looking at their own roster, and baking need in as well
would double-count it.

Pipeline:

    ESPN appliedTotal          league-applied to exact per-stat scoring (8.1)
      x availability factor    ADR 0033, measured -- see tools/nfl-availability
      - replacement baseline   VORP: best player expected to go undrafted
      = board value

WHY VORP
--------
Of the three conventions, VORP is the only one that prices the alternative you
actually have: the waiver wire. That matters most where it matters most -- it
puts kickers and defences around pick 130 with no override, because the best
undrafted kicker is nearly as good as the best drafted one. VOLS and BEER both
surface a kicker inside the top 45, which on a board read live is actively
misleading. VORP also self-adjusts with league depth: a deeper league thins the
waiver pool, raises the baseline, and converges toward VOLS on its own.

Draft depth is estimated from ESPN's own rank, which behaves like a consensus /
ADP ordering (9.3). That is a market observation rather than a forecast.

Usage:
    python3 build.py --projections sample-projections-2026.json --teams 8 \\
        --qb 1 --rb 2 --wr 2 --te 1 --flex 1 --k 1 --dst 1 --bench 7
    python3 build.py ... --top 32 --compare
    python3 build.py ... --emit board.json     # playerIds, ready for draftStrategy
"""

import argparse
import json
import os
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
FACTORS = os.path.join(HERE, "..", "nfl-availability", "factors.json")
POSITIONS = ("QB", "RB", "WR", "TE", "K", "DST")
FLEX_OK = ("RB", "WR", "TE")


def load_factors(path):
    with open(path) as handle:
        return json.load(handle)


def availability(player, factors, qb_rank):
    """p for one player. Only QB carries a tier rule -- it is the one position
    where a tier effect is statistically established, and ESPN projects every
    plausible starter at full time so the tier is not already priced in."""
    pos = player["p"]
    if pos == "DST":
        return 1.0
    if pos == "QB":
        tier = factors["qb_tier"]
        if qb_rank.get(player["i"], 1) >= tier["threshold_rank"]:
            return 1 - tier["deep_games_missed"] / factors["basis_games"]
    return factors["p"][pos]


def build(players, cfg, factors):
    pool = [
        dict(x) for x in players if x.get("j") is not None and x.get("p") in POSITIONS
    ]

    # QB tier is keyed to projection rank, not to ESPN's rank or last year's
    # finish -- it is a statement about expected role this season.
    qb_rank = {
        p["i"]: i + 1
        for i, p in enumerate(
            sorted((x for x in pool if x["p"] == "QB"), key=lambda x: -x["j"])
        )
    }
    for p in pool:
        p["exp"] = p["j"] * availability(p, factors, qb_rank)

    # VORP baseline: the best player at each position expected to go undrafted.
    depth = cfg["teams"] * cfg["rounds"]
    ranked = sorted((x for x in pool if x.get("r")), key=lambda x: x["r"])
    drafted = {x["i"] for x in ranked[:depth]}
    baseline = {}
    for pos in POSITIONS:
        rest = sorted((x for x in pool if x["p"] == pos), key=lambda x: -x["exp"])
        undrafted = next((x for x in rest if x["i"] not in drafted), None)
        baseline[pos] = undrafted["exp"] if undrafted else 0.0

    for p in pool:
        p["v"] = p["exp"] - baseline[p["p"]]
    pool.sort(key=lambda x: -x["v"])
    for i, p in enumerate(pool):
        p["rank"] = i + 1
    return pool, baseline


def tier_breaks(board, k, window):
    """Cliffs in the value curve, found within position.

    Normalizing each gap against a rolling neighbourhood rather than against the
    whole position is what makes the threshold usable at all: a positional tail
    is nearly flat, so a position-wide median is tiny and almost every gap near
    the top clears any plausible k.

    Keyed by the overall board rank of the player *below* the cliff.
    """
    breaks = {}
    for pos in POSITIONS:
        ranked = [p for p in board if p["p"] == pos]
        gaps = [ranked[i - 1]["v"] - ranked[i]["v"] for i in range(1, len(ranked))]
        if len(gaps) < window:
            continue
        for i, gap in enumerate(gaps):
            near = gaps[max(0, i - window) : i + window + 1]
            median = statistics.median(near)
            if median > 0 and gap > k * median:
                breaks[ranked[i + 1]["rank"]] = (pos, gap, gap / median)
    return breaks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--projections",
        required=True,
        help="JSON list of {i,n,p,r,j} -- ESPN ids, names, positions, "
        "PPR draft rank, appliedTotal",
    )
    ap.add_argument("--factors", default=FACTORS)
    ap.add_argument("--teams", type=int, required=True)
    for slot in ("qb", "rb", "wr", "te", "k", "dst", "flex", "superflex", "bench"):
        ap.add_argument(f"--{slot}", type=int, default=0)
    ap.add_argument("--top", type=int, default=32)
    ap.add_argument(
        "--compare", action="store_true", help="show ESPN's own ranking beside ours"
    )
    ap.add_argument(
        "--tiers", action="store_true", help="mark cliffs in the value curve"
    )
    ap.add_argument(
        "--tier-k",
        type=float,
        default=4.0,
        help="a gap is a cliff at k x the local median gap",
    )
    ap.add_argument(
        "--tier-window",
        type=int,
        default=10,
        help="half-width of the neighbourhood the median is taken over",
    )
    ap.add_argument(
        "--emit",
        metavar="PATH",
        help="write the ordered playerId list for draftStrategy",
    )
    args = ap.parse_args()

    slots = {
        "QB": args.qb,
        "RB": args.rb,
        "WR": args.wr,
        "TE": args.te,
        "K": args.k,
        "DST": args.dst,
    }
    cfg = {
        "teams": args.teams,
        "slots": slots,
        "rounds": sum(slots.values()) + args.flex + args.superflex + args.bench,
    }
    factors = load_factors(args.factors)
    with open(args.projections) as handle:
        players = json.load(handle)

    board, baseline = build(players, cfg, factors)

    print(
        f"{args.teams} teams | starters {slots} flex {args.flex} bench {args.bench}"
        f" | {cfg['rounds']} rounds"
    )
    print(
        "VORP baselines (expected points): "
        + "  ".join(f"{k} {v:.0f}" for k, v in baseline.items())
    )
    print()

    if args.compare:
        by_espn = sorted((x for x in board if x.get("r")), key=lambda x: x["r"])
        print(
            f"{'':>4}  {'OUR BOARD (VORP, measured availability)':<44}"
            f"{'ESPN DRAFT RANK':<32}"
        )
        print(
            f"{'#':>4}  {'pos':<5}{'player':<24}{'value':>6}   "
            f"{'pos':<5}{'player':<22}{'proj':>6}"
        )
        for i in range(args.top):
            a, b = board[i], by_espn[i]
            mark = " " if a["i"] == b["i"] else "*"
            print(
                f"{i + 1:>4}{mark} {a['p']:<5}{a['n'][:23]:<24}{a['v']:>6.0f}   "
                f"{b['p']:<5}{b['n'][:21]:<22}{b['j']:>6.0f}"
            )
        agree = len(
            {x["i"] for x in board[: args.top]} & {x["i"] for x in by_espn[: args.top]}
        )
        print(
            f"\nsame players in both top {args.top}: {agree}/{args.top}"
            f"   (* marks a row where the two disagree)"
        )
    else:
        breaks = tier_breaks(board, args.tier_k, args.tier_window) if args.tiers else {}
        for p in board[: args.top]:
            if p["rank"] in breaks:
                pos, gap, ratio = breaks[p["rank"]]
                print(
                    f"{'':>6}===== {pos} cliff: {gap:.1f} pts ({ratio:.0f}x local) ====="
                )
            print(
                f"{p['rank']:>4}. {p['p']:<5}{p['n']:<26}"
                f"proj {p['j']:>6.1f}  exp {p['exp']:>6.1f}  value {p['v']:>6.1f}"
            )
        if args.tiers:
            # The cut is only worth trusting if it survives the threshold moving,
            # so the run that produces it also reports whether it does.
            counts = [
                (
                    k,
                    sum(
                        1
                        for r in tier_breaks(board, k, args.tier_window)
                        if r <= args.top
                    ),
                )
                for k in (args.tier_k * 0.75, args.tier_k, args.tier_k * 1.5)
            ]
            print(
                f"\nbreaks in top {args.top} by k: "
                + "  ".join(f"k={k:.1f} -> {n}" for k, n in counts)
            )

    if args.emit:
        with open(args.emit, "w") as handle:
            json.dump([{"playerId": p["i"]} for p in board], handle)
        print(f"\nwrote {len(board)} entries to {args.emit}")


if __name__ == "__main__":
    main()
