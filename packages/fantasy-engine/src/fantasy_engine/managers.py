"""Fantasy managers setting a week's lineups at each kickoff.

Each commits only the players who lock then, by expected points, knowing who
plays in the games about to start and only the chance of it in later ones. One
left without a starter can add a free agent who has yet to lock, where there is
a place for him.
"""

from bisect import bisect_left
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from copy import copy
from dataclasses import dataclass, field, replace
from enum import Enum, auto
from itertools import islice, product
from math import inf, prod
from typing import Any

import numpy as np
from numpy.typing import NDArray

from .nfl_draws import Absences, Branch, absence_patterns, uniform
from .position import Position
from .uncertain_week import Candidate

INACTIVES = 90 * 60.0
"""Seconds before a kickoff that its inactive lists are out."""

FINAL_REPORT = 40 * 3600.0
"""Seconds before a kickoff that a club's final injury report is taken to be out. It
comes in the evening two days before, and only its order among the kickoffs counts:
after a Thursday game for a Sunday one, before Sunday's for a Monday one."""

ANNOUNCED = 0.73
"""The share of absences that report settles: 1,326 of 1,815 backs, receivers, tight
ends, and quarterbacks who missed a Sunday game from 2016 to 2024, most healthy ones
benched left out, were listed as out or doubtful or on a reserve list."""

IN_DOUBT = 0.1
"""The chance of sitting, or of playing, from which a manager plans for both outcomes.
One surer either way counts for his chance to play until it is known."""

MOST_IN_DOUBT = 3
"""How many players of one kickoff are planned for that way, the most uncertain. Each
doubles the outcomes to work out."""

UNLIKELY = 0.5
"""The chance of sitting from which a free agent is nobody's cover."""

_NAMED = 1_000.0
"""Points added to a player named to start, more than any choice between others."""

_LEAST = 1e-6

_NOBODY: frozenset[int] = frozenset()


type _Kind = tuple[tuple[int, ...], Position]
"""The seats a free agent fits, and his position, which decides the place he needs."""


class _View(Enum):
    """What a projection that turns on a teammate allows for."""

    NOW = auto()
    """All that is known by a kickoff."""

    AHEAD = auto()
    """One of the outcomes planned for, which tell only some of them apart."""


type _Seats = tuple[int, ...]
type _Values = NDArray[np.float64]
type _Ids = frozenset[int]


@dataclass(frozen=True, slots=True)
class Drop:
    """A player a team could give up."""

    player_id: int
    position: Position
    costs: float
    """What he is expected to add over the rest of the season, beyond this week and
    beyond what the best free agent would."""


@dataclass(frozen=True, slots=True)
class Places:
    """What room a team has for a pickup."""

    open: int = 0
    """Roster places nobody holds, less one for each player who has to leave injured
    reserve before the team may add anyone."""

    reserve: int = 0
    """Injured reserve slots nobody holds, each of which takes a player ruled out."""

    unreserved: frozenset[int] = frozenset()
    """Players ruled out whom such a slot does not take, those already in one among
    them."""

    drops: tuple[Drop, ...] = ()
    """Among those who cost the same, the one to give up first comes first."""

    room: Mapping[Position, int] = field(default_factory=dict)
    """How many more of a position the league allows, where it has a limit."""

    left: int = 0
    """How many players the team may still add this week."""


@dataclass(frozen=True)
class Clock:
    """When each player locks, and what is known of him by then."""

    kickoffs: Mapping[int, float] = field(default_factory=dict)
    """When each player's game starts, by id, in seconds. One left out locks first."""

    now: float = -inf
    deadline: float = inf
    """When everybody locks, in a league that locks them all at the first game."""

    free: tuple[Candidate, ...] = ()
    """Players on no roster who have yet to lock."""

    clears: Mapping[int, float] = field(default_factory=dict)
    """When each of them on waivers can be added outright."""

    places: Mapping[int, Places] = field(default_factory=dict)
    """By team, one left out having none."""

    healthy: Mapping[int, float] = field(default_factory=dict)
    """What a player ruled out was projected for before, which is what his manager
    has to cover."""


@dataclass(frozen=True, slots=True)
class Pickup:
    """A free agent a team adds in some of the runs."""

    team: int
    player_id: int
    dropped: tuple[int, ...]
    reserve: bool
    """Whether moving a player ruled out to injured reserve made the place."""

    at: float
    """The kickoff he is added before."""

    runs: NDArray[np.intp]


@dataclass(frozen=True)
class Played:
    points: Mapping[int, _Values]
    """Each team's score in every run."""

    pickups: tuple[Pickup, ...]


@dataclass(frozen=True, slots=True)
class _Moves:
    """What a team has done with its roster this week."""

    added: _Ids = frozenset()
    dropped: _Ids = frozenset()
    reserved: _Ids = frozenset()
    """Those moved to injured reserve."""

    def plus(self, player: int, place: "_Place") -> "_Moves":
        return _Moves(
            self.added | {player},
            self.dropped | set(place.dropped),
            self.reserved | set(place.reserved),
        )


@dataclass(frozen=True, slots=True)
class _Node:
    """Where a team stands in some of the runs."""

    seats: _Seats
    """Seats left."""

    moves: _Moves = _Moves()
    out: _Ids = frozenset()
    """Who is known to sit, of those yet to lock."""


@dataclass(frozen=True, slots=True, eq=False)
class _Part:
    """Seats whose players fit no others."""

    shape: _Seats
    """The size of the whole lineup's table along these seats, and 1 along others."""

    players: _Ids
    turns_on: _Ids
    """Them, and whoever a projection of theirs turns on."""

    def of(self, seats: _Seats) -> _Seats:
        """The place of these seats in this part's table."""
        return tuple(min(s, n - 1) for s, n in zip(seats, self.shape, strict=True))


