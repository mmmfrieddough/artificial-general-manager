"""A waiver claim list compiled from ranked chains, and what a run makes of it.

ESPN files a claim as one player to add and at most one to drop, and tries a
team's claims in the team's own order whenever its turn comes. A want with
fallbacks, or with a choice of drops, is therefore several claims, and their
order decides whether they hold together. What other teams claim cannot be seen
before the run, so it arrives as named sets of players gone first rather than
as a prediction.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

type LineOutcome = Literal[
    "won",
    "player gone",
    "already yours",
    "drop gone",
    "no free place",
    "roster invalid",
]
type EmptyReason = Literal[
    "every target gone", "drop gone", "no free place", "roster invalid"
]
type PendingState = Literal["none", "same", "reordered", "different"]

NOBODY_ELSE = "nobody else claims"
FIRST_CHOICES = "first choices taken"
CONTESTED = "contested taken"


@dataclass(frozen=True, slots=True)
class Chain:
    """One acquisition: who it would take, best first, and who it may give up
    for him, most expendable first."""

    name: str
    targets: tuple[int, ...]
    drops: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class ClaimLine:
    """One claim to file."""

    position: int
    """1 is tried first."""

    chain: str
    add: int
    drop: int | None
    """Nothing where the claim needs a free place instead."""

    group: int
    """The index of the first chain in this one's group. Chains whose only
    drop is the same player share a group, since only one claim can drop him.
    A chain naming several drops can win beside the chains it shares one with,
    so it is a group of its own, as is a chain naming none."""


@dataclass(frozen=True, slots=True)
class TakenSet:
    """Targets another team takes before a claim on them is tried."""

    name: str
    taken: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class LineResult:
    position: int
    outcome: LineOutcome
    place: int
    """The claimant's place in the waiver order when the line was tried."""


@dataclass(frozen=True, slots=True)
class EmptyChain:
    """A group that came away with nothing, named by its first chain."""

    chain: str
    reason: EmptyReason


@dataclass(frozen=True, slots=True)
class ScenarioRun:
    name: str
    taken: tuple[int, ...]
    results: tuple[LineResult, ...]
    """One per line, in the compiled order."""

    added: tuple[int, ...]
    dropped: tuple[int, ...]
    """In the order the run made them, as `added` is."""

    open_spots: int
    """Roster places holding nobody once the run is over."""

    empty_chains: tuple[EmptyChain, ...]


@dataclass(frozen=True, slots=True)
class PendingClaim:
    transaction_id: str
    add: int
    drop: int | None


@dataclass(frozen=True, slots=True)
class PendingComparison:
    state: PendingState
    to_file: tuple[ClaimLine, ...]
    to_cancel: tuple[PendingClaim, ...]
    order: tuple[str, ...]
    """The pending claims' ids in the compiled order where both hold the same
    claims, and nothing otherwise."""


def _groups(chains: Sequence[Chain]) -> list[int]:
    first_dropping: dict[int, int] = {}
    groups = []
    for index, chain in enumerate(chains):
        if len(chain.drops) == 1:
            groups.append(first_dropping.setdefault(chain.drops[0], index))
        else:
            groups.append(index)
    return groups


def compile_claims(chains: Sequence[Chain]) -> tuple[ClaimLine, ...]:
    """The claims that carry these chains, in the order to file them.

    Each chain in turn, each of its targets in rank order, and each of its
    drops in order, or once with no drop. A single target's later drops are
    kept only as far as the chains ahead of it could have spent the ones
    before: each of those wins once at most, so it reaches at most one drop
    past their number, and none past a drop no chain ahead of it names. A
    group counts once, since its chains succeed once between them.
    """
    if not chains:
        raise ValueError("no chains to compile into claims")
    for chain in chains:
        if not chain.targets:
            raise ValueError(f"chain '{chain.name}' names no target to claim")
        if len(chain.targets) > 1 and len(chain.drops) > 1:
            raise ValueError(
                f"chain '{chain.name}' ranks several targets and names several "
                "drops; a chain with more than one target names one drop at "
                "most, since a second would let a fallback succeed beside the "
                "first choice"
            )
    both = {target for chain in chains for target in chain.targets} & {
        drop for chain in chains for drop in chain.drops
    }
    if both:
        raise ValueError(
            f"players named both as a target and as a drop: {sorted(both)}"
        )
    groups = _groups(chains)
    lines: list[ClaimLine] = []
    for index, chain in enumerate(chains):
        for target in chain.targets:
            for drop in _reachable(chains, index, groups) or (None,):
                lines.append(
                    ClaimLine(
                        position=len(lines) + 1,
                        chain=chain.name,
                        add=target,
                        drop=drop,
                        group=groups[index],
                    )
                )
    return tuple(lines)


