"""Which trades are worth pricing exactly, out of the thousands a league allows.

Two rosters of sixteen offer more exchanges than anything can evaluate, so the
search is bounded at every step: the assets each side would part with, the
packages built from them, and the packages that come back. Every bound that
bites is counted, because a search that quietly dropped the answer reads
exactly like one that found nothing.
"""

from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import combinations

from .locks import LockState, PlayerGame, player_locks
from .optimizer import LineupCandidate, optimize_current_lineup
from .position import Position, positions_over
from .scarcity import NEAR_MISS, CoveragePlayer, team_coverage
from .trade import Horizon, calculate_roster_surplus, landing_games, price_exchange

SHAPES = ((1, 1), (2, 1), (1, 2), (2, 2))
"""Assets the owner sends against assets it receives."""


@dataclass(frozen=True, slots=True)
class SearchSide:
    """One team the search considers, and what it is screened on."""

    team_id: int
    players: tuple[LineupCandidate, ...]
    """Its roster as a lineup decision finds it, injured reserve out."""

    coverage: tuple[CoveragePlayer, ...]
    """The same roster as the weeks ahead find it. A player absent here is
    never offered, carrying no position the grid counts him at."""

    games: Mapping[int, PlayerGame | None]
    """The game each player's trade lock is read from, one entry per player on
    the roster. A trade locks separately from a roster move and from a lineup
    change, so this carries the platform's trade flag rather than either of the
    others."""


@dataclass(frozen=True, slots=True)
class SearchBounds:
    assets: int = 8
    """Assets one side offers a counterparty."""

    packages: int = 5
    """Packages one counterparty contributes to the answer."""

    reviews: int = 10
    """Packages one search returns."""

    priced: int = 32
    """Packages of one shape a counterparty may have priced exactly. Wide
    enough to price every package an ordinary league screens through, so it
    binds only where a roster is thin at every position at once and the shapes
    run to thousands."""


WORKING_BOUNDS = SearchBounds()
"""What the search runs under until measurement settles them."""


@dataclass(frozen=True, slots=True)
class PackageSide:
    """One side of a package the search kept, priced on the roster it leaves."""

    team_id: int
    sends: tuple[int, ...]
    gain: float
    """What the package is worth to this side: the best lineup the resulting
    roster could be set to, against the best one this side can set now, over
    the period in play alone."""

    drops_required: int
    """Players this side has to drop to fit what arrives, and zero where it has
    the places and no position the package leaves over the league's limit.
    Nothing here prices the drop: which player goes is a decision of its own,
    and the exact evaluation prices the package with him named."""

    drops_at: tuple[Position, ...]
    """Positions some of those drops have to come from, one for each player a
    position would hold over its limit: only a drop there clears it."""

    exposure: int
    """How far this roster sits from having somebody spare at every position
    the lineup demands a start at, added over the weeks ahead. Zero is a team
    that could lose any one player and still field a legal lineup."""

    exposure_after: int
    """The same reading once the package lands, counting what arrives and what
    leaves but not a drop made to fit them, so it is the whole reading only
    where `drops_required` is zero."""


@dataclass(frozen=True, slots=True)
class TradePackage:
    owner: PackageSide
    counterparty: PackageSide


@dataclass(frozen=True, slots=True)
class Counterparty:
    """One team the search looked at, and what looking at it produced."""

    team_id: int
    thin: tuple[Position, ...]
    """Where the survey finds this team vulnerable: positions the lineup
    demands a dedicated start at and it is one deep at or short in, in some
    week ahead."""

    offered: tuple[int, ...]
    """The owner's shortlist for this team, best first."""

    wanted: tuple[int, ...]
    """Its own shortlist, read the same way."""

    locked_out: int
    """Its players no package carries: ESPN has locked their trade, or their
    game kicks off before a trade accepted now would clear the league's review,
    so a package carrying them gains nothing in the period priced here."""