@dataclass(frozen=True, slots=True)
class _Need:
    """What a team is short of, on its own players' news."""

    node: _Node
    """Where it stands, without the news that bears only on free agents."""

    gone: _Ids
    parts: tuple[_Part, ...]
    """Those worth less for somebody missing."""


@dataclass(frozen=True, slots=True)
class _Place:
    """How a team makes room for a free agent."""

    dropped: tuple[int, ...]
    reserved: tuple[int, ...]
    later: float
    """What those dropped are worth in later weeks."""

    now: float
    """What the lineup loses without them this week."""


@dataclass(frozen=True, slots=True)
class _Option:
    player_id: int
    place: _Place


def projections_without(
    branches: Sequence[Branch[Mapping[int, float]]], absent: AbstractSet[int]
) -> dict[int, float]:
    """The projections that replace the usual ones while these players sit."""
    found: dict[int, float] = {}
    # Reversed, so that the first entry that applies to a club overwrites the rest.
    for one in reversed(branches):
        if one.fits(absent):
            found |= one.value
    return found


def _less(seats: _Seats, axis: int) -> _Seats:
    return (*seats[:axis], seats[axis] - 1, *seats[axis + 1 :])


class Week:
    """What every manager of a league shares in one week."""

    def __init__(
        self,
        clock: Clock,
        sits: Mapping[int, float],
        branches: Sequence[Branch[Mapping[int, float]]] = (),
    ) -> None:
        self.clock, self.sits, self.branches = clock, sits, branches
        self.times = sorted(
            {min(t, clock.deadline) for t in clock.kickoffs.values() if t > clock.now}
        ) or [inf]
        self.free = {
            one.player_id: one
            for one in clock.free
            if sits.get(one.player_id, 0.0) < UNLIKELY
        }
        self._stepped: dict[int, tuple[int, int, int | None]] = {}
        self._lines: dict[int, list[Branch[Mapping[int, float]]]] = {}
        for branch in branches:
            for player in branch.value:
                self._lines.setdefault(player, []).append(branch)
        self.turns_on = {
            player: frozenset(p for one in lines for p in one.deciding)
            for player, lines in self._lines.items()
        }
        """Whose absence changes each player's line."""

    def locks(self, player: int) -> int:
        """Which kickoff locks him."""
        return self._steps(player)[0]

    def known(self, player: int) -> int:
        """The first kickoff by which his game's inactive list is out."""
        return self._steps(player)[1]

    def reported(self, player: int) -> int | None:
        """The first kickoff by which his club's final report is out, where that is
        still to come and before the inactive list. Nobody waits on it for a player
        with little chance of sitting: telling those apart nearly doubles the work,
        and moves a win chance by less than the draws do."""
        return self._steps(player)[2]

    def _steps(self, player: int) -> tuple[int, int, int | None]:
        if player not in self._stepped:
            kickoff = self.clock.kickoffs.get(player, -inf)
            locks, known, reported = (
                bisect_left(self.times, at)
                for at in (
                    min(kickoff, self.clock.deadline),
                    kickoff - INACTIVES,
                    kickoff - FINAL_REPORT,
                )
            )
            to_come = (
                self.sits.get(player, 0.0) >= IN_DOUBT
                and kickoff - FINAL_REPORT > self.clock.now
                and reported < known
            )
            self._stepped[player] = locks, known, reported if to_come else None
        return self._stepped[player]

    def projection(
        self, player: int, usual: float, out: _Ids, chances: Mapping[int, float]
    ) -> float:
        """What he is projected for where he plays. Where his line turns on a teammate,
        it is the one for what is known of him: that he is in `out`, or otherwise that he
        plays. For those in `chances` it is the average over their chance of sitting."""
        on = self.turns_on[player] - {player}
        open_ = sorted(on & chances.keys() - out)
        total = 0.0
        for sits in product((False, True), repeat=len(open_)):
            chance = prod(
                chances[p] if s else 1 - chances[p]
                for p, s in zip(open_, sits, strict=True)
            )
            if chance:
                absent = out & on | {p for p, s in zip(open_, sits, strict=True) if s}
                lines = projections_without(self._lines[player], absent)
                total += chance * lines.get(player, usual)
        return total

    def residual(self, player: int, at: int) -> float:
        """His chance of sitting where no news by this kickoff has said that he will."""
        chance = self.sits.get(player, 0.0)
        report = self.reported(player)
        if report is None or report > at:
            return chance
        return chance * (1 - ANNOUNCED) / (1 - chance * ANNOUNCED)

    def lines(self, player: int) -> Iterator[Mapping[int, float]]:
        """Every line he could have other than his usual one."""
        return (one.value for one in self._lines.get(player, ()))

    def deciding(self, players: AbstractSet[int]) -> _Ids:
        """Whose absence changes what any of these players is projected for."""
        return frozenset(
            p for one in players & self.turns_on.keys() for p in self.turns_on[one]
        )


