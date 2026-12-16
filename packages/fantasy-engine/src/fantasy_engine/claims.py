"""The waiver claims for one run, built from the lineup's needs and the bench's
pickups.

ESPN files a claim as one player to add and at most one to drop, and tries a
team's claims in the team's own order whenever its turn comes. A claim on a
player already gone, or whose drop has already left, fails at no cost. A need
with fallbacks, or a pickup with a choice of drops, is therefore several claims,
and their order decides whether they hold together.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from .position import Position


@dataclass(frozen=True, slots=True)
class ClaimLine:
    position: int
    """1 is tried first."""

    chain: str
    add: int
    drop: int | None
    """Nothing where the claim needs a free place instead."""


@dataclass(frozen=True, slots=True)
class LineupNeed:
    """A lineup seat to fill: its first choice, then who takes the seat if he
    cannot be had, every claim giving up the same player."""

    name: str
    targets: tuple[int, ...]
    drop: int | None = None
    """The player the seat's own position gives up, where the need replaces
    him rather than spending one of the drops."""


@dataclass(frozen=True, slots=True)
class BenchPickup:
    """A bench place to fill with one player, giving up whoever is least
    valuable among the drops when his turn comes."""

    name: str
    target: int


@dataclass(frozen=True, slots=True)
class Step:
    """The next `take` targets of one need or pickup, or all the rest."""

    unit: str
    take: int | None = None


@dataclass(frozen=True, slots=True)
class PositionLimits:
    """What the league's position limits make of a claim."""

    positions: Mapping[int, Position]
    """The position each target and drop counts at, by id. A player a limit
    does not count, one in injured reserve among them, is left out."""

    held: Mapping[Position, int]
    """The roster counted the same way."""

    limits: Mapping[Position, int]
    """The most of each position the roster may hold, a position left out
    having no limit."""

    position_drops: Sequence[int] = ()
    """Players a claim may give up only for one at his own position, never as
    one of the drops every claim rolls through."""


@dataclass(frozen=True, slots=True)
class LeftOut:
    """A claim a position limit stops."""

    chain: str
    add: int
    position: Position
    """Where the roster it leaves would hold more than the league allows."""


@dataclass(frozen=True, slots=True)
class PlannedClaims:
    lines: tuple[ClaimLine, ...]
    cut: tuple[ClaimLine, ...]
    """Lines left out to keep the list to its cap, in the order they went."""

    left_out: tuple[LeftOut, ...]
    """Claims a position limit stops, which are never filed."""


