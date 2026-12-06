"""ESPN's line for the quarterback it promotes once it rules out a club's
passer, rebuilt from the arithmetic of its projections. A quarterback ruling
moves the club's passer line and its touchdown total, so the replacement's
volume and rates are stand-ins fitted on ESPN's promotions, and everything else
is the club's own arithmetic."""

import statistics
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

from .position import Position
from .promoted_line import (
    ATTEMPTS,
    CARRIES,
    COMPLETIONS,
    FUMBLE_TDS,
    FUMBLE_TDS_PER_FUMBLE,
    FUMBLES,
    FUMBLES_LOST,
    GAMES,
    INTERCEPTIONS,
    LOST_PER_RUSHING_FUMBLE,
    PASSING_TDS,
    PASSING_TWO_POINT,
    PASSING_YARDS,
    RUSHING_FUMBLES,
    RUSHING_FUMBLES_LOST,
    RUSHING_TDS,
    RUSHING_TWO_POINT,
    RUSHING_YARDS,
    SACKS,
    TARGETS,
    TURNOVERS,
    TWO_POINT,
    ClubWeek,
    Listed,
    derive,
    designed_rushes,
)

DROPBACK_FUMBLES, DROPBACK_FUMBLES_LOST = 65, 69
LOST_PER_DROPBACK_FUMBLE = 0.48

LEAD_PASSER = 15.0
"""The attempts on a passer line with real volume."""

PLAYS_PER_TD = 0.4905945
"""The plays ESPN adds to a club's week for each touchdown more it projects
the club, this season's slope."""

YARDS_PER_CARRY_STEP = 0.012
"""How far ESPN moves a quarterback's yards per carry for each rushing yard
he gains in a game beyond his own rate."""

# The replacement's inputs no line shows before the ruling, chosen and fitted
# on ESPN's quarterback promotions from 2018 to 2026's week 12.
ATTEMPTS_FIT = (18.21283495137013, 0.45881157254482136)
"""His attempts: a + b × the starter's."""
CLUB_TDS_FIT = (0.5357811589302829, 0.28058769554706386)
"""The club's touchdowns: a × the league's mean + b × the club's with the
starter."""
YARDS_PER_ATTEMPT_FIT = 0.9534436814999143
"""× the league's."""
COMPLETION_FIT = (
    -0.004919662731623407,
    -0.02248597070209618,
    0.21582034943323883,
    0.44255775418863846,
)
"""Above the league's: (a with his own history, a without it, b per point the
starter is above it, c per point his own history was above its own league)."""
INTERCEPTIONS_FIT = (
    0.6414334282362536,
    1.234444932264342,
    0.029417196289286178,
    0.389799002596535,
)
"""Per attempt, × the league's: (a with his own history, a without it, b per
unit of the starter's rate over the league's, c per unit of his own history's
over its own league's)."""
SACK_RATE_FIT = 0.06870105436786345
"""Of his dropbacks."""
SCRAMBLES_FIT = (0.00582647676170419, 0.8494270771406677, 0.04055587866979632)
"""Per dropback: a + b × his own history's, or c without one."""
DESIGNED_SHARE_FIT = 0.06
"""Of the club's designed rushes."""
YARDS_PER_CARRY_FIT = (0.6892563904409112, 0.8259765754530628, 3.957574024958057)
"""a + b × his own history's, or c without one."""
RUSHING_TD_WEIGHT_FIT = (0.4514062788818404, 0.6195181936520108, 1.2585547335)
"""His rushing touchdowns per carry relative to his club's: a + b × his own
history's, or c without one."""
FUMBLES_PER_TOUCH_FIT = 0.0134157548286823
CARRIES_PER_ATTEMPT_FIT = 0.08821994806112163
RUSHING_TDS_PER_CARRY_FIT = 0.034506681123414096
"""His carries and rushing touchdowns where the club's lines do not solve for
the passer's scrambles."""
SURPRISE_FIT = 0.08471664898355992
"""How far ESPN moves a promoted quarterback's figure for the next week of the
absence per point his game beat his projection, touch for touch."""


@dataclass(frozen=True, slots=True)
class League:
    """A week's means over every club's lead passer."""

    yards_per_attempt: float
    completion_rate: float
    interceptions_per_attempt: float
    club_tds: float
    """Each club's touchdown total, averaged."""


