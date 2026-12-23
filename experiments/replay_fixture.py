"""A week 14 league read with persistent rosters, substitutes, and a locked game."""

import random
import sys
from collections import defaultdict
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from espn_fantasy import (
    LeagueSchedule,
    Matchup,
    NflGame,
    NflSeasonSchedule,
    ProTeam,
    Roster,
    RosterEntry,
    ScoringRule,
)
from fantasy_engine.playing_chance import Health
from fantasy_state import Overrides, SeasonReads
from season_games import DST, POSITIONS, PPR, QB, RB, RULES, TE, WR, K, score

# Supply the same typed ESPN records as the state adapter's offline tests.
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "packages/fantasy-state/tests")
)
import season_league as records

SLOT = {QB: 0, RB: 2, WR: 4, TE: 6, DST: 16, K: 17}
FLEX = 23
BENCH = 20
TEAMS = range(1, 13)
NOW = datetime(2025, 12, 4, tzinfo=UTC)


def schedule():
    rng = random.Random(1905)
    games = []
    order = list(TEAMS)
    for week in range(1, 15):
        for a, b in zip(order[:6], reversed(order[6:]), strict=True):
            x, y = (rng.randrange(7000, 16000) / 100 for _ in range(2))
            winner = "HOME" if x > y else "AWAY" if y > x else "TIE"
            if week == 14:
                x = y = 0
                winner = "UNDECIDED"
            games.append(
                Matchup(
                    len(games),
                    week,
                    records.side(a, x),
                    records.side(b, y),
                    winner,
                    "NONE",
                )
            )
        order.insert(1, order.pop())
    return LeagueSchedule(
        14, 14, {w: (w,) for w in range(1, 18)}, tuple(games), {0: "A", 1: "B"}
    )


def fixture(games):
    keys = {w: [s.key for _, _, s in slate] for w, slate in games.items()}
    schedule_by_club = {}
    clubs = {}
    positions = {}
    lines = defaultdict(dict)
    for week, slate in games.items():
        for i, (home, away, snap) in enumerate(slate):
            kickoff = NOW + timedelta(weeks=week - 14, hours=i)
            event = NflGame(week * 100 + i, week, home, away, kickoff, True)
            for team, side in zip((home, away), snap.sides, strict=True):
                schedule_by_club[team, week] = event
                for p, stats in side.items():
                    clubs[p] = team
                    positions[p] = snap.positions[p]
                    value = score(stats, RULES, position_ids=(positions[p],))
                    line = records.projection(week, value)
                    lines[p][week] = replace(
                        line,
                        surface=replace(line.surface, season=2025),
                        components=stats,
                    )
    nfl = NflSeasonSchedule(
        {t: ProTeam(t, str(t), None) for t in set(clubs.values())}, schedule_by_club
    )
    template = records.league()
    seats = {0: 1, 2: 2, 4: 2, 6: 1, FLEX: 1, 16: 1, 17: 1, BENCH: 6}
    settings = replace(
        template,
        season=2025,
        size=12,
        current_scoring_period=14,
        current_matchup_period=14,
        playoff_team_count=6,
        scoring_rules=tuple(ScoringRule(k, v, {}, False) for k, v in PPR.items()),
        roster=replace(
            template.roster,
            lineup_slot_counts=seats,
            lineup_slot_names={k: str(k) for k in seats},
            position_limits={},
        ),
        standings=replace(
            template.standings, seeding_tiebreaker="H2H_RECORD", playoff_reseed=True
        ),
    )
    teams = [
        replace(records.teams()[0], team_id=t, division_id=(t - 1) // 6, playoff_seed=t)
        for t in TEAMS
    ]
    # Even a reserve needs an NFL draw in every week the roster carries him.
    pool = {}
    for p, weeks in lines.items():
        if len(weeks) != 4:
            continue
        pos = positions[p]
        slots = (SLOT[pos], BENCH) + ((FLEX,) if pos in (RB, WR, TE) else ())
        player = records.player(
            p, str(p), pro_team_id=clubs[p], eligible_slots=slots, position_id=pos
        )
        pool[p] = replace(player, stats=tuple(weeks.values()))
    held = {t: [] for t in TEAMS}
    for pos, count in [(QB, 1), (RB, 4), (WR, 6), (TE, 2), (DST, 1), (K, 1)]:
        ranked = sorted(
            (p for p in pool if positions[p] == pos),
            key=lambda p: (-lines[p][14].points, p),
        )
        for i in range(count):
            for t in TEAMS:
                p = ranked[i * 12 + (t - 1 if i % 2 == 0 else 12 - t)]
                slot = (
                    SLOT[pos]
                    if i < seats[SLOT[pos]]
                    else FLEX
                    if pos == WR and i == 2
                    else BENCH
                )
                pool[p] = replace(pool[p], on_team_id=t)
                held[t].append(RosterEntry(slot, "NORMAL", pool[p], lines[p][14], None))
    rosters = [Roster(t, tuple(entries)) for t, entries in held.items()]
    owned = {e.player.player_id for r in rosters for e in r.entries}
    free = [
        replace(pl, on_team_id=0, pool_status="FREEAGENT")
        for p, pl in pool.items()
        if p not in owned
    ]
    reads = SeasonReads(
        settings,
        schedule(),
        teams,
        rosters,
        list(pool.values()),
        nfl,
        NOW,
        health={p: Health(POSITIONS[positions[p]]) for p in pool},
        unrostered=free,
    )
    return reads, keys


def moves(reads, team):
    def available(p):
        return (
            reads.nfl.games[p.pro_team_id, 14].kickoff > NOW
            and p.default_position_id == WR
        )

    roster = reads.rosters[team - 1]
    choices = [e for e in roster.entries if available(e.player)]
    drop = min(choices, key=lambda e: e.projection.points).player.player_id
    options = sorted(
        (p for p in reads.unrostered if available(p)),
        key=lambda p: (-p.stats[0].points, p.player_id),
    )
    yield Overrides()
    for player in options[:7]:
        yield Overrides(
            rosters={
                (p, w): owner
                for w in range(14, 18)
                for p, owner in [(drop, None), (player.player_id, team)]
            }
        )


def lineups(reads, team):
    entries = reads.rosters[team - 1].entries
    starting = {e.player.player_id for e in entries if e.lineup_slot_id != BENCH}
    flex = next(e.player.player_id for e in entries if e.lineup_slot_id == FLEX)
    backup = max(
        (
            e
            for e in entries
            if e.lineup_slot_id == BENCH
            and e.player.default_position_id == RB
            and reads.nfl.games[e.player.pro_team_id, 14].kickoff > NOW
        ),
        key=lambda e: e.projection.points,
    )
    for lineup in [starting, starting - {flex} | {backup.player.player_id}]:
        yield Overrides(lineups={(team, 14): frozenset(lineup)})