@dataclass(frozen=True, slots=True)
class SearchTally:
    """What the search built and refused on the way to its answer."""

    generated: int
    refused_by_owner: int
    refused_by_counterparty: int
    """Asked of the counterparty first, so a package neither side gains from
    is counted here."""

    dominated: int
    """Beaten by another package of its shape for both sides, or by a smaller
    one that does as much for the owner."""


@dataclass(frozen=True, slots=True)
class PackageSearch:
    packages: tuple[TradePackage, ...]
    counterparties: tuple[Counterparty, ...]
    owner_thin: tuple[Position, ...]
    """Where the owner is vulnerable, read the way each counterparty's `thin`
    is."""

    locked_out: int
    """The owner's own players no package could carry, read the way each
    counterparty's is."""

    truncated: int
    """Packages the bounds left out, whether unsolved or cut from a full
    answer."""

    tally: SearchTally


def enumerate_trade_packages(
    owner: SearchSide,
    counterparties: Sequence[SearchSide],
    *,
    arrivals: Sequence[LineupCandidate],
    horizon: Horizon,
    starting_slots: Mapping[int, int],
    capacity: int,
    position_limits: Mapping[Position, int],
    review: timedelta,
    now: datetime,
    bounds: SearchBounds = WORKING_BOUNDS,
) -> PackageSearch:
    """Shortlist the packages worth pricing exactly, and disclose what was cut.

    `arrivals` carries every player a package could move, on the bench, where
    each starts from before the roster receiving him seats him, and
    `horizon.arriving` the same players as the weeks ahead find them.
    `capacity` is how many places a roster carries, `position_limits` the most
    of each position a roster may hold, a position it leaves out having none,
    and `review` how long the league reviews an accepted trade.

    Each side offers only players at a position the other is thin at, which is
    the survey's reading of where a roster is vulnerable rather than a guess
    about what a manager wants. An empty answer is an ordinary result: a league
    where nobody is short of anything the owner can spare holds no trade, and
    reporting one there would be inventing it.
    """
    if not counterparties:
        raise ValueError("a search with no counterparty has nowhere to trade")
    sides = (owner, *counterparties)
    named = [side.team_id for side in sides]
    if len(set(named)) != len(named):
        raise ValueError(f"a team is named twice among the search's sides: {named}")
    arriving = {player.player_id: player for player in arrivals}
    covering = {player.player_id: player for player in horizon.arriving}
    for side in sides:
        short = sorted(
            ({player.player_id for player in side.players} - arriving.keys())
            | ({player.player_id for player in side.coverage} - covering.keys())
        )
        if short:
            raise ValueError(
                f"the search supplies no figures for players team "
                f"{side.team_id} could send: {short}"
            )

    reads = {
        side.team_id: _read(
            side,
            horizon=horizon,
            starting_slots=starting_slots,
            capacity=capacity,
            review=review,
            now=now,
        )
        for side in sides
    }
    mine = reads[owner.team_id]

    def shortlist(giver: _Read, taker: _Read) -> tuple[_Asset, ...]:
        return _shortlist(
            giver,
            taker,
            arriving=arriving,
            covering=covering,
            horizon=horizon,
            starting_slots=starting_slots,
            now=now,
            limit=bounds.assets,
        )

    rows: list[Counterparty] = []
    screened: list[TradePackage] = []
    generated = truncated = refused_owner = refused_counterparty = dominated = 0
    for side in counterparties:
        theirs = reads[side.team_id]
        offered = shortlist(mine, theirs)
        wanted = shortlist(theirs, mine)

        drafted: dict[tuple[int, int], list[_Draft]] = {shape: [] for shape in SHAPES}
        for sends, receives in _combinations(offered, wanted):
            generated += 1
            # The counterparty refuses far more often than the owner, so it is
            # asked first.
            yours = _screen(
                theirs,
                out=receives,
                into=sends,
                horizon=horizon,
                limits=position_limits,
            )
            if yours is None:
                refused_counterparty += 1
                continue
            ours = _screen(
                mine, out=sends, into=receives, horizon=horizon, limits=position_limits
            )
            if ours is None:
                refused_owner += 1
                continue
            drafted[len(sends), len(receives)].append(
                _Draft(out=sends, into=receives, owner=ours, counterparty=yours)
            )

        built: list[TradePackage] = []
        for drafts in drafted.values():
            ordered = sorted(drafts, key=_promise)
            truncated += max(len(ordered) - bounds.priced, 0)
            priced = []
            for draft in ordered[: bounds.priced]:
                priced_yours = _exact(
                    theirs,
                    draft.counterparty,
                    out=draft.into,
                    into=draft.out,
                    starting_slots=starting_slots,
                    now=now,
                )
                if priced_yours is None:
                    refused_counterparty += 1
                    continue
                priced_ours = _exact(
                    mine,
                    draft.owner,
                    out=draft.out,
                    into=draft.into,
                    starting_slots=starting_slots,
                    now=now,
                )
                if priced_ours is None:
                    refused_owner += 1
                    continue
                priced.append(
                    TradePackage(owner=priced_ours, counterparty=priced_yours)
                )
            frontier = _nondominated(priced)
            dominated += len(priced) - len(frontier)
            built.extend(frontier)
        pool = [
            package
            for package in built
            if not any(_outclassed(package, other) for other in built)
        ]
        dominated += len(built) - len(pool)
        chosen = _spread(pool, bounds.packages)
        truncated += len(pool) - len(chosen)
        screened.extend(chosen)
        rows.append(
            Counterparty(
                team_id=side.team_id,
                thin=theirs.thin,
                offered=tuple(asset.player_id for asset in offered),
                wanted=tuple(asset.player_id for asset in wanted),
                locked_out=len(theirs.side.players) - len(theirs.movable),
            )
        )

    packages = tuple(sorted(screened, key=_ranking)[: bounds.reviews])
    return PackageSearch(
        packages=packages,
        counterparties=tuple(rows),
        owner_thin=mine.thin,
        locked_out=len(mine.side.players) - len(mine.movable),
        truncated=truncated + len(screened) - len(packages),
        tally=SearchTally(generated, refused_owner, refused_counterparty, dominated),
    )


