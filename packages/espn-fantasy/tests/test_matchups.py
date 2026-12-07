"""Schedule parsing whose failure would read as a fact about the league."""

import pytest
from espn_fantasy import WinLoss
from espn_fantasy.matchups import parse_box_scores, parse_league_schedule


def side(team_id: int, *, points: float = 0.0) -> dict[str, object]:
    return {"teamId": team_id, "totalPoints": points}


def in_play(
    team_id: int, *, pregame: float, scored: float, projected: float
) -> dict[str, object]:
    """A side of the period in progress, as ESPN serves it before the period
    is scored."""
    return {
        "teamId": team_id,
        "totalPoints": 0.0,
        "totalPointsLive": scored,
        "totalProjectedPoints": pregame,
        "totalProjectedPointsLive": projected,
        "winProbability": 0.75,
    }


def payload() -> dict[str, object]:
    return {
        "status": {"currentMatchupPeriod": 2},
        "settings": {
            "scheduleSettings": {
                "matchupPeriodCount": 2,
                "matchupPeriods": {"1": [1], "2": [2], "3": [3, 4]},
                "divisions": [{"id": 0, "name": "League Standings"}],
            }
        },
        "schedule": [
            {
                "id": 1,
                "matchupPeriodId": 1,
                "home": side(1, points=110.4),
                "away": side(2),
                "winner": "UNDECIDED",
                "playoffTierType": "NONE",
            },
            {
                "id": 2,
                "matchupPeriodId": 2,
                "home": in_play(1, pregame=115.3, scored=63.7, projected=144.1),
                "away": in_play(2, pregame=102.6, scored=0.0, projected=102.6),
                "winner": "UNDECIDED",
                "playoffTierType": "NONE",
            },
            {
                "id": 3,
                "matchupPeriodId": 3,
                "home": side(2),
                "away": side(1),
                "winner": "UNDECIDED",
                "playoffTierType": "NONE",
            },
        ],
    }


def test_a_period_espn_does_not_project_carries_no_projection() -> None:
    schedule = parse_league_schedule(payload())

    (current,) = schedule.current()
    assert current.home.projected_points == 144.1
    # Zero here would be indistinguishable from a team ESPN projects to score none.
    (future,) = schedule.for_matchup_period(3)
    assert future.home.projected_points is None
    assert future.home.pregame_projected_points is None
    assert (current.home.win_probability, future.home.win_probability) == (0.75, None)


def test_a_period_in_play_reports_the_running_score_rather_than_the_zero() -> None:
    # ESPN leaves `totalPoints` at zero and the pregame projection standing
    # until the period is scored, which reads as a week nobody has played.
    schedule = parse_league_schedule(payload())

    (current,) = schedule.current()
    assert current.home.points == 63.7
    assert current.home.pregame_projected_points == 115.3
    (past,) = schedule.for_matchup_period(1)
    assert past.home.points == 110.4


def test_a_matchup_period_can_cover_more_than_one_week() -> None:
    schedule = parse_league_schedule(payload())

    assert schedule.scoring_periods[2] == (2,)
    assert schedule.scoring_periods[3] == (3, 4)
    assert schedule.regular_season_matchup_periods == 2


def test_the_remaining_schedule_starts_at_the_period_in_progress() -> None:
    schedule = parse_league_schedule(payload())

    assert [matchup.matchup_id for matchup in schedule.remaining()] == [2, 3]


def test_an_unpaired_team_has_no_opponent_rather_than_a_missing_matchup() -> None:
    body = payload()
    schedule_entries = body["schedule"]
    assert isinstance(schedule_entries, list)
    del schedule_entries[1]["away"]

    schedule = parse_league_schedule(body)

    (current,) = schedule.current()
    assert current.away is None


def test_an_undrawn_period_is_one_the_league_still_holds() -> None:
    body = payload()
    schedule_entries = body["schedule"]
    assert isinstance(schedule_entries, list)
    # ESPN carries no matchup for a playoff round until the bracket is drawn.
    del schedule_entries[2]

    schedule = parse_league_schedule(body)

    assert schedule.for_matchup_period(3) == ()
    assert schedule.matchup_periods() == (1, 2, 3)


def test_a_playoff_matchup_names_its_bracket_as_espn_s_playoffs_page_does() -> None:
    body = payload()
    schedule_entries = body["schedule"]
    assert isinstance(schedule_entries, list)
    schedule_entries[2]["playoffTierType"] = "LOSERS_CONSOLATION_LADDER"

    schedule = parse_league_schedule(body)

    (regular,) = schedule.for_matchup_period(1)
    (playoff,) = schedule.for_matchup_period(3)
    assert regular.bracket is None
    assert playoff.bracket == "consolation ladder"