class Manager:
    """One team's choices, which depend on what is known and never on the runs, so
    they are worked out once for all of them."""

    def __init__(
        self,
        team: int,
        roster: Sequence[Candidate],
        seats: Mapping[int, int],
        week: Week,
        *,
        named: AbstractSet[int] = frozenset(),
    ) -> None:
        """`named` start unless they turn out not to play."""
        self.team, self.week, self.roster = team, week, tuple(roster)
        self.named = named
        self._benched: _Ids = frozenset()
        """Who starts only where one of the named turns out not to play."""

        self.seated = tuple(one.player_id for one in roster if one.locked and one.slots)
        open_ = dict(seats)
        # One named from the bench after his lock can fit several seats, and takes what
        # those locked in a seat of their own leave.
        for one in sorted(roster, key=lambda one: len(one.slots)):
            if one.locked:
                seat = next((s for s in sorted(one.slots) if open_.get(s)), None)
                if seat is not None:
                    open_[seat] -= 1
        self.open_seats = open_
        self._slots = [slot for slot in sorted(open_) if open_[slot]]
        self._shape = tuple(open_[slot] + 1 for slot in self._slots)
        every = slice(None)
        self._steps = [
            (
                (every,) * axis + (slice(1, None),),
                (every,) * axis + (slice(None, -1),),
            )
            for axis in range(len(self._slots))
        ]
        self._one = {
            one.player_id: one for one in roster if not one.locked and one.slots
        }
        self._mine = frozenset(self._one)
        everyone = (*self._one.values(), *week.free.values())
        fit = [sum(slot in one.slots for one in everyone) for slot in self._slots]
        # The seat fewest others fit first, which keeps the rest open for a swap.
        order = sorted(range(len(self._slots)), key=lambda i: (fit[i], i))
        self._axes = {
            one.player_id: tuple(i for i in order if self._slots[i] in one.slots)
            for one in everyone
        }
        self._parts = self._split_seats()
        last = len(week.times)
        self._at: list[list[int]] = [[] for _ in range(last + 1)]
        for player in self._one:
            self._at[week.locks(player)].append(player)
        self.places = week.clock.places.get(team, Places())
        self._free: dict[_Kind, list[int]] = {}
        """Free agents, the best of each kind first."""

        self._varying: dict[_Kind, list[int]] = {}
        """The same for those whose worth depends on news, by the most it could be."""

        self.watched = self._mine | week.deciding(self._mine)
        """Whose absence this team's own choices turn on."""

        scouted = week.deciding(week.free.keys()) if self.places.left else _NOBODY
        self._scouted = scouted - self.watched
        """The same for its choice of a free agent, which it follows only while it needs
        one: following everybody would tell apart far more runs."""

        self._doubts = self._in_doubt()
        self._lines: dict[tuple[int, int, _Ids, _View], float] = {}
        self._most = {
            p: max(
                0.0,
                one.starter.projection,
                *(line[p] for line in week.lines(p)),
            )
            for p, one in week.free.items()
        }
        """The most each free agent could be projected for, whoever sits."""

        self._tables: list[dict[Any, _Values]] = [{} for _ in range(last)]
        self._chosen: dict[tuple[int, _Node], tuple[tuple[int, ...], _Seats]] = {}
        self._options: dict[tuple[int, _Node, _Ids], _Option | None] = {}
        self._needs: dict[tuple[int, _Node], _Need] = {}
        self._waits: dict[tuple[int, _Node], _Values] = {}
        self._nets: dict[Any, float] = {}
        self._rooms: dict[Any, _Place | None] = {}
        self._plains: dict[Any, _Values] = {}
        self.start = _Node(
            tuple(size - 1 for size in self._shape),
            out=frozenset(
                p for p in self.watched | self._scouted if week.sits.get(p, 0.0) >= 1
            ),
        )
        self._matter = self.watched
        """Whose absence changes what a manager plans for."""

        self._empties = {part: np.zeros(part.shape) for part in self._parts}
        if self.places.left:
            self._sort_free()
            self._empties = {part: self._count_empty(part) for part in self._parts}
        self._weekly = dict.fromkeys(self._one, 0.0)
        """What the lineup would lose this week without each player, as things stand."""

        for part in self._parts:
            whole = self._worth(part, _Moves())
            for p in part.players & self._mine:
                without = self._worth(part, _Moves(dropped=frozenset({p})))
                self._weekly[p] = whole - without

        self._matter = (
            self._doubts
            | week.deciding(self._mine)
            | {p for p, worth in self._weekly.items() if worth > _LEAST}
            | self.start.out
        )
        for tables in self._tables:
            tables.clear()

        # A report on anyone else changes nothing until his own inactive list.
        self._news_at = [
            sorted(
                p
                for p in self.watched
                if week.known(p) == at or p in self._matter and week.reported(p) == at
            )
            for at in range(last)
        ]

    def _usual(self, player: int) -> float:
        one = self._one.get(player) or self.week.free[player]
        return one.starter.projection

    def _gain(self, at: int, player: int, out: _Ids, view: _View) -> float:
        """What he is expected to score, as of a kickoff."""
        points = self._line(at, player, out, view)
        if self.week.known(player) > at:
            points *= 1 - self.week.residual(player, at)
        elif view is _View.AHEAD:
            points *= self._likely(player)
        return points + (_NAMED if player in self.named else 0.0)

    def _line(self, at: int, player: int, out: _Ids, view: _View) -> float:
        """What he is projected for where he plays, on what a manager knows by then."""
        if (on := self.week.turns_on.get(player)) is None:
            return self._usual(player)
        key = at, player, out & on, view
        if key not in self._lines:
            self._lines[key] = self.week.projection(
                player,
                self._usual(player),
                out,
                {p: c for p in on if (c := self._unsure(at, p, view)) is not None},
            )
        return self._lines[key]

    def _unsure(self, at: int, player: int, view: _View) -> float | None:
        """The chance that somebody not known to sit does, or nothing where he is known
        to play."""
        week = self.week
        told = {
            _View.NOW: self.watched | self._scouted,
            _View.AHEAD: self._doubts,
        }[view]
        if player not in told:
            return week.sits.get(player, 0.0)
        return None if week.known(player) <= at else week.residual(player, at)

    def _likely(self, player: int) -> float:
        """His chance to play, or 1 for one planned for both ways or ruled out."""
        chance = self.week.sits.get(player, 0.0)
        return 1.0 if player in self._doubts or chance >= 1 else 1 - chance

    def _restored(self, at: int, player: int, out: _Ids, view: _View) -> float:
        """What he would score if he were not missing."""
        line = self._line(at, player, out - {player}, view)
        return max(line, self.week.clock.healthy.get(player, 0.0)) + (
            _NAMED if player in self.named else 0.0
        )

    def _missing(self, at: int, out: _Ids, moves: _Moves) -> tuple[_Ids, _Ids]:
        """Who of this team sits out before a kickoff, counting one almost sure to, and
        with them who may."""
        sits = {
            p: 1.0 if p in out else self.week.sits.get(p, 0.0)
            for p in self._mine - moves.dropped
            if self.week.locks(p) >= at and (p in out or self.week.known(p) > at)
        }
        gone = frozenset(p for p, c in sits.items() if c > 1 - IN_DOUBT)
        may_be = frozenset(p for p, c in sits.items() if c >= IN_DOUBT)
        added = moves.added & out
        return gone | added, may_be | added

    def _sort_free(self) -> None:
        for player, one in self.week.free.items():
            if axes := self._axes[player]:
                varies = player in self.week.turns_on
                doubtful = self.week.sits.get(player, 0.0) >= IN_DOUBT
                kept = self._varying if varies or doubtful else self._free
                if one.starter.projection > 0 or varies:
                    kept.setdefault((axes, one.starter.position), []).append(player)
        for players in self._free.values():
            players.sort(
                key=lambda p: (-self._cover(0, p, frozenset(), _View.AHEAD), p)
            )
        for players in self._varying.values():
            players.sort(key=lambda p: (-self._most[p], p))

    def _cover(self, at: int, player: int, out: _Ids, view: _View) -> float:
        """What a free agent is worth as cover. A small chance that he sits counts even
        once it is known that he plays, or a team would add a second man for the sake
        of it."""
        points = self._line(at, player, out, view)
        chance = self.week.sits.get(player, 0.0)
        if chance >= IN_DOUBT and self.week.known(player) <= at:
            return points
        return points * (1 - chance)

    def _in_doubt(self) -> _Ids:
        """Who is planned for both ways."""
        by_kickoff: dict[int, list[tuple[float, int]]] = {}
        for player in self.watched:
            chance = self.week.sits.get(player, 0.0)
            if IN_DOUBT <= chance <= 1 - IN_DOUBT:
                by_kickoff.setdefault(self.week.known(player), []).append(
                    (-min(chance, 1 - chance), player)
                )
        return frozenset(
            p for found in by_kickoff.values() for _, p in sorted(found)[:MOST_IN_DOUBT]
        )

    def _seat(self, values: _Values, player: int, gain: float) -> _Values:
        """The best expected points by how many of each seat are left, as `values` are,
        once this player can take one."""
        if gain <= 0:
            return values
        new = values.copy()
        for axis in self._axes[player]:
            used, left = self._steps[axis]
            np.maximum(new[used], values[left] + gain, out=new[used])
        return new

    def _with(self, values: _Values, player: int, gain: float, seats: _Seats) -> float:
        """The one figure for these seats of what `_seat` gives."""
        found = [values[seats]]
        if gain > 0:
            found += [
                values[_less(seats, axis)] + gain
                for axis in self._axes[player]
                if seats[axis]
            ]
        return float(max(found))

    def _locking(self, at: int, moves: _Moves, part: _Part | None = None) -> list[int]:
        joined = [p for p in moves.added if self.week.locks(p) == at]
        found = [p for p in self._at[at] if p not in moves.dropped] + sorted(joined)
        return found if part is None else [p for p in found if p in part.players]

    def _allowed(self, player: int, out: _Ids) -> bool:
        return player not in self._benched or bool(self.named & out)

    def _patterns(
        self, at: int, out: _Ids, part: _Part | None
    ) -> Iterator[tuple[float, _Ids]]:
        """Who of those in doubt is found to sit before a kickoff, with the chance."""
        found = []
        doubts = self._doubts if part is None else self._doubts & self._bearing(part)
        for player in sorted(doubts - out):
            if self.week.known(player) == at:
                found.append((player, self.week.residual(player, at)))
            elif self.week.reported(player) == at:
                found.append((player, self.week.sits[player] * ANNOUNCED))
        for sits in product((False, True), repeat=len(found)):
            yield (
                prod(c if s else 1 - c for (_, c), s in zip(found, sits, strict=True)),
                frozenset(p for (p, _), s in zip(found, sits, strict=True) if s),
            )

    def _bearing(self, part: _Part) -> _Ids:
        """Whose absence changes what a part is worth."""
        return part.turns_on | self.named if self._benched else part.turns_on

    def _ahead(
        self,
        at: int,
        out: _Ids,
        moves: _Moves,
        part: _Part | None = None,
        restored: _Ids | None = None,
    ) -> _Values:
        """What is expected from a kickoff on, before it is known who plays in it, where
        one pickup can be made when somebody is found to sit. For a `part` nobody is
        added, and those in `restored` play whatever the news: with any given, no seat
        is empty."""
        if at >= len(self.week.times):
            if part is None:
                return np.zeros(self._shape)
            return np.zeros(part.shape) if restored is None else self._empties[part]
        locks = self.week.locks
        matter = self._matter | moves.added | self.week.deciding(moves.added)
        if part is not None:
            matter &= self._bearing(part)
        out = frozenset(p for p in out & matter if locks(p) >= at)
        if restored is not None:
            restored = frozenset(p for p in restored if locks(p) >= at)
        tables, key = self._tables[at], (out, moves, part, restored)
        if key not in tables:
            total = np.zeros(self._shape if part is None else part.shape)
            for chance, more in self._patterns(at, out, part):
                sitting = out | more
                values = self._from(at, sitting, moves, _View.AHEAD, part, restored)
                if part is None and more:
                    values = self._covered(at, sitting, moves, values)
                total += chance * values
            tables[key] = total
        return tables[key]

    def _from(
        self,
        at: int,
        out: _Ids,
        moves: _Moves,
        view: _View = _View.NOW,
        part: _Part | None = None,
        restored: _Ids | None = None,
    ) -> _Values:
        """What is expected from a kickoff on once it is known who plays in it, with
        nobody added at it."""
        values = self._ahead(at + 1, out, moves, part, restored)
        for player in self._locking(at, moves, part):
            if restored and player in restored:
                if player not in self._benched:
                    gain = self._restored(at, player, out, view)
                    values = self._seat(values, player, gain)
            elif player not in out and self._allowed(player, out):
                values = self._seat(values, player, self._gain(at, player, out, view))
        return values

    def _plain(
        self,
        at: int,
        out: _Ids,
        moves: _Moves,
        view: _View,
        part: _Part,
        restored: _Ids | None = None,
    ) -> _Values:
        """`_from` for one part, where nobody else is added."""
        ours = _Moves(moves.added & part.players, moves.dropped & part.players)
        if restored is not None:
            restored &= part.players
        key = at, out & self._bearing(part), ours, view, part, restored
        if key not in self._plains:
            self._plains[key] = self._from(at, out, ours, view, part, restored)
        return self._plains[key]

    def _worth(self, part: _Part, moves: _Moves) -> float:
        """What a part is expected to score this week with nobody else added."""
        values = self._ahead(0, self.start.out, moves, part)
        return float(values[part.of(self.start.seats)])

    def _count_empty(self, part: _Part) -> _Values:
        """What the seats nobody on the roster can fill are worth, each as if the best
        free agent had it, so that leaving one empty reads as somebody missing."""
        sits = self.week.sits
        ours = part.players & self._mine
        hurt = frozenset(p for p in ours if sits.get(p, 0.0) >= IN_DOUBT)
        out, seats = self.start.out, part.of(self.start.seats)
        values = self._ahead(0, out, _Moves(), part, hurt)
        found = np.zeros(part.shape)
        grid = np.indices(part.shape)
        for axis in range(len(self._slots)):
            fit = [
                self._cover(0, p, out, _View.AHEAD)
                for (axes, _), players in (*self._free.items(), *self._varying.items())
                if axis in axes
                for p in players
            ]
            empty = 0
            while seats[axis] and values[seats] - values[_less(seats, axis)] <= _LEAST:
                seats, empty = _less(seats, axis), empty + 1
            found += np.minimum(grid[axis], empty) * max(fit, default=0.0)
        return found

    def _short(self, seats: _Seats) -> bool:
        """Whether nobody on the roster can fill one of these seats."""
        return any(v[part.of(seats)] > _LEAST for part, v in self._empties.items())

    def _place(
        self, at: int, out: _Ids, moves: _Moves, position: Position
    ) -> _Place | None:
        """The cheapest way to hold a free agent, where there is one."""
        key = at, out & self._mine, moves, position
        if key not in self._rooms:
            self._rooms[key] = self._room(at, out, moves, position)
        return self._rooms[key]

    def _room(
        self, at: int, out: _Ids, moves: _Moves, position: Position
    ) -> _Place | None:
        places, locks, free = self.places, self.week.locks, self.week.free
        if len(moves.added) >= places.left:
            return None
        given_up = {d.player_id: d.position for d in places.drops}

        def plays(player: int) -> bool:
            return self._one[player].starter.position is position

        ruled_out = sorted(
            p
            for p in (out & self._mine)
            - moves.dropped
            - moves.reserved
            - places.unreserved
            if locks(p) >= at
        )
        slots = places.reserve - len(moves.reserved)
        held = len(moves.added) - len(moves.dropped) - len(moves.reserved)
        short = 1 - (places.open - held)
        room = places.room.get(position)
        over = room is not None and (
            room
            - sum(free[p].starter.position is position for p in moves.added)
            + sum(given_up[p] is position for p in moves.dropped)
            + sum(plays(p) for p in moves.reserved)
            <= 0
        )

        def now(drop: Drop) -> float:
            return 0.0 if drop.player_id in out else self._weekly.get(drop.player_id, 0)

        able = sorted(
            (
                drop
                for drop in places.drops
                if drop.player_id not in moves.dropped | moves.reserved
                and drop.player_id not in self.named
                and (
                    drop.player_id not in self.week.clock.kickoffs
                    or locks(drop.player_id) >= at
                )
            ),
            # Sorting keeps the order given among those who cost the same.
            key=lambda drop: round(drop.costs + now(drop), 6),
        )
        chosen: list[Drop] = []
        reserved: list[int] = []
        if over:
            # Neither a player in injured reserve nor one dropped counts to the limit.
            hurt = next((p for p in ruled_out if plays(p)), None)
            same = next((d for d in able if d.position is position), None)
            if slots > 0 and hurt is not None:
                reserved.append(hurt)
            elif same is not None:
                chosen.append(same)
            else:
                return None
        for player in ruled_out:
            if len(chosen) + len(reserved) >= short or len(reserved) >= slots:
                break
            if player not in reserved:
                reserved.append(player)
        for drop in able:
            if len(chosen) + len(reserved) >= short:
                break
            if drop not in chosen and drop.player_id not in reserved:
                chosen.append(drop)
        if len(chosen) + len(reserved) < short:
            return None
        return _Place(
            tuple(d.player_id for d in chosen),
            tuple(reserved),
            later=sum(d.costs for d in chosen),
            now=sum(now(d) for d in chosen),
        )

    def _fitting(
        self,
        at: int,
        out: _Ids,
        moves: _Moves,
        gone: _Ids,
        view: _View,
        parts: Collection[_Part],
    ) -> Iterator[tuple[int, _Place, _Part]]:
        """The best free agent of each position for these parts as things stand, leaving
        out those gone, and any who gains where one of this team's players sits. Each
        comes with the place made for him."""
        clears, time = self.week.clock.clears, self.week.times[at]

        def able(player: int) -> bool:
            return (
                player not in gone
                and player not in moves.added
                and player not in out
                and self.week.locks(player) >= at
                and clears.get(player, -inf) <= time
            )

        for kind in self._free.keys() | self._varying.keys():
            axes, position = kind
            part = next((p for p in parts if p.shape[axes[0]] > 1), None)
            if part is None or (place := self._place(at, out, moves, position)) is None:
                continue
            worth = {
                p: self._cover(at, p, out, view)
                for p in islice(filter(able, self._free.get(kind, ())), 1)
            }
            for player in self._varying.get(kind, ()):
                if self._most[player] <= max(worth.values(), default=0.0):
                    break
                if able(player):
                    worth[player] = self._cover(at, player, out, view)
            if not worth:
                continue
            best = max(worth, key=lambda p: (worth[p], -p))
            behind = (
                p
                for p in worth
                if view is _View.NOW
                and self._most[p] > worth[best]
                and self._doubts & self.week.turns_on.get(p, _NOBODY)
            )
            for player in dict.fromkeys((best, *behind)):
                yield player, place, part

    def _covered(self, at: int, out: _Ids, moves: _Moves, values: _Values) -> _Values:
        """`values` with the best pickup made where one stands in for somebody known to
        be missing and is worth his place, who then has a seat kept for him."""
        gone, _ = self._missing(at, out, moves)
        if not self.places.left:
            return values
        view, tables = _View.AHEAD, {}
        for part in self._parts:
            plain = self._plain(at, out, moves, view, part)
            full = self._plain(at, out, moves, view, part, gone)
            if (full - plain).max() > _LEAST:
                tables[part] = plain, full
        best = values
        fitting = self._fitting(at, out, moves, _NOBODY, view, tables)
        for player, place, part in fitting:
            plain, full = tables[part]
            gain = self._cover(at, player, out, view)
            stands_in = self._seat(plain, player, gain) - plain
            better = self._seat(full, player, gain) - full
            with_him = self._seat(values, player, gain) - place.later - place.now
            best = np.where(
                stands_in - better > _LEAST, np.maximum(best, with_him), best
            )
        return best

    def option(self, at: int, node: _Node, gone: _Ids) -> _Option | None:
        """The pickup most worth making before a kickoff, if any, with these free
        agents gone. It has to stand in for somebody: a player who sits, one who may,
        or nobody where a seat would be empty. That is, he adds more than he would if
        nobody were missing."""
        if not self.places.left:
            return None
        key = at, node, gone
        if key not in self._options:
            self._options[key] = self._worthwhile(at, node, gone)
        return self._options[key]

    def _worthwhile(self, at: int, node: _Node, lost: _Ids) -> _Option | None:
        need, turns_on = self._need(at, node), self.week.turns_on
        if not need.parts:
            return None
        best: tuple[float, int, _Option] | None = None
        fitting = self._fitting(at, node.out, node.moves, lost, _View.NOW, need.parts)
        for player, place, part in fitting:
            gain = self._cover(at, player, node.out, _View.NOW)
            news = need.node
            if theirs := node.out & turns_on.get(player, _NOBODY):
                news = replace(news, out=news.out | theirs)
            key = at, news, player, gain
            if key not in self._nets:
                self._nets[key] = self._net(at, news, need, player, gain, place, part)
            net = self._nets[key]
            if net > _LEAST:
                found = round(-net, 9), player, _Option(player, place)
                best = found if best is None else min(best, found, key=lambda o: o[:2])
        return None if best is None else best[2]

    def _score(
        self,
        at: int,
        node: _Node,
        part: _Part,
        moves: _Moves,
        restored: _Ids | None = None,
    ) -> float:
        """What a part is expected to score with these moves and no more."""
        values = self._plain(at, node.out, moves, _View.NOW, part, restored)
        return float(values[part.of(node.seats)])

    def _need(self, at: int, node: _Node) -> _Need:
        added = node.moves.added
        ours = self.watched | added | self.week.deciding(added)
        node = replace(node, out=node.out & ours)
        key = at, node
        if key not in self._needs:
            gone, may_be = self._missing(at, node.out, node.moves)
            parts = (
                part
                for part in self._parts
                if (may_be or self._short(node.seats))
                and self._score(at, node, part, node.moves, may_be)
                - self._score(at, node, part, node.moves)
                > _LEAST
            )
            self._needs[key] = _Need(node, gone, tuple(parts))
        return self._needs[key]

    def _net(
        self,
        at: int,
        node: _Node,
        need: _Need,
        player: int,
        gain: float,
        place: _Place,
        part: _Part,
    ) -> float:
        """What adding a free agent now is worth beyond waiting and the place he takes,
        where he stands in for somebody."""
        seats, out, moves = node.seats, node.out, node.moves
        gone = need.gone
        if (at, need.node) not in self._waits:
            self._waits[at, need.node] = self._from(at, need.node.out, moves)
        values = self._waits[at, need.node]
        waiting = float(values[seats])
        adds = -inf
        if gone or self._short(seats):
            ours = part.of(seats)
            plain = self._plain(at, out, moves, _View.NOW, part)
            full = self._plain(at, out, moves, _View.NOW, part, gone)
            stands_in = self._with(plain, player, gain, ours) - plain[ours]
            better = self._with(full, player, gain, ours) - full[ours]
            if stands_in - better > _LEAST:
                adds = self._with(values, player, gain, seats) - waiting - place.now
        if late := self._dearer_later(at, node, player, place):
            # Without the drop, which may be of somebody restored.
            beside = replace(moves, added=moves.added | {player})
            stands_in, better = (
                self._score(at, node, part, beside, restored)
                - self._score(at, node, part, moves, restored)
                for restored in (None, late)
            )
            if stands_in - better > _LEAST:
                with_him = self._from(at, out, moves.plus(player, place))[seats]
                adds = max(adds, float(with_him - waiting))
        return adds - place.later

    def _dearer_later(self, at: int, node: _Node, player: int, place: _Place) -> _Ids:
        """Who of this team is still in doubt when a free agent would cost more or could
        not be had. For anybody else, nothing is lost by waiting."""
        locks = self.week.locks(player)
        position = self.week.free[player].starter.position

        def dearer(doubt: int) -> bool:
            known = self.week.known(doubt)
            if known <= at:
                return False
            if known > locks == at:
                return True
            out = node.out | {doubt} if known <= locks else node.out
            later = self._place(min(known, locks), out, node.moves, position)
            return later is None or (
                later.later + later.now > place.later + place.now + _LEAST
            )

        mine = self._doubts & self._mine & self._part(player).players
        return frozenset(filter(dearer, mine - node.out - node.moves.dropped))

    def _split_seats(self) -> list[_Part]:
        """The seats in groups no player can move between. What a lineup with nobody
        added scores is the sum of theirs, so each is worked out on its own."""
        groups: list[set[int]] = []
        for axes in {a for a in self._axes.values() if a}:
            joined = set(axes).union(*(g for g in groups if g & set(axes)))
            groups = [g for g in groups if not g & joined] + [joined]
        parts = []
        for group in groups:
            players = frozenset(
                p for p, axes in self._axes.items() if group & set(axes)
            )
            shape = tuple(n if i in group else 1 for i, n in enumerate(self._shape))
            turns_on = players | self.week.deciding(players)
            parts.append(_Part(shape, players, turns_on))
        return parts

    def _part(self, player: int) -> "_Part":
        return next(part for part in self._parts if player in part.players)

    def _walk(
        self, after: _Values, locking: Sequence[tuple[int, float]], seats: _Seats
    ) -> tuple[tuple[int, ...], _Seats]:
        """Who of those locking is seated, and the seats left for later."""
        layers = [after]
        for player, gain in locking:
            layers.append(self._seat(layers[-1], player, gain))
        started = []
        for i in range(len(locking) - 1, -1, -1):
            player, gain = locking[i]
            before, best = layers[i], layers[i + 1][seats]
            if best <= before[seats] + _LEAST:
                continue
            for axis in self._axes[player]:
                if seats[axis]:
                    less = _less(seats, axis)
                    if before[less] + gain >= best - _LEAST:
                        started.append(player)
                        seats = less
                        break
        return tuple(started), seats

    def trying(self, at: int, named: _Ids) -> "Manager":
        """The same team starting these of the players who lock at a kickoff, and the
        others of them only in place of one who sits."""
        one = copy(self)
        one.named = (self.named - frozenset(self._at[at])) | named
        one._benched = frozenset(self._at[at]) - named
        one._chosen, one._options, one._rooms, one._plains = {}, {}, {}, {}
        one._needs, one._nets, one._waits = {}, {}, {}
        # What follows that kickoff is the same whoever starts at it.
        one._tables = [{} if k <= at else kept for k, kept in enumerate(self._tables)]
        return one

    def locking(self, at: int) -> tuple[int, ...]:
        return tuple(self._at[at])

    def next_lock(self) -> int | None:
        """The first kickoff that locks one of this team's players."""
        return next((at for at, players in enumerate(self._at) if players), None)

    def choose(self, at: int, node: _Node) -> tuple[tuple[int, ...], _Seats]:
        """Who starts of those locking at a kickoff, and the seats left."""
        key = at, node
        if key not in self._chosen:
            self._chosen[key] = self._walk(
                self._ahead(at + 1, node.out, node.moves),
                # By projection, so that a tie is settled the same way every time.
                sorted(
                    (
                        (p, self._gain(at, p, node.out, _View.NOW))
                        for p in self._locking(at, node.moves)
                        if p not in node.out and self._allowed(p, node.out)
                    ),
                    key=lambda one: (one[1], -one[0]),
                ),
                node.seats,
            )
        return self._chosen[key]

    def learn(
        self, at: int, node: _Node, news: "_News", runs: NDArray[np.intp]
    ) -> Iterator[tuple[_Node, NDArray[np.intp]]]:
        """A node split by who is now known to sit, each part with its runs."""
        added = node.moves.added
        gone = frozenset(p for p in node.out if self.week.locks(p) >= at)
        asked = (
            *self._news_at[at],
            *(p for p in added if at in (self.week.reported(p), self.week.known(p))),
            *(self.week.deciding(added) & self._scouted),
        )
        split = self._split(at, replace(node, out=gone), news, runs, asked)
        for one, where in split:
            if self._scouted and self._need(at, one).parts:
                yield from self._split(at, one, news, where, self._scouted)
            else:
                yield one, where

    def _split(
        self,
        at: int,
        node: _Node,
        news: "_News",
        runs: NDArray[np.intp],
        players: Iterable[int],
    ) -> Iterator[tuple[_Node, NDArray[np.intp]]]:
        told = {
            player: found[runs]
            for player in players
            if player not in node.out and (found := news.of(player, at)) is not None
        }
        for out, where in absence_patterns(told, len(runs)):
            yield replace(node, out=node.out | out), runs[where]

    def settle(self, node: _Node, seats: _Seats) -> _Node:
        """A node after a kickoff, without the news it has no more use for."""
        added = node.moves.added
        kept = self.watched | added | self.week.deciding(added) | self.start.out
        return _Node(seats, node.moves, node.out & kept)