def claim_scenarios(
    lines: Sequence[ClaimLine],
    *,
    contested: Sequence[int],
    named: Sequence[TakenSet],
) -> tuple[TakenSet, ...]:
    """Every case a list is run against, in the order they are answered.

    First choices are taken per group rather than per chain, which leaves a
    split chain's fallbacks standing, since they sit in a later chain of the
    same group. A player no line claims is refused wherever he is named:
    taking him tests nothing.
    """
    claimed = {line.add for line in lines}
    unclaimed = sorted(set(contested) - claimed)
    if unclaimed:
        raise ValueError(f"contested names players no chain claims: {unclaimed}")
    for case in named:
        unclaimed = sorted(set(case.taken) - claimed)
        if unclaimed:
            raise ValueError(
                f"scenario '{case.name}' takes players no chain claims: {unclaimed}"
            )
    firsts: dict[int, int] = {}
    for line in lines:
        firsts.setdefault(line.group, line.add)
    cases = [
        TakenSet(name=NOBODY_ELSE, taken=()),
        TakenSet(name=FIRST_CHOICES, taken=_distinct(firsts.values())),
    ]
    if contested:
        cases.append(TakenSet(name=CONTESTED, taken=_distinct(contested)))
    cases.extend(
        TakenSet(name=case.name, taken=_distinct(case.taken)) for case in named
    )
    return tuple(cases)


def _reachable(
    chains: Sequence[Chain], index: int, groups: Sequence[int]
) -> tuple[int, ...]:
    chain = chains[index]
    ahead = [
        other
        for other in range(index)
        if groups[other] != groups[index]
        and set(chains[other].drops) & set(chain.drops)
    ]
    spendable = {drop for other in ahead for drop in chains[other].drops}
    kept: list[int] = []
    for drop in chain.drops:
        kept.append(drop)
        if len(kept) > len({groups[other] for other in ahead}) or drop not in spendable:
            break
    return tuple(kept)


def _distinct(players: Collection[int]) -> tuple[int, ...]:
    return tuple(dict.fromkeys(players))


def _outcome(
    line: ClaimLine,
    *,
    roster_valid: bool,
    held: Collection[int],
    taken: Collection[int],
    free: int,
) -> LineOutcome:
    """`free` counts the places open once the line's drop has left."""
    if not roster_valid:
        return "roster invalid"
    if line.add in held:
        return "already yours"
    if line.add in taken:
        return "player gone"
    if line.drop is not None and line.drop not in held:
        return "drop gone"
    if free < 1:
        return "no free place"
    return "won"


def _emptied_by(outcomes: Collection[LineOutcome]) -> EmptyReason:
    if "roster invalid" in outcomes:
        return "roster invalid"
    if "no free place" in outcomes:
        return "no free place"
    if "drop gone" in outcomes:
        return "drop gone"
    return "every target gone"