def test_a_tier_nothing_here_names_is_not_read_as_the_regular_season() -> None:
    body = payload()
    schedule_entries = body["schedule"]
    assert isinstance(schedule_entries, list)
    schedule_entries[2]["playoffTierType"] = "WINNERS_THIRD_PLACE"

    (playoff,) = parse_league_schedule(body).for_matchup_period(3)

    assert playoff.bracket == "WINNERS_THIRD_PLACE"


def test_a_body_without_a_schedule_is_a_read_that_did_not_happen() -> None:
    body = payload()
    del body["schedule"]

    with pytest.raises(ValueError):
        parse_league_schedule(body)


SEASON = 2026


def lineup_entry(
    player_id: int,
    slot: int,
    *,
    week: int,
    projected: float | None,
    scored: float | None,
) -> dict[str, object]:
    """A box score lineup entry. None leaves the stat line out; a figure of
    zero arrives with an empty component map, which is how ESPN sends a
    week a player did not play."""
    stats: list[dict[str, object]] = []
    if projected is not None:
        stats.append(
            {
                "id": f"11{SEASON}{week}",
                "statSourceId": 1,
                "statSplitTypeId": 1,
                "seasonId": SEASON,
                "scoringPeriodId": week,
                "externalId": f"{SEASON}{week}",
                "appliedTotal": projected,
                "stats": {"53": 1.0} if projected else {},
            }
        )
    if scored is not None:
        stats.append(
            {
                "id": "01401772911",
                "statSourceId": 0,
                "statSplitTypeId": 1,
                "seasonId": SEASON,
                "scoringPeriodId": week,
                "externalId": "401772911",
                "appliedTotal": scored,
                "stats": {"53": 1.0} if scored else {},
            }
        )
    return {
        "lineupSlotId": slot,
        "playerId": player_id,
        "playerPoolEntry": {
            "id": player_id,
            "player": {
                "id": player_id,
                "fullName": f"Player {player_id}",
                "defaultPositionId": 2,
                "proTeamId": 12,
                "stats": stats,
            },
        },
    }


def box_side(
    team_id: int,
    entries: list[dict[str, object]],
    *,
    points: dict[str, float] | None = None,
    projected: float = 100.0,
) -> dict[str, object]:
    side: dict[str, object] = {
        "teamId": team_id,
        "totalPoints": 0.0,
        "totalProjectedPoints": projected,
        "rosterForCurrentScoringPeriod": {"entries": entries},
    }
    if points is not None:
        side["pointsByScoringPeriod"] = points
    return side


def box_body(*schedule: dict[str, object]) -> dict[str, object]:
    return {
        "settings": {
            "scheduleSettings": {"matchupPeriods": {"1": [1], "2": [2], "3": [3, 4]}}
        },
        "teams": [{"id": team, "name": f"Team {team}"} for team in (1, 2, 3)],
        "schedule": [
            # Another period's matchup, which ESPN sends without lineups.
            {"id": 1, "matchupPeriodId": 1, "home": side(1), "away": side(2)},
            *schedule,
        ],
    }


def test_a_past_week_carries_each_player_projection_beside_what_he_scored() -> None:
    body = box_body(
        {
            "id": 2,
            "matchupPeriodId": 2,
            "home": box_side(
                1,
                [
                    lineup_entry(10, 2, week=2, projected=14.25, scored=21.5),
                    lineup_entry(11, 20, week=2, projected=8.5, scored=0.0),
                ],
                points={"2": 21.5},
                projected=14.25,
            ),
            "away": box_side(2, [], points={"2": 0.0}),
        }
    )

    (box,) = parse_box_scores(body, season=SEASON, scoring_period=2)

    assert (box.matchup_id, box.matchup_period) == (2, 2)
    assert (box.home.team_name, box.home.points) == ("Team 1", 21.5)
    assert box.home.projected_points == 14.25
    starter, benched = box.home.lineup
    assert (starter.name, starter.lineup_slot_id) == ("Player 10", 2)
    assert starter.projection is not None and starter.projection.points == 14.25
    assert starter.result is not None and starter.result.points == 21.5
    # A zero with nothing behind it is a week he did not play, not one he
    # scored nothing in.
    assert benched.result is not None and benched.result.points is None