class _News:
    """Who sits in each run, and by which kickoff it is known."""

    def __init__(
        self, week: Week, out: Absences, runs: range, seed: int, number: int
    ) -> None:
        self._week, self._out = week, out
        self._runs, self._key = runs, f"{seed}/{number}"
        self._reported: dict[int, NDArray[np.bool_]] = {}

    def of(self, player: int, at: int) -> NDArray[np.bool_] | None:
        """The runs in which he is known to sit by a kickoff, where that is news."""
        if (sits := self._out.get(player)) is None or self._week.sits.get(player) == 1:
            return None
        if self._week.known(player) <= at:
            return sits
        report = self._week.reported(player)
        if report is None or not report <= at < self._week.known(player):
            return None
        if player not in self._reported:
            told = uniform(f"{self._key}/{player}/report", self._runs) < ANNOUNCED
            self._reported[player] = sits & told
        return self._reported[player]


type _Nodes = dict[_Node, NDArray[np.intp]]


def _merged(parts: Iterator[tuple[_Node, NDArray[np.intp]]]) -> _Nodes:
    found: dict[_Node, list[NDArray[np.intp]]] = {}
    for node, runs in parts:
        if len(runs):
            found.setdefault(node, []).append(runs)
    return {
        node: runs[0] if len(runs) == 1 else np.concatenate(runs)
        for node, runs in found.items()
    }