@dataclass(frozen=True, slots=True)
class _Asset:
    """One player a package could carry, priced on both rosters at once."""

    player_id: int
    cost: float
    """What the side holding him loses by parting with him."""

    value: float
    """What he is worth to the side receiving him, arriving alone."""

    cells: frozenset[tuple[Position, int]]
    """Positions and weeks he could be started in there, which is the depth he
    arrives with."""

    position: Position

    arrival: LineupCandidate
    """Him on the bench, where he starts from before the roster receiving him
    seats him."""


@dataclass(frozen=True, slots=True)
class _Read:
    """One roster, solved once for everything the screen asks of it."""

    side: SearchSide
    points: float
    cost: Mapping[int, float]
    position: Mapping[int, Position]
    cells: Mapping[int, frozenset[tuple[Position, int]]]
    counts: Mapping[tuple[Position, int], int]
    thin: tuple[Position, ...]
    exposure: int
    movable: frozenset[int]
    open_spots: int


def _read(
    side: SearchSide,
    *,
    horizon: Horizon,
    starting_slots: Mapping[int, int],
    capacity: int,
    review: timedelta,
    now: datetime,
) -> _Read:
    if len(side.players) < 2:
        raise ValueError(
            f"team {side.team_id} fields {len(side.players)} players, which "
            "prices nobody against a lineup; name the counterparties without it"
        )
    held = {player.player_id for player in side.players}
    if held != side.games.keys():
        raise ValueError(
            f"team {side.team_id} carries a trade lock for a different set of "
            "players than the roster it brought"
        )
    surplus = calculate_roster_surplus(
        side.players, starting_slots=starting_slots, now=now
    )
    grid = team_coverage(
        side.coverage,
        team_id=side.team_id,
        starting_slots=starting_slots,
        required=horizon.required,
        periods=horizon.periods,
        current_period=horizon.current_period,
        now=now,
    )
    counts = {
        (cell.position, cell.scoring_period): cell.startable
        for cell in grid
        if cell.position in horizon.required
    }
    cells: dict[int, set[tuple[Position, int]]] = {}
    for cell in grid:
        if cell.position not in horizon.required:
            continue
        for player_id in cell.players:
            cells.setdefault(player_id, set()).add((cell.position, cell.scoring_period))
    locks = player_locks(landing_games(side.games, review=review), now=now)
    return _Read(
        side=side,
        points=surplus.lineup.total_points,
        cost={player.player_id: player.cost for player in surplus.players},
        position={player.player_id: player.position for player in side.coverage},
        cells={player_id: frozenset(found) for player_id, found in cells.items()},
        counts=counts,
        thin=tuple(
            sorted(
                {
                    cell.position
                    for cell in grid
                    if cell.position in horizon.required and cell.coverage <= NEAR_MISS
                },
                key=lambda position: position.value,
            )
        ),
        exposure=_exposure(counts, horizon),
        movable=frozenset(
            player_id
            for player_id in held
            if locks[player_id].state is not LockState.LOCKED
        ),
        open_spots=capacity - len(side.players),
    )


