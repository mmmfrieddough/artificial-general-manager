"""A backup estimate the agent would plan on as more than it is: one given for
a starter ESPN has already ruled out, the wrong club-mate named as his
replacement, the wrong week's figures fed to the formula, last week's
promotion overlooked, or a doubt drawn from another club's game."""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from fantasy_engine import Position
from fantasy_engine.promoted_line import ClubWeek, Listed, Played, promoted_line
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
    TEAMS_BODY,
    MockHandler,
    entry,
    find,
    freshness_read,
    player_filter,
    player_requests,
    recorded,
    refusal,
    server,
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

ESTIMATE_RB = 5.31 + 0.293 * 16.6 + 0.482 * 6.7
"""From the starter's and backup's figures for Detroit's week 4 game."""

BACK_FROM_AN_ABSENCE: dict[int, dict[int, float | None]] = {
    STARTER: {2: 16.0, 3: None, WEEK: 14.05},
    BACKUP: {2: 6.5, 3: 12.74, WEEK: 6.76},
    THIRD: {2: 2.0, 3: 5.0, WEEK: 2.2},
}
"""A starter ESPN projects again after missing week 3, his backup promoted for
it; Detroit's week 4 is its bye."""

YARD = 0.1
"""What the league pays a rushing yard, the one stat these projections carry."""

LEAGUE = league_body(
    scoring_period=WEEK,
    current_matchup=WEEK,
    first_period=1,
    final_period=17,
    lineup_slot_counts={"0": 1, "2": 2, "23": 1, "20": 6},
    scoring_items=[
        {"statId": 24, "points": YARD, "isReverseItem": False, "pointsOverrides": {}}
    ],
)


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def projected(week: int, figure: float) -> dict[str, Any]:
    """ESPN's projection of `figure` points, all of them rushing yards."""
    return {**week_projection(week, figure), "stats": {"24": figure / YARD}}


def game_id(week: int) -> int:
    """Detroit's game in `week`, as its schedule and its backs' results name it."""
    return 401772900 + week