@dataclass(frozen=True, slots=True)
class _Totals:
    attempts: float
    sacks: float
    passing_tds: float
    rushing_tds: float
    carries: float

    @property
    def tds(self) -> float:
        return self.passing_tds + self.rushing_tds

    @property
    def plays(self) -> float:
        return self.attempts + self.sacks + self.carries


def _totals(listed: Mapping[int, Listed], *, quarterbacks: bool = False) -> _Totals:
    """The club's week over every line that passes, or over its quarterbacks'
    alone, which is how the league and a replacement's history were counted
    when the stand-ins were fitted."""
    passers = [
        line.stats
        for line in listed.values()
        if (
            line.position is Position.QB
            if quarterbacks
            else line.stats.get(ATTEMPTS, 0.0) > 0
        )
    ]
    return _Totals(
        attempts=sum(stats.get(ATTEMPTS, 0.0) for stats in passers),
        sacks=sum(stats.get(SACKS, 0.0) for stats in passers),
        passing_tds=sum(stats.get(PASSING_TDS, 0.0) for stats in passers),
        rushing_tds=sum(line.stats.get(RUSHING_TDS, 0.0) for line in listed.values()),
        carries=sum(line.stats.get(CARRIES, 0.0) for line in listed.values()),
    )


def league(clubs: Iterable[Mapping[int, Listed]]) -> League | None:
    """The week's league from each club's lines, attempt-weighted, or nothing
    where no club has a lead passer."""
    attempts = completions = yards = interceptions = 0.0
    tds = []
    for listed in clubs:
        leads = [
            line.stats
            for line in listed.values()
            if line.position is Position.QB
            and line.stats.get(ATTEMPTS, 0.0) >= LEAD_PASSER
        ]
        if not leads:
            continue
        lead = max(leads, key=lambda stats: stats[ATTEMPTS])
        attempts += lead[ATTEMPTS]
        completions += lead.get(COMPLETIONS, 0.0)
        yards += lead.get(PASSING_YARDS, 0.0)
        interceptions += lead.get(INTERCEPTIONS, 0.0)
        tds.append(_totals(listed, quarterbacks=True).tds)
    if attempts <= 0:
        return None
    return League(
        yards_per_attempt=yards / attempts,
        completion_rate=completions / attempts,
        interceptions_per_attempt=interceptions / attempts,
        club_tds=statistics.fmean(tds),
    )


def _lead(listed: Mapping[int, Listed]) -> int | None:
    passers = {
        player: line.stats.get(ATTEMPTS, 0.0)
        for player, line in listed.items()
        if line.stats.get(ATTEMPTS, 0.0) > 0
    }
    return max(passers, key=lambda player: passers[player], default=None)


def _weight(stats: Mapping[int, float], totals: _Totals) -> float | None:
    """His rushing touchdowns per carry over his club's."""
    carries = stats.get(CARRIES, 0.0)
    if carries <= 0 or totals.carries <= 0 or totals.rushing_tds <= 0:
        return None
    return (stats.get(RUSHING_TDS, 0.0) / carries) / (
        totals.rushing_tds / totals.carries
    )


@dataclass(frozen=True, slots=True)
class History:
    """The replacement's own inputs as ESPN last projected him with real
    volume."""

    completion_rate: float
    """Above that week's league's."""
    interceptions: float | None
    """Per attempt, over that week's league's."""
    scrambles: float | None
    """Where that week's lines solve with him as his club's passer."""
    yards_per_carry: float | None
    rushing_td_weight: float | None


def history(
    player: int,
    *,
    club: Mapping[int, Listed],
    league: League,
    games: Sequence[tuple[float, float]] = (),
) -> History:
    """His history from a week ESPN projected him with real volume: `club` is
    every line of his club that week, his among them, `league` that week's,
    and `games` his carries and rushing yards in each game of this season from
    that one through his club's last in which ESPN had projected him carries
    and he had one, which step his yards per carry."""
    stats = club[player].stats
    attempts, carries = stats[ATTEMPTS], stats.get(CARRIES, 0.0)
    yards_per_carry = stats.get(RUSHING_YARDS, 0.0) / carries if carries > 0 else None
    if yards_per_carry is not None:
        for game_carries, game_yards in games:
            yards_per_carry += YARDS_PER_CARRY_STEP * (
                game_yards - yards_per_carry * game_carries
            )
    return History(
        completion_rate=stats.get(COMPLETIONS, 0.0) / attempts - league.completion_rate,
        interceptions=stats.get(INTERCEPTIONS, 0.0)
        / attempts
        / league.interceptions_per_attempt
        if league.interceptions_per_attempt > 0
        else None,
        scrambles=designed_rushes(club).scrambles if _lead(club) == player else None,
        yards_per_carry=yards_per_carry,
        rushing_td_weight=_weight(stats, _totals(club, quarterbacks=True)),
    )


