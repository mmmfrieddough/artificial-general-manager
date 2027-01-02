"""Fantasy managers setting a week's lineups at each kickoff.

Each commits only the players who lock then, by expected points, knowing who
plays in the games about to start and only the chance of it in later ones. One
left without a starter can add a free agent who has yet to lock, where there is
a place for him.
"""

from bisect import bisect_left
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from copy import copy
from dataclasses import dataclass, field
from itertools import islice, product
from math import inf, prod
from typing import Any

import numpy as np
from numpy.typing import NDArray

from .nfl_draws import Absences, Branch, uniform
from .position import Position
from .uncertain_week import Candidate

INACTIVES = 90 * 60.0
"""Seconds before a kickoff that its inactive lists are out."""

FINAL_REPORT = 40 * 3600.0
"""Seconds before a kickoff that a club's final injury report is taken to be out. It
comes in the evening two days before, and only its order among the kickoffs counts:
after a Thursday game for a Sunday one, before Sunday's for a Monday one."""

ANNOUNCED = 0.73
"""The share of absences that report settles. Of 1,815 backs, receivers, tight ends,
and quarterbacks who missed a Sunday game from 2016 to 2024, leaving out most of the
healthy ones benched, it had listed 1,326 as out or doubtful or they were on a reserve
list."""

IN_DOUBT = 0.1
"""The chance of sitting, or of playing, from which a manager plans for both outcomes.
One surer either way counts for his chance to play until it is known."""

MOST_IN_DOUBT = 3
"""How many players of one kickoff are planned for that way, the most uncertain."""

UNLIKELY = 0.5
"""The chance of sitting from which a free agent is nobody's cover."""

WORTH = 0.5
"""The points a pickup has to add, beyond what it costs, before a manager makes it.
With free places on most rosters, less would have him adding players over roundoff in
their projections."""

_NAMED = 1_000.0
"""Points added to a player named to start, more than any choice between others."""

_LEAST = 1e-6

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
    """The one to give up first of those who cost the same comes first."""

    room: Mapping[Position, int] = field(default_factory=dict)
    """How many more of a position the league allows, where it has a limit."""

    left: int = 0
    """How many players the team may still add this week."""


@dataclass(frozen=True)
class Clock:
    """When each player locks, and what is known of him by then."""

    kickoffs: Mapping[int, float] = field(default_factory=dict)
    """When each player locks, by id, in seconds. One left out locks first."""

    now: float = -inf
    deadline: float = inf
    """When everybody locks, in a league that locks them all at the first game."""

    free: tuple[Candidate, ...] = ()
    """Players on no roster."""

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

    runs: int