def _exposure(counts: Mapping[tuple[Position, int], int], horizon: Horizon) -> int:
    """How far this roster sits from having somebody spare everywhere.

    Only a position the lineup demands a dedicated start at is counted. A
    position filled from a seat several of them reach is covered by whichever
    of them has somebody spare, so a shortage there is already counted at the
    position that ran out.
    """
    return sum(
        max(0, NEAR_MISS - (counts.get((position, period), 0) - demanded))
        for position, demanded in horizon.required.items()
        for period in horizon.periods
    )


def _shortlist(
    giver: _Read,
    taker: _Read,
    *,
    arriving: Mapping[int, LineupCandidate],
    covering: Mapping[int, CoveragePlayer],
    horizon: Horizon,
    starting_slots: Mapping[int, int],
    now: datetime,
    limit: int,
) -> tuple[_Asset, ...]:
    """What this side could send that the other is thin at, best first.

    Ordered by what an asset would be worth where it is going against what it
    costs where it is now, which is the whole of the structural edge: a player
    filling no seat on one roster and an empty one on the other. Whether this
    side has him to spare is that same difference and is not asked separately,
    since a roster deep enough to be counted spare is rarer than one with a
    player its lineup does not miss.
    """
    wanted = frozenset(taker.thin)
    assets = []
    for player in giver.side.players:
        player_id = player.player_id
        if (
            player_id not in giver.movable
            or giver.position.get(player_id) not in wanted
        ):
            continue
        assets.append(
            _Asset(
                player_id=player_id,
                cost=giver.cost[player_id],
                value=_value(
                    taker, arriving[player_id], starting_slots=starting_slots, now=now
                ),
                cells=_arriving_cells(
                    covering[player_id],
                    taker,
                    horizon=horizon,
                    starting_slots=starting_slots,
                    now=now,
                ),
                position=giver.position[player_id],
                arrival=arriving[player_id],
            )
        )
    assets.sort(key=lambda asset: (asset.cost - asset.value, asset.player_id))
    return tuple(assets[:limit])


def _value(
    taker: _Read,
    arrival: LineupCandidate,
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
) -> float:
    """What one arriving player is worth to the lineup receiving him."""
    lineup = optimize_current_lineup(
        [*taker.side.players, arrival], starting_slots=starting_slots, now=now
    )
    return lineup.total_points - taker.points