@dataclass(frozen=True, slots=True)
class _State:
    """The club as one week's lines show it with the starter passing."""

    line: Mapping[int, float]
    attempts: float
    carries: float
    tds: float
    pass_share: float
    rushing_tds: float
    plays: float
    scrambles: float | None
    td_share: float
    """His part of the club's rushing touchdowns."""
    weight: float | None


def _state(
    listed: Mapping[int, Listed], starter: int, scrambles: float | None
) -> _State | None:
    if starter not in listed or listed[starter].stats.get(ATTEMPTS, 0.0) <= 0:
        return None
    line = listed[starter].stats
    totals = _totals(listed)
    return _State(
        line=line,
        attempts=line[ATTEMPTS],
        carries=line.get(CARRIES, 0.0),
        tds=totals.tds,
        pass_share=totals.passing_tds / totals.tds if totals.tds > 0 else 0.0,
        rushing_tds=totals.rushing_tds,
        plays=totals.plays,
        scrambles=scrambles,
        td_share=line.get(RUSHING_TDS, 0.0) / totals.rushing_tds
        if totals.rushing_tds > 0
        else 0.0,
        weight=_weight(line, totals),
    )


def _fitted_attempts(state: _State) -> float:
    return ATTEMPTS_FIT[0] + ATTEMPTS_FIT[1] * state.attempts


def _fitted_tds(state: _State, league: League) -> float:
    return CLUB_TDS_FIT[0] * league.club_tds + CLUB_TDS_FIT[1] * state.tds


def _own(fit: tuple[float, float, float], own: float | None) -> float:
    """a + b × his own history's, or c without one."""
    return fit[2] if own is None else fit[0] + fit[1] * own


def _pooled(fit: tuple[float, float, float, float], own: float | None) -> float:
    """The part of a league-relative form his own history sets: a + c × his
    history's, or b without one."""
    return fit[1] if own is None else fit[0] + fit[3] * own


