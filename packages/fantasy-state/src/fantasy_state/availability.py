"""Typed availability records, and which source governs one game.

A verdict here settles real-game participation and nothing else: slot
eligibility, roster state, locks, transactions and injured-reserve behaviour
are read from ESPN's own records.

The enums are plain `Enum` because a `StrEnum` member equals any string of the
same value, which would make one source's `out` or `unknown` equal another's.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Protocol

from espn_fantasy import Player


class AvailabilityAuthority(Enum):
    """What kind of source a fact came from, ordered by what it can settle.

    The value is the ranking, so a new member goes where its authority sits.
    """

    ESPN_FANTASY = 1
    OFFICIAL_WEEKLY = 2
    OFFICIAL_GAME_DAY = 3


@dataclass(frozen=True, slots=True)
class SourceAttribution:
    """Who said it, with what standing, and when.

    `effective_at` is when the source says the fact took effect, `observed_at`
    when this project read it.
    """

    provider: str
    authority: AvailabilityAuthority
    observed_at: datetime
    effective_at: datetime | None = None

    @property
    def when(self) -> datetime:
        """The moment this fact supersedes an earlier one from the same source."""
        return self.effective_at or self.observed_at


class Participation(Enum):
    """What a fact says about a player taking the field in one game.

    `ELIGIBLE` is permitted to play, not healthy, not certain to play, and not
    a claim about snaps or workload. The value orders them by caution: where
    two facts of equal authority disagree, the more cautious governs.
    """

    ELIGIBLE = 1
    IN_DOUBT = 2
    UNKNOWN = 3
    EXCLUDED = 4


@dataclass(frozen=True, slots=True)
class GameScope:
    """The one game a participation question is about."""

    season: int
    week: int
    game_id: int


class AvailabilityFact(Protocol):
    """A record that carries its source and can say what it means for a game."""

    @property
    def source(self) -> SourceAttribution:
        """A plain attribute here would leave every frozen record failing to match."""
        ...

    def game_statement(self, scope: GameScope) -> Participation | None:
        """What this fact says about that game, or nothing where it is silent."""
        ...


class PracticeParticipation(Enum):
    """How much of a practice a player took part in.

    It describes practice. It is not a game designation and never becomes one.
    """

    FULL = "full"
    LIMITED = "limited"
    DID_NOT_PARTICIPATE = "did_not_participate"
    UNKNOWN = "unknown"


class GameDesignation(Enum):
    """A club's game designation on an official weekly injury report.

    `NONE` is a report carrying the player with no designation; `UNKNOWN` is a
    designation never established.
    """

    QUESTIONABLE = "questionable"
    DOUBTFUL = "doubtful"
    OUT = "out"
    NONE = "none"
    UNKNOWN = "unknown"


_DESIGNATION_STATEMENT: Mapping[GameDesignation, Participation] = {
    GameDesignation.OUT: Participation.EXCLUDED,
    GameDesignation.DOUBTFUL: Participation.IN_DOUBT,
    GameDesignation.QUESTIONABLE: Participation.IN_DOUBT,
}
"""`NONE` and `UNKNOWN` are absent because neither says a player will play."""


@dataclass(frozen=True, slots=True)
class WeeklyInjuryReport:
    """One player's row on an official weekly injury report.

    The report carries the provider's own key but no ESPN one, so
    `espn_player_id` is absent until the row is joined on team, name and
    position.
    """

    season: int
    week: int
    team: str
    player_name: str
    participation: PracticeParticipation
    designation: GameDesignation
    source: SourceAttribution
    espn_player_id: int | None = None
    position: str | None = None
    injury: str | None = None
    """The reason column, which carries a non-injury or personal absence in the
    same field as a body part."""
    source_key: str | None = None
    """The provider's own key for the player, which stays the same across the
    republications of a report that is replaced rather than amended."""

    def game_statement(self, scope: GameScope) -> Participation | None:
        if (self.season, self.week) != (scope.season, scope.week):
            return None
        return _DESIGNATION_STATEMENT.get(self.designation)


class InactiveListStatus(Enum):
    """A player's standing on a club's game-day inactive publication.

    `UNKNOWN` is a row whose status did not read. A player merely absent from
    the publication produces no row at all, which is not an `ACTIVE` either.
    """

    INACTIVE = "inactive"
    ACTIVE = "active"
    UNKNOWN = "unknown"


_INACTIVE_STATEMENT: Mapping[InactiveListStatus, Participation] = {
    InactiveListStatus.INACTIVE: Participation.EXCLUDED,
    InactiveListStatus.ACTIVE: Participation.ELIGIBLE,
    InactiveListStatus.UNKNOWN: Participation.UNKNOWN,
}


@dataclass(frozen=True, slots=True)
class InactiveListRow:
    """One row of a game-day inactive publication.

    Rows are kept for players outside the ESPN fantasy universe, so
    `espn_player_id` is often absent.
    """

    season: int
    week: int
    game_id: int
    team: str
    player_name: str
    status: InactiveListStatus
    source: SourceAttribution
    espn_player_id: int | None = None
    position: str | None = None

    def game_statement(self, scope: GameScope) -> Participation | None:
        if (self.season, self.week, self.game_id) != (
            scope.season,
            scope.week,
            scope.game_id,
        ):
            return None
        return _INACTIVE_STATEMENT[self.status]


class EspnPlayerStatus(Enum):
    """ESPN's designation, which ESPN applies and a manager cannot set.

    `NOT_PUBLISHED` is the field ESPN omits, which is not only the defences.
    `UNKNOWN` is a token this project does not recognize.
    """

    ACTIVE = "active"
    QUESTIONABLE = "questionable"
    DOUBTFUL = "doubtful"
    DAY_TO_DAY = "day_to_day"
    OUT = "out"
    INJURY_RESERVE = "injury_reserve"
    SUSPENSION = "suspension"
    NOT_PUBLISHED = "not_published"
    UNKNOWN = "unknown"


_ESPN_TOKENS: Mapping[str, EspnPlayerStatus] = {
    "ACTIVE": EspnPlayerStatus.ACTIVE,
    "QUESTIONABLE": EspnPlayerStatus.QUESTIONABLE,
    "DOUBTFUL": EspnPlayerStatus.DOUBTFUL,
    "DAY_TO_DAY": EspnPlayerStatus.DAY_TO_DAY,
    "OUT": EspnPlayerStatus.OUT,
    "INJURY_RESERVE": EspnPlayerStatus.INJURY_RESERVE,
    "SUSPENSION": EspnPlayerStatus.SUSPENSION,
}

_ESPN_STATEMENT: Mapping[EspnPlayerStatus, Participation] = {
    EspnPlayerStatus.ACTIVE: Participation.ELIGIBLE,
    EspnPlayerStatus.QUESTIONABLE: Participation.IN_DOUBT,
    EspnPlayerStatus.DOUBTFUL: Participation.IN_DOUBT,
    EspnPlayerStatus.DAY_TO_DAY: Participation.IN_DOUBT,
    EspnPlayerStatus.OUT: Participation.EXCLUDED,
    EspnPlayerStatus.INJURY_RESERVE: Participation.EXCLUDED,
    EspnPlayerStatus.SUSPENSION: Participation.EXCLUDED,
}
"""`DAY_TO_DAY` is a health note rather than a club's designation.
`NOT_PUBLISHED` and `UNKNOWN` are absent: a designation ESPN never gave says
nothing about the game."""


def espn_participation(status: EspnPlayerStatus) -> Participation | None:
    """What one ESPN designation says about playing, or nothing where it is
    silent."""
    return _ESPN_STATEMENT.get(status)


@dataclass(frozen=True, slots=True)
class EspnAvailability:
    """ESPN's designation for one player."""

    player_id: int
    status: EspnPlayerStatus
    source: SourceAttribution
    token: str | None = None
    """ESPN's own string, kept so a token nothing recognizes is visible rather
    than only unknown."""

    def game_statement(self, scope: GameScope) -> Participation | None:
        """ESPN's designation is current standing and carries no game of its own."""
        return espn_participation(self.status)