def play_week(
    managers: Sequence[Manager],
    points: Mapping[int, _Values],
    out: Absences,
    *,
    runs: range,
    seed: int,
    week: int,
    taken: Sequence[Pickup] = (),
) -> Played:
    """Play one week of some of a league's teams, kickoff by kickoff, over runs whose
    games are drawn already. `points` can hold more runs than are played. `taken` is
    who the teams not among them add."""
    if not managers:
        return Played({}, ())
    n = len(runs)
    shared = managers[0].week
    news = _News(shared, out, runs, seed, week)
    everyone = np.arange(n)
    totals = {one.team: np.zeros(n) for one in managers}
    nodes: dict[int, _Nodes] = {one.team: {one.start: everyone} for one in managers}
    first = {
        one.team: uniform(f"{seed}/{week}/{one.team}/first", runs)
        for one in managers
        if one.places.left
    }
    """Who adds a player first where several teams want him."""

    gone: dict[int, NDArray[np.bool_]] = {}

    def unavailable(player: int, at: int) -> NDArray[np.bool_]:
        gone.setdefault(player, np.zeros(n, dtype=bool))
        sits = out.get(player)
        if sits is not None and shared.known(player) <= at:
            return gone[player] | sits
        return gone[player]

    pickups: list[Pickup] = []
    for one in managers:
        for player in one.seated:
            totals[one.team] += points[player][:n]
    for at, time in enumerate(shared.times):
        for pickup in taken:
            if pickup.at == time:
                runs_gone = gone.setdefault(pickup.player_id, np.zeros(n, dtype=bool))
                runs_gone[pickup.runs] = True
        for one in managers:
            nodes[one.team] = _merged(
                part
                for node, where in nodes[one.team].items()
                for part in one.learn(at, node, news, where)
            )
        wanting = [one for one in managers if one.places.left]
        while wanting:
            wanting = _add(wanting, nodes, at, unavailable, gone, first, pickups)
        for one in managers:
            total = totals[one.team]
            left = []
            for node, where in nodes[one.team].items():
                started, seats = one.choose(at, node)
                for player in started:
                    total[where] += points[player][where]
                left.append((one.settle(node, seats), where))
            nodes[one.team] = _merged(iter(left))
    return Played(totals, tuple(pickups))