def schedule(*, bye: int) -> dict[str, Any]:
    """Detroit hosts Kansas City a week apart in every week to the current one
    but Detroit's bye, the current week's game at the suites' kickoff."""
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
        for week in range(1, WEEK + 1)
        if week != bye
    ]
    by_week = {str(game["scoringPeriodId"]): [game] for game in games}
    return {
        "settings": {
            "proTeams": [
                {
                    "id": DETROIT,
                    "abbrev": "DET",
                    "byeWeek": bye,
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
    touches: dict[int, tuple[float, float]] = TOUCHES,
    *,
    last_game: int = 4,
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
                    last_game,
                    10.0,
                    stats={"23": touches[player_id][0], "58": touches[player_id][1]},
                ),
                "externalId": str(game_id(last_game)),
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


def answering(players: list[dict[str, Any]], *, bye: int = 8) -> MockHandler:
    """Every read, every players read answered with `players`."""
    nfl = schedule(bye=bye)

    def handler(request: httpx.Request) -> httpx.Response:
        view = request.url.params["view"]
        if view == "mSettings":
            return httpx.Response(200, json=LEAGUE)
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
    reason: str = row["if_out_withheld"]
    return reason


def past_reads(asked: list[httpx.Request]) -> list[httpx.Request]:
    return [
        one
        for one in player_requests(asked)
        if not freshness_read(one) and int(one.url.params["scoringPeriodId"]) < WEEK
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


@pytest.mark.usefixtures("configured")
def test_nothing_is_estimated_or_read_for_it_unless_asked() -> None:
    asked, record = recorded(answering(backfield()))

    row = rows(record, STARTER)[STARTER]

    assert (row["if_out"], row["if_out_withheld"]) == ([], None)
    assert past_reads(asked) == []


@pytest.mark.usefixtures("configured")
def test_a_projected_starter_gets_what_his_backup_would_be_given_this_week() -> None:
    # Both figures come from Detroit's last game, the week the formula was
    # fitted on, not from this week's; asked for week 7, it still answers for
    # the league's current week.
    asked, record = recorded(answering(backfield()))

    out = estimate(record, weeks=[7])

    assert out == {
        "week": WEEK,
        "starter": {
            "player_id": STARTER,
            "name": "Starter",
            "position": "RB",
            "pro_team": "DET",
        },
        "replacement": backup(),
        "named_by": "projection",
        "estimate": pytest.approx(ESTIMATE_RB),
        "low": pytest.approx(ESTIMATE_RB - 3.1),
        "high": pytest.approx(ESTIMATE_RB + 2.5),
        "basis": "formula",
        "doubt": None,
    }
    past = past_reads(asked)
    assert [int(one.url.params["scoringPeriodId"]) for one in past] == [4]
    assert player_filter(past[0])["filterIds"] == {"value": [STARTER, BACKUP, THIRD]}


@pytest.mark.usefixtures("configured")
def test_a_starter_back_from_an_absence_keeps_his_backups_promoted_figure() -> None:
    # Detroit's bye in week 4 makes week 3, which the starter missed, its last
    # game, so ESPN promoted the backup then.
    out = estimate(answering(backfield(BACK_FROM_AN_ABSENCE, last_game=3), bye=4))

    assert (out["basis"], out["replacement"], out["estimate"]) == (
        "already promoted",
        backup(),
        pytest.approx(12.74),
    )


def worked(week: int, figure: float, carries: float, targets: float) -> Any:
    """ESPN's projection of `figure` points on `carries` and `targets`."""
    line = projected(week, figure)
    return {**line, "stats": {**line["stats"], "23": carries, "58": targets}}


@pytest.mark.usefixtures("configured")
def test_a_backup_already_promoted_moves_with_how_his_game_went() -> None:
    # Projected for 12 of Detroit's 19 projected opportunities, he had all 16
    # it saw, and scored 8.7 on a projection of 12.74.
    def result(points: float, carries: float, targets: float) -> dict[str, Any]:
        return {
            **weekly_result(3, points, stats={"23": carries, "58": targets}),
            "externalId": str(game_id(3)),
        }

    players = [
        entry(STARTER, "Starter", unprojected_week(3), projected(WEEK, 14.05)),
        entry(
            BACKUP,
            "Backup",
            worked(3, 12.74, 10.0, 2.0),
            projected(WEEK, 6.76),
            result(8.7, 14.0, 2.0),
        ),
        entry(THIRD, "Third", worked(3, 5.0, 6.0, 1.0), projected(WEEK, 2.2)),
    ]

    out = estimate(answering(players, bye=4))

    expected = 12.74 - 0.26 + 8.12 * (1.0 - 12.0 / 19.0) + 0.102 * (8.7 - 12.74)
    assert (out["basis"], out["estimate"], out["low"], out["high"]) == (
        "already promoted",
        pytest.approx(expected),
        pytest.approx(expected - 2.0),
        pytest.approx(expected + 1.7),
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
def test_a_starter_whose_game_has_kicked_off_gets_none() -> None:
    reason = withheld(answering(backfield()), now=KICKOFF + timedelta(minutes=5))

    assert "kicked off" in reason


THIN = {**TOUCHES, BACKUP: (1.0, 0.0), THIRD: (6.0, 2.0)}
"""The backup with one of Detroit's 28 running back opportunities, the third
back with eight."""


@pytest.mark.usefixtures("configured")
def test_a_backup_with_a_thin_share_is_doubted_beside_the_busier_back() -> None:
    first, second = estimates(answering(backfield(touches=THIN)))

    assert first["doubt"] is not None and "Backup had 4%" in first["doubt"]
    assert (first["named_by"], first["estimate"]) == (
        "projection",
        pytest.approx(ESTIMATE_RB),
    )
    assert (second["replacement"]["player_id"], second["named_by"]) == (
        THIRD,
        "last game",
    )
    assert second["estimate"] == pytest.approx(5.31 + 0.293 * 16.6 + 0.482 * 2.2)
    assert second["doubt"] is None


@pytest.mark.usefixtures("configured")
def test_a_busier_back_ruled_out_is_no_fallback() -> None:
    players = backfield(touches=THIN)
    players[2]["player"]["injuryStatus"] = "INJURY_RESERVE"

    (only,) = estimates(answering(players))

    assert only["replacement"] == backup()


@pytest.mark.usefixtures("configured")
def test_an_estimate_never_falls_below_the_backups_figure_now() -> None:
    figures = {**FIGURES, BACKUP: {**FIGURES[BACKUP], WEEK: 14.0}}

    out = estimate(answering(backfield(figures)))

    assert (out["estimate"], out["low"], out["high"]) == pytest.approx(
        (14.0, 14.0, ESTIMATE_RB + 2.5)
    )


@pytest.mark.usefixtures("configured")
def test_the_wire_lists_the_busier_back_beside_the_doubted_one() -> None:
    listed = find(
        answering(tagged("QUESTIONABLE", THIN)),
        positions=["RB"],
        behind_starter_in_doubt=True,
    )["groups"][0]["players"]

    assert {row["player_id"]: row["if_starter_out"]["named_by"] for row in listed} == {
        BACKUP: "projection",
        THIRD: "last game",
    }


@pytest.mark.usefixtures("configured")
def test_a_backup_quarterback_espn_never_projects_is_chosen_undesignated_first() -> (
    None
):
    # ESPN projected none of Detroit's backups for its last game, and the old
    # starter it has put on injured reserve is no replacement.
    players = [
        passer(20, "Old Starter", "INJURY_RESERVE", unprojected_week(WEEK), owned=90),
        passer(
            21,
            "Starter",
            "ACTIVE",
            *(projected(w, 21.0) for w in (2, 3, 4, 5)),
            owned=98,
        ),
        passer(22, "Third", "ACTIVE", unprojected_week(WEEK), owned=2),
    ]

    out = estimate(answering(players), 21)

    assert out["replacement"]["player_id"] == 22
    assert out["estimate"] == pytest.approx(10.48 + 0.227 * 21.0)


def tagged(
    status: str, touches: dict[int, tuple[float, float]] = TOUCHES
) -> list[dict[str, Any]]:
    """Detroit's backfield with its starter designated `status`."""
    players = backfield(touches=touches)
    players[0]["player"]["injuryStatus"] = status
    return players


@pytest.mark.usefixtures("configured")
def test_the_wire_keeps_only_a_designated_starters_backup_with_his_figure() -> None:
    (listed,) = find(
        answering(tagged("QUESTIONABLE")),
        positions=["RB"],
        behind_starter_in_doubt=True,
    )["groups"][0]["players"]

    assert listed["player_id"] == BACKUP
    assert listed["if_starter_out"]["starter"]["player_id"] == STARTER
    assert listed["if_starter_out"]["estimate"] == pytest.approx(ESTIMATE_RB)


@pytest.mark.usefixtures("configured")
def test_no_backup_is_kept_behind_an_undesignated_starter() -> None:
    listed = find(
        answering(tagged("ACTIVE")), positions=["RB"], behind_starter_in_doubt=True
    )

    assert listed["groups"][0]["players"] == []


@pytest.mark.usefixtures("configured")
def test_the_backups_behind_starters_in_doubt_are_for_the_current_week_alone() -> None:
    refused = refusal(
        answering(tagged("QUESTIONABLE")),
        "espn_find_players",
        {"behind_starter_in_doubt": True, "week": WEEK + 1},
    )

    assert f"week {WEEK}" in refused


PASSER, RECEIVER, KANSAS_CITY_DEFENCE = 6, 7, 16
DEFENCE_POSITION = 16
PPR = [
    {"statId": stat, "points": points, "isReverseItem": False, "pointsOverrides": {}}
    for stat, points in ((24, 0.1), (25, 6.0), (42, 0.1), (43, 6.0), (53, 1.0))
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
        64: 2.0,
        **carrying(0.14 * DESIGNED + 0.04 * 37, 0.0),
    },
    STARTER: carrying(0.61 * DESIGNED, 4.0),
    BACKUP: carrying(0.22 * DESIGNED, 2.0),
    THIRD: carrying(0.03 * DESIGNED, 1.0),
    RECEIVER: carrying(0.0, 28.0),
}
"""Every Detroit line in its last game, its 35 targets and the passer's line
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


def club(*, extra: dict[int, float] | None = None) -> list[dict[str, Any]]:
    """Detroit's passer, three backs and receiver with full lines for week 4
    and this week, its week 4 box score, and Kansas City's defence projected
    to allow 21 points then and 24 now; `extra` joins the backup's line this
    week."""

    def line(week: int, player_id: int) -> dict[str, Any]:
        stats = dict((CLUB_LINES_NOW if week == WEEK else CLUB_LINES)[player_id])
        if week == WEEK and player_id == BACKUP and extra:
            stats.update(extra)
        figure = FIGURES_NOW[player_id] if week == WEEK else 10.0
        return {
            **week_projection(week, figure),
            "stats": {str(stat): value for stat, value in stats.items()},
        }

    names = {**NAMES, PASSER: "Passer", RECEIVER: "Receiver"}
    positions = {PASSER: QUARTERBACK, RECEIVER: 3}
    players = [
        entry(
            player_id,
            names[player_id],
            line(4, player_id),
            line(WEEK, player_id),
            {
                **weekly_result(4, 10.0, stats=CLUB_GAME[player_id]),
                "externalId": str(game_id(4)),
            },
            position=positions.get(player_id, 2),
        )
        for player_id in CLUB_LINES
    ]
    defence = entry(
        KANSAS_CITY_DEFENCE,
        "Chiefs D/ST",
        {**week_projection(4, 6.0), "stats": {"120": 21.0}},
        {**week_projection(WEEK, 6.0), "stats": {"120": 24.0}},
        position=DEFENCE_POSITION,
        slots=(16, 20),
        pro_team=KANSAS_CITY,
    )
    return [*players, defence]


def scoring_answers(
    players: list[dict[str, Any]], items: list[dict[str, Any]]
) -> MockHandler:
    """`answering`, with the league scoring `items`."""
    nfl = schedule(bye=8)
    league = league_body(
        scoring_period=WEEK,
        current_matchup=WEEK,
        first_period=1,
        final_period=17,
        lineup_slot_counts={"0": 1, "2": 2, "23": 1, "20": 6},
        scoring_items=items,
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


def rebuilt_backup() -> float:
    """The backup's line rebuilt from Detroit's week 4 lines and box score and
    this week's, scored in PPR."""

    def week(lines: dict[int, dict[int, float]], allowed: float) -> ClubWeek:
        positions = {PASSER: Position.QB, RECEIVER: Position.WR}
        return ClubWeek(
            listed={
                player_id: Listed(
                    position=positions.get(player_id, Position.RB), stats=stats
                )
                for player_id, stats in lines.items()
            },
            points_allowed=allowed,
        )

    game = {
        player_id: Played(
            targets=box.get("58", 0.0),
            carries=box.get("23", 0.0),
            attempts=box.get("0", 0.0),
        )
        for player_id, box in CLUB_GAME.items()
    }
    line = promoted_line(
        Position.RB,
        starter=STARTER,
        named=BACKUP,
        last=week(CLUB_LINES, 21.0),
        game=game,
        coming=week(CLUB_LINES_NOW, 24.0),
    )
    return 0.1 * (line[24] + line[42]) + 6.0 * (line[25] + line[43]) + line[53]


@pytest.mark.usefixtures("configured")
def test_a_club_with_its_passer_line_gets_the_backups_line_rebuilt() -> None:
    asked, record = recorded(scoring_answers(club(), PPR))

    out = estimate(record)

    expected = rebuilt_backup()
    assert (out["basis"], out["replacement"]) == ("model", backup())
    assert out["estimate"] == pytest.approx(expected)
    assert (out["low"], out["high"]) == (
        pytest.approx(expected - 2.68),
        pytest.approx(expected + 1.98),
    )
    (past,) = past_reads(asked)
    assert player_filter(past)["filterIds"] == {
        "value": sorted([PASSER, STARTER, BACKUP, THIRD, RECEIVER, KANSAS_CITY_DEFENCE])
    }


@pytest.mark.usefixtures("configured")
def test_a_league_scoring_what_the_rebuilt_line_leaves_out_keeps_the_formula() -> None:
    # A bonus for a long run, which his line this week carries and the
    # rebuilt one does not.
    bonus = {"statId": 35, "points": 2.0, "isReverseItem": False, "pointsOverrides": {}}

    out = estimate(scoring_answers(club(extra={35: 0.05}), [*PPR, bonus]))

    assert out["basis"] == "formula"
