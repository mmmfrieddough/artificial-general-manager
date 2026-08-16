"""Typed availability records.

Health, practice, roster status, and eligibility answer different questions, so
each source's fact keeps its own type, scope, and authority. Collapsing them
into one status loses information no consumer can recover: a practice report
becomes an eligibility claim, and a forecast becomes an exclusion.

Nothing here ranks or reconciles them. Which fact governs when two disagree is
the reference renderer's deterministic rule set.

The enums are plain `Enum` rather than `StrEnum`. A `StrEnum` member equals any
string of the same value, which would make an official injury-report `out`
compare equal to ESPN's and put every `UNKNOWN` in this package into one bucket
— the same collapse, arriving through the base class.
"""

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum

from fantasy_state._time import require_aware_datetimes


class AvailabilityAuthority(Enum):
    """What kind of source a fact came from.

    Recorded separately from the provider's name so a resolution rule can weigh
    facts without knowing every provider. Declaration order is not a ranking.
    """

    OFFICIAL_INACTIVE = "official_inactive"
    OFFICIAL_STATUS = "official_status"
    ESPN_FANTASY = "espn_fantasy"
    ATTRIBUTED_REPORT = "attributed_report"


@dataclass(frozen=True, slots=True)
class SourceAttribution:
    """`effective_at` is when the source says the fact took effect;
    `observed_at` is when this project read it. Both are kept because a fact
    observed later is not thereby more authoritative.
    """

    provider: str
    authority: AvailabilityAuthority
    observed_at: datetime
    effective_at: datetime | None = None

    def __post_init__(self) -> None:
        require_aware_datetimes(self)


class PracticeParticipation(Enum):
    """Describes practice, not game eligibility."""

    FULL = "full"
    LIMITED = "limited"
    DID_NOT_PARTICIPATE = "did_not_participate"
    UNKNOWN = "unknown"


class GameDesignation(Enum):
    """An official weekly injury-report game designation.

    `QUESTIONABLE` and `DOUBTFUL` are forecasts, not exclusions and not fixed
    probabilities. `NONE` is a report carrying no designation for the player;
    `UNKNOWN` is the designation not having been established, and conflating
    the two turns an unread report into a clean bill of health.
    """

    QUESTIONABLE = "questionable"
    DOUBTFUL = "doubtful"
    OUT = "out"
    NONE = "none"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class WeeklyInjuryReport:
    """One player's row on an official weekly injury report.

    The week scopes it: a designation applies to that week's game.
    """

    player_id: str
    season: int
    week: int
    participation: PracticeParticipation
    designation: GameDesignation
    source: SourceAttribution
    injury: str | None = None
    practice_date: date | None = None


class InactiveListStatus(Enum):
    """A player's standing on an official game-day inactive publication.

    `ACTIVE` means eligible for that game — not healthy, and not certain to
    play. `UNKNOWN` is for a row whose status did not parse, which must fail
    unknown rather than produce a false active or inactive fact. A player
    merely absent from the publication produces no row at all, and that absence
    is likewise never read as `ACTIVE`.
    """

    INACTIVE = "inactive"
    ACTIVE = "active"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class InactiveListRow:
    """One row of an official inactive publication, scoped to its game.

    Rows are kept for players outside the ESPN fantasy universe, and a row is
    joined to a canonical player only on sufficient identity evidence — so
    `player_id` is absent until that join is made, and the provider's own
    identity fields have to stand on their own until then.
    """

    season: int
    week: int
    game_id: str
    team: str
    player_name: str
    status: InactiveListStatus
    source: SourceAttribution
    player_id: str | None = None
    position: str | None = None


class RosterListStatus(Enum):
    """A non-injury status reported about a player's standing with his NFL club.

    An absent or incomplete roster-list field is `UNKNOWN` rather than
    `ACTIVE_ROSTER`.
    """

    ACTIVE_ROSTER = "active_roster"
    RESERVE_LIST = "reserve_list"
    SUSPENDED = "suspended"
    RELEASED = "released"
    PERSONAL_ABSENCE = "personal_absence"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class RosterListing:
    """`team` is absent for a released player, who has no club to have a
    standing with."""

    player_id: str
    status: RosterListStatus
    source: SourceAttribution
    team: str | None = None


class EspnPlayerStatus(Enum):
    """ESPN's operational designation for a player.

    ESPN applies these from the NFL's official injury and inactive list; a
    manager cannot set one.

    `NONE` is ESPN carrying no designation, which is the ordinary state for a
    healthy player and is also what makes an IR-slot occupant invalid.
    `UNKNOWN` is the designation not having been established.
    """

    INJURED_RESERVE = "injured_reserve"
    OUT = "out"
    QUESTIONABLE = "questionable"
    DOUBTFUL = "doubtful"
    SUSPENDED = "suspended"
    NONE = "none"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class EspnAvailability:
    """Kept apart from the official sources above because ESPN stays
    authoritative for its own eligibility, roster, lock, transaction, and
    IR-slot behaviour even where an official source controls real-game
    participation.
    """

    player_id: str
    status: EspnPlayerStatus
    source: SourceAttribution
