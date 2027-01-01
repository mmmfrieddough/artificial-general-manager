"""What a play did to the live odds, and how closely those are known, from the
runs of each NFL game."""

import math
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
from fantasy_data.live_starts import LiveStart
from fantasy_engine.game_season import Vector
from fantasy_state import week_runner

LEVEL = 1e-6
"""Margins closer to zero than this are level. Subtracting leaves roundoff."""

KEPT = week_runner.WEEK_REFINED_RUNS
"""How many runs of each game an effect is worked out from."""

THIN = 1_024
"""How many runs of each game the error of a win chance is worked out from. Where
they all end the same way, `KEPT` are used instead."""

WITHIN = 1.96
"""Standard errors either side that hold the true value 95 times in 100."""

CLEAR = 2.5
"""How many standard errors from none an effect has to be to be given. Each play is
looked at several times as its runs are drawn, and an ordinary one should pass all
of them without a number."""

SMALLEST = 0.005
"""The smallest effect worth a number. Most plays move the odds by less."""

NOTICED = 0.2
"""The smallest change to a player's expected points given as part of why."""


def repeated(values: Vector, runs: int) -> Vector:
    """The values over again for as many runs, or a single one as it is, since adding
    it to the rest repeats it for far less."""
    return values if len(values) == 1 else np.resize(values, runs)


@dataclass(frozen=True, eq=False)
class Game:
    """One NFL game as an answer counted it."""

    start: LiveStart
    given: object
    """What else its runs were drawn and scored from. A change here is no play's."""

    margins: Mapping[int, Vector]
    """What its locked starters add to the home team's margin in each run, by the
    home team of each matchup with one."""

    runs: int

    points: Mapping[int, tuple[float, float]] = field(default_factory=dict)
    """What each of its starters is expected to score, and the variance of that from
    the runs."""


@dataclass(frozen=True, eq=False)
class Counted:
    """What the odds of an answer were counted from."""

    games: Mapping[int, Game]
    """Those where every fantasy player is locked."""

    rest: Mapping[int, Vector]
    """Each matchup's margin from everything else, by its home team."""

    rest_runs: int
    ties: Mapping[int, float]
    """The home team's share of a win where the two finish level."""

    def others(self, home: int, but: int | None, runs: int) -> Vector:
        """A matchup's margin without one of the games."""
        total = np.zeros(runs) + repeated(self.rest[home], runs)
        for game_id, game in self.games.items():
            if game_id != but and home in game.margins:
                total += repeated(game.margins[home], runs)
        return total


def wins(margins: Vector, others: Vector, tie: float) -> Vector:
    """The chance to win at each of `margins`, over every one of `others`, sorted."""
    below = np.searchsorted(others, -margins - LEVEL, "left")
    reached = np.searchsorted(others, -margins + LEVEL, "right")
    won: Vector = (len(others) - reached + tie * (reached - below)) / len(others)
    return won


def swings(counted: Counted, home: int) -> tuple[float, dict[int, float]]:
    """How far a matchup's win chance can be from what endless runs would give, 95
    times in 100, which says nothing of how far the model itself is right. Then how
    far what is left of each game still moves it, as a standard deviation."""
    tie = counted.ties[home]
    parts = [(None, counted.rest[home], counted.rest_runs)] + [
        (game_id, game.margins[home], game.runs)
        for game_id, game in counted.games.items()
        if home in game.margins
    ]
    # To first order, each part adds the variance of the chance to win over its runs.
    variance, moves = 0.0, {}
    for size in (THIN, KEPT):
        whole = counted.others(home, None, size)
        for game_id, margins, runs in parts:
            own = repeated(margins, size)
            if np.ptp(own):
                spread = float(np.var(wins(own, np.sort(whole - own), tie)))
                variance += spread / runs
                if game_id is not None:
                    moves[game_id] = math.sqrt(spread)
        if variance:
            break
    return WITHIN * math.sqrt(variance), moves


@dataclass(frozen=True, eq=False)
class _Before:
    """One matchup just before a play."""

    others: Vector
    """Its margin without the play's game, sorted."""

    chances: Vector
    """The chance to win at each of `others`."""

    variance: float
    """That of the win chance, from the runs of the play's game."""

    tie: float

    def effect(self, margins: Vector) -> tuple[float, float]:
        """What the game's runs since did to the win chance, and the variance of
        that. Both sides of the play are set beside the same runs of the rest."""
        change = wins(self.others, np.sort(margins), self.tie) - self.chances
        variance = (
            np.var(change) / len(change)
            + np.var(wins(margins, self.others, self.tie)) / len(margins)
            + self.variance
        )
        return float(np.mean(change)), float(variance)


type _Found = dict[int, tuple[float, float]]
"""An effect and its variance, by the matchup's home team, or a change to a player's
expected points and its variance."""