def _arriving_cells(
    player: CoveragePlayer,
    taker: _Read,
    *,
    horizon: Horizon,
    starting_slots: Mapping[int, int],
    now: datetime,
) -> frozenset[tuple[Position, int]]:
    """Which cells of the receiving grid he would fill.

    He is read as the caller supplied him, on the bench whatever seat he holds
    now. A bench seat is not one a lock leaves him covered in, so a
    player already locked into this week's lineup brings nothing to it.
    """
    return frozenset(
        (cell.position, cell.scoring_period)
        for cell in team_coverage(
            [player],
            team_id=taker.side.team_id,
            starting_slots=starting_slots,
            required=horizon.required,
            periods=horizon.periods,
            current_period=horizon.current_period,
            now=now,
        )
        if cell.players and cell.position in horizon.required
    )


def _combinations(
    offered: Sequence[_Asset], wanted: Sequence[_Asset]
) -> Iterator[tuple[tuple[_Asset, ...], tuple[_Asset, ...]]]:
    """Every package the allowed shapes make of two shortlists."""
    for out, back in SHAPES:
        for sends in combinations(offered, out):
            for receives in combinations(wanted, back):
                yield sends, receives


@dataclass(frozen=True, slots=True)
class _Half:
    """One side of a package as the cheap reading leaves it."""

    ceiling: float
    """The most the package could be worth to this side, which is what the
    arrivals are worth to it one at a time. Nothing it gives up is counted, so
    the figure is an upper bound rather than a guess: a package worth having is
    never ordered below one that is not."""

    drops_required: int
    drops_at: tuple[Position, ...]
    exposure_after: int
    deeper: bool


@dataclass(frozen=True, slots=True)
class _Draft:
    out: tuple[_Asset, ...]
    into: tuple[_Asset, ...]
    owner: _Half
    counterparty: _Half


def _screen(
    read: _Read,
    *,
    out: Sequence[_Asset],
    into: Sequence[_Asset],
    horizon: Horizon,
    limits: Mapping[Position, int],
) -> _Half | None:
    """Read this side of the package without solving a lineup for it.

    A side gains in points or in depth. Depth counts only where it has the
    places for what arrives: a roster that must drop somebody to fit the
    package ends the trade holding what it held before, and which player goes
    is not read here, so the grid's reading is one the package cannot promise.

    The arrivals bound the points. Together they are worth no more than they
    are worth one at a time, so a side no arrival helps on its own gains
    nothing however the lineup falls out, and most of a league's exchanges are
    refused here rather than solved.
    """
    counts = dict(read.counts)
    for asset in out:
        for cell in read.cells.get(asset.player_id, ()):
            counts[cell] -= 1
    for asset in into:
        for cell in asset.cells:
            counts[cell] = counts.get(cell, 0) + 1
    after = _exposure(counts, horizon)
    arriving = sum(asset.value for asset in into)
    held = Counter(read.position.values())
    for asset in out:
        held[asset.position] -= 1
    for asset in into:
        held[asset.position] += 1
    # A drop at a position over its limit also frees a place, so the drops a
    # package needs are the larger of the two shortfalls rather than their sum.
    drops_at = tuple(
        excess.position
        for excess in positions_over(held, limits)
        for _ in range(excess.held - excess.limit)
    )
    drops = max(0, len(into) - len(out) - read.open_spots, len(drops_at))
    deeper = not drops and after < read.exposure
    if not deeper and arriving <= 0:
        return None
    return _Half(
        ceiling=arriving,
        drops_required=drops,
        drops_at=drops_at,
        exposure_after=after,
        deeper=deeper,
    )


def _exact(
    read: _Read,
    half: _Half,
    *,
    out: Sequence[_Asset],
    into: Sequence[_Asset],
    starting_slots: Mapping[int, int],
    now: datetime,
) -> PackageSide | None:
    """Price this side on the roster the package would leave it, and drop it
    where that roster is worth no more than the one it has and leaves it no
    deeper."""
    departing = {asset.player_id for asset in out}
    _, gain = price_exchange(
        read.side.players,
        read.points,
        gone=departing,
        arriving=[asset.arrival for asset in into],
        starting_slots=starting_slots,
        now=now,
    )
    if gain <= 0 and not half.deeper:
        return None
    return PackageSide(
        team_id=read.side.team_id,
        sends=tuple(sorted(departing)),
        gain=gain,
        drops_required=half.drops_required,
        drops_at=half.drops_at,
        exposure=read.exposure,
        exposure_after=half.exposure_after,
    )


