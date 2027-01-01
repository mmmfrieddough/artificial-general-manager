"""The best lineup a roster can still be set to, and what constraining it costs.

A seat is searched only where a decision can still reach it: its holder has not
kicked off. What the answer is worth is what those seats are worth, and every
assignment is scored on ESPN's projection and nothing else. A player ESPN
publishes no projection for scores zero, and so does one with no game in the
period or one ESPN has ruled out, whatever ESPN published for him; a player
scoring zero is never started unless a scenario requires him.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from functools import cache
from math import fsum, inf

from .eligibility import SlotGraph
from .lineups import (
    LineupPlayer,
    Move,
    Placement,
    placeable_slots,
    validate_lineup_change,
)
from .locks import BindingDeadline, LockState, PlayerLock, player_locks


@dataclass(frozen=True, slots=True)
class LineupCandidate(LineupPlayer):
    """One player the optimizer may start, carrying what he is scored on."""

    projection: float | None
    """ESPN's league-applied projection for the period, and nothing where ESPN
    publishes none, which scores zero. A player with no game in the period or
    one ESPN has ruled out is scored zero whatever this holds."""

    ruled_out: bool
    """ESPN designates him out, on injured reserve, or suspended. Questionable
    and doubtful are not this: they say a club has not decided."""


@dataclass(frozen=True, slots=True)
class Scenario:
    """The same lineup question asked under a constraint."""

    name: str
    without: frozenset[int] = frozenset()
    """Players the lineup may not start. An unresolved starter held out here
    gives the fallback to fall back to."""

    require: frozenset[int] = frozenset()
    """Players the lineup must start, wherever they fit best. This is what
    prices the owner's own choice, and what starts a player who scores zero."""


@dataclass(frozen=True, slots=True)
class OptimalLineup:
    """The highest-projected lineup reachable from where the roster stands."""

    placements: tuple[Placement, ...]
    """The whole lineup, the seats held by locked players included."""

    changes: tuple[Move, ...]
    """What to do to reach it, and empty where the lineup already is it. A
    change that gains nothing is still here when it keeps a seat swappable for
    longer, which is what the roster is left holding."""

    total_points: float
    """What every seat this lineup fills is projected for together, which is
    what two rosters are compared on: the seats below cover what a decision can
    still reach, and that is a different set on each roster."""

    recommended_points: float
    """What the movable seats are projected for once the changes are made."""

    current_points: float
    """What the same seats are projected for as the lineup stands, counting a
    seat whose player a scenario holds out as already empty."""

    recommended_gain: float
    locked_points: float
    """What the locked seats are projected for. Kept out of the comparison,
    since no decision reaches them."""

    vacant: tuple[int, ...]
    """One slot id per seat left empty, which happens where nobody left is
    projected above zero and where nobody eligible is left at all."""

    ruled_out: tuple[int, ...]
    """Every player on the roster ESPN has ruled out, none of whom this lineup
    starts unless his game has started where he sits or a scenario requires
    him."""

    deadline: BindingDeadline
    """Read over the players the changes move."""


@dataclass(frozen=True, slots=True)
class ScenarioOutcome:
    name: str
    lineup: OptimalLineup | None
    """Nothing where no legal lineup meets the scenario: a player held out or
    required has already kicked off where he sits, or the required players
    cannot all be seated at once."""

    cost: float | None
    """Points the constraint gives up against the unconstrained answer, and
    nothing for the same reason `lineup` is."""


@dataclass(frozen=True, slots=True)
class ScenarioComparison:
    baseline: OptimalLineup
    """The answer with nothing held out and nothing required."""

    scenarios: tuple[ScenarioOutcome, ...]
    """In the order they were asked. A scenario is a contingency as often as a
    choice, so nothing here is ranked."""


class _Unfillable(Exception):
    """No legal lineup meets a scenario's constraints."""


_UNCONSTRAINED = Scenario(name="")


def optimize_current_lineup(
    players: Sequence[LineupCandidate],
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
) -> OptimalLineup:
    """Fill the still-movable seats with the highest-projected legal lineup.

    `players` is everyone a lineup change may place, `starting_slots` the
    league's slot counts with the bench and injured reserve out, and `now` the
    instant the kickoffs are read against, so all of them are aware or all are
    naive.

    Locked players are left exactly where they are, whether that is a starting
    slot or the bench. Only the seats left over are searched. The search is
    exhaustive rather than greedy: filling each slot with the best player it
    can hold spends a flex on someone a narrower slot needed.

    Among assignments worth the same, later replacement flexibility decides.
    A seat stops being swappable when whoever holds it locks, so the players
    who lock earliest take the slots the fewest players projected above zero
    can fill and the wider seats are left to whoever can still be moved, an
    empty one being swappable to the end of the period. The lineup as it stands breaks what
    that leaves tied, so an assignment worth no more and no more swappable
    than the current one is never recommended.

    A roster with nobody on it, a player on it twice, or a lineup with no
    starting slot is refused rather than answered.
    """
    return _solve(
        _scheduled(players), _UNCONSTRAINED, starting_slots=starting_slots, now=now
    )