def simulate_claims(
    lines: Sequence[ClaimLine],
    scenarios: Sequence[TakenSet],
    *,
    placed: frozenset[int],
    reserve: frozenset[int],
    capacity: int,
    roster_valid: bool,
    clears_at: Mapping[int, datetime | None],
    rank: int,
    last: int,
) -> tuple[ScenarioRun, ...]:
    """What each scenario's run makes of the list.

    `placed` is the players holding the roster's places, `capacity` how many
    places there are, and `reserve` the players held in injured reserve
    outside them, so dropping one frees nothing. `roster_valid` is false where
    an ineligible player in injured reserve makes every claim fail. `clears_at`
    is the run each target clears at, and a target it gives none is taken to
    clear after every run it does give. `rank` is the claimant's place until
    his first win and `last` his place after it.

    Lines clearing at different runs are tried run by run, earliest first,
    keeping their order within a run, and the roster carries over between runs.
    """
    runs: dict[datetime | None, list[ClaimLine]] = {}
    for line in lines:
        runs.setdefault(clears_at.get(line.add), []).append(line)
    known = sorted(when for when in runs if when is not None)
    tried = [line for when in known for line in runs[when]] + runs.get(None, [])
    groups: dict[int, list[ClaimLine]] = {}
    for line in lines:
        groups.setdefault(line.group, []).append(line)

    answered = []
    for scenario in scenarios:
        held = set(placed | reserve)
        filling = set(placed)
        outcomes: dict[int, LineOutcome] = {}
        places: dict[int, int] = {}
        added: list[int] = []
        dropped: list[int] = []
        for line in tried:
            places[line.position] = last if added else rank
            outcome = _outcome(
                line,
                roster_valid=roster_valid,
                held=held,
                taken=scenario.taken,
                free=capacity - len(filling) + (1 if line.drop in filling else 0),
            )
            outcomes[line.position] = outcome
            if outcome != "won":
                continue
            held.add(line.add)
            filling.add(line.add)
            added.append(line.add)
            if line.drop is not None:
                held.discard(line.drop)
                filling.discard(line.drop)
                dropped.append(line.drop)
        empty = []
        for members in groups.values():
            seen = {outcomes[line.position] for line in members}
            if "won" not in seen:
                empty.append(
                    EmptyChain(chain=members[0].chain, reason=_emptied_by(seen))
                )
        answered.append(
            ScenarioRun(
                name=scenario.name,
                taken=scenario.taken,
                results=tuple(
                    LineResult(
                        position=line.position,
                        outcome=outcomes[line.position],
                        place=places[line.position],
                    )
                    for line in lines
                ),
                added=tuple(added),
                dropped=tuple(dropped),
                open_spots=capacity - len(filling),
                empty_chains=tuple(empty),
            )
        )
    return tuple(answered)


def compare_pending(
    lines: Sequence[ClaimLine], pending: Sequence[PendingClaim]
) -> PendingComparison:
    """How the claims already filed stand against the compiled list.

    `pending` comes in the order its claims will be tried, and a claim matches
    a line adding and dropping the same players, one claim to a line. `same`
    is every line matched in order, `reordered` every line matched in another
    order, `none` nothing pending and `different` anything else. The lines
    left over are `to_file`, and the claims left over `to_cancel`.
    """
    unmatched = list(pending)
    matched: list[PendingClaim] = []
    to_file: list[ClaimLine] = []
    for line in lines:
        claim = next(
            (
                claim
                for claim in unmatched
                if (claim.add, claim.drop) == (line.add, line.drop)
            ),
            None,
        )
        if claim is None:
            to_file.append(line)
            continue
        unmatched.remove(claim)
        matched.append(claim)
    state: PendingState
    if not pending:
        state = "none"
    elif to_file or unmatched:
        state = "different"
    elif matched == list(pending):
        state = "same"
    else:
        state = "reordered"
    return PendingComparison(
        state=state,
        to_file=tuple(to_file),
        to_cancel=tuple(unmatched),
        order=()
        if state == "different"
        else tuple(claim.transaction_id for claim in matched),
    )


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
    instead and spends none of `drops`. Past the drops, a claim needs a free place. A
    need split by the order keeps its drop, so its later targets stay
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
    chains: list[Chain] = []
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
            chains.append(
                Chain(
                    name=unit.name,
                    targets=(unit.target,),
                    drops=tuple(drops[: ahead + 1]),
                )
            )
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
        if not rest or not 1 <= count <= len(rest):
            raise ValueError(
                f"the order asks need '{unit.name}' for more targets than it has"
            )
        taken[unit.name] = taken.get(unit.name, 0) + count
        drop = drop_of[unit.name]
        chains.append(
            Chain(
                name=unit.name,
                targets=rest[:count],
                drops=() if drop is None else (drop,),
            )
        )
    lines = list(compile_claims(chains)) if chains else []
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
