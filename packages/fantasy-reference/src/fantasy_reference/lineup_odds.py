"""What lineups make of this week's simulated games, counted the way `LiveWeek`
counts each matchup's odds."""

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from math import isfinite, sqrt
from typing import Any

import numpy as np
from fantasy_engine import Starter
from fantasy_engine.game_season import tie_share
from fantasy_engine.lineup_search import legal_lineups
from fantasy_engine.managers import Manager, Played, play_week
from fantasy_engine.managers import Week as SharedWeek
from fantasy_engine.play_by_play.simulation import BLOCK
from fantasy_engine.uncertain_week import Candidate
from fantasy_state import lineup_runner, runner, week_runner
from fantasy_state.engine_terms import POSITIONS
from fantasy_state.lineup_runner import Question, Side

from .live_week import ALL_BUT_OUT, Drawn, LiveWeek, _unlocked
from .play_effects import wins

MOST = 2_000
"""How many lineups a search looks through, from the highest projected down. Sixteen
players with every seat open make about a thousand."""

FINALISTS = 20
"""How many choices for the next kickoff are counted on half of the runs, to choose
one. Its gain is counted on the other half, where the luck that helped it lead is
not."""

FEW = 1_024
"""How many runs every choice is first tried on."""

THIN = 512
"""How many outcomes of the games already locked each is tried against."""

SHOWN = 0.01
"""The share of runs a pickup is made in from which it is named."""


def lineup_kind(week: LiveWeek) -> runner.Kind:
    def answer(
        question: Question, runs: int, deadline: float
    ) -> tuple[int, Any] | None:
        drawn = week.drawn(runs, deadline=deadline)
        if drawn is None:
            return None
        return min(drawn.kept.held().values()), judge(drawn, question)

    return lineup_runner.lineup_kind(week.version, answer)