def compare_lineup_scenarios(
    players: Sequence[LineupCandidate],
    scenarios: Sequence[Scenario],
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
) -> ScenarioComparison:
    """Price each scenario against the lineup nothing constrains.

    Every scenario is the same optimization under a constraint, so each answer
    is the best legal lineup that holds its players out and starts the ones it
    requires, and its cost is what the constraint gives up.

    A scenario naming a player who is not on the roster is refused. One no
    legal lineup can meet comes back empty rather than refused: a player held
    out or required has already kicked off where he sits, or the required
    players cannot all be seated at once.
    """
    if not scenarios:
        raise ValueError("no scenarios to compare against the lineup as it stands")
    players = _scheduled(players)
    baseline = _solve(players, _UNCONSTRAINED, starting_slots=starting_slots, now=now)
    outcomes: list[ScenarioOutcome] = []
    for scenario in scenarios:
        try:
            lineup = _solve(players, scenario, starting_slots=starting_slots, now=now)
        except _Unfillable:
            outcomes.append(ScenarioOutcome(scenario.name, lineup=None, cost=None))
            continue
        cost = baseline.recommended_points - lineup.recommended_points
        outcomes.append(ScenarioOutcome(scenario.name, lineup=lineup, cost=cost))
    return ScenarioComparison(baseline=baseline, scenarios=tuple(outcomes))


def fix_obvious_faults(
    players: Sequence[LineupCandidate],
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
) -> OptimalLineup:
    """The lineup as it stands with every seat that is plainly wrong put right.

    A seat is plainly wrong where it is empty or its holder is ruled out, has
    no game in the period, or is projected at zero, ESPN publishing no
    projection included, and it is filled with the best player who can take
    it, staying empty where nobody who can is projected above zero. Everybody
    else who is started stays started, though one may change slots to make
    room. A seat whose holder has kicked off cannot be put right and is left
    alone.
    """
    players = _scheduled(players)
    space = _space(players, _UNCONSTRAINED, starting_slots=starting_slots, now=now)
    started = [
        player
        for player in players
        if player.slot in space.graph.seats and not space.locked(player.player_id)
    ]
    return _solve(
        players,
        Scenario(
            name="",
            require=frozenset(
                player.player_id for player in started if player.projection
            ),
        ),
        starting_slots=starting_slots,
        now=now,
    )


def _scheduled(players: Sequence[LineupCandidate]) -> list[LineupCandidate]:
    """A player with no game in the period scores nothing, whatever figure ESPN
    attached to him, and neither does one ESPN has ruled out. Those are the
    schedule and a designation rather than forecasts."""
    return [
        player
        if player.game is not None and not player.ruled_out
        else replace(player, projection=0.0)
        for player in players
    ]


def _points(candidate: LineupCandidate) -> float:
    return 0.0 if candidate.projection is None else candidate.projection


def _total(seated: Iterable[LineupCandidate]) -> float:
    # Exact, so totals over the same players are equal whatever order they
    # were seated in.
    return fsum(_points(player) for player in seated)


def _lateness(
    pool: Sequence[LineupCandidate], locks: Mapping[int, PlayerLock]
) -> dict[int, int]:
    """Rank the movable players by how long each stays movable, shortest first.

    Everyone locking at one kickoff shares a rank, since neither of their seats
    outlasts the other and a lineup that swaps them has done nothing. Most of a
    week's games start together, so ranking them apart would recommend those
    swaps constantly.

    A player whose team does not play never locks and ranks last. One whose
    kickoff is unpublished ranks first, since a time published later can land
    before every known one and never after.
    """

    def closes(player_id: int) -> tuple[int, datetime | None]:
        lock = locks[player_id]
        if lock.state is LockState.NO_GAME:
            return 2, None
        if lock.locks_at is None:
            return 0, None
        return 1, lock.locks_at

    instants = {candidate.player_id: closes(candidate.player_id) for candidate in pool}
    ranks = {
        instant: rank for rank, instant in enumerate(sorted(set(instants.values())))
    }
    return {player_id: ranks[instant] for player_id, instant in instants.items()}


@dataclass(frozen=True, slots=True)
class _Space:
    """The seats a lineup decision can still reach, and who may take them."""

    roster: Mapping[int, LineupCandidate]
    graph: SlotGraph
    locks: Mapping[int, PlayerLock]
    locked_seats: tuple[Placement, ...]
    open_seats: Mapping[int, int]
    pool: tuple[LineupCandidate, ...]

    def locked(self, player_id: int) -> bool:
        return self.locks[player_id].state is LockState.LOCKED