def espn_status(token: str | None) -> EspnPlayerStatus:
    """What ESPN's `injuryStatus` token says, `None` being the field absent."""
    if token is None:
        return EspnPlayerStatus.NOT_PUBLISHED
    return _ESPN_TOKENS.get(token, EspnPlayerStatus.UNKNOWN)


def espn_availability(player: Player, *, observed_at: datetime) -> EspnAvailability:
    """ESPN's designation for a player a read returned.

    ESPN's `injured` and `active` flags are not read: `active` is true for out,
    injured-reserve and suspended rows alike, and `injured` misses suspensions.
    """
    token = player.injury_status
    return EspnAvailability(
        player_id=player.player_id,
        status=espn_status(token),
        source=SourceAttribution(
            provider="espn-fantasy",
            authority=AvailabilityAuthority.ESPN_FANTASY,
            observed_at=observed_at,
        ),
        token=token,
    )


@dataclass(frozen=True, slots=True)
class ParticipationVerdict:
    participation: Participation
    governing: AvailabilityFact | None
    """Nothing where no fact spoke to the game, which is what leaves the verdict
    unknown."""


def resolve_game_participation(
    facts: Iterable[AvailabilityFact], scope: GameScope
) -> ParticipationVerdict:
    """Which source governs whether one player plays in one game.

    The facts are all one player's; nothing here checks whose they are.

    A hard exclusion controls whatever published it, so an exclusion is never
    undone by a source that only forecasts the game. Otherwise authority
    decides and time does not; time separates only facts of one authority from
    one provider, where the later supersedes the earlier.
    """
    latest: dict[
        tuple[str, AvailabilityAuthority], tuple[AvailabilityFact, Participation]
    ] = {}
    for fact in facts:
        statement = fact.game_statement(scope)
        if statement is None:
            continue
        key = (fact.source.provider, fact.source.authority)
        held = latest.get(key)
        if held is None or (fact.source.when, statement.value) > (
            held[0].source.when,
            held[1].value,
        ):
            latest[key] = (fact, statement)
    if not latest:
        return ParticipationVerdict(Participation.UNKNOWN, None)

    governing, participation = max(
        latest.values(),
        key=lambda pair: (
            pair[1] is Participation.EXCLUDED,
            pair[0].source.authority.value,
            pair[1].value,
        ),
    )
    return ParticipationVerdict(participation, governing)