def plan_claims(
    needs: Sequence[LineupNeed],
    pickups: Sequence[BenchPickup],
    *,
    drops: Sequence[int],
    order: Sequence[Step] = (),
    cap: int,
    position_limits: PositionLimits | None = None,
) -> PlannedClaims:
    """The claims for these needs and pickups, tried in `order`.

    `drops` are the players to give up, least valuable first, and `order`
    defaults to every need in turn, then every pickup. Each need or pickup
    with `n` drop-spending needs and pickups ahead of it can find at most `n`
    drops gone, since each of those succeeds once and spends one of the first
    `n`: a need takes drop `n`, which is certain to be there, and a pickup
    rolls through the first `n + 1`. A need naming its own drop gives up him
    instead and spends none of `drops`. Past the drops, a claim needs a free
    place. A need split by the order keeps its drop, so its later targets stay
    fallbacks of its first.

    ESPN refuses a claim whose roster would hold more of a position than the
    league allows, so under `position_limits` a claim stands only where the
    roster it leaves is within every limit, counting each need and pickup
    ahead as landing at the positions it targets. One whose first target
    needs a drop at a position gets the first player there among `drops` and
    then the `position_drops`, as its own drop kept out of those every other
    claim rolls through. A claim that still does not stand is left out.

    Past `cap` lines, a pickup's lower drops go first, the least valuable
    first and the latest pickup first among them, since each fires only when
    more of the claims ahead have failed, then the deepest fallbacks of the
    latest needs. A pickup keeps his highest drop, which is always there when
    he is tried, so the cut changes only who leaves, never who arrives; a
    need keeps its first choice.
    """
    units: dict[str, LineupNeed | BenchPickup] = {}
    every: list[LineupNeed | BenchPickup] = [*needs, *pickups]
    for unit in every:
        if unit.name in units:
            raise ValueError(f"two needs or pickups are both named '{unit.name}'")
        units[unit.name] = unit
    steps = order or [Step(unit=unit.name) for unit in every]
    own = {unit.name: unit.drop for unit in needs if unit.drop is not None}
    room_at: dict[str, Mapping[Position, int]] = {}
    if position_limits is not None:
        own, room_at = _limit_claims(
            units, steps, drops=drops, own=own, limits=position_limits
        )
    left_out: list[LeftOut] = []
    reserved = set(own.values())
    drops = [drop for drop in drops if drop not in reserved]
    started: list[str] = []
    spending = 0
    drop_of: dict[str, int | None] = {}
    taken: dict[str, int] = {}
    lines: list[ClaimLine] = []

    def add(chain: str, target: int, drop: int | None) -> None:
        if chain in room_at and position_limits is not None:
            over = _over(target, drop, room_at[chain], position_limits.positions)
            if over is not None:
                left_out.append(LeftOut(chain=chain, add=target, position=over))
                return
        lines.append(
            ClaimLine(position=len(lines) + 1, chain=chain, add=target, drop=drop)
        )

    for step in steps:
        if step.unit not in units:
            raise ValueError(
                f"the order names '{step.unit}', which is no need or pickup"
            )
        unit = units[step.unit]
        ahead = spending
        if isinstance(unit, BenchPickup):
            if unit.name in started:
                raise ValueError(f"the order names pickup '{unit.name}' twice")
            started.append(unit.name)
            if unit.name in own:
                add(unit.name, unit.target, own[unit.name])
                continue
            spending += 1
            reach = drops[: ahead + 1]
            for drop in (*reach, None) if len(reach) <= ahead else reach:
                add(unit.name, unit.target, drop)
            continue
        if unit.name not in drop_of:
            started.append(unit.name)
            if unit.name in own:
                drop_of[unit.name] = own[unit.name]
            else:
                spending += 1
                drop_of[unit.name] = drops[ahead] if ahead < len(drops) else None
        rest = unit.targets[taken.get(unit.name, 0) :]
        count = len(rest) if step.take is None else step.take
        if not 1 <= count <= len(rest):
            raise ValueError(
                f"the order asks need '{unit.name}' for more targets than it has"
            )
        taken[unit.name] = taken.get(unit.name, 0) + count
        for target in rest[:count]:
            add(unit.name, target, drop_of[unit.name])

    rank = {drop: index for index, drop in enumerate(drops)}
    begun = {name: index for index, name in enumerate(started)}
    last_drop = {}
    for line in lines:
        if isinstance(units[line.chain], BenchPickup):
            last_drop[line.chain] = line.position
    candidates = sorted(
        (
            line
            for line in lines
            if isinstance(units[line.chain], BenchPickup)
            and line.position != last_drop[line.chain]
        ),
        key=lambda line: (
            len(rank) if line.drop is None else rank[line.drop],
            -begun[line.chain],
        ),
    )
    needs_by_name = {need.name: need for need in needs}
    candidates += sorted(
        (
            line
            for line in lines
            if line.chain in needs_by_name
            and needs_by_name[line.chain].targets.index(line.add) > 0
        ),
        key=lambda line: (
            -needs_by_name[line.chain].targets.index(line.add),
            -begun[line.chain],
        ),
    )
    cut: list[ClaimLine] = []
    for line in candidates:
        if len(lines) - len(cut) <= cap:
            break
        cut.append(line)
    kept = [line for line in lines if line not in cut]
    return PlannedClaims(
        lines=tuple(
            replace(line, position=position)
            for position, line in enumerate(kept, start=1)
        ),
        cut=tuple(cut),
        left_out=tuple(left_out),
    )


def _limit_claims(
    units: Mapping[str, LineupNeed | BenchPickup],
    steps: Sequence[Step],
    *,
    drops: Sequence[int],
    own: Mapping[str, int],
    limits: PositionLimits,
) -> tuple[dict[str, int], dict[str, Mapping[Position, int]]]:
    """Each need and pickup's own drop where a limit needs one, and the room
    at each position it starts from, in the order the claims are tried.

    Room is taken where a claim may land and never given back where one may
    drop, since ESPN judges each claim against the roster as it stands when
    it is filed.
    """
    positions = limits.positions
    room = {
        position: limit - limits.held.get(position, 0)
        for position, limit in limits.limits.items()
    }
    own = dict(own)
    reserved = set(own.values())
    candidates = [*drops, *limits.position_drops]
    room_at: dict[str, Mapping[Position, int]] = {}
    for name in dict.fromkeys(step.unit for step in steps):
        unit = units.get(name)
        if unit is None:
            continue
        targets = unit.targets if isinstance(unit, LineupNeed) else (unit.target,)
        lead = positions.get(targets[0])
        if name not in own:
            short = [
                position
                for position, left in room.items()
                if left - (position is lead) < 0
            ]
            # One drop clears one position, so a claim short at two stands
            # nowhere and is left to be refused line by line.
            if len(short) == 1:
                drop = next(
                    (
                        player_id
                        for player_id in candidates
                        if player_id not in reserved
                        and positions.get(player_id) is short[0]
                    ),
                    None,
                )
                # A drop that still leaves the first target's claim over is
                # kept for a claim it can clear.
                if (
                    drop is not None
                    and _over(targets[0], drop, room, positions) is None
                ):
                    own[name] = drop
                    reserved.add(drop)
        room_at[name] = dict(room)
        freed = positions.get(own[name]) if name in own else None
        for position in {positions.get(target) for target in targets}:
            if (
                position is not None
                and position is not freed
                and room.get(position, 0) > 0
            ):
                room[position] -= 1
    return own, room_at


def _over(
    target: int,
    drop: int | None,
    room: Mapping[Position, int],
    positions: Mapping[int, Position],
) -> Position | None:
    """The first position this claim would leave over its limit, given the room
    at each when it is tried, and nothing where it stands."""
    arriving = positions.get(target)
    leaving = None if drop is None else positions.get(drop)
    for position, left in room.items():
        if left - (position is arriving) + (position is leaving) < 0:
            return position
    return None