def _space(
    players: Sequence[LineupCandidate],
    scenario: Scenario,
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
) -> _Space:
    roster = {player.player_id: player for player in players}
    named = scenario.without | scenario.require
    if not named <= roster.keys():
        raise ValueError(
            f"scenario '{scenario.name}' names players who are not on this "
            f"roster: {sorted(named - roster.keys())}"
        )
    graph = placeable_slots(roster.values(), starting_slots=starting_slots)
    locks = player_locks(
        {player_id: player.game for player_id, player in roster.items()}, now=now
    )

    def locked(player_id: int) -> bool:
        return locks[player_id].state is LockState.LOCKED

    def seated(player_id: int) -> bool:
        return roster[player_id].slot in graph.seats

    locked_seats = tuple(
        Placement(slot=player.slot, player_id=player_id)
        for player_id, player in sorted(roster.items())
        if seated(player_id) and locked(player_id)
    )
    if any(placement.player_id in scenario.without for placement in locked_seats):
        raise _Unfillable
    open_seats = dict(graph.seats)
    for placement in locked_seats:
        open_seats[placement.slot] -= 1
        if open_seats[placement.slot] < 0:
            raise ValueError(
                f"slot {placement.slot} holds more players than this league seats there"
            )

    # A player scoring zero is never worth a seat, so he is left out of the
    # search and of the counts that decide which seats stay swappable.
    pool = [
        player
        for player_id, player in sorted(roster.items())
        if not locked(player_id)
        and player_id not in scenario.without
        and (player_id in scenario.require or _points(player) > 0)
    ]
    return _Space(
        roster=roster,
        graph=graph,
        locks=locks,
        locked_seats=locked_seats,
        open_seats=open_seats,
        pool=tuple(pool),
    )


def _solve(
    players: Sequence[LineupCandidate],
    scenario: Scenario,
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
) -> OptimalLineup:
    space = _space(players, scenario, starting_slots=starting_slots, now=now)
    roster, graph, locks, locked_seats, open_seats, pool = (
        space.roster,
        space.graph,
        space.locks,
        space.locked_seats,
        space.open_seats,
        space.pool,
    )
    frozen_ids = {placement.player_id for placement in locked_seats}

    required = scenario.require - frozen_ids
    if not required <= {player.player_id for player in pool}:
        raise _Unfillable

    scored = sorted(
        ((_points(player), player) for player in pool),
        key=lambda pair: (-pair[0], pair[1].player_id),
    )
    slots = tuple(graph.seats)
    lateness = _lateness(pool, locks)
    # A seat nobody holds stays swappable to the end of the period, so it
    # ranks after every player who could take it.
    settled = max(lateness.values(), default=0) + 1
    admits = {
        slot: sum(
            1 for player in pool if slot in graph.slots_by_player[player.player_id]
        )
        for slot in slots
    }

    def flexibility(player: LineupCandidate, slot: int) -> tuple[int, int]:
        """What this placement costs in later swaps, and whether it stays put.

        A seat stops being swappable when whoever holds it kicks off, so a
        placement costs how much of the roster it shuts out and how early.
        """
        return (
            (lateness[player.player_id] - settled) * admits[slot],
            1 if player.slot == slot else 0,
        )

    @cache
    def fill(
        index: int, remaining: tuple[int, ...]
    ) -> tuple[tuple[float, int, int], tuple[Placement, ...]]:
        """The best assignment of `scored[index:]` to the seats still open.

        Ordered by projected points, then by what the assignment leaves
        swappable, then by how much of the current lineup it keeps.
        """
        if index == len(scored):
            return (0.0, 0, 0), ()
        points, player = scored[index]
        eligible = graph.slots_by_player[player.player_id]
        chosen: tuple[Placement, ...] = ()
        if player.player_id in required:
            best = (-inf, 0, 0)
        else:
            best, chosen = fill(index + 1, remaining)
        for seat, slot in enumerate(slots):
            if not remaining[seat] or slot not in eligible:
                continue
            after = (*remaining[:seat], remaining[seat] - 1, *remaining[seat + 1 :])
            below, taken = fill(index + 1, after)
            swappable, kept = flexibility(player, slot)
            here = (below[0] + points, below[1] + swappable, below[2] + kept)
            if here > best:
                best = here
                chosen = (Placement(slot=slot, player_id=player.player_id), *taken)
        return best, chosen

    best, placed = fill(0, tuple(open_seats[slot] for slot in slots))
    if best[0] == -inf:
        raise _Unfillable

    placements = tuple(
        sorted(
            locked_seats + placed,
            key=lambda placement: (placement.slot, placement.player_id),
        )
    )
    checked = validate_lineup_change(
        players, placements, starting_slots=starting_slots, now=now
    )
    recommended = _total(roster[placement.player_id] for placement in placed)
    current = _total(
        player
        for player_id, player in roster.items()
        if player.slot in graph.seats
        and player_id not in frozen_ids
        and player_id not in scenario.without
    )
    return OptimalLineup(
        placements=placements,
        changes=checked.moves,
        total_points=_total(roster[placement.player_id] for placement in placements),
        recommended_points=recommended,
        current_points=current,
        recommended_gain=recommended - current,
        locked_points=_total(roster[placement.player_id] for placement in locked_seats),
        vacant=checked.vacant,
        ruled_out=tuple(
            player_id
            for player_id, player in sorted(roster.items())
            if player.ruled_out
        ),
        deadline=checked.deadline,
    )
