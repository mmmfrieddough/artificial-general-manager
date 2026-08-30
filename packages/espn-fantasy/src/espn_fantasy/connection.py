"""Whether a credential pair opens the league an installation is bound to, and
which team it manages there."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from .reads import read_league, read_teams
from .teams import Team
from .transport import (
    EspnCooldownError,
    EspnHttpClient,
    EspnStatusError,
    EspnTransportError,
)

type ConnectionHealth = Literal[
    "unknown", "valid", "suspected_invalid", "invalid", "upstream_unavailable"
]
"""What one check learned about a pair.

`unknown` is a check that learned nothing: ESPN was not asked, or answered
about something other than the pair. `suspected_invalid` is a refusal a wrong
pair would explain and so would something else, a league the account is no
longer in or ESPN pushing back on the client; `upstream_unavailable` is ESPN
failing to answer at all.
"""

CHECK_AGE = 0.0
"""What a check reads at. A stored answer was retrieved under whichever pair
was installed then, so reusing one would confirm a pair ESPN never saw."""


@dataclass(frozen=True, slots=True)
class ConnectionIdentity:
    """The league a pair opens, and the team it manages there."""

    season: int
    league_id: int
    league_name: str
    team_id: int
    team_name: str


@dataclass(frozen=True, slots=True)
class ConnectionCheck:
    health: ConnectionHealth
    identity: ConnectionIdentity | None
    """What the pair proved it manages, present only where the check is `valid`."""

    detail: str
    """Why, in terms that name conditions rather than values."""


async def check_connection(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    swid: str,
    expected_team_id: int | None = None,
) -> ConnectionCheck:
    """Ask ESPN whether this pair opens this league, and which team it owns there.

    The client must carry the pair being checked and no other, since what
    comes back is evidence about whichever pair was sent.

    `expected_team_id` is the team an installation is already bound to.
    Without one this is first contact, where a refusal is as consistent with a
    league the account is not in as with a pair ESPN will not accept. With
    one, that league has answered before and a refusal is about the pair.
    """
    try:
        league = await read_league(
            http, season=season, league_id=league_id, max_age=CHECK_AGE
        )
        teams = await read_teams(
            http, season=season, league_id=league_id, max_age=CHECK_AGE
        )
    except EspnTransportError as failure:
        return _classify_failure(failure, established=expected_team_id is not None)

    owned = _owned_team(teams, swid)
    if owned is None:
        return _refusal(
            "invalid", "ESPN opened that league, but the SWID sent owns no team in it"
        )
    if expected_team_id is not None and owned.team_id != expected_team_id:
        return _refusal(
            "invalid",
            "ESPN opened that league, but the SWID sent owns a different team "
            "than this installation manages",
        )
    return ConnectionCheck(
        health="valid",
        identity=ConnectionIdentity(
            season=league.season,
            league_id=league.league_id,
            league_name=league.name,
            team_id=owned.team_id,
            team_name=owned.name,
        ),
        detail="ESPN opened that league and the SWID sent owns one team in it",
    )


def _owned_team(teams: Sequence[Team], swid: str) -> Team | None:
    """ESPN reports an owner as the `SWID` cookie verbatim, so a pair names its
    own team. Nothing upstream does: a read is authorized on `espn_s2` alone
    and ESPN never checks whose account the `SWID` belongs to.
    """
    for team in teams:
        if swid in team.owner_ids:
            return team
    return None


def _refusal(health: ConnectionHealth, detail: str) -> ConnectionCheck:
    return ConnectionCheck(health=health, identity=None, detail=detail)


def _classify_failure(
    failure: EspnTransportError, *, established: bool
) -> ConnectionCheck:
    if isinstance(failure, EspnCooldownError):
        return _refusal(
            "unknown", "the adapter is holding back from ESPN, so it asked nothing"
        )
    if not isinstance(failure, EspnStatusError):
        return _refusal("upstream_unavailable", "ESPN gave no usable answer")
    if failure.status_code == 401:
        if established:
            return _refusal(
                "invalid", "ESPN no longer opens the configured league for this pair"
            )
        return _refusal(
            "suspected_invalid",
            "ESPN did not open that league: the pair may be wrong or expired, "
            "or the account may not be in the league that was named",
        )
    if failure.status_code == 403:
        return _refusal(
            "suspected_invalid",
            "ESPN refused without saying why, which a stale pair would "
            "explain and so would ESPN pushing back on the client",
        )
    if failure.status_code == 404:
        return _refusal("unknown", "ESPN has no such league in that season")
    return _refusal(
        "unknown",
        f"ESPN refused the read with HTTP {failure.status_code}, which says "
        "nothing about the pair",
    )
