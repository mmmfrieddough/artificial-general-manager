"""The coming lines read from the wrong moment, or missing a week or a club."""

from fantasy_engine.coming_projections import coming_lines
from fantasy_engine.projection_model import Inversion, K, State
from fantasy_engine.projection_steps import OVER
from fantasy_engine.projection_update import Game, Pending
from projection_league import CLUBS, league, published, schedule

WEEK = 3


def test_every_week_after_the_played_one_comes_back_moved_by_its_games() -> None:
    season, inputs = league()
    lines = published(season, inputs)
    games: dict[int, dict[int, Game]] = {}
    for week, pairs in schedule().items():
        for home, away in pairs:
            for club, opponent in ((home, away), (away, home)):
                if week <= WEEK:
                    drives = 14 if week == WEEK else 11
                    games.setdefault(club, {})[week] = Game(
                        week=week,
                        opponent=opponent,
                        over_at=season.game[(club, week)][2] + OVER,
                        drives=drives,
                        passing_tds=2,
                        rushing_tds=1,
                        other_tds=0,
                        two_point_tries=0,
                        attempts=34,
                        completions=22,
                        carries=25,
                        passing_yards=240.0,
                        rushing_yards=105.0,
                        interceptions=1,
                        scrimmage_plays=63,
                    )
    now = season.game[(1, WEEK)][2] + OVER + 3600.0
    asked: list[float] = []

    def state_at(at: float) -> State:
        asked.append(at)
        return lines

    inversions: dict[tuple[int, float], Inversion | None] = {}
    coming = coming_lines(
        season,
        WEEK,
        now,
        [],
        state_at,
        games=games,
        passing={},
        results={},
        pregame={},
        fumble_history={},
        inversions=inversions,
    )

    assert coming is not None
    assert coming.week == WEEK
    assert coming.pending == {club: Pending(True, True, True, True) for club in CLUBS}
    assert {week for _, week in coming.lines} == {4, 5, 6}
    assert any(season.pos(player) == K for player, _ in lines)
    assert all(season.pos(player) != K for player, _ in coming.lines)
    # 14 drives in the played game against 11 before move the club levels.
    moved = [
        key
        for key, (_, points) in coming.lines.items()
        if key in lines and abs(points - lines[key][0]) > 1e-6
    ]
    assert moved
    # The moment predicted from is inverted once and kept for the next call.
    assert asked == [now]
    assert inversions[(WEEK, now)] is not None
