"""The coming lines read from the wrong moment, or missing a week, a club or a
game."""

from fantasy_engine.coming_projections import Coming, coming_lines
from fantasy_engine.projection_model import K, Season, State
from fantasy_engine.projection_steps import OVER, Ratings
from fantasy_engine.projection_update import Game, Pending
from projection_league import CLUBS, league, published, schedule

WEEK = 3


def played_games(season: Season) -> dict[int, dict[int, Game]]:
    """Every club's games through the played week, with more drives in it than
    in the weeks before."""
    games: dict[int, dict[int, Game]] = {}
    for week, pairs in schedule().items():
        for home, away in pairs:
            for club, opponent in ((home, away), (away, home)):
                if week <= WEEK:
                    games.setdefault(club, {})[week] = Game(
                        week=week,
                        opponent=opponent,
                        over_at=season.game[(club, week)][2] + OVER,
                        drives=14 if week == WEEK else 11,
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
                        field_goal_attempts=2,
                        field_goals=(),
                    )
    return games


def moment(season: Season) -> float:
    """An hour after the played week's first game is over."""
    return season.game[(1, WEEK)][2] + OVER + 3600.0


def coming(
    season: Season,
    state: State,
    games: dict[int, dict[int, Game]],
    asked: list[float],
    kept: dict[tuple[int, float], Ratings | None],
) -> Coming | None:
    def state_at(at: float) -> State:
        asked.append(at)
        return state

    return coming_lines(
        season,
        WEEK,
        moment(season),
        [],
        state_at,
        games=games,
        passing={},
        results={},
        pregame={},
        fumble_history={},
        kept=kept,
    )


def differs(a: dict[int, float], b: dict[int, float]) -> bool:
    return any(abs(a.get(k, 0.0) - b.get(k, 0.0)) > 1e-6 for k in a.keys() | b.keys())


def test_every_week_after_the_played_one_comes_back_moved_by_its_games() -> None:
    season, inputs = league()
    lines = published(season, inputs)
    asked: list[float] = []
    kept: dict[tuple[int, float], Ratings | None] = {}

    found = coming(season, lines, played_games(season), asked, kept)

    assert found is not None
    assert found.week == WEEK
    assert found.pending == {club: Pending(True, True, True, True) for club in CLUBS}
    assert {week for _, week in found.lines} == {4, 5, 6}
    assert any(season.pos(player) == K for player, _ in found.lines)
    # 14 drives in the played game against 11 before move the club levels.
    assert any(
        differs(dict(stats), lines[key][2])
        for key, stats in found.lines.items()
        if key in lines
    )
    # The moment predicted from is read once, and kept only by the call.
    assert asked == [moment(season)]
    assert (WEEK, moment(season)) not in kept


def test_a_club_missing_a_game_has_no_steps() -> None:
    season, inputs = league()
    games = played_games(season)
    # A game of the week before the played one ESPN would not serve.
    opponent = games[1][WEEK - 1].opponent
    del games[1][WEEK - 1], games[opponent][WEEK - 1]

    found = coming(season, published(season, inputs), games, [], {})

    assert found is not None
    assert {club for club, steps in found.pending.items() if steps is None} == {
        1,
        opponent,
    }