def _promise(draft: _Draft) -> tuple[float, float, tuple[int, ...], tuple[int, ...]]:
    """Which packages of one shape are worth solving first.

    Best possible case first, so the ones left unsolved are the ones that
    could not have beaten what was solved before them.
    """
    return (
        -draft.owner.ceiling,
        -draft.counterparty.ceiling,
        tuple(asset.player_id for asset in draft.out),
        tuple(asset.player_id for asset in draft.into),
    )


def _nondominated(packages: Sequence[TradePackage]) -> list[TradePackage]:
    """Keep only the packages no other one beats outright.

    Read within one shape, because moving more players is a cost of its own
    that no figure here carries: it takes two players off a roster instead of
    one, and the counterparty has more to object to.
    """
    return [
        package
        for package in packages
        if not any(
            _as_good(other, package) and not _as_good(package, other)
            for other in packages
        )
    ]


def _spread(packages: Sequence[TradePackage], limit: int) -> list[TradePackage]:
    """Fill the answer from every shape before spending it on one.

    A larger package usually reads better, having more to gain from, so an
    answer taken in rank order is one shape however the league is built. Each
    shape puts its best forward first, smallest first, and the rest of the room
    goes in rank order.
    """
    ordered = sorted(packages, key=_ranking)
    leading: dict[tuple[int, int], TradePackage] = {}
    for package in ordered:
        leading.setdefault(_shape(package), package)
    considered = sorted(
        leading.values(), key=lambda package: (_assets(package), _ranking(package))
    )
    considered += [
        package for package in ordered if leading[_shape(package)] is not package
    ]
    return considered[:limit]


def _outclassed(package: TradePackage, other: TradePackage) -> bool:
    """Whether a smaller package leaves the owner at least as well off, in
    points and in depth, asking neither side for more drops at a limited
    position.

    The counterparty gains from the smaller one already or it would not have
    been kept, so a larger one that does nothing more for the owner only gives
    something away.
    """
    return (
        _assets(other) < _assets(package)
        and other.owner.gain >= package.owner.gain
        and other.owner.exposure_after <= package.owner.exposure_after
        and len(other.owner.drops_at) <= len(package.owner.drops_at)
        and len(other.counterparty.drops_at) <= len(package.counterparty.drops_at)
    )


def _as_good(one: TradePackage, other: TradePackage) -> bool:
    """Whether `one` leaves both sides at least as well off as `other`, in
    points and in depth, since a side gains in either, and asks neither for
    more drops at a limited position."""
    return (
        one.owner.gain >= other.owner.gain
        and one.counterparty.gain >= other.counterparty.gain
        and one.owner.exposure_after <= other.owner.exposure_after
        and one.counterparty.exposure_after <= other.counterparty.exposure_after
        and len(one.owner.drops_at) <= len(other.owner.drops_at)
        and len(one.counterparty.drops_at) <= len(other.counterparty.drops_at)
    )


def _shape(package: TradePackage) -> tuple[int, int]:
    return len(package.owner.sends), len(package.counterparty.sends)


def _assets(package: TradePackage) -> int:
    return len(package.owner.sends) + len(package.counterparty.sends)


def _ranking(
    package: TradePackage,
) -> tuple[float, float, int, int, tuple[int, ...], tuple[int, ...]]:
    """Owner improvement first, and the more mutual of two equal ones next."""
    return (
        -package.owner.gain,
        -package.counterparty.gain,
        _assets(package),
        package.counterparty.team_id,
        package.owner.sends,
        package.counterparty.sends,
    )
