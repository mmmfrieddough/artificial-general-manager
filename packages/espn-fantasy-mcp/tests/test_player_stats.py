"""Weekly projections and box scores, including stat lines that score no points."""

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from espn_fantasy.game_summaries import GameSummary
from synthetic import (
    CHICAGO,
    DETROIT,
    GAME_WEEK,
    KANSAS_CITY,
    KICKOFF,
    NFL_GAME,
    SEASON,
    install,
)
from test_player_tools import (
    DETROIT_DEFENCE,
    GIBBS,
    call,
    entry,
    player_filter,
    recorded,
    refusal,
    serving,
    template_read,
    week_projection,
    weekly_result,
)

TOOL = "espn_get_player_stats"


@pytest.fixture(autouse=True)
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def actual(team: int, stats: dict[str, float]) -> dict[str, Any]:
    return {
        **weekly_result(GAME_WEEK, 0, stats=stats),
        "externalId": str(NFL_GAME["id"]),
        "proTeamId": team,
    }


def test_stat_lines_are_selected_by_week_and_source_in_one_read() -> None:
    asked, handler = recorded(
        serving(
            entry(
                GIBBS,
                "Gibbs",
                actual(
                    DETROIT,
                    {"23": 18, "25": 1, "41": 4, "43": 2, "53": 4, "58": 7, "240": 3},
                ),
                weekly_result(GAME_WEEK, 40, season=SEASON - 1),
                {**week_projection(GAME_WEEK, 15), "stats": {"23": 14.25, "53": 3.5}},
                {**week_projection(17, 22), "stats": {"23": 17.7}},
            )
        )
    )
    data = call(handler, TOOL, {"player_ids": [GIBBS], "weeks": [17, GAME_WEEK, 17]})
    weeks = data["players"][0]["weeks"]
    assert weeks[str(GAME_WEEK)]["actual"] == {
        "carries": 18,
        "rushing touchdowns": 1,
        "receiving touchdowns": 2,
        "targets": 7,
        "receptions": 4,
        "Receptions (stat 41)": 4,
        "stat 240": 3,
    }
    assert weeks[str(GAME_WEEK)]["projected"] == {"carries": 14.25, "receptions": 3.5}
    assert weeks["17"]["projected"] == {"carries": 17.7}
    assert weeks["17"]["actual"] is None
    (request,) = [r for r in asked if template_read(r)]
    assert (
        f"11{SEASON}17"
        in player_filter(request)["filterStatsForTopScoringPeriodIds"][
            "additionalValue"
        ]
    )


def test_a_missing_stat_is_zero_only_when_the_line_exists() -> None:
    handler = serving(
        entry(GIBBS, "Gibbs", actual(DETROIT, {"58": 4})),
        entry(2, "Other", actual(DETROIT, {})),
        entry(
            DETROIT_DEFENCE,
            "D/ST",
            week_projection(GAME_WEEK, 4),
            pro_team=CHICAGO,
            position=16,
        ),
    )
    result = call(
        handler,
        TOOL,
        {
            "player_ids": [GIBBS, 2, DETROIT_DEFENCE],
            "weeks": [GAME_WEEK],
            "stats": ["receptions"],
        },
    )
    missed, absent, bye = [p["weeks"][str(GAME_WEEK)] for p in result["players"]]
    assert missed["actual"] == {"receptions": 0}
    assert absent["actual"] is None
    assert bye["state"] == "bye"
    assert bye["projected"] is None
    refusal(
        handler,
        TOOL,
        {"player_ids": [GIBBS], "weeks": [GAME_WEEK], "stats": ["catchess"]},
    )


@pytest.mark.parametrize("final", [False, True])
def test_game_state_and_team_workload_follow_the_club_he_played_for(
    monkeypatch: pytest.MonkeyPatch, final: bool
) -> None:
    end = KICKOFF + timedelta(hours=3)

    async def summary(*args: Any, **kwargs: Any) -> GameSummary:
        return GameSummary(
            NFL_GAME["id"],
            final,
            not final,
            end.timestamp() if final else None,
            {},
            {},
            {},
        )

    monkeypatch.setattr("espn_fantasy_mcp.game_summary", summary)
    handler = serving(
        entry(GIBBS, "Gibbs", actual(DETROIT, {"23": 18, "58": 5}), pro_team=CHICAGO),
        entry(2, "Teammate", actual(DETROIT, {"23": 7, "58": 2})),
        entry(3, "Opponent", actual(KANSAS_CITY, {"23": 10})),
    )
    answer = call(
        handler,
        TOOL,
        {"player_ids": [GIBBS], "weeks": [GAME_WEEK], "include_team": True},
        now=end,
    )
    (player,) = answer["players"]
    row = player["weeks"][str(GAME_WEEK)]
    assert row["club"] == "DET"
    assert row["state"] == ("final" if final else "live")
    assert (row["ended_at"] is not None) == final
    assert row["club_actual"] == {"carries": 25, "targets": 7}