def promoted_passer(
    *,
    starter: int,
    named: int,
    last: ClubWeek,
    coming: ClubWeek,
    league: League,
    history: History | None,
) -> dict[int, float] | None:
    """The coming week's line ESPN can be expected to give `named` once it
    rules out `starter`, the club's passer, from the club's lines for its last
    game and the coming week as ESPN shows them before the ruling, `league` as
    that last game's week showed it, and his own history where he has one.
    Nothing where the starter has no passer line in either week."""
    lead = _lead(last.listed)
    scrambles = designed_rushes(last.listed).scrambles if lead == starter else None
    then = _state(last.listed, starter, scrambles)
    now = _state(coming.listed, starter, scrambles)
    if then is None or now is None:
        return None
    # His volume and the club's touchdowns are fitted on the club's last game;
    # its change since is ESPN's own and passes through whole.
    attempts = _fitted_attempts(then) + now.attempts - then.attempts
    tds = _fitted_tds(then, league) + now.tds - then.tds

    starter_completion = now.line.get(COMPLETIONS, 0.0) / now.attempts
    completion_rate = (
        league.completion_rate
        + _pooled(COMPLETION_FIT, None if history is None else history.completion_rate)
        + COMPLETION_FIT[2] * (starter_completion - league.completion_rate)
    )
    starter_interceptions = now.line.get(INTERCEPTIONS, 0.0) / now.attempts
    interceptions_per_attempt = (
        _pooled(INTERCEPTIONS_FIT, None if history is None else history.interceptions)
        * league.interceptions_per_attempt
        + INTERCEPTIONS_FIT[2] * starter_interceptions
    )
    own_scrambles = _own(SCRAMBLES_FIT, None if history is None else history.scrambles)
    yards_per_carry = _own(
        YARDS_PER_CARRY_FIT, None if history is None else history.yards_per_carry
    )
    weight = _own(
        RUSHING_TD_WEIGHT_FIT, None if history is None else history.rushing_td_weight
    )

    sacks = SACK_RATE_FIT / (1.0 - SACK_RATE_FIT) * attempts
    dropbacks = attempts + sacks
    ratio = tds / now.tds if now.tds > 0 else 1.0
    # A club with no passing or no rushing touchdowns keeps that side's count.
    passing_ratio = ratio if now.pass_share > 0 else 1.0
    rushing_ratio = ratio if now.pass_share < 1 else 1.0
    if now.scrambles is not None:
        plays = now.plays + PLAYS_PER_TD * (tds - now.tds)
        carries = (
            DESIGNED_SHARE_FIT * (plays - dropbacks * (1.0 + own_scrambles))
            + own_scrambles * dropbacks
        )
    else:
        carries = CARRIES_PER_ATTEMPT_FIT * attempts
    if now.carries > 0 and now.td_share > 0 and now.weight:
        part = (carries / now.carries) * (weight / now.weight) * now.td_share
        rushing_tds = (
            now.rushing_tds * rushing_ratio * part / (1.0 - now.td_share + part)
        )
    else:
        rushing_tds = carries * RUSHING_TDS_PER_CARRY_FIT * rushing_ratio
    starter_rushing_tds = now.line.get(RUSHING_TDS, 0.0)

    rebuilt = {
        ATTEMPTS: attempts,
        COMPLETIONS: attempts * completion_rate,
        PASSING_YARDS: attempts * YARDS_PER_ATTEMPT_FIT * league.yards_per_attempt,
        INTERCEPTIONS: attempts * interceptions_per_attempt,
        SACKS: sacks,
        PASSING_TDS: now.line.get(PASSING_TDS, 0.0) * passing_ratio,
        CARRIES: carries,
        RUSHING_YARDS: carries * yards_per_carry,
        RUSHING_TDS: rushing_tds,
        PASSING_TWO_POINT: now.line.get(PASSING_TWO_POINT, 0.0) * ratio,
        RUSHING_TWO_POINT: now.line.get(RUSHING_TWO_POINT, 0.0)
        * rushing_tds
        / starter_rushing_tds
        if starter_rushing_tds > 0
        else 0.0,
        DROPBACK_FUMBLES: FUMBLES_PER_TOUCH_FIT * dropbacks,
        RUSHING_FUMBLES: FUMBLES_PER_TOUCH_FIT * carries,
    }
    rebuilt[DROPBACK_FUMBLES_LOST] = (
        LOST_PER_DROPBACK_FUMBLE * rebuilt[DROPBACK_FUMBLES]
    )
    rebuilt[RUSHING_FUMBLES_LOST] = LOST_PER_RUSHING_FUMBLE * rebuilt[RUSHING_FUMBLES]
    rebuilt[FUMBLES] = rebuilt[DROPBACK_FUMBLES] + rebuilt[RUSHING_FUMBLES]
    rebuilt[FUMBLES_LOST] = (
        rebuilt[DROPBACK_FUMBLES_LOST] + rebuilt[RUSHING_FUMBLES_LOST]
    )
    rebuilt[FUMBLE_TDS] = FUMBLE_TDS_PER_FUMBLE * rebuilt[FUMBLES]
    rebuilt[TURNOVERS] = rebuilt[FUMBLES_LOST] + rebuilt[INTERCEPTIONS]
    rebuilt[TWO_POINT] = rebuilt[PASSING_TWO_POINT] + rebuilt[RUSHING_TWO_POINT]
    if named in coming.listed and GAMES in coming.listed[named].stats:
        rebuilt[GAMES] = coming.listed[named].stats[GAMES]
    derive(rebuilt)
    return rebuilt


TOUCHES = ((ATTEMPTS, range(23)), (CARRIES, range(23, 41)), (TARGETS, range(41, 62)))
"""Each kind of touch and the ESPN stats it scores through: passing, rushing
and receiving."""


def later_figure(
    *,
    projected: Mapping[int, float],
    result: Mapping[int, float],
    points: Callable[[Mapping[int, float]], float],
) -> float:
    """The figure ESPN can be expected to give a quarterback it promoted for
    the club's last game, for the next week of the absence: his figure for
    that game, moved by how far his game beat it touch for touch, his points
    less what his projection's points per pass attempt, carry and target give
    the touches he had."""
    expected = 0.0
    for volume, stats in TOUCHES:
        planned = projected.get(volume, 0.0)
        if planned > 0:
            part = points(
                {stat: projected[stat] for stat in stats if stat in projected}
            )
            expected += result.get(volume, 0.0) * part / planned
    return points(projected) + SURPRISE_FIT * (points(result) - expected)
