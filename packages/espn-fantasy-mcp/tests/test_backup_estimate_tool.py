"""A backup estimate the agent would plan on as more than it is: one given for
a starter ESPN has already ruled out, the wrong club-mate named as his
replacement, a line rebuilt from the wrong week or another club's lines, last
week's promotion overlooked, or a doubt drawn from another club's game."""

from collections.abc import Mapping
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.game_summaries import GameSummary
from fantasy_engine import Position
from fantasy_engine.backup_estimate import FIRST_WEEK, LATER_WEEK
from fantasy_engine.promoted_line import (
    ClubWeek,
    Listed,
    Played,
    later_line,
    promoted_line,
)
from fantasy_engine.promoted_passer import (
    History,
    history,
    later_figure,
    league,
    promoted_passer,
)
from fantasy_engine.scoring import ScoringRule, score
from fantasy_state import SqliteReadCache
from mcp.types import CallToolResult
from synthetic import (
    BEFORE_KICKOFF,
    DETROIT,
    GAME_WEEK,
    KANSAS_CITY,
    KICKOFF,
    install,
    league_body,
)
from test_player_tools import (
    DEFENCE,
    TEAMS_BODY,
    MockHandler,
    entry,
    find,
    player_filter,
    recorded,
    refusal,
    server,
    template_read,
    unprojected_week,
    week_projection,
    weekly_result,
)

WEEK = GAME_WEEK
QUARTERBACK = 1
KICKER_POSITION = 5
STARTER, BACKUP, THIRD, RIVAL, KICKER = 1, 2, 3, 4, 5
NAMES = {STARTER: "Starter", BACKUP: "Backup", THIRD: "Third"}

FIGURES: dict[int, dict[int, float | None]] = {
    STARTER: {2: 16.0, 3: 16.5, 4: 16.6, WEEK: 16.36},
    BACKUP: {2: 6.5, 3: 6.9, 4: 6.7, WEEK: 6.81},
    THIRD: {2: 2.0, 3: 2.1, 4: 2.2, WEEK: 2.2},
}
"""Each Detroit back's figure by week, None for a week ESPN projects him
nothing in."""

TOUCHES: dict[int, tuple[float, float]] = {
    STARTER: (15.0, 4.0),
    BACKUP: (8.0, 2.0),
    THIRD: (2.0, 1.0),
}
"""Each back's carries and targets in Detroit's last game."""

YARD = 0.1
"""What the league pays a rushing yard, the one stat these projections carry."""

YARDS_ONLY = [
    {"statId": 24, "points": YARD, "isReverseItem": False, "pointsOverrides": {}}
]


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def projected(week: int, figure: float) -> dict[str, Any]:
    """ESPN's projection of `figure` points, all of them rushing yards."""
    return {**week_projection(week, figure), "stats": {"24": figure / YARD}}


def game_id(week: int) -> int:
    """Detroit's game in `week`, as its schedule and its backs' results name it."""
    return 401772900 + week


def schedule() -> dict[str, Any]:
    """Detroit hosts Kansas City every week through week 7."""
    games = [
        {
            "id": game_id(week),
            "scoringPeriodId": week,
            "homeProTeamId": DETROIT,
            "awayProTeamId": KANSAS_CITY,
            "startTimeTBD": False,
            "date": int((KICKOFF - timedelta(weeks=WEEK - week)).timestamp() * 1000),
            "validForLocking": True,
        }
        for week in range(1, 8)
    ]
    by_week = {str(game["scoringPeriodId"]): [game] for game in games}
    return {
        "settings": {
            "proTeams": [
                {
                    "id": DETROIT,
                    "abbrev": "DET",
                    "byeWeek": 8,
                    "proGamesByScoringPeriod": by_week,
                },
                {
                    "id": KANSAS_CITY,
                    "abbrev": "KC",
                    "byeWeek": 6,
                    "proGamesByScoringPeriod": by_week,
                },
            ]
        }
    }


def backfield(
    figures: dict[int, dict[int, float | None]] = FIGURES,
) -> list[dict[str, Any]]:
    """Detroit's three backs, a Kansas City back projected above them all, and
    Detroit's kicker."""
    backs = [
        entry(
            player_id,
            NAMES[player_id],
            *(
                unprojected_week(week) if figure is None else projected(week, figure)
                for week, figure in figures[player_id].items()
            ),
            {
                **weekly_result(
                    4,
                    10.0,
                    stats={"23": TOUCHES[player_id][0], "58": TOUCHES[player_id][1]},
                ),
                "externalId": str(game_id(4)),
            },
        )
        for player_id in NAMES
    ]
    return [
        *backs,
        entry(RIVAL, "Rival", week_projection(WEEK, 20.0), pro_team=KANSAS_CITY),
        entry(
            KICKER,
            "Kicker",
            week_projection(WEEK, 8.0),
            position=KICKER_POSITION,
            slots=(17, 20),
        ),
    ]