def _hold(
    given: dict[int, float], key: int, value: float, variance: float, least: float
) -> None:
    """Give a value that is large enough and told from none, and leave one given
    already until closer runs show it was wrong."""
    doubt = math.sqrt(variance)
    held = given.get(key)
    if held is not None and abs(value - held) <= WITHIN * doubt:
        # The same number, as far as these runs can tell.
        return
    if abs(value) >= least and abs(value) > CLEAR * doubt:
        given[key] = round(value, 4)
    else:
        given.pop(key, None)


@dataclass
class _Play:
    """The latest play of a game, or several that were first counted together."""

    before: dict[int, _Before] | None
    """Nothing where the next change to the game is measured from the last answer."""

    points: Mapping[int, tuple[float, float]]
    """What the game's starters were expected to score before it."""

    plays: int
    earlier: _Found = field(default_factory=dict)
    """What it had done before something else changed its game."""

    found: _Found = field(default_factory=dict)
    given: dict[int, float] = field(default_factory=dict)
    """The effects told from none, by the matchup's home team."""

    moved_before: _Found = field(default_factory=dict)
    moved: _Found = field(default_factory=dict)
    changes: dict[int, float] = field(default_factory=dict)
    """The same for its starters' expected points, by player."""

    def find(self, home: int, margins: Vector) -> None:
        """Take a matchup's runs since the play."""
        assert self.before is not None
        effect, variance = self.before[home].effect(margins)
        earlier, spread = self.earlier.get(home, (0.0, 0.0))
        effect, variance = earlier + effect, spread + variance
        self.found[home] = effect, variance
        _hold(self.given, home, effect, variance, SMALLEST)

    def reckon(self, points: Mapping[int, tuple[float, float]]) -> None:
        """Take what the starters are expected to score since the play."""
        for player in points.keys() & self.points.keys():
            (after, spread), (was, doubt) = points[player], self.points[player]
            earlier, more = self.moved_before.get(player, (0.0, 0.0))
            change, variance = earlier + after - was, spread + doubt + more
            self.moved[player] = change, variance
            _hold(self.changes, player, change, variance, NOTICED)


def _before(counted: Counted, game_id: int) -> dict[int, _Before]:
    found = {}
    for home, margins in counted.games[game_id].margins.items():
        others = np.sort(counted.others(home, game_id, KEPT))
        tie = counted.ties[home]
        found[home] = _Before(
            others,
            wins(others, np.sort(margins), tie),
            float(np.var(wins(margins, others, tie)) / len(margins)),
            tie,
        )
    return found


def _report_alone(was: LiveStart, now: LiveStart) -> bool:
    """Whether an injury report is all that changed. The clock can move with it,
    since the game is read again."""
    return (
        was.played == now.played
        and replace(was.snapshot, state=now.snapshot.state) != now.snapshot
    )


class PlayEffects:
    """Follows the answers shown, and measures each game's latest play from the last
    one shown before it. Held in memory alone, so after a restart a game has no
    effects until its next play."""

    def __init__(self) -> None:
        self._last: Counted | None = None
        self._plays: dict[int, _Play] = {}

    def show(self, now: Counted) -> None:
        """Take an answer about to be shown."""
        for game_id, game in now.games.items():
            was = self._last.games.get(game_id) if self._last else None
            if was is not None:
                if (
                    was.start != game.start
                    or was.start.plays != game.start.plays
                    or was.given != game.given
                ):
                    self._follow(game_id, was, game)
                elif was.runs >= KEPT:
                    # The runs an effect is worked out from are the same ones.
                    continue
            play = self._plays.get(game_id)
            if play is None or play.before is None:
                continue
            for home in play.before.keys() & game.margins.keys():
                play.find(home, game.margins[home])
            play.reckon(game.points)
        self._last = now

    def _follow(self, game_id: int, was: Game, now: Game) -> None:
        assert self._last is not None
        play = self._plays.get(game_id)
        before, after = (one.start.plays for one in (was, now))
        fresh = len(after) - len(before)
        if after[-1:] != before[-1:]:
            if was.given == now.given and fresh > 0:
                before_it = _before(self._last, game_id)
                self._plays[game_id] = _Play(before_it, was.points, fresh)
            else:
                self._plays.pop(game_id, None)
        elif play is None:
            return
        elif was.given != now.given or _report_alone(was.start, now.start):
            play.earlier, play.before = dict(play.found), None
            play.moved_before = dict(play.moved)
        elif play.before is None:
            play.before = _before(self._last, game_id)
            play.points = was.points

    def of(self, game_id: int) -> dict[str, Any]:
        """What a game's latest play did. `effects` are the numbers worth giving, by
        each matchup's home team. `found` has every one, and whether it is told from
        none. `changes` are to what its starters are expected to score."""
        play = self._plays.get(game_id)
        if play is None:
            return {"plays": 1, "effects": {}, "found": {}, "changes": {}}
        return {
            "plays": play.plays,
            "effects": dict(play.given),
            "found": {
                home: [
                    play.given.get(home, round(effect, 4)),
                    home in play.given or abs(effect) > CLEAR * math.sqrt(variance),
                ]
                for home, (effect, variance) in play.found.items()
            },
            "changes": {player: round(by, 1) for player, by in play.changes.items()},
        }
