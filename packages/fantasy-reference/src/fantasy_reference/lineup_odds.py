"""What lineups make of this week's simulated games, counted the way `LiveWeek`
counts each matchup's odds."""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cached_property
from math import sqrt
from typing import Any

import numpy as np
from fantasy_engine.game_season import projections_without, tie_share
from fantasy_engine.lineup_search import legal_lineups
from fantasy_engine.nfl_draws import WhenPlaying, absence_patterns
from fantasy_engine.play_by_play.simulation import BLOCK
from fantasy_engine.uncertain_week import seat_best
from fantasy_state import lineup_runner, runner, week_runner
from fantasy_state.lineup_runner import Question, Side, Spot

from .live_week import ALL_BUT_OUT, Drawn, LiveWeek, _unlocked
from .play_effects import wins

MOST = 2_000
"""How many lineups a search tries, from the highest projected down. Sixteen
players with every seat open make about a thousand."""

FINALISTS = 20
"""How many of them are counted on half of the runs, to choose one. Its gain is
counted on the other half, where the luck that helped it lead is not."""

THIN = 512
"""How many outcomes of the games already locked every lineup is tried against."""

RARE = 0.01
"""Players who sit out together in less than this share of the runs are not replaced
while every lineup is tried. Each healthy player sits now and then, which makes a
hundred such combinations."""


def lineup_kind(week: LiveWeek) -> runner.Kind:
    def answer(
        question: Question, runs: int, deadline: float
    ) -> tuple[int, Any] | None:
        drawn = week.drawn(runs, deadline=deadline)
        if drawn is None:
            return None
        return min(drawn.kept.held().values()), judge(drawn, question)

    return lineup_runner.lineup_kind(week.version, answer)


def _in_order(spots: Iterable[Spot]) -> list[Spot]:
    return sorted(spots, key=lambda s: (not s.locked, -s.projection, s.player_id))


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


@dataclass(frozen=True)
class _Pattern:
    """The runs where the same players sit."""

    absent: frozenset[int]
    runs: np.ndarray
    ranked: Sequence[Spot]
    """Who could start, those who sit there included, in seating order by what they
    are projected for there."""

    best: frozenset[int] | None
    """The best projected lineup there, where projections differ from today's."""


