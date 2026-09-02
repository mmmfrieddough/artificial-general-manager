"""Typed availability records, and which source governs one game.

Health, practice, roster standing, and fantasy eligibility answer different
questions, so each source's fact keeps its own type, its own scope, and its own
authority. One status column loses distinctions nothing downstream can recover:
a practice report becomes an eligibility claim, and a forecast becomes an
exclusion.

The resolution here settles real-game participation and nothing else. ESPN
Fantasy stays authoritative for slot eligibility, roster state, locks,
transactions, and injured-reserve behaviour, and those are read from ESPN's own
records rather than from a verdict here.

The enums are plain `Enum` rather than `StrEnum`. A `StrEnum` member equals any
string of the same value, so an official injury report's `out` would compare
equal to ESPN's and every `unknown` here would land in one bucket: the same
collapse, arriving through the base class.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Protocol

from espn_fantasy import Player


class AvailabilityAuthority(Enum):
    """What kind of source a fact came from, ordered by what it can settle.

    Kept apart from the provider's name so the rules weigh a fact without
    knowing every provider. The value orders them: a club's game-day list
    settles participation in that game, a weekly report only forecasts it, and
    ESPN reports a designation it applied from both.
    """

    ESPN_FANTASY = 1
    OFFICIAL_WEEKLY = 2
    OFFICIAL_GAME_DAY = 3


@dataclass(frozen=True, slots=True)
class SourceAttribution:
    """Who said it, with what standing, and when.

    `effective_at` is when the source says the fact took effect, `observed_at`
    when this project read it. Both are kept because a fact read later is not
    thereby more authoritative.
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

    `QUESTIONABLE` and `DOUBTFUL` forecast participation: neither an exclusion
    nor a fixed probability. `NONE` is a report carrying the player with no
    designation; `UNKNOWN` is a designation never established. Reading the
    second as the first turns an unread report into a clean bill of health.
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

    The week scopes it, and the join to an ESPN player is evidence-bearing work
    the source client does, so `espn_player_id` is absent until it is made.
    """

    season: int
    week: int
    participation: PracticeParticipation
    designation: GameDesignation
    source: SourceAttribution
    espn_player_id: int | None = None
    injury: str | None = None

    def game_statement(self, scope: GameScope) -> Participation | None:
        """Only the designation speaks to the game; the practice column does not."""
        if (self.season, self.week) != (scope.season, scope.week):
            return None
        return _DESIGNATION_STATEMENT.get(self.designation)


class InactiveListStatus(Enum):
    """A player's standing on a club's game-day inactive publication.

    `UNKNOWN` is a row whose status did not read, which stays unknown rather
    than resolving to a false active. A player merely absent from the
    publication produces no row at all, and that absence is not an `ACTIVE`
    either.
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
    """One row of a game-day inactive publication, scoped to its game.

    Rows are kept for players outside the ESPN fantasy universe, so the
    provider's own identity fields stand alone until a join is made.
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
    """ESPN's operational designation, which ESPN applies and a manager cannot set.

    `NOT_PUBLISHED` is the field ESPN omits, which a live pool showed is not
    only the defences. `UNKNOWN` is a token this project does not recognize,
    kept apart so a token ESPN adds reads as unestablished rather than as any
    of the meanings above it.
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
"""Every token but `DOUBTFUL` has been read off a live pool. That one is mapped
on the symmetry of the three designations ESPN carries beside it, and a token
that turns out to differ falls to `UNKNOWN` rather than to a wrong meaning."""

_ESPN_STATEMENT: Mapping[EspnPlayerStatus, Participation] = {
    EspnPlayerStatus.ACTIVE: Participation.ELIGIBLE,
    EspnPlayerStatus.QUESTIONABLE: Participation.IN_DOUBT,
    EspnPlayerStatus.DOUBTFUL: Participation.IN_DOUBT,
    EspnPlayerStatus.DAY_TO_DAY: Participation.IN_DOUBT,
    EspnPlayerStatus.OUT: Participation.EXCLUDED,
    EspnPlayerStatus.INJURY_RESERVE: Participation.EXCLUDED,
    EspnPlayerStatus.SUSPENSION: Participation.EXCLUDED,
}
"""`DAY_TO_DAY` is a health note rather than a club's designation, so it leaves
participation unsettled instead of confirming it. `NOT_PUBLISHED` and `UNKNOWN`
are absent: a designation ESPN never gave is not a statement that a player
plays."""

ESPN_FANTASY_PROVIDER = "espn-fantasy"


@dataclass(frozen=True, slots=True)
class EspnAvailability:
    """ESPN's designation for one player.

    Kept apart from the official sources because ESPN reports what it applied
    rather than publishing a club's own fact, and because ESPN goes on
    governing its own eligibility, roster, lock, transaction, and
    injured-reserve behaviour whatever an official source says about the game.
    """

    player_id: int
    status: EspnPlayerStatus
    source: SourceAttribution
    token: str | None = None
    """ESPN's own string, kept so a token nothing recognizes is visible rather
    than only unknown."""

    def game_statement(self, scope: GameScope) -> Participation | None:
        """ESPN's designation is current standing and carries no game of its own."""
        return _ESPN_STATEMENT.get(self.status)


def espn_availability(player: Player, *, observed_at: datetime) -> EspnAvailability:
    """ESPN's designation for a player a read returned.

    ESPN's `injured` and `active` flags are not read: over a live pool
    `active` was true for every out, injured-reserve and suspended row alike,
    and `injured` covered only the first two.
    """
    token = player.injury_status
    return EspnAvailability(
        player_id=player.player_id,
        status=(
            EspnPlayerStatus.NOT_PUBLISHED
            if token is None
            else _ESPN_TOKENS.get(token, EspnPlayerStatus.UNKNOWN)
        ),
        source=SourceAttribution(
            provider=ESPN_FANTASY_PROVIDER,
            authority=AvailabilityAuthority.ESPN_FANTASY,
            observed_at=observed_at,
        ),
        token=token,
    )


@dataclass(frozen=True, slots=True)
class ParticipationVerdict:
    """What governs a player's participation in one game, and what settled it."""

    participation: Participation
    governing: AvailabilityFact | None
    """Nothing where no fact spoke to the game, which is what leaves the verdict
    unknown."""


def resolve_game_participation(
    facts: Iterable[AvailabilityFact], scope: GameScope
) -> ParticipationVerdict:
    """Which source governs whether one player plays in one game.

    The facts are that player's; nothing here checks whose they are, because a
    row is joined to a player before it reaches this and an unjoined one has no
    id to check against.

    The ranking is typed rather than global. A hard exclusion controls whatever
    published it, so a suspension or an injured-reserve placement is not undone
    by a more authoritative source that merely forecasts the game. Everywhere
    else authority decides and time does not: a club's game-day list settles
    what a weekly report forecast, and ESPN's applied designation yields to
    both however recently it was read. Time separates only facts of one
    authority from one provider, where the later supersedes the earlier. A
    player no fact speaks to is unknown rather than available.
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

    excluding = [pair for pair in latest.values() if pair[1] is Participation.EXCLUDED]
    governing, participation = max(
        excluding or latest.values(),
        key=lambda pair: (pair[0].source.authority.value, pair[1].value),
    )
    return ParticipationVerdict(participation, governing)