def answering(
    players: list[dict[str, Any]],
    *,
    scoring_items: list[dict[str, Any]] = YARDS_ONLY,
) -> MockHandler:
    """Every read, every players read answered with `players`, in a league
    scoring `scoring_items`."""
    nfl = schedule()
    league = league_body(
        scoring_period=WEEK,
        current_matchup=WEEK,
        first_period=1,
        final_period=17,
        lineup_slot_counts={"0": 1, "2": 2, "23": 1, "20": 6},
        scoring_items=scoring_items,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        view = request.url.params["view"]
        if view == "mSettings":
            return httpx.Response(200, json=league)
        if view == "mTeam":
            return httpx.Response(200, json=TEAMS_BODY)
        if view == "proTeamSchedules_wl":
            return httpx.Response(200, json=nfl)
        return httpx.Response(200, json={"players": players})

    return handler


def rows(
    handler: MockHandler,
    *player_ids: int,
    now: datetime = BEFORE_KICKOFF,
    cache: SqliteReadCache | None = None,
    **asked: Any,
) -> dict[int, Any]:
    result = anyio.run(
        server(handler, cache, now).call_tool,
        "espn_get_projections",
        {"player_ids": list(player_ids), "weeks": [WEEK], **asked},
    )
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    assert result.structured_content is not None
    return {row["player_id"]: row for row in result.structured_content["result"]}


def estimates(handler: MockHandler, player_id: int = STARTER, **asked: Any) -> Any:
    row = rows(handler, player_id, estimate_if_out=True, **asked)[player_id]
    assert row["if_out_withheld"] is None, row["if_out_withheld"]
    return row["if_out"]


def estimate(handler: MockHandler, player_id: int = STARTER, **asked: Any) -> Any:
    (only,) = estimates(handler, player_id, **asked)
    return only


def withheld(handler: MockHandler, player_id: int = STARTER, **asked: Any) -> str:
    row = rows(handler, player_id, estimate_if_out=True, **asked)[player_id]
    assert row["if_out"] == []
    reason: str = row["if_out_withheld"][str(WEEK)]
    return reason


def past_reads(asked: list[httpx.Request]) -> list[httpx.Request]:
    """The pool reads of weeks before the current one, which only an estimate
    makes."""
    return [
        one
        for one in asked
        if one.url.params["view"] == "kona_player_info"
        and not template_read(one)
        and int(one.url.params["scoringPeriodId"]) < WEEK
    ]


def passer(
    player_id: int,
    name: str,
    status: str,
    *lines: dict[str, Any],
    owned: float | None = None,
) -> dict[str, Any]:
    """A Detroit quarterback ESPN lists with `status`."""
    player = entry(
        player_id, name, *lines, position=QUARTERBACK, slots=(0, 20), owned=owned
    )
    player["player"]["injuryStatus"] = status
    return player


def backup(**changes: Any) -> dict[str, Any]:
    return {
        "player_id": BACKUP,
        "name": "Backup",
        "position": "RB",
        "pro_team": "DET",
        **changes,
    }


PASSER, RECEIVER, KANSAS_CITY_DEFENCE = 6, 7, 16
PPR_POINTS = {24: 0.1, 25: 6.0, 42: 0.1, 43: 6.0, 53: 1.0}
PPR = [
    {"statId": stat, "points": points, "isReverseItem": False, "pointsOverrides": {}}
    for stat, points in PPR_POINTS.items()
]
DESIGNED = 23.7
"""Detroit's designed rushes, of which its backs hold 61, 22 and 3 percent and
its passer the remaining 14, his scrambles the rest of his carries."""


def carrying(carries: float, targets: float) -> dict[int, float]:
    """A line gaining 4.5 a carry and scoring 0.04 a carry, and catching,
    gaining and scoring at the club's rates per target."""
    return {
        23: carries,
        24: 4.5 * carries,
        25: 0.04 * carries,
        58: targets,
        53: targets * 23 / 35,
        42: targets * 7.0,
        43: targets * 0.04,
    }


CLUB_LINES: dict[int, dict[int, float]] = {
    PASSER: {
        0: 35.0,
        1: 23.0,
        3: 245.0,
        4: 1.4,
        20: 0.8,
        64: 2.0,
        **carrying(0.14 * DESIGNED + 0.04 * 37, 0.0),
    },
    STARTER: carrying(0.61 * DESIGNED, 4.0),
    BACKUP: carrying(0.22 * DESIGNED, 2.0),
    THIRD: carrying(0.03 * DESIGNED, 1.0),
    RECEIVER: carrying(0.0, 28.0),
}
"""Every Detroit line for its last game, its 35 targets and the passer's line
the club totals the backs' lines split."""

CLUB_LINES_NOW = {**CLUB_LINES, PASSER: {**CLUB_LINES[PASSER], 1: 24.0, 4: 1.8}}
"""This week's, the passer projected for more completions and touchdowns."""

CLUB_GAME: dict[int, dict[str, float]] = {
    PASSER: {"0": 33.0, "23": 4.0},
    STARTER: {"23": 15.0, "58": 4.0},
    BACKUP: {"23": 5.0, "58": 2.0},
    THIRD: {"58": 1.0},
    RECEIVER: {"58": 24.0},
}
"""Detroit's week 4 box score."""

FIGURES_NOW = {PASSER: 18.0, STARTER: 16.36, BACKUP: 6.81, THIRD: 2.2, RECEIVER: 15.0}


def result(week: int, stats: Mapping[str, float], club: int = DETROIT) -> Any:
    """A result from Detroit's game in `week`, scored for `club`."""
    return {
        **weekly_result(week, 10.0, stats=dict(stats)),
        "externalId": str(game_id(week)),
        "proTeamId": club,
    }


def line(week: int, stats: Mapping[int, float], figure: float = 10.0) -> Any:
    return {
        **week_projection(week, figure),
        "stats": {str(stat): value for stat, value in stats.items()},
    }


def club(
    *,
    then: Mapping[int, Mapping[int, float]] = CLUB_LINES,
    now: Mapping[int, Mapping[int, float]] = CLUB_LINES_NOW,
    game: Mapping[int, Mapping[str, float]] = CLUB_GAME,
    figures: Mapping[int, float] = FIGURES_NOW,
    extra: Mapping[int, float] | None = None,
) -> list[dict[str, Any]]:
    """Detroit's passer, three backs and receiver with their lines for week 4
    (`then`) and this week (`now`), its week 4 box score, and Kansas City's
    defence projected to allow 21 points then and 24 now; `extra` joins the
    backup's line this week. A player missing from `then` was not projected
    for week 4, and one missing from `game` did not play in it."""
    names = {**NAMES, PASSER: "Passer", RECEIVER: "Receiver"}
    positions = {PASSER: QUARTERBACK, RECEIVER: 3}
    players = []
    for player_id in now:
        lines = [
            line(4, then[player_id]) if player_id in then else unprojected_week(4),
            line(
                WEEK,
                {**now[player_id], **(extra or {})}
                if player_id == BACKUP
                else now[player_id],
                figures[player_id],
            ),
        ]
        if player_id in game:
            lines.append(result(4, game[player_id]))
        players.append(
            entry(
                player_id,
                names[player_id],
                *lines,
                position=positions.get(player_id, 2),
            )
        )
    defence = entry(
        KANSAS_CITY_DEFENCE,
        "Chiefs D/ST",
        {**week_projection(4, 6.0), "stats": {"120": 21.0}},
        {**week_projection(WEEK, 6.0), "stats": {"120": 24.0}},
        position=DEFENCE,
        slots=(16, 20),
        pro_team=KANSAS_CITY,
    )
    return [*players, defence]


POSITIONS = {PASSER: Position.QB, RECEIVER: Position.WR}
PPR_RULES = {stat: ScoringRule(points=points) for stat, points in PPR_POINTS.items()}


def week_of(
    lines: Mapping[int, Mapping[int, float]], allowed: float | None
) -> ClubWeek:
    return ClubWeek(
        listed={
            player_id: Listed(
                position=POSITIONS.get(player_id, Position.RB), stats=dict(stats)
            )
            for player_id, stats in lines.items()
        },
        points_allowed=allowed,
    )


def box(game: Mapping[int, Mapping[str, float]]) -> dict[int, Played]:
    return {
        player_id: Played(
            targets=stats.get("58", 0.0),
            carries=stats.get("23", 0.0),
            attempts=stats.get("0", 0.0),
        )
        for player_id, stats in game.items()
    }


def ppr(stats: Mapping[int, float], position_id: int = 2) -> float:
    return score(stats, PPR_RULES, position_ids=(position_id, position_id))


def rebuilt(
    named: int = BACKUP,
    *,
    allowed: float = 21.0,
    then: Mapping[int, Mapping[int, float]] = CLUB_LINES,
    now: Mapping[int, Mapping[int, float]] = CLUB_LINES_NOW,
    game: Mapping[int, Mapping[str, float]] = CLUB_GAME,
) -> float:
    """The named back's line rebuilt from Detroit's week 4 lines and box score
    and this week's, scored in PPR."""
    found = promoted_line(
        Position.RB,
        starter=STARTER,
        named=named,
        last=week_of(then, allowed),
        game=box(game),
        coming=week_of(now, 24.0),
    )
    assert isinstance(found, dict)
    return ppr(found)


@pytest.mark.usefixtures("configured")
def test_nothing_is_estimated_or_read_for_it_unless_asked() -> None:
    asked, record = recorded(answering(backfield()))

    row = rows(record, STARTER)[STARTER]

    assert (row["if_out"], row["if_out_withheld"]) == ([], None)
    assert past_reads(asked) == []


@pytest.mark.usefixtures("configured")
def test_a_projected_starter_gets_his_backups_line_rebuilt_for_this_week() -> None:
    asked, record = recorded(answering(club(), scoring_items=PPR))

    out = estimate(record)

    expected = rebuilt()
    low, high = FIRST_WEEK[Position.RB]
    assert (out["week"], out["basis"], out["replacement"]) == (
        WEEK,
        "rebuilt",
        backup(),
    )
    assert (out["estimate"], out["low"], out["high"]) == pytest.approx(
        (expected, expected + low, expected + high)
    )
    (past,) = past_reads(asked)
    sent = player_filter(past)
    assert int(past.url.params["scoringPeriodId"]) == 4
    assert "filterIds" not in sent
    named = sent["filterStatsForTopScoringPeriodIds"]["additionalValue"]
    assert f"01{game_id(4)}" in named


@pytest.mark.usefixtures("configured")
def test_a_club_whose_last_game_shows_no_passer_line_gets_none_and_says_why() -> None:
    assert "no passer line" in withheld(answering(backfield()))


@pytest.mark.usefixtures("configured")
def test_a_league_scoring_what_the_rebuilt_line_cannot_carry_gets_none_and_says_why() -> (
    None
):
    # A point a completion, which ESPN shows on his line and no rebuilt line
    # of a back carries.
    completion = {
        "statId": 1,
        "points": 1.0,
        "isReverseItem": False,
        "pointsOverrides": {},
    }

    reason = withheld(
        answering(club(extra={1: 0.05}), scoring_items=[*PPR, completion])
    )

    assert "Each Pass Completed" in reason


def without(lines: Mapping[int, Any], *gone: int) -> dict[int, Any]:
    return {
        player_id: value for player_id, value in lines.items() if player_id not in gone
    }


PROMOTED = {
    **without(CLUB_LINES, STARTER),
    BACKUP: carrying(0.83 * DESIGNED, 5.0),
}
"""Detroit's week 4 lines with the starter out and the backup promoted to his
carries."""

PROMOTED_GAME = {**without(CLUB_GAME, STARTER), BACKUP: {"23": 18.0, "58": 3.0}}


@pytest.mark.usefixtures("configured")
def test_a_starter_back_from_an_absence_gets_his_backups_promotion_carried_on() -> None:
    out = estimate(
        answering(club(then=PROMOTED, game=PROMOTED_GAME), scoring_items=PPR)
    )

    found = later_line(
        named=BACKUP,
        last=week_of(PROMOTED, 21.0),
        game=box(PROMOTED_GAME),
        coming=week_of(CLUB_LINES_NOW, 24.0),
    )
    assert isinstance(found, dict)
    expected = ppr(found)
    low, high = LATER_WEEK[Position.RB]
    assert (out["basis"], out["replacement"]) == ("already promoted", backup())
    assert (out["estimate"], out["low"], out["high"]) == pytest.approx(
        (expected, expected + low, expected + high)
    )


@pytest.mark.usefixtures("configured")
def test_a_kicker_gets_none_and_says_why() -> None:
    assert "kickers" in withheld(answering(backfield()), KICKER)


@pytest.mark.usefixtures("configured")
def test_a_player_below_his_clubs_top_projection_gets_none_and_names_it() -> None:
    assert "Starter is" in withheld(answering(backfield()), BACKUP)


@pytest.mark.usefixtures("configured")
def test_a_starter_espn_no_longer_projects_gets_none_and_nothing_is_read() -> None:
    figures = {**FIGURES, STARTER: {**FIGURES[STARTER], WEEK: None}}
    asked, record = recorded(answering(backfield(figures)))

    assert "does not project him" in withheld(record)
    assert past_reads(asked) == []


@pytest.mark.usefixtures("configured")
def test_a_starter_with_no_club_mate_projected_gets_none() -> None:
    figures = {
        **FIGURES,
        BACKUP: {**FIGURES[BACKUP], WEEK: None},
        THIRD: {**FIGURES[THIRD], WEEK: None},
    }

    assert "no other RB" in withheld(answering(backfield(figures)))


@pytest.mark.usefixtures("configured")
def test_kickoff_does_not_end_a_what_if_or_use_the_game_itself() -> None:
    out = estimate(
        answering(club(), scoring_items=PPR), now=KICKOFF + timedelta(minutes=5)
    )
    assert out["reference_week"] == 4
    assert out["estimate"] == pytest.approx(rebuilt())


def future() -> list[dict[str, Any]]:
    players = club()
    for p in players:
        pid = p["id"]
        for week in (6, 7):
            stats = {120: 24.0} if pid == KANSAS_CITY_DEFENCE else CLUB_LINES_NOW[pid]
            p["player"]["stats"].append(line(week, stats, FIGURES_NOW.get(pid, 6.0)))
        if pid in CLUB_GAME:
            p["player"]["stats"].append(result(WEEK, CLUB_GAME[pid]))
    return players


@pytest.mark.usefixtures("configured")
def test_weeks_keep_their_own_figures_and_reasons_and_share_a_reference() -> None:
    players = future()
    for p in players:
        if p["id"] == BACKUP:
            p["player"]["stats"][-2]["appliedTotal"] = 16.3
    asked, record = recorded(answering(players, scoring_items=PPR))
    row = rows(record, STARTER, weeks=[7, 6, 8, 6], estimate_if_out=True)[STARTER]
    first, second = row["if_out"]
    assert [(e["week"], e["reference_week"]) for e in row["if_out"]] == [(6, 4), (7, 4)]
    assert first["estimate"] == pytest.approx(rebuilt())
    assert second["estimate"] == 16.3
    assert list(row["if_out_withheld"]) == ["8"]
    assert len(past_reads(asked)) == 1


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize("final", [True, False])
def test_only_a_final_game_supplies_this_weeks_work(
    monkeypatch: pytest.MonkeyPatch, final: bool
) -> None:
    async def summary(*args: Any, **kwargs: Any) -> GameSummary:
        return GameSummary(game_id(WEEK), final, not final, None, {}, {}, {})

    monkeypatch.setattr("espn_fantasy_mcp.game_summary", summary)
    out = estimate(
        answering(future(), scoring_items=PPR),
        weeks=[7],
        now=KICKOFF + timedelta(hours=4),
    )
    assert out["reference_week"] == (WEEK if final else 4)
    assert out["estimate"] == pytest.approx(
        rebuilt(then=CLUB_LINES_NOW, allowed=24.0) if final else rebuilt()
    )


@pytest.mark.usefixtures("configured")
def test_a_game_without_results_is_skipped() -> None:
    players = club(game={})
    for p in players:
        pid = p["id"]
        if pid in CLUB_LINES:
            p["player"]["stats"].extend(
                [line(3, CLUB_LINES[pid]), result(3, CLUB_GAME.get(pid, {}))]
            )
    out = estimate(answering(players, scoring_items=PPR))
    assert out["reference_week"] == 3


@pytest.mark.usefixtures("configured")
def test_no_game_before_week_one() -> None:
    players = club()
    for p in players:
        if p["id"] in FIGURES_NOW:
            p["player"]["stats"].append(
                line(1, CLUB_LINES[p["id"]], FIGURES_NOW[p["id"]])
            )
    row = rows(answering(players), STARTER, weeks=[1], estimate_if_out=True)[STARTER]
    assert "no completed game" in row["if_out_withheld"]["1"]


@pytest.mark.usefixtures("configured")
def test_a_reserve_cannot_carry_forward_a_different_backs_promotion() -> None:
    players = club(then=PROMOTED, game=PROMOTED_GAME)
    for p in players:
        if p["id"] == BACKUP:
            p["player"]["stats"][0]["appliedTotal"] = 18.0
    assert "leading role" in withheld(
        answering(players), replacement_ids={str(STARTER): THIRD}
    )


@pytest.mark.usefixtures("configured")
def test_a_past_week_uses_the_club_then_and_only_earlier_work() -> None:
    players = club()
    for p in players:
        pid = p["id"]
        stats = p["player"]["stats"]
        if pid in CLUB_LINES:
            stats[0]["appliedTotal"] = FIGURES_NOW[pid]
            stats.append(line(3, CLUB_LINES[pid]))
            stats.append(result(3, CLUB_GAME.get(pid, {})))
        if pid == STARTER:
            p["player"]["proTeamId"] = KANSAS_CITY
    out = estimate(answering(players, scoring_items=PPR), weeks=[4])
    assert (out["week"], out["reference_week"], out["starter"]["pro_team"]) == (
        4,
        3,
        "DET",
    )
    assert out["replacement"] == backup()
    for p in players:
        if p["id"] == BACKUP:
            p["player"]["proTeamId"] = KANSAS_CITY
    listed = find(answering(players, scoring_items=PPR), week=4, behind_starter=True)[
        "groups"
    ][0]["players"]
    assert listed[0]["pro_team"] == "DET"


@pytest.mark.usefixtures("configured")
def test_nominating_a_deeper_back_estimates_him_alone() -> None:
    (out,) = rows(
        answering(club(), scoring_items=PPR),
        STARTER,
        replacement_ids={str(STARTER): THIRD},
    )[STARTER]["if_out"]
    assert (out["named_by"], out["replacement"]["player_id"]) == ("requested", THIRD)
    assert out["estimate"] == pytest.approx(rebuilt(THIRD))


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize("candidate", [STARTER, PASSER, RIVAL])
def test_a_nomination_has_to_be_another_club_mate_at_the_position(
    candidate: int,
) -> None:
    assert "club and position" in withheld(
        answering(club()), replacement_ids={str(STARTER): candidate}
    )


@pytest.mark.usefixtures("configured")
def test_a_nomination_requires_the_starter_in_the_request() -> None:
    assert "player_ids" in refusal(
        answering(club()),
        "espn_get_projections",
        {
            "player_ids": [BACKUP],
            "weeks": [WEEK],
            "replacement_ids": {str(STARTER): THIRD},
        },
    )


THIN_GAME = {**CLUB_GAME, BACKUP: {"23": 1.0}, THIRD: {"23": 6.0, "58": 2.0}}
"""The backup with one of Detroit's 28 running back opportunities in week 4,
the third back with eight."""


@pytest.mark.usefixtures("configured")
def test_a_backup_with_a_thin_share_is_doubted_beside_the_busier_back() -> None:
    first, second = estimates(answering(club(game=THIN_GAME), scoring_items=PPR))

    assert first["doubt"] is not None and "Backup had 4%" in first["doubt"]
    assert (first["named_by"], first["estimate"]) == (
        "projection",
        pytest.approx(rebuilt(game=THIN_GAME)),
    )
    assert (second["replacement"]["player_id"], second["named_by"]) == (
        THIRD,
        "last game",
    )
    assert second["estimate"] == pytest.approx(rebuilt(THIRD, game=THIN_GAME))
    assert second["doubt"] is None


@pytest.mark.usefixtures("configured")
def test_a_busier_back_ruled_out_is_no_fallback() -> None:
    players = club(game=THIN_GAME)
    players[3]["player"]["injuryStatus"] = "INJURY_RESERVE"

    (only,) = estimates(answering(players, scoring_items=PPR))

    assert only["replacement"] == backup()


@pytest.mark.usefixtures("configured")
def test_an_estimate_never_falls_below_the_backups_figure_now() -> None:
    out = estimate(
        answering(
            club(figures={**FIGURES_NOW, STARTER: 40.0, BACKUP: 30.0}),
            scoring_items=PPR,
        )
    )

    high = rebuilt() + FIRST_WEEK[Position.RB][1]
    assert (out["estimate"], out["low"], out["high"]) == pytest.approx(
        (30.0, 30.0, max(high, 30.0))
    )


def designated(status: str, players: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`players` with Detroit's starting back designated `status`."""
    starter = next(one for one in players if one["player"]["id"] == STARTER)
    starter["player"]["injuryStatus"] = status
    return players


@pytest.mark.usefixtures("configured")
def test_the_wire_lists_the_busier_back_beside_the_doubted_one() -> None:
    listed = find(
        answering(designated("QUESTIONABLE", club(game=THIN_GAME)), scoring_items=PPR),
        positions=["RB"],
        behind_starter_in_doubt=True,
    )["groups"][0]["players"]

    assert {row["player_id"]: row["if_starter_out"]["named_by"] for row in listed} == {
        BACKUP: "projection",
        THIRD: "last game",
    }


@pytest.mark.usefixtures("configured")
def test_the_wire_keeps_only_a_designated_starters_backup_with_his_figure() -> None:
    (listed,) = find(
        answering(designated("QUESTIONABLE", club()), scoring_items=PPR),
        positions=["RB"],
        behind_starter_in_doubt=True,
    )["groups"][0]["players"]

    assert listed["player_id"] == BACKUP
    assert listed["if_starter_out"]["starter"]["player_id"] == STARTER
    assert listed["if_starter_out"]["estimate"] == pytest.approx(rebuilt())


@pytest.mark.usefixtures("configured")
def test_no_backup_is_kept_behind_an_undesignated_starter() -> None:
    listed = find(
        answering(designated("ACTIVE", backfield())),
        positions=["RB"],
        behind_starter_in_doubt=True,
    )

    assert listed["groups"][0]["players"] == []


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize("in_doubt", [False, True])
def test_the_wire_finds_future_promotions_even_behind_healthy_starters(
    in_doubt: bool,
) -> None:
    players = designated("QUESTIONABLE" if in_doubt else "ACTIVE", future())
    (listed,) = find(
        answering(players, scoring_items=PPR),
        positions=["RB"],
        behind_starter_in_doubt=in_doubt,
        behind_starter=not in_doubt,
        week=7,
    )["groups"][0]["players"]
    assert listed["player_id"] == BACKUP
    assert listed["if_starter_out"]["week"] == 7


JOINED, LEFT = 8, 9


@pytest.mark.usefixtures("configured")
def test_a_player_who_moved_since_the_last_game_counts_with_the_club_he_played_for() -> (
    None
):
    # One receiver joined Detroit from Kansas City after week 4, another left
    # it for Kansas City; Detroit's week 4 is the second's, not the first's.
    joined = {58: 6.0, 53: 4.0, 42: 50.0, 43: 0.3}
    left = {58: 9.0, 53: 6.0, 42: 70.0, 43: 0.4}
    players = [
        *club(),
        entry(
            JOINED,
            "Joined",
            line(4, joined),
            line(WEEK, joined),
            result(4, {"58": 5.0}, club=KANSAS_CITY),
            position=3,
        ),
        entry(
            LEFT,
            "Left",
            line(4, left),
            line(WEEK, left),
            result(4, {"58": 8.0}),
            position=3,
            pro_team=KANSAS_CITY,
        ),
    ]

    out = estimate(answering(players, scoring_items=PPR))

    POSITIONS.update({JOINED: Position.WR, LEFT: Position.WR})
    then = {**CLUB_LINES, LEFT: left}
    now = {**CLUB_LINES_NOW, JOINED: joined}
    game = {**CLUB_GAME, LEFT: {"58": 8.0}}
    assert out["estimate"] == pytest.approx(rebuilt(then=then, now=now, game=game))


RESERVE, UNDESIGNATED = 20, 22
PASSING_RULES = {**PPR_RULES, 3: ScoringRule(points=0.04), 4: ScoringRule(points=4.0)}
PASSING = [
    *PPR,
    {"statId": 3, "points": 0.04, "isReverseItem": False, "pointsOverrides": {}},
    {"statId": 4, "points": 4.0, "isReverseItem": False, "pointsOverrides": {}},
]


def quarterbacks(
    *, backup_lines: tuple[dict[str, Any], ...] = ()
) -> list[dict[str, Any]]:
    """Detroit with its passer the starter, an old starter on injured reserve,
    and a backup ESPN projects nothing for this week, `backup_lines` his
    earlier ones."""
    detroit = [one for one in club() if one["player"]["id"] != PASSER]
    starter = passer(
        PASSER,
        "Passer",
        "ACTIVE",
        line(4, CLUB_LINES[PASSER]),
        line(WEEK, CLUB_LINES_NOW[PASSER], 18.0),
        result(4, CLUB_GAME[PASSER]),
        owned=98,
    )
    return [
        *detroit,
        starter,
        passer(
            RESERVE, "Old Starter", "INJURY_RESERVE", unprojected_week(WEEK), owned=90
        ),
        passer(
            UNDESIGNATED,
            "Third",
            "ACTIVE",
            *backup_lines,
            unprojected_week(WEEK),
            owned=2,
        ),
    ]


def rebuilt_passer(own: History | None) -> float:
    found = promoted_passer(
        starter=PASSER,
        named=UNDESIGNATED,
        last=week_of(CLUB_LINES, 21.0),
        coming=week_of(CLUB_LINES_NOW, 24.0),
        league=league([week_of(CLUB_LINES, None).listed]) or pytest.fail("no league"),
        history=own,
    )
    assert isinstance(found, dict)
    return score(found, PASSING_RULES, position_ids=(QUARTERBACK, 0))


@pytest.mark.usefixtures("configured")
def test_a_backup_quarterback_espn_never_projects_is_chosen_undesignated_first() -> (
    None
):
    # ESPN projected none of Detroit's backups for its last game, and the old
    # starter it has put on injured reserve is no replacement.
    out = estimate(answering(quarterbacks(), scoring_items=PASSING), PASSER)

    low, high = FIRST_WEEK[Position.QB]
    expected = rebuilt_passer(None)
    assert out["replacement"]["player_id"] == UNDESIGNATED
    assert (out["estimate"], out["low"], out["high"]) == pytest.approx(
        (expected, expected + low, expected + high)
    )


def reads_the_backups_history(request: httpx.Request) -> bool:
    return template_read(request) and player_filter(request).get("filterIds") == {
        "value": [UNDESIGNATED]
    }


@pytest.mark.usefixtures("configured")
def test_a_backup_quarterbacks_last_start_is_read_as_his_history() -> None:
    # ESPN projected him 30 passes in week 2, his own completion rate the
    # league's that week.
    start = {0: 30.0, 1: 20.0, 3: 210.0, 4: 1.2, 20: 0.6, 64: 2.0, 23: 3.0, 24: 18.0}
    asked, record = recorded(
        answering(quarterbacks(backup_lines=(line(2, start),)), scoring_items=PASSING)
    )

    out = estimate(record, PASSER)

    own = history(
        UNDESIGNATED,
        club={UNDESIGNATED: Listed(position=Position.QB, stats=start)},
        league=league([{UNDESIGNATED: Listed(position=Position.QB, stats=start)}])
        or pytest.fail("no league"),
    )
    assert out["estimate"] == pytest.approx(rebuilt_passer(own))
    assert any(reads_the_backups_history(one) for one in asked)
    week_two = [
        one
        for one in asked
        if template_read(one) and one.url.params.get("scoringPeriodId") == "2"
    ]
    (template,) = week_two
    named = player_filter(template)["filterStatsForTopScoringPeriodIds"][
        "additionalValue"
    ]
    assert f"01{game_id(2)}" in named


@pytest.mark.usefixtures("configured")
def test_a_quarterback_promoted_last_week_moves_with_how_his_game_went() -> None:
    # Detroit's passer missed week 4, the backup projected for 35 passes then
    # and completing 25 of 38.
    promoted = {**CLUB_LINES[PASSER]}
    game = {"0": 38.0, "1": 25.0, "3": 300.0, "4": 2.0, "23": 2.0, "24": 9.0}
    players = [
        one
        for one in quarterbacks()
        if one["player"]["id"] not in (PASSER, UNDESIGNATED)
    ]
    players += [
        passer(
            PASSER,
            "Passer",
            "ACTIVE",
            unprojected_week(4),
            line(WEEK, CLUB_LINES_NOW[PASSER], 18.0),
            owned=98,
        ),
        passer(
            UNDESIGNATED,
            "Third",
            "ACTIVE",
            line(4, promoted),
            unprojected_week(WEEK),
            result(4, game),
            owned=2,
        ),
    ]

    out = estimate(
        answering(players, scoring_items=PASSING), PASSER, promotion_stats="all"
    )

    expected = later_figure(
        projected=promoted,
        result={int(stat): value for stat, value in game.items()},
        points=lambda stats: score(stats, PASSING_RULES, position_ids=(QUARTERBACK, 0)),
    )
    low, high = LATER_WEEK[Position.QB]
    assert out["basis"] == "already promoted"
    assert out["line"] is None
    assert (out["estimate"], out["low"], out["high"]) == pytest.approx(
        (expected, expected + low, expected + high)
    )


@pytest.mark.usefixtures("configured")
def test_an_unreadable_history_leaves_the_quarterback_without_one() -> None:
    handler = answering(quarterbacks(), scoring_items=PASSING)

    def unreadable_seasons(request: httpx.Request) -> httpx.Response:
        if reads_the_backups_history(request):
            return httpx.Response(200, json={"unexpected": True})
        return handler(request)

    out = estimate(unreadable_seasons, PASSER)

    assert out["estimate"] == pytest.approx(rebuilt_passer(None))


@pytest.mark.usefixtures("configured")
def test_a_returner_unprojected_last_week_keeps_this_weeks_returns() -> None:
    # A kick-return touchdown chance on his line this week, which a ruling
    # leaves as it is, scored by a league that pays for one.
    returns = {
        "statId": 101,
        "points": 6.0,
        "isReverseItem": False,
        "pointsOverrides": {},
    }
    then = without(CLUB_LINES, BACKUP)
    game = without(CLUB_GAME, BACKUP)

    # Idle in that game, he is doubted beside the busier back.
    out, _ = estimates(
        answering(
            club(then=then, game=game, extra={101: 0.03}), scoring_items=[*PPR, returns]
        )
    )

    found = promoted_line(
        Position.RB,
        starter=STARTER,
        named=BACKUP,
        last=week_of(then, 21.0),
        game=box(game),
        coming=week_of(
            {**CLUB_LINES_NOW, BACKUP: {**CLUB_LINES_NOW[BACKUP], 101: 0.03}}, 24.0
        ),
    )
    assert isinstance(found, dict) and found[101] == pytest.approx(0.03)
    rules = {**PPR_RULES, 101: ScoringRule(points=6.0)}
    assert out["estimate"] == pytest.approx(score(found, rules, position_ids=(2, 2)))


@pytest.mark.usefixtures("configured")
def test_show_the_rebuilt_work_and_the_ordinary_line() -> None:
    out = estimate(
        answering(club(), scoring_items=PPR),
        promotion_stats=["carries", "targets", "receptions"],
    )
    shown = out["line"]
    assert shown["points"] == pytest.approx(rebuilt())
    assert out["ordinary"] == FIGURES_NOW[BACKUP]
    assert out["change"] == pytest.approx(rebuilt() - FIGURES_NOW[BACKUP])
    assert shown["ordinary_stats"]["targets"] == CLUB_LINES_NOW[BACKUP][58]
    assert set(shown["stats"]) == {"carries", "targets", "receptions"}
    for category, stat in (("carry", 23), ("target", 58)):
        total = sum(line.get(stat, 0) for line in CLUB_LINES_NOW.values())
        key = "carries" if stat == 23 else "targets"
        assert shown[category + "_share"] == pytest.approx(shown["stats"][key] / total)


@pytest.mark.usefixtures("configured")
def test_rebuilt_points_remain_visible_where_ordinary_points_set_the_floor() -> None:
    (out,) = rows(
        answering(
            club(figures={**FIGURES_NOW, STARTER: 40.0, BACKUP: 30.0}),
            scoring_items=PPR,
        ),
        STARTER,
        promotion_stats="all",
    )[STARTER]["if_out"]
    assert out["line"]["points"] == pytest.approx(rebuilt())
    assert out["estimate"] == 30.0 and out["change"] == 0.0


@pytest.mark.usefixtures("configured")
def test_previous_absences_match_the_pair_and_end_at_the_reference_game() -> None:
    players = future()
    for p in players:
        stats = p["player"]["stats"]
        if p["id"] == STARTER:
            stats.extend([result(1, {}), result(2, {}), result(3, {})])
            stats.append(line(3, CLUB_LINES[STARTER]))
        if p["id"] == BACKUP:
            for w in (1, 2, 3):
                stats.extend(
                    [
                        result(w, {"23": 19}, KANSAS_CITY if w == 1 else DETROIT),
                        line(w, {23: 17, 24: 85, 53: 6}, 25.0),
                    ]
                )
    asked, record = recorded(answering(players))
    out = rows(
        record,
        STARTER,
        weeks=[WEEK, 7],
        include_absences=True,
        promotion_stats=["carries", "targets"],
    )[STARTER]["if_out"]
    assert len(out) == 2
    assert (
        out[0]["prior_absences"]
        == out[1]["prior_absences"]
        == [
            {
                "week": 2,
                "projected_points": 8.5,
                "projected": {"carries": 17, "targets": 0},
                "actual": {"carries": 19, "targets": 0},
            }
        ]
    )
    assert len([r for r in asked if template_read(r)]) == 1


@pytest.mark.usefixtures("configured")
def test_previous_absence_compares_the_carried_role_with_the_actual_game() -> None:
    players = club(then=PROMOTED, game=PROMOTED_GAME)
    for p in players:
        if p["id"] == STARTER:
            p["player"]["stats"].append(result(4, {}))
    out = estimate(
        answering(players, scoring_items=PPR),
        include_absences=True,
        promotion_stats=["carries"],
    )
    assert out["basis"] == "already promoted"
    assert out["line"]["points"] == pytest.approx(out["estimate"])
    (past,) = out["prior_absences"]
    assert past["projected"]["carries"] == PROMOTED[BACKUP][23]
    assert past["actual"]["carries"] == 18


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize("points", [0.0, -0.1])
def test_a_named_back_can_have_work_without_positive_points(points: float) -> None:
    out = estimate(
        answering(club(figures={**FIGURES_NOW, BACKUP: points}), scoring_items=PPR),
        replacement_ids={str(STARTER): BACKUP},
        promotion_stats=["carries"],
    )
    assert out["ordinary"] == points
    assert out["change"] == pytest.approx(out["estimate"] - points)
    detail = out["line"]
    assert detail["ordinary_stats"]["carries"] == CLUB_LINES_NOW[BACKUP][23]
    assert detail["ordinary_carry_share"] == pytest.approx(
        CLUB_LINES_NOW[BACKUP][23] / sum(s.get(23, 0) for s in CLUB_LINES_NOW.values())
    )