class _Team:
    def __init__(
        self,
        side: Side,
        games: _Games,
        seats: Mapping[int, int],
        sits: Mapping[int, float],
        restored: Sequence[WhenPlaying[Mapping[int, float]]],
    ) -> None:
        self._games, self._seats = games, seats
        named = set(side.starters or ())
        for spot in side.roster:
            counts = (
                spot.player_id in named
                or spot.slots
                and (spot.locked or spot.projection > 0)
            )
            if counts and spot.player_id not in games:
                raise ValueError(
                    f"player {spot.player_id} is in no game that was simulated"
                )
        # One certain to sit is nobody's choice before his game.
        self._ranked = _in_order(
            spot
            for spot in side.roster
            if spot.slots
            and spot.player_id in games
            and (spot.locked or sits.get(spot.player_id, 0.0) < 1)
        )
        self.free = {s.player_id: s for s in self._ranked if not s.locked}
        self.base = (
            frozenset(spot.player_id for spot in self._seat(self._ranked))
            if side.starters is None
            else frozenset(p for p in side.starters if p in games)
        )
        self._adapts = side.starters is None
        """Whether its lineup is picked again in the runs where projections differ,
        since nobody named one."""

        self._restored = [
            one
            for one in restored
            if one.value.keys() & {s.player_id for s in self._ranked}
        ]
        self.worth = {p: spot.projection for p, spot in self.free.items()}
        """What each is projected for if he plays. One who almost surely will not
        stays at what ESPN has for him now, and is not worth a seat."""

        for one in self._restored:
            for player in one.players & self.free.keys():
                if sits[player] < ALL_BUT_OUT:
                    self.worth[player] = one.value[player]
        self._points: dict[int, np.ndarray] = {}

    def _seat(self, ranked: Sequence[Spot]) -> tuple[Spot, ...]:
        return seat_best([(spot, spot.slots) for spot in ranked], self._seats)

    def _scored(self, player: int) -> np.ndarray:
        if player not in self._points:
            self._points[player] = self._games.points(player)
        return self._points[player]

    def locked(self) -> tuple[np.ndarray, int | None]:
        """What the lineup's players in the locked games add, and the fewest runs
        any of those games has, or nothing where all are over."""
        scored = {p: self._scored(p) for p in self.base if not self._games.open(p)}
        left = [p for p, values in scored.items() if len(values) > 1]
        runs = max((len(values) for values in scored.values()), default=1)
        return (
            sum(
                (np.resize(values, runs) for values in scored.values()), np.zeros(runs)
            ),
            self._games.drawn(left) if left else None,
        )

    @cached_property
    def _patterns(self) -> list[_Pattern]:
        locked = {s.player_id for s in self._ranked if s.locked}
        deciding = {player for one in self._restored for player in one.players}
        out = {
            player: runs
            for player in (self.free.keys() | self.base | deciding) - locked
            if self._games.open(player)
            and (runs := self._games.absent(player)) is not None
        }
        found = []
        for absent, where in absence_patterns(out.keys(), out, self._games.runs):
            ranked, best = self._ranked, None
            if other := projections_without(self._restored, absent):
                ranked = _in_order(
                    replace(s, projection=other.get(s.player_id, s.projection))
                    for s in ranked
                )
                able = [s for s in ranked if s.player_id not in absent]
                best = frozenset(s.player_id for s in self._seat(able))
            found.append(_Pattern(absent, where, ranked, best))
        return found

    def rest(
        self, lineup: frozenset[int], runs: int, *, least: float = 1
    ) -> np.ndarray:
        """What a lineup scores in the open games. A starter who sits is replaced
        by the best projected of the bench who fits, and a lineup nobody named is
        picked again where projections differ, each only where as many runs as
        `least` have the same players out."""
        total = np.zeros(runs)
        for player in lineup:
            if self._games.open(player):
                total += self._scored(player)[:runs]
        adapts = self._adapts and lineup == self.base
        for pattern in self._patterns:
            absent, best = pattern.absent, pattern.best if adapts else None
            missing = absent & lineup
            if not missing and best is None:
                continue
            here = pattern.runs[: np.searchsorted(pattern.runs, runs)]
            if len(here) < least:
                continue
            if best is not None:
                total[here] = 0
                added = [p for p in best if self._games.open(p)]
            else:
                able = [
                    s
                    for s in pattern.ranked
                    if s.player_id not in absent
                    and (s.player_id in lineup or not s.locked)
                ]
                # The lineup's own first, so the bench takes only the seats they leave.
                able.sort(key=lambda spot: spot.player_id not in lineup)
                seated = [s.player_id for s in self._seat(able)]
                # A seat the lineup itself left empty stays empty.
                added = [p for p in seated if p not in lineup][: len(missing)]
            for player in added:
                scored = self._scored(player)
                total[here] += scored[here] if len(scored) > 1 else scored[0]
        return total


@dataclass(frozen=True)
class _Count:
    """A lineup's chance to win at every outcome of each part of the margin."""

    margins: np.ndarray
    by_rest: np.ndarray
    by_locked: np.ndarray

    @property
    def chance(self) -> float:
        return float(self.by_rest.mean())


