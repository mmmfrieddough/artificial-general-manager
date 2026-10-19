"""Who a roster needs for its best lineup this week, from the roster and the
players nobody holds, and who to fall back on for each one it cannot get.

Every answer is the lineup optimizer's own, run on the roster beside the
players nobody holds.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from .locks import LockState, player_locks
from .optimizer import LineupCandidate, OptimalLineup, optimize_current_lineup

FALLBACKS = 4
"""Enough for a claim chain, which ESPN works down one claim at a time."""


@dataclass(frozen=True, slots=True)
class Seat:
    player_id: int
    slot: int
    projection: float | None
    locked: bool


@dataclass(frozen=True, slots=True)
class Fallback:
    player_id: int
    total_points: float | None
    """The best total with him in place of the target and of every fallback
    before him."""


@dataclass(frozen=True, slots=True)
class Target:
    player_id: int
    adds: float | None
    """The best total less the best one without him, and nothing where either
    is unknown."""

    fallbacks: tuple[Fallback, ...]
    """Who takes his seat if he cannot be had: each in turn where the ones
    before cannot be had either, ending at a player the roster already holds,
    after `FALLBACKS`, or where the seat would go empty."""


@dataclass(frozen=True, slots=True)
class WeekTargets:
    lineup: tuple[Seat, ...]
    total_points: float | None
    roster_only_points: float | None
    """The best total the roster reaches without the players nobody holds."""

    targets: tuple[Target, ...]
    """The players nobody holds that the lineup starts, by what each adds."""

    would_start: tuple[int, ...]
    """The players held out as likely to sit who would start if each played,
    the rest still held out."""


def prune_available(
    available: Sequence[LineupCandidate], *, starting_slots: Mapping[int, int]
) -> list[LineupCandidate]:
    """The players nobody holds who could still be in the best lineup.

    Players eligible for exactly the same starting slots compete only for
    those seats, so no more of them can start than the seats there number, and
    a best lineup never starts one of them over a better-projected one beside
    him. Keeping that many of each, best first, leaves every best total
    reachable while the search runs over a dozen players rather than the pool.
    A player ruled out, or with no figure, could never start and holds no
    place.
    """
    seats = {slot: count for slot, count in starting_slots.items() if count > 0}
    ranked = sorted(
        (
            (player.projection, player)
            for player in available
            if player.projection is not None and not player.ruled_out
        ),
        key=lambda ranked: (-ranked[0], ranked[1].player_id),
    )
    kept: list[LineupCandidate] = []
    taken: Counter[frozenset[int]] = Counter()
    for _, player in ranked:
        group = frozenset(slot for slot in player.eligible_slots if slot in seats)
        if taken[group] < sum(seats[slot] for slot in group):
            taken[group] += 1
            kept.append(player)
    return kept


def find_week_targets(
    roster: Sequence[LineupCandidate],
    available: Sequence[LineupCandidate],
    *,
    plays: Mapping[int, bool],
    starting_slots: Mapping[int, int],
    now: datetime,
) -> WeekTargets:
    """Solve the best lineup from a roster and the players nobody holds.

    `roster` is the roster as a lineup decision finds it, injured reserve out,
    and `available` the players nobody holds, each on the bench. Of those,
    only a player ESPN projects whose game is still to kick off is a
    candidate: one already playing cannot be added in time to start, and one
    with no game or no figure has nothing to start on.

    `plays` overrides the designation of each player it names: one likely to
    play counts whatever ESPN tags him, and one likely to sit is held out.
    Putting a player back can only seat him and bump one other, so the lineup
    with him playing is drawn from this one and him, and holding him out never
    hides a player the week would need.
    """
    roster = _as_decided(roster, plays)
    candidates = _candidates(_as_decided(available, plays), now=now)
    unheld = {player.player_id for player in candidates}
    locks = player_locks({player.player_id: player.game for player in roster}, now=now)
    locked = {
        player.player_id
        for player in roster
        if locks[player.player_id].state is LockState.LOCKED
    }
    lineup = _best(roster, candidates, starting_slots=starting_slots, now=now)
    by_id = {player.player_id: player for player in [*roster, *candidates]}
    started = {placement.player_id for placement in lineup.placements}
    targets = []
    for player_id in started & unheld:
        rest = _best(
            roster,
            candidates,
            starting_slots=starting_slots,
            now=now,
            without=frozenset((player_id,)),
        )
        targets.append(
            Target(
                player_id=player_id,
                adds=(
                    None
                    if lineup.total_points is None or rest.total_points is None
                    else lineup.total_points - rest.total_points
                ),
                fallbacks=_fallbacks(
                    player_id,
                    started,
                    roster,
                    candidates,
                    by_id=by_id,
                    unheld=unheld,
                    starting_slots=starting_slots,
                    now=now,
                ),
            )
        )
    targets.sort(
        key=lambda target: (
            target.adds is None,
            -(target.adds or 0.0),
            target.player_id,
        )
    )
    held_out = sorted(player_id for player_id, playing in plays.items() if not playing)
    would_start = []
    for player_id in held_out:
        back = {**plays, player_id: True}
        alone = _best(
            _as_decided(roster, back),
            _candidates(_as_decided(available, back), now=now),
            starting_slots=starting_slots,
            now=now,
        )
        if any(placement.player_id == player_id for placement in alone.placements):
            would_start.append(player_id)
    return WeekTargets(
        lineup=tuple(
            Seat(
                player_id=placement.player_id,
                slot=placement.slot,
                projection=by_id[placement.player_id].projection,
                locked=placement.player_id in locked,
            )
            for placement in lineup.placements
        ),
        total_points=lineup.total_points,
        roster_only_points=optimize_current_lineup(
            roster, starting_slots=starting_slots, now=now
        ).total_points,
        targets=tuple(targets),
        would_start=tuple(would_start),
    )


def _as_decided(
    players: Sequence[LineupCandidate], plays: Mapping[int, bool]
) -> list[LineupCandidate]:
    return [
        replace(player, ruled_out=not plays[player.player_id])
        if player.player_id in plays
        else player
        for player in players
    ]


def _candidates(
    available: Sequence[LineupCandidate], *, now: datetime
) -> list[LineupCandidate]:
    locks = player_locks(
        {player.player_id: player.game for player in available}, now=now
    )
    return [
        player
        for player in available
        if player.projection is not None
        and locks[player.player_id].state in (LockState.OPEN, LockState.UNSCHEDULED)
    ]


def _best(
    roster: Sequence[LineupCandidate],
    available: Sequence[LineupCandidate],
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
    without: frozenset[int] = frozenset(),
) -> OptimalLineup:
    # The pool is cut again for each solve, so a player held out makes room for
    # the next one eligible where he was.
    pool = prune_available(
        [player for player in available if player.player_id not in without],
        starting_slots=starting_slots,
    )
    return optimize_current_lineup(
        [player for player in roster if player.player_id not in without] + pool,
        starting_slots=starting_slots,
        now=now,
    )


def _fallbacks(
    target: int,
    started: set[int],
    roster: Sequence[LineupCandidate],
    available: Sequence[LineupCandidate],
    *,
    by_id: Mapping[int, LineupCandidate],
    unheld: set[int],
    starting_slots: Mapping[int, int],
    now: datetime,
) -> tuple[Fallback, ...]:
    gone = {target}
    found: list[Fallback] = []
    while len(found) < FALLBACKS:
        lineup = _best(
            roster,
            available,
            starting_slots=starting_slots,
            now=now,
            without=frozenset(gone),
        )
        taker = _next_option(
            [by_id[player] for player in started if player not in gone],
            [
                by_id[placement.player_id]
                for placement in lineup.placements
                if placement.player_id not in started
            ],
            starting_slots=starting_slots,
            now=now,
        )
        if taker is None:
            break
        found.append(Fallback(player_id=taker, total_points=lineup.total_points))
        if taker not in unheld:
            break
        gone.add(taker)
    return tuple(found)


def _next_option(
    kept: Sequence[LineupCandidate],
    entrants: Sequence[LineupCandidate],
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
) -> int | None:
    """Who took the seat of a starter held out, from the players his absence
    brought into the lineup, `kept` being the rest of the lineup he left.

    Projections that tie let the solve trade equals for equals elsewhere in
    the lineup, so a player can enter beside the one who took the seat, or
    where nobody took it. Only one the lineup can start alongside everyone
    kept could have taken it, and the one projected highest of those did;
    where none can, the seat went empty.
    """
    fitting = [
        (entrant.projection, entrant)
        for entrant in entrants
        if entrant.projection is not None
        and len(
            optimize_current_lineup(
                [*kept, entrant], starting_slots=starting_slots, now=now
            ).placements
        )
        > len(kept)
    ]
    return (
        max(fitting, key=lambda ranked: (ranked[0], -ranked[1].player_id))[1].player_id
        if fitting
        else None
    )