@dataclass(frozen=True)
class Played:
    points: Mapping[int, _Values]
    """Each team's score in every run."""

    pickups: tuple[Pickup, ...]
    added: Mapping[int, tuple[tuple[int, int, NDArray[np.intp]], ...]]
    """Who each team added, before which kickoff, and the runs it did."""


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
            if min(clock.kickoffs.get(one.player_id, -inf), clock.deadline) > clock.now
            and sits.get(one.player_id, 0.0) < UNLIKELY
        }
        self._projections: dict[_Ids, dict[int, float]] = {}
        self._stepped: dict[int, tuple[int, int, int | None]] = {}
        self._deciding = frozenset(p for one in branches for p in one.deciding)

    def locks(self, player: int) -> int:
        """Which kickoff locks him."""
        return self._steps(player)[0]

    def known(self, player: int) -> int:
        """The first kickoff by which his game's inactive list is out."""
        return self._steps(player)[1]

    def reported(self, player: int) -> int | None:
        """The first kickoff by which his club's final report is out, where that is
        still to come and before the inactive list."""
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
            to_come = kickoff - FINAL_REPORT > self.clock.now and reported < known
            self._stepped[player] = locks, known, reported if to_come else None
        return self._stepped[player]

    def projection(self, player: int, usual: float, out: _Ids) -> float:
        """What he is projected for once it is known who sits."""
        if not self.branches:
            return usual
        out &= self._deciding
        if out not in self._projections:
            self._projections[out] = projections_without(self.branches, out)
        return self._projections[out].get(player, usual)

    def residual(self, player: int, at: int) -> float:
        """His chance of sitting by a kickoff with no news that he will."""
        chance = self.sits.get(player, 0.0)
        report = self.reported(player)
        if report is None or report > at:
            return chance
        return chance * (1 - ANNOUNCED) / (1 - chance * ANNOUNCED)

    def varying(self, players: AbstractSet[int]) -> _Ids:
        """Whose projection changes where one of these players sits or plays."""
        return frozenset(
            p for one in self.branches if players & one.deciding for p in one.value
        )

    def deciding(self, players: AbstractSet[int]) -> _Ids:
        """Whose absence changes what any of these players is projected for."""
        return frozenset(
            p
            for one in self.branches
            if players & one.value.keys()
            for p in one.deciding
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
        last = len(week.times)
        self._at: list[list[int]] = [[] for _ in range(last + 1)]
        for player in self._one:
            self._at[week.locks(player)].append(player)
        self.places = week.clock.places.get(team, Places())
        self._free: dict[tuple[int, ...], list[int]] = {}
        """Free agents by the seats they fit, the best first, and apart from those whose
        worth depends on news."""

        self._varying: dict[tuple[int, ...], list[int]] = {}
        if self.places.left:
            self._sort_free()
        self.watched = self._mine | week.deciding(self._mine)
        """Whose absence this team's own choices turn on."""

        self._doubts = self._in_doubt()
        # Each by kickoff, so that a choice at one can share what follows it.
        self._tables: list[dict[Any, _Values]] = [{} for _ in range(last)]
        self._plain: list[dict[Any, _Values]] = [{} for _ in range(last)]
        self._whole: list[dict[Any, _Values]] = [{} for _ in range(last)]
        self._chosen: dict[tuple[int, _Node], tuple[tuple[int, ...], _Seats]] = {}
        self._options: dict[tuple[int, _Node, _Ids], _Option | None] = {}
        self._rooms: dict[Any, _Place | None] = {}
        self.start = _Node(
            tuple(size - 1 for size in self._shape),
            out=frozenset(p for p in self.watched if week.sits.get(p, 0.0) >= 1),
        )
        self._empty = np.zeros(self._shape)
        if self._free:
            self._fill_empty()
        self._weekly = self._worth_now()
        self._matter = (
            self._doubts
            | (self.watched - self._mine)
            | {p for p, worth in self._weekly.items() if worth > _LEAST}
            | self.start.out
        )
        """Whose absence changes what a manager plans for. Somebody who would not have
        started is still missed when his own kickoff comes."""

    # What the players are worth.

    def _usual(self, player: int) -> float:
        one = self._one.get(player) or self.week.free[player]
        return one.starter.projection

    def _gain(self, at: int, player: int, out: _Ids, *, rough: bool = False) -> float:
        points = self.week.projection(player, self._usual(player), out)
        if self.week.known(player) > at:
            points *= 1 - self.week.residual(player, at)
        elif rough:
            points *= self._likely(player)
        return points + (_NAMED if player in self.named else 0.0)

    def _likely(self, player: int) -> float:
        """His chance to play, or 1 for one planned for both ways or ruled out."""
        chance = self.week.sits.get(player, 0.0)
        return 1.0 if player in self._doubts or chance >= 1 else 1 - chance

    def _healthy(self, player: int) -> float:
        """What he would count for if nobody in doubt or ruled out sat."""
        points = max(
            self.week.projection(player, self._usual(player), frozenset()),
            self.week.clock.healthy.get(player, 0.0),
        )
        if player not in self._one or self.week.sits.get(player, 0.0) < IN_DOUBT:
            points *= self._likely(player)
        return points + (_NAMED if player in self.named else 0.0)

    def _sort_free(self) -> None:
        varying = self.week.varying(self._mine)
        for player, one in self.week.free.items():
            if axes := self._axes[player]:
                doubtful = self.week.sits.get(player, 0.0) >= IN_DOUBT
                kept = self._varying if player in varying or doubtful else self._free
                if one.starter.projection > 0 or player in varying:
                    kept.setdefault(axes, []).append(player)
        for players in self._free.values():
            players.sort(key=lambda p: (-self._cover(0, p, frozenset()), p))

    def _cover(self, at: int, player: int, out: _Ids) -> float:
        """What a free agent is worth as cover. A small chance that he sits counts even
        once it is known that he plays, or a team would add a second man for the sake
        of it."""
        points = self.week.projection(player, self._usual(player), out)
        chance = self.week.sits.get(player, 0.0)
        if chance >= IN_DOUBT and self.week.known(player) <= at:
            return points
        return points * (1 - chance)

    def _in_doubt(self) -> _Ids:
        """Who is planned for both ways, by chance of sitting."""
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

    # Seats, as arrays of the best expected points by how many of each are left.

    def _seat(self, values: _Values, player: int, gain: float) -> _Values:
        if gain <= 0:
            return values
        new = values.copy()
        for axis in self._axes[player]:
            used, left = self._steps[axis]
            np.maximum(new[used], values[left] + gain, out=new[used])
        return new

    def _locking(self, at: int, moves: _Moves) -> list[int]:
        joined = [p for p in moves.added if self.week.locks(p) == at]
        return [p for p in self._at[at] if p not in moves.dropped] + sorted(joined)

    def _allowed(self, player: int, out: _Ids) -> bool:
        return player not in self._benched or bool(self.named & out)

    def _patterns(self, at: int, out: _Ids) -> Iterator[tuple[float, _Ids]]:
        """Who of those in doubt is found to sit before a kickoff, with the chance."""
        found = []
        for player in sorted(self._doubts - out):
            if self.week.known(player) == at:
                found.append((player, self.week.residual(player, at)))
            elif self.week.reported(player) == at:
                found.append((player, self.week.sits[player] * ANNOUNCED))
        for sits in product((False, True), repeat=len(found)):
            yield (
                prod(c if s else 1 - c for (_, c), s in zip(found, sits, strict=True)),
                frozenset(p for (p, _), s in zip(found, sits, strict=True) if s),
            )

    def _ahead(self, at: int, out: _Ids, moves: _Moves, covers: bool) -> _Values:
        """What is expected from a kickoff on, before it is known who plays in it. With
        `covers`, one pickup can still be made where somebody is found to sit."""
        if at >= len(self.week.times):
            return np.zeros(self._shape)
        out = frozenset(p for p in out & self._matter if self.week.locks(p) >= at)
        tables, key = self._tables[at], (out, moves, covers)
        if key not in tables:
            total = np.zeros(self._shape)
            for chance, more in self._patterns(at, out):
                sitting = out | more
                values = self._from(at, sitting, moves, covers, rough=True)
                if covers and more:
                    values = self._covered(at, sitting, moves, values)
                total += chance * values
            tables[key] = total
        return tables[key]

    def _from(
        self,
        at: int,
        out: _Ids,
        moves: _Moves,
        covers: bool,
        *,
        rough: bool = False,
    ) -> _Values:
        """What is expected from a kickoff on once it is known who plays in it, with
        nobody added at it."""
        tables, key = self._plain[at], (out, moves, covers, rough)
        if key not in tables:
            values = self._ahead(at + 1, out, moves, covers)
            for player in self._locking(at, moves):
                if player not in out and self._allowed(player, out):
                    gain = self._gain(at, player, out, rough=rough)
                    values = self._seat(values, player, gain)
            tables[key] = values
        return tables[key]

    def _if_healthy(self, at: int, moves: _Moves) -> _Values:
        """What would be expected from a kickoff on if everybody played."""
        if at >= len(self.week.times):
            return self._empty
        tables, key = self._whole[at], moves
        if key not in tables:
            values = self._if_healthy(at + 1, moves)
            for player in self._locking(at, moves):
                if player not in self._benched:
                    values = self._seat(values, player, self._healthy(player))
            tables[key] = values
        return tables[key]

    def _fill_empty(self) -> None:
        """Count a seat nobody on the roster can fill as filled by the best free agent,
        so that leaving it empty reads as somebody missing."""
        seats = self.start.seats
        for at in range(len(self.week.times)):
            _, seats = self._walk(
                self._if_healthy(at + 1, _Moves()),
                [(p, self._healthy(p)) for p in self._locking(at, _Moves())],
                seats,
            )
        worth = [0.0] * len(self._slots)
        for axes, players in self._free.items():
            for axis in axes:
                worth[axis] = max(worth[axis], self._usual(players[0]))
        grid = np.indices(self._shape)
        self._empty = np.sum(
            [
                np.minimum(left, empty) * points
                for left, empty, points in zip(grid, seats, worth, strict=True)
            ],
            axis=0,
            initial=0.0,
        ) + np.zeros(self._shape)
        for tables in self._whole:
            tables.clear()

    def _worth_now(self) -> dict[int, float]:
        """What the lineup would lose this week without each player."""
        seats = self.start.seats
        whole = self._if_healthy(0, _Moves())[seats]
        return {
            player: float(
                whole - self._if_healthy(0, _Moves(dropped=frozenset({player})))[seats]
            )
            for player in self._one
        }

    # Pickups.

    def _place(self, at: int, out: _Ids, moves: _Moves, player: int) -> _Place | None:
        """The cheapest way to hold a free agent, where there is one."""
        position = self.week.free[player].starter.position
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

    def _fitting(self, at: int, out: _Ids, gone: _Ids) -> Iterator[int]:
        """The best free agent for each set of seats, leaving out those gone, and any
        whose worth depends on news and could be more than his."""
        clears, time = self.week.clock.clears, self.week.times[at]

        def able(player: int) -> bool:
            return (
                player not in gone
                and player not in out
                and self.week.locks(player) >= at
                and clears.get(player, -inf) <= time
            )

        for players in self._free.values():
            yield from islice(filter(able, players), 1)
        for players in self._varying.values():
            yield from filter(able, players)

    def _covered(self, at: int, out: _Ids, moves: _Moves, values: _Values) -> _Values:
        """`values` with the best pickup made where one is worth its place, who then
        has a seat kept for him."""
        if not self._free:
            return values
        whole = self._if_healthy(at, moves)
        if (whole - values).max() < WORTH - _LEAST:
            return values
        best = values
        for player in self._fitting(at, out, moves.added):
            if (place := self._place(at, out, moves, player)) is None:
                continue
            gain = self._cover(at, player, out)
            with_him = self._seat(values, player, gain) - place.later - place.now
            better = self._seat(whole, player, gain) - whole
            worth = with_him - values - better >= WORTH - _LEAST
            best = np.where(worth, np.maximum(best, with_him), best)
        return best

    def option(self, at: int, node: _Node, gone: _Ids) -> _Option | None:
        """The pickup most worth making before a kickoff, if any, with these free
        agents gone. It covers a player who sits, one who may, or a seat nobody can
        fill: what somebody would add with everybody healthy is no reason to add
        him."""
        if not self._free:
            return None
        key = at, node, gone
        if key not in self._options:
            self._options[key] = self._worthwhile(at, node, gone)
        return self._options[key]

    def _worthwhile(self, at: int, node: _Node, gone: _Ids) -> _Option | None:
        seats, out, moves = node.seats, node.out, node.moves
        healthy = self._if_healthy(at, moves)
        values = self._from(at, out, moves, True)
        whole, waiting = healthy[seats], values[seats]
        if whole - waiting < WORTH - _LEAST:
            return None
        best: tuple[float, int, _Option] | None = None
        for player in self._fitting(at, out, moves.added | gone):
            if (place := self._place(at, out, moves, player)) is None:
                continue
            gain = self._cover(at, player, out)
            adds = self._seat(values, player, gain)[seats] - waiting - place.now
            better = self._seat(healthy, player, gain)[seats] - whole
            if self._dearer_later(at, node, player, place):
                joined = moves.plus(player, place)
                ahead = self._from(at, out, joined, True)[seats] - waiting
                adds = max(adds, ahead)
            if adds - better - place.later >= WORTH - _LEAST:
                found = (
                    round(float(place.later - adds), 9),
                    player,
                    _Option(player, place),
                )
                best = found if best is None else min(best, found, key=lambda o: o[:2])
        return None if best is None else best[2]

    def _dearer_later(self, at: int, node: _Node, player: int, place: _Place) -> bool:
        """Whether a free agent would cost more, or could not be had, by the time it is
        known if somebody in doubt plays. Otherwise nothing is lost by waiting."""
        for doubt in self._doubts - node.out:
            known = self.week.known(doubt)
            if not at < known <= self.week.locks(player):
                continue
            later = self._place(known, node.out | {doubt}, node.moves, player)
            if later is None or (
                later.later + later.now > place.later + place.now + _LEAST
            ):
                return True
        return False

    # Playing the week.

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
                    less = (*seats[:axis], seats[axis] - 1, *seats[axis + 1 :])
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
        one._chosen, one._options, one._rooms = {}, {}, {}
        # What follows that kickoff is the same whoever starts at it.
        for part in ("_tables", "_plain", "_whole"):
            kept = getattr(self, part)
            setattr(one, part, [{} if k <= at else kept[k] for k in range(len(kept))])
        return one

    def locking(self, at: int) -> tuple[int, ...]:
        """Who of this team locks at a kickoff."""
        return tuple(self._at[at])

    def next_lock(self) -> int | None:
        """The first kickoff that locks one of this team's players."""
        return next((at for at, players in enumerate(self._at) if players), None)

    def choose(self, at: int, node: _Node) -> tuple[tuple[int, ...], _Seats]:
        """Who starts of those locking at a kickoff, and the seats left."""
        key = at, node
        if key not in self._chosen:
            self._chosen[key] = self._walk(
                self._ahead(at + 1, node.out, node.moves, True),
                # By projection, so that a tie is settled the same way every time.
                sorted(
                    (
                        (p, self._gain(at, p, node.out))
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
        """The same team in the runs told apart by what is known by a kickoff."""
        told = [
            (player, found)
            for player in sorted((self.watched | node.moves.added) - node.out)
            # A report on one who was not to start changes nothing until his own list.
            if (player in self._matter or self.week.known(player) == at)
            and (found := news.of(player, at)) is not None
        ]
        gone = frozenset(p for p in node.out if self.week.locks(p) >= at)
        if not told:
            yield _Node(node.seats, node.moves, gone), runs
            return
        rows = np.column_stack([found[runs] for _, found in told])
        quiet = ~rows.any(axis=1)
        if quiet.any():
            yield _Node(node.seats, node.moves, gone), runs[quiet]
        if quiet.all():
            return
        rows, loud = rows[~quiet], runs[~quiet]
        patterns, which = np.unique(rows, axis=0, return_inverse=True)
        for i, row in enumerate(patterns):
            out = gone | {p for (p, _), sits in zip(told, row, strict=True) if sits}
            yield (
                _Node(node.seats, node.moves, out),
                loud[which.ravel() == i],
            )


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
        if self._week.known(player) == at:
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
    taken: Sequence[tuple[int, int, NDArray[np.intp]]] = (),
) -> Played:
    """Play one week of some of a league's teams, kickoff by kickoff, over runs whose
    games are drawn already. `taken` is who goes to a team not among them, before which
    kickoff, and in which runs."""
    if not managers:
        return Played({}, (), {})
    n = len(runs)
    shared = managers[0].week
    news = _News(shared, out, runs, seed, week)
    everyone = np.arange(n)
    totals = {one.team: np.zeros(n) for one in managers}
    nodes: dict[int, _Nodes] = {one.team: {one.start: everyone} for one in managers}
    first = {
        one.team: uniform(f"{seed}/{week}/{one.team}/first", runs)
        for one in managers
        if one.places.left and len(managers) > 1
    }
    """Who adds a player first where several teams want him."""

    gone: dict[int, NDArray[np.bool_]] = {}

    def unavailable(player: int, at: int) -> NDArray[np.bool_]:
        gone.setdefault(player, np.zeros(n, dtype=bool))
        sits = out.get(player)
        if sits is not None and shared.known(player) <= at:
            return gone[player] | sits
        return gone[player]

    tally: Counter[tuple[int, _Option, int]] = Counter()
    added: dict[int, list[tuple[int, int, NDArray[np.intp]]]] = {
        one.team: [] for one in managers
    }
    for one in managers:
        for player in one.seated:
            totals[one.team] += points[player]
    for at in range(len(shared.times)):
        for player, when, where in taken:
            if when == at:
                gone.setdefault(player, np.zeros(n, dtype=bool))[where] = True
        for one in managers:
            nodes[one.team] = _merged(
                part
                for node, where in nodes[one.team].items()
                for part in one.learn(at, node, news, where)
            )
        wanting = [one for one in managers if one.places.left]
        while wanting:
            wanting = _add(wanting, nodes, at, unavailable, gone, first, tally, added)
        for one in managers:
            total = totals[one.team]
            left = []
            for node, where in nodes[one.team].items():
                started, seats = one.choose(at, node)
                for player in started:
                    total[where] += points[player][where]
                left.append((_Node(seats, node.moves, node.out), where))
            nodes[one.team] = _merged(iter(left))
    return Played(
        totals,
        tuple(
            Pickup(
                team,
                option.player_id,
                option.place.dropped,
                bool(option.place.reserved),
                shared.times[at],
                count,
            )
            for (team, option, at), count in tally.items()
        ),
        {team: tuple(found) for team, found in added.items()},
    )


def _add(
    managers: Sequence[Manager],
    nodes: dict[int, _Nodes],
    at: int,
    unavailable: Callable[[int, int], NDArray[np.bool_]],
    gone: Mapping[int, NDArray[np.bool_]],
    first: Mapping[int, _Values],
    tally: Counter[tuple[int, _Option, int]],
    added: Mapping[int, list[tuple[int, int, NDArray[np.intp]]]],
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
    holds: dict[int, tuple[NDArray[np.int64], _Values]] = {}
    settled: list[tuple[Manager, _Node, NDArray[np.intp], _Ids, _Option]] = []
    """Every ask that won, which a team drawn earlier can still take from it."""

    ids = {one.team: i for i, one in enumerate(managers)}
    while asking:
        one, node, where, lost = asking.pop()
        option = one.option(at, node, lost) if len(where) else None
        if option is None:
            continue
        player = option.player_id
        free = ~unavailable(player, at)[where]
        if not free.all():
            asking.append((one, node, where[~free], lost | {player}))
            where = where[free]
            if not len(where):
                continue
        if player not in holds:
            n = len(gone[player])
            holds[player] = np.full(n, -1), np.full(n, inf)
        holder, rank = holds[player]
        mine = first[one.team][where] if first else np.zeros(len(where))
        wins = mine < rank[where]
        if not wins.all():
            asking.append((one, node, where[~wins], lost | {player}))
            where = where[wins]
        displaced = where[holder[where] >= 0]
        if len(displaced):
            beaten = np.zeros(len(holder), dtype=bool)
            beaten[displaced] = True
            kept = []
            for other, its, runs, its_lost, had in settled:
                if had.player_id == player and beaten[runs].any():
                    asking.append((other, its, runs[beaten[runs]], its_lost | {player}))
                    runs = runs[~beaten[runs]]
                kept.append((other, its, runs, its_lost, had))
            settled = kept
        holder[where] = ids[one.team]
        rank[where] = first[one.team][where] if first else 0.0
        settled.append((one, node, where, lost, option))
    moved: dict[int, list[tuple[_Node, NDArray[np.intp]]]] = {}
    staying = {
        (one.team, node): np.ones(len(where), dtype=bool)
        for one in managers
        for node, where in nodes[one.team].items()
    }
    again = {}
    for one, node, where, _, option in settled:
        if not len(where):
            continue
        gone[option.player_id][where] = True
        tally[one.team, option, at] += len(where)
        added[one.team].append((option.player_id, at, where))
        runs = nodes[one.team][node]
        staying[one.team, node] &= ~np.isin(runs, where)
        joined = _Node(
            node.seats,
            node.moves.plus(option.player_id, option.place),
            node.out,
        )
        moved.setdefault(one.team, []).append((joined, where))
        again[one.team] = one
    for team, parts in moved.items():
        rest = [
            (node, where[staying[team, node]]) for node, where in nodes[team].items()
        ]
        nodes[team] = _merged(iter([*rest, *parts]))
    return list(again.values())