class _Games:
    """The week's runs in `LiveWeek`'s two parts: the games where every fantasy player
    is locked, and the rest, whose runs stay together because who sits in one can
    decide who starts from another."""

    def __init__(self, drawn: Drawn, sides: Collection[Side]) -> None:
        self._kept, self._held = drawn.kept, drawn.kept.held()
        games = drawn.kept.filled(0, self._held)
        self._of = {
            player: key for key, game in games.items() for player in game.positions
        }
        (week,) = drawn.league.plan.weeks
        self.still = set(_unlocked(week, games)) | {
            self._of[spot.player_id]
            for side in sides
            for spot in side.roster
            if not spot.locked and spot.player_id in self._of
        }
        held = [self._held[key] for key in self.still] or [BLOCK]
        first = min(max(held), week_runner.WEEK_REFINED_RUNS)
        self._blocks = -(-max(min(held), first) // BLOCK)
        self.runs = self._blocks * BLOCK

    def __contains__(self, player: int) -> bool:
        return player in self._of

    def open(self, player: int) -> bool:
        return self._of[player] in self.still

    def drawn(self, players: Iterable[int]) -> int:
        """The fewest runs that any of these players' games has."""
        return min(
            (self._held[self._of[player]] for player in players), default=self.runs
        )

    def positions(self) -> Mapping[int, int]:
        """Everyone's position, by ESPN's id for it."""
        games = self._kept.filled(0, self._held).values()
        return {p: position for game in games for p, position in game.positions.items()}

    def points(self, player: int) -> np.ndarray:
        """His points in every run, those of a game still open repeated until it
        has as many as the others."""
        blocks = [block[player] for block in self._kept.scores(self._of[player])]
        if self.open(player):
            blocks = [blocks[n % len(blocks)] for n in range(self._blocks)]
        scored = np.concatenate(blocks)
        # A game that is over says the same in every run.
        return scored if np.ptp(scored) else scored[:1]

    def absent(self, player: int) -> np.ndarray | None:
        """The runs he sits out of a game still open, where there are any."""
        key = self._of[player]
        out = [
            self._kept.filled(n, self._held)[key].absent.get(player)
            for n in range(self._blocks)
        ]
        found = [one for one in out if one is not None]
        return np.concatenate(found) if found else None


class _Side:
    """One team's lineup in the games, in the two parts."""

    def __init__(
        self,
        side: Side,
        games: _Games,
        seats: Mapping[int, int],
        projected: Mapping[int, float],
    ) -> None:
        """`projected` is what the games were drawn from, which can trail what the
        question was asked with."""
        named = None if side.starters is None else set(side.starters)
        # A named lineup is taken as given, a started player it leaves out included.
        counted = [
            spot
            for spot in side.roster
            if named is None or not spot.locked or spot.player_id in named
        ]
        for spot in counted:
            counts = spot.slots and (spot.locked or spot.projection > 0)
            if (
                counts or spot.player_id in (named or ())
            ) and spot.player_id not in games:
                raise ValueError(
                    f"player {spot.player_id} is in no game that was simulated"
                )
        positions = games.positions()
        self.team, self.seats = side.team_id, seats
        self.roster = [
            Candidate(
                spot.player_id,
                frozenset(spot.slots),
                Starter(
                    POSITIONS[positions[spot.player_id]],
                    projected.get(spot.player_id, spot.projection),
                ),
                0.0,
                spot.locked,
            )
            for spot in counted
            if spot.player_id in games
        ]
        self.named = frozenset(
            one.player_id
            for one in self.roster
            if not one.locked and one.player_id in (named or ())
        )
        self.seated = [o.player_id for o in self.roster if o.locked and o.slots]
        self.ruled_out = {
            s.player_id: 1.0 for s in counted if s.ruled_out and not s.locked
        }

    def manager(self, shared: SharedWeek) -> Manager:
        return Manager(self.team, self.roster, self.seats, shared, named=self.named)

    def locked(self, games: _Games) -> tuple[np.ndarray, int | None]:
        """What the lineup's players in the locked games add, and the fewest runs
        any of those games has, or nothing where all are over."""
        scored = {p: games.points(p) for p in self.seated if not games.open(p)}
        left = [p for p, values in scored.items() if len(values) > 1]
        runs = max((len(values) for values in scored.values()), default=1)
        return (
            sum(
                (np.resize(values, runs) for values in scored.values()), np.zeros(runs)
            ),
            games.drawn(left) if left else None,
        )


class _Play:
    """Every team's week in the open games: the two sides as the question has them,
    and the rest of the league as the page does, since they want the same free
    agents."""

    def __init__(self, drawn: Drawn, games: _Games, sides: Sequence[_Side]) -> None:
        self._games, self._drawn = games, drawn
        (week,) = drawn.league.plan.weeks
        self.number = week.week
        asked = {one.team for one in sides}
        held = {one.player_id for side in sides for one in side.roster} | {
            one.player_id
            for team, roster in week.rosters.items()
            if team not in asked
            for one in roster
        }
        # A roster can have changed since the league was read.
        clock = replace(
            week.clock,
            free=tuple(
                one
                for one in week.clock.free
                if one.player_id not in held and one.player_id in games
            ),
            places={
                team: replace(
                    places,
                    # One on a bye is in no question's roster.
                    drops=tuple(
                        d
                        for d in places.drops
                        if d.player_id in held or d.player_id not in week.clock.kickoffs
                    ),
                )
                if team in asked
                else places
                for team, places in week.clock.places.items()
            },
        )
        sits = dict(drawn.league.sits)
        for side in sides:
            sits |= side.ruled_out
        self.week = SharedWeek(clock, sits, week.branches)
        self.sides = tuple(side.manager(self.week) for side in sides)
        self._others = tuple(
            Manager(team, roster, drawn.league.plan.seats, self.week)
            for team, roster in week.rosters.items()
            if team not in asked
        )
        players = (
            {one.player_id for m in (*self.sides, *self._others) for one in m.roster}
            | self.week.free.keys()
            | {p for m in self.sides for p in m.watched}
        )
        nothing = np.zeros(games.runs)
        self._points = {
            p: np.broadcast_to(games.points(p), games.runs)
            if games.open(p)
            else nothing
            for p in players
            if p in games
        }
        self._out = {
            p: out
            for p in players
            if p in games and games.open(p) and (out := games.absent(p)) is not None
        }
        self.base = self._run((*self.sides, *self._others), games.runs, ())
        self._rest = {
            m.team: self.base.added[m.team] for m in (*self.sides, *self._others)
        }

    def _run(
        self,
        managers: Sequence[Manager],
        runs: int,
        taken: Sequence[tuple[int, int, np.ndarray]],
    ) -> Played:
        return play_week(
            managers,
            {p: values[:runs] for p, values in self._points.items()},
            {p: out[:runs] for p, out in self._out.items()},
            runs=range(runs),
            seed=self._drawn.kept.seed,
            week=self.number,
            taken=taken,
        )

    def scores(self, managers: Sequence[Manager], runs: int) -> Mapping[int, Any]:
        """What these teams score in the open games, every other team adding the free
        agents it did in `base`."""
        ours = {one.team for one in managers}
        taken = [
            (player, at, where[where < runs])
            for team, added in self._rest.items()
            if team not in ours
            for player, at, where in added
        ]
        return self._run(managers, runs, taken).points


@dataclass(frozen=True)
class _Count:
    """A lineup's chance to win at every outcome of each part of the margin."""

    margins: np.ndarray
    by_rest: np.ndarray
    by_locked: np.ndarray

    @property
    def chance(self) -> float:
        return float(self.by_rest.mean())


def _published(at: float) -> float | None:
    """A kickoff's time, or nothing while ESPN has none for it."""
    return at if isfinite(at) else None


def _choices(ours: Manager, at: int) -> set[frozenset[int]]:
    """Every set of the players who lock at a kickoff that some legal lineup worth
    considering starts."""
    week = ours.week
    worth = {}
    for one in ours.roster:
        if one.locked or not one.slots:
            continue
        # One who almost surely will not play stays at what ESPN has for him now.
        likely = week.sits.get(one.player_id, 0.0) < ALL_BUT_OUT
        points = max(
            one.starter.projection,
            *(
                branch.value[one.player_id]
                for branch in week.branches
                if likely and one.player_id in branch.value.keys() & branch.playing
            ),
            0.0,
        )
        if points > 0 and week.sits.get(one.player_id, 0.0) < 1:
            worth[one.player_id] = points
    lineups = legal_lineups(
        {
            one.player_id: tuple(one.slots)
            for one in ours.roster
            if one.player_id in worth
        },
        worth,
        ours.open_seats,
        most=MOST,
    )
    locking = frozenset(p for p in worth if week.locks(p) == at)
    return {lineup & locking for lineup in lineups}


def judge(drawn: Drawn, question: Question) -> dict[str, Any]:
    """The side's chance to win with its lineup, and with the likeliest other choice
    at the next kickoff where the question asks for a search."""
    league = drawn.league
    asked = question.side, question.opponent
    for side in asked:
        if reason := league.unplayed.get(side.team_id):
            raise ValueError(reason)
    if question.period != league.period:
        raise ValueError("the matchup period has changed since it was asked")
    games = _Games(drawn, asked)
    (week,) = league.plan.weeks
    projected = {
        one.player_id: one.starter.projection
        for players in (*week.rosters.values(), week.clock.free)
        for one in players
    }
    sides = [_Side(one, games, question.seats, projected) for one in asked]
    (fixed, mine), (against, other) = (one.locked(games) for one in sides)
    play = _Play(drawn, games, sides)
    ours, theirs = play.sides
    runs = max(len(fixed), len(against))
    locked = np.resize(fixed, runs) - np.resize(against, runs)
    locked_runs = min((n for n in (mine, other) if n is not None), default=None)
    scored = league.plan.scored
    earlier = [scored.get((league.period, side.team_id), 0.0) for side in asked]
    locked += earlier[0] - earlier[1]
    tie = tie_share(league.plan.season, league.period, *(s.team_id for s in asked))
    ordered = np.sort(locked)
    open_runs = min(
        games.runs,
        games.drawn(
            one.player_id
            for side in sides
            for one in side.roster
            if games.open(one.player_id)
        ),
    )

    def margins(points: Mapping[int, np.ndarray]) -> np.ndarray:
        # Fractional yards summed in another order should not decide a tie.
        margin: np.ndarray = points[ours.team] - points[theirs.team]
        return margin.round(10)

    def count(part: np.ndarray) -> _Count:
        return _Count(part, wins(part, ordered, tie), wins(locked, np.sort(part), tie))

    def error(by_rest: np.ndarray, by_locked: np.ndarray, rest: int) -> float:
        """One standard error: to first order, the two parts' variances add."""
        variance = float(np.var(by_rest)) / rest
        if locked_runs is not None:
            variance += float(np.var(by_locked)) / locked_runs
        return sqrt(variance)

    scores = play.base.points
    base = count(margins(scores))
    result: dict[str, Any] = {
        "win_chance": base.chance,
        "error": error(base.by_rest, base.by_locked, open_runs),
        "projected": [
            round(float(scores[side.team_id].mean() + whole.mean()) + before, 2)
            for side, whole, before in zip(
                asked, (fixed, against), earlier, strict=True
            )
        ],
        "spread": round(sqrt(float(np.var(base.margins) + np.var(locked))), 2),
        "pickups": [
            {
                "team": one.team,
                "player": one.player_id,
                "dropped": list(one.dropped),
                "reserve": one.reserve,
                "before": _published(one.at),
                "share": round(one.runs / games.runs, 4),
            }
            for one in sorted(play.base.pickups, key=lambda one: -one.runs)
            if one.team in (ours.team, theirs.team) and one.runs >= SHOWN * games.runs
        ],
        **drawn.basis,
    }
    if question.search:
        result |= _search(play, count, margins, base, tie, ordered, open_runs, error)
    return result


def _search(
    play: _Play,
    count: Callable[[np.ndarray], _Count],
    margins: Callable[[Mapping[int, np.ndarray]], np.ndarray],
    base: _Count,
    tie: float,
    ordered: np.ndarray,
    open_runs: int,
    error: Callable[[np.ndarray, np.ndarray, int], float],
) -> dict[str, Any]:
    """The likeliest choice at the next kickoff that locks one of the side's players,
    leaving those after it to the rules."""
    ours, theirs = play.sides
    at = ours.next_lock()
    planned: frozenset[int] = frozenset()
    others: set[frozenset[int]] = set()
    if at is not None:
        planned = frozenset(ours.choose(at, ours.start)[0])
        others = _choices(ours, at) - {planned}
    runs = len(base.margins)
    half, few = runs // 2, min(runs // 2, FEW)
    thin = ordered[((np.arange(THIN) + 0.5) * len(ordered) / THIN).astype(int)]
    faced = play.base.points[theirs.team][:few]

    def roughly(choice: frozenset[int]) -> float:
        assert at is not None
        one = ours.trying(at, choice)
        scored = play.scores([one], few)[ours.team]
        return float(wins((scored - faced).round(10), thin, tie).mean())

    # As many choices as tie are tried in the same order every time.
    likely = sorted(sorted(others, key=sorted), key=roughly, reverse=True)[:FINALISTS]
    # Every choice is played against the same pickups by the rest of the league.
    found = {planned: margins(play.scores([ours, theirs], runs))}
    for choice in likely:
        assert at is not None
        found[choice] = margins(play.scores([ours.trying(at, choice), theirs], runs))

    def leads(choice: frozenset[int]) -> tuple[float, bool]:
        # A tie leaves the lineup as it is.
        chance = float(wins(found[choice][:half], ordered, tie).mean())
        return chance, choice == planned

    chosen = max(found, key=leads)
    before, after = (count(found[choice][half:]) for choice in (planned, chosen))
    gain = after.chance - before.chance
    if gain <= 0:
        chosen, gain, after = planned, 0.0, before
    locking = () if at is None else ours.locking(at)

    def named(choice: frozenset[int]) -> dict[str, list[int]]:
        benched = sorted(p for p in locking if p not in choice)
        return {"starters": sorted(choice), "benched": benched}

    return {
        "tried": len(others) + 1,
        "before": None if at is None else _published(play.week.times[at]),
        "planned": named(planned),
        "likeliest": named(chosen)
        | {
            "win_chance": min(base.chance + gain, 1.0),
            "gain": gain,
            "error": error(
                after.by_rest - before.by_rest,
                after.by_locked - before.by_locked,
                max(open_runs // 2, 1),
            ),
        },
    }
