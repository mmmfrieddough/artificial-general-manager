"""The waiver claims for one run, built from the lineup's needs and the bench's
pickups.

ESPN files a claim as one player to add and at most one to drop, and tries a
team's claims in the team's own order whenever its turn comes. A claim on a
player already gone, or whose drop has already left, fails at no cost. A need
with fallbacks, or a pickup with a choice of drops, is therefore several claims,
and their order decides whether they hold together.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace


@dataclass(frozen=True, slots=True)
class ClaimLine:
    """One claim to file."""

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
class PlannedClaims:
    lines: tuple[ClaimLine, ...]
    cut: tuple[ClaimLine, ...]
    """Lines left out to keep the list to its cap, in the order they went."""


def plan_claims(
    needs: Sequence[LineupNeed],
    pickups: Sequence[BenchPickup],
    *,
    drops: Sequence[int],
    order: Sequence[Step] = (),
    cap: int,
) -> PlannedClaims:
    """The claims for these needs and pickups, tried in `order`.

    `drops` are the players to give up, least valuable first, and `order`
    defaults to every need in turn, then every pickup. Each need or pickup
    starting with `n` already started ahead of it can find at most `n` drops
    gone, since each of those succeeds once and spends one of the first `n`:
    a need takes drop `n`, which is certain to be there, and a pickup rolls
    through the first `n + 1`. A need naming its own drop gives up him
    instead and spends none of `drops`. Past the drops, a claim needs a free
    place. A need split by the order keeps its drop, so its later targets stay
    fallbacks of its first.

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
    started: list[str] = []
    spending = 0
    drop_of: dict[str, int | None] = {}
    taken: dict[str, int] = {}
    lines: list[ClaimLine] = []

    def add(chain: str, target: int, drop: int | None) -> None:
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
            spending += 1
            reach = drops[: ahead + 1]
            for drop in (*reach, None) if len(reach) <= ahead else reach:
                add(unit.name, unit.target, drop)
            continue
        if unit.name not in drop_of:
            started.append(unit.name)
            if unit.drop is not None:
                drop_of[unit.name] = unit.drop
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
    )