def judge(drawn: Drawn, question: Question) -> dict[str, Any]:
    """The side's chance to win with its lineup, and with the likeliest other one
    where the question asks for a search."""
    league = drawn.league
    sides = question.side, question.opponent
    for side in sides:
        if reason := league.unplayed.get(side.team_id):
            raise ValueError(reason)
    if question.period != league.period:
        raise ValueError("the matchup period has changed since it was asked")
    games = _Games(drawn, sides)
    (week,) = league.plan.weeks
    ours, theirs = (
        _Team(one, games, question.seats, league.sits, week.restored) for one in sides
    )
    (fixed, mine), (against, other) = ours.locked(), theirs.locked()
    runs = max(len(fixed), len(against))
    locked = np.resize(fixed, runs) - np.resize(against, runs)
    locked_runs = min((n for n in (mine, other) if n is not None), default=None)
    scored = league.plan.scored
    earlier = [scored.get((league.period, side.team_id), 0.0) for side in sides]
    locked += earlier[0] - earlier[1]
    faced = theirs.rest(theirs.base, games.runs)
    tie = tie_share(league.plan.season, league.period, *(s.team_id for s in sides))
    ordered = np.sort(locked)

    def count(lineup: frozenset[int], part: slice = slice(None)) -> _Count:
        margins = (ours.rest(lineup, games.runs) - faced)[part]
        return _Count(
            margins,
            wins(margins, ordered, tie),
            wins(locked, np.sort(margins), tie),
        )

    def error(by_rest: np.ndarray, by_locked: np.ndarray, rest: int) -> float:
        """One standard error: to first order, the two parts' variances add."""
        variance = float(np.var(by_rest)) / rest
        if locked_runs is not None:
            variance += float(np.var(by_locked)) / locked_runs
        return sqrt(variance)

    def rest_runs(lineup: frozenset[int]) -> int:
        counted = {*theirs.base, *ours.free, *lineup}
        return min(games.runs, games.drawn(p for p in counted if games.open(p)))

    base = count(ours.base)
    result: dict[str, Any] = {
        "win_chance": base.chance,
        "error": error(base.by_rest, base.by_locked, rest_runs(ours.base)),
        "projected": [
            round(float(part.mean() + whole.mean()) + before, 2)
            for part, whole, before in (
                (base.margins + faced, fixed, earlier[0]),
                (faced, against, earlier[1]),
            )
        ],
        "spread": round(sqrt(float(np.var(base.margins) + np.var(locked))), 2),
        **drawn.basis,
    }
    if question.search:
        open_ = dict(question.seats)
        for spot in question.side.roster:
            if spot.locked and spot.slots:
                open_[spot.slots[0]] -= 1
        kept_in = ours.base & {s.player_id for s in question.side.roster if s.locked}
        pool = {p: spot for p, spot in ours.free.items() if ours.worth[p] > 0}
        lineups = {ours.base} | {
            kept_in | found
            for found in legal_lineups(
                {p: spot.slots for p, spot in pool.items()},
                {p: ours.worth[p] for p in pool},
                open_,
                most=MOST,
            )
        }
        half = games.runs // 2
        few = min(half, week_runner.WEEK_REFINED_RUNS)
        thin = ordered[((np.arange(THIN) + 0.5) * len(ordered) / THIN).astype(int)]

        def roughly(lineup: frozenset[int]) -> float:
            margins = ours.rest(lineup, few, least=RARE * few) - faced[:few]
            return float(wins(margins, thin, tie).mean())

        def leads(lineup: frozenset[int]) -> tuple[float, bool]:
            margins = ours.rest(lineup, half) - faced[:half]
            # A tie leaves the lineup as it is.
            return float(wins(margins, ordered, tie).mean()), lineup == ours.base

        likely = sorted(lineups, key=roughly, reverse=True)[:FINALISTS]
        chosen = max({*likely, ours.base}, key=leads)
        before, after = (
            count(lineup, slice(half, None)) for lineup in (ours.base, chosen)
        )
        gain = after.chance - before.chance
        if gain <= 0:
            chosen, gain, after = ours.base, 0.0, before
        result |= {
            "tried": len(lineups),
            "likeliest": {
                "starters": sorted(chosen),
                "win_chance": min(base.chance + gain, 1.0),
                "gain": gain,
                "error": error(
                    after.by_rest - before.by_rest,
                    after.by_locked - before.by_locked,
                    max(rest_runs(chosen) // 2, 1),
                ),
            },
        }
    return result