def test_the_week_is_found_in_the_period_covering_it() -> None:
    # Week 4 is the second week of period 3, so reading the period off the
    # week number lands on a period with no matchup at all.
    body = box_body(
        {
            "id": 3,
            "matchupPeriodId": 3,
            "home": box_side(
                3,
                [lineup_entry(10, 2, week=4, projected=12.0, scored=None)],
                points={"3": 90.0, "4": 15.5},
            ),
            "away": box_side(1, []),
        }
    )

    (box,) = parse_box_scores(body, season=SEASON, scoring_period=4)

    assert box.matchup_period == 3
    # The week's own points, not the period's.
    assert box.home.points == 15.5
    (player,) = box.home.lineup
    assert player.result is None


def test_a_week_not_started_has_no_points_rather_than_zero() -> None:
    body = box_body(
        {"id": 2, "matchupPeriodId": 2, "home": box_side(1, []), "away": None}
    )

    (box,) = parse_box_scores(body, season=SEASON, scoring_period=2)

    assert box.home.points is None
    assert box.away is None


def test_a_side_with_no_lineup_is_a_read_that_did_not_happen() -> None:
    body = box_body({"id": 2, "matchupPeriodId": 2, "home": side(1), "away": None})

    with pytest.raises(ValueError):
        parse_box_scores(body, season=SEASON, scoring_period=2)


def settled(*winners: str) -> dict[str, object]:
    body = payload()
    entries = body["schedule"]
    assert isinstance(entries, list)
    for entry, winner in zip(entries, winners, strict=False):
        entry["winner"] = winner
    return body


def test_a_team_s_weeks_are_read_off_whichever_side_it_played() -> None:
    schedule = parse_league_schedule(settled("HOME", "HOME", "AWAY"))

    # Period 3 covers two weeks.
    assert [
        (week.scoring_period, week.points) for week in schedule.weekly_scores(1)
    ] == [
        (1, 110.4),
        (2, 63.7),
    ]
    assert [
        (week.scoring_period, week.points) for week in schedule.weekly_scores(2)
    ] == [
        (1, 0.0),
        (2, 0.0),
    ]


def test_a_period_espn_has_not_settled_is_not_a_finished_week() -> None:
    schedule = parse_league_schedule(settled("HOME"))

    assert [week.scoring_period for week in schedule.weekly_scores(1)] == [1]


def test_a_team_meets_its_opponent_only_in_the_week_its_period_covers() -> None:
    schedule = parse_league_schedule(payload())

    meeting = schedule.meeting(2, scoring_period=2)

    assert meeting is not None
    assert [side.team_id for side in meeting] == [2, 1]
    assert schedule.meeting(2, scoring_period=3) is None
    assert schedule.meeting(9, scoring_period=2) is None


def test_a_period_covering_two_weeks_has_no_meeting_in_either() -> None:
    body = payload()
    body["status"] = {"currentMatchupPeriod": 3}
    schedule = parse_league_schedule(body)

    assert schedule.meeting(1, scoring_period=3) is None
    assert schedule.meeting(1, scoring_period=4) is None


def meetings(*games: tuple[int, int, int, str]) -> dict[str, object]:
    """A four-team league in two divisions, its season the given games, each
    `(period, home, away, winner)`, with period 3 the playoffs."""
    return {
        "status": {"currentMatchupPeriod": 3},
        "settings": {
            "scheduleSettings": {
                "matchupPeriodCount": 2,
                "matchupPeriods": {"1": [1], "2": [2], "3": [3]},
                "divisions": [{"id": 0, "name": "East"}, {"id": 1, "name": "West"}],
            }
        },
        "schedule": [
            {
                "id": index,
                "matchupPeriodId": period,
                "home": side(home),
                "away": side(away),
                "winner": winner,
                "playoffTierType": "NONE",
            }
            for index, (period, home, away, winner) in enumerate(games, start=1)
        ],
    }


def test_head_to_head_follows_espn_s_winner_from_either_side() -> None:
    schedule = parse_league_schedule(
        meetings(
            (1, 1, 2, "HOME"),
            (1, 3, 4, "TIE"),
            (2, 2, 1, "HOME"),
            (2, 4, 3, "UNDECIDED"),
            # A playoff meeting decides no seed, so it is no part of the record.
            (3, 1, 2, "HOME"),
        )
    )

    assert schedule.head_to_head(1) == {2: WinLoss(wins=1, losses=1)}
    assert schedule.head_to_head(3) == {4: WinLoss(ties=1)}


def test_a_division_is_named_only_where_the_league_is_divided() -> None:
    body = meetings((1, 1, 2, "HOME"))
    divided = parse_league_schedule(body)
    settings = body["settings"]
    assert isinstance(settings, dict)
    settings["scheduleSettings"]["divisions"] = [{"id": 0, "name": "League Standings"}]

    undivided = parse_league_schedule(body)

    assert (divided.division_name(1), divided.division_name(7)) == ("West", None)
    assert undivided.division_name(0) is None
