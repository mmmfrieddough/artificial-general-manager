"""A bye is read off an absence, so a partial schedule must not produce one.

This is the only failure in these records that does not announce itself, which
is why it is the only one tested.
"""

from datetime import UTC, datetime

from fantasy_state.games import GameStatus, NflGame, TeamWeekStatus, WeekSchedule

KICKOFF = datetime(2026, 9, 13, 17, 0, tzinfo=UTC)


def _game(game_id: str, home: str, away: str) -> NflGame:
    return NflGame(
        game_id=game_id,
        season=2026,
        week=2,
        home_team=home,
        away_team=away,
        status=GameStatus.SCHEDULED,
        kickoff=KICKOFF,
    )


def test_team_with_a_game_reports_its_opponent() -> None:
    schedule = WeekSchedule(
        season=2026, week=2, games=(_game("g1", "KC", "PHI"),), complete=True
    )

    team_week = schedule.team_week("PHI")

    assert team_week.status is TeamWeekStatus.GAME
    assert team_week.opponent == "KC"


def test_team_absent_from_a_complete_week_is_on_bye() -> None:
    schedule = WeekSchedule(
        season=2026, week=2, games=(_game("g1", "KC", "PHI"),), complete=True
    )

    assert schedule.team_week("BUF").status is TeamWeekStatus.BYE


def test_team_absent_from_a_partial_week_is_unknown() -> None:
    schedule = WeekSchedule(
        season=2026, week=2, games=(_game("g1", "KC", "PHI"),), complete=False
    )

    team_week = schedule.team_week("BUF")

    assert team_week.status is TeamWeekStatus.UNKNOWN
    assert team_week.opponent is None