def _add(
    managers: Sequence[Manager],
    nodes: dict[int, _Nodes],
    at: int,
    unavailable: Callable[[int, int], NDArray[np.bool_]],
    gone: Mapping[int, NDArray[np.bool_]],
    first: Mapping[int, _Values],
    pickups: list[Pickup],
) -> list[Manager]:
    """Let each team add one free agent before a kickoff, and return those that did.
    Where several want the same one in a run, the team drawn first has him and the
    others take their next choice."""
    # Each part of a team's runs, with the free agents it has found gone.
    asking: list[tuple[Manager, _Node, NDArray[np.intp], _Ids]] = [
        (one, node, where, frozenset())
        for one in managers
        for node, where in nodes[one.team].items()
    ]
    ranks: dict[int, _Values] = {}
    """The place in the draw of whoever has each free agent, by run."""

    settled: list[tuple[Manager, _Node, NDArray[np.intp], _Ids, _Option]] = []
    """Every ask that won, which a team drawn earlier can still take from it."""

    while asking:
        one, node, where, lost = asking.pop()
        if (option := one.option(at, node, lost)) is None:
            continue
        player = option.player_id
        free_runs = ~unavailable(player, at)
        free = free_runs[where]
        if not free.all():
            asking.append((one, node, where[~free], lost | {player}))
            where = where[free]
            if not len(where):
                continue
        rank = ranks.setdefault(player, np.full(len(free_runs), inf))
        mine = first[one.team][where]
        wins = mine < rank[where]
        if not wins.all():
            asking.append((one, node, where[~wins], lost | {player}))
            where, mine = where[wins], mine[wins]
        displaced = where[rank[where] < inf]
        if len(displaced):
            beaten = np.zeros(len(rank), dtype=bool)
            beaten[displaced] = True
            kept = []
            for other, its, runs, its_lost, had in settled:
                if had.player_id == player and beaten[runs].any():
                    asking.append((other, its, runs[beaten[runs]], its_lost | {player}))
                    runs = runs[~beaten[runs]]
                kept.append((other, its, runs, its_lost, had))
            settled = kept
        rank[where] = mine
        settled.append((one, node, where, lost, option))
    moved: dict[int, list[tuple[_Node, NDArray[np.intp]]]] = {}
    took = {one.team: np.zeros(len(first[one.team]), dtype=bool) for one in managers}
    for one, node, where, _, option in settled:
        if not len(where):
            continue
        gone[option.player_id][where] = True
        pickups.append(
            Pickup(
                one.team,
                option.player_id,
                option.place.dropped,
                bool(option.place.reserved),
                one.week.times[at],
                where,
            )
        )
        took[one.team][where] = True
        joined = _Node(
            node.seats,
            node.moves.plus(option.player_id, option.place),
            node.out,
        )
        moved.setdefault(one.team, []).append((joined, where))
    for team, parts in moved.items():
        rest = [
            (node, where[~took[team][where]]) for node, where in nodes[team].items()
        ]
        nodes[team] = _merged(iter([*rest, *parts]))
    return [one for one in managers if one.team in moved]
