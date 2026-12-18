"""The coming lines read from the wrong moment or from too few later weeks, or
missing a week, a club or a game."""

import copy
from collections.abc import Callable, Iterable

from fantasy_engine.coming_projections import Coming, coming_lines
from fantasy_engine.projection_model import DST_BASE, K, Season, State
from fantasy_engine.projection_steps import FULL, OVER, Change, Ratings
from fantasy_engine.projection_update import Game, Pending
from projection_league import (
    CLUBS,
    RB1,
    league,
    player,
    published,
    rerate,
    schedule,
)

WEEK = 2


def played_games(season: Season, played: int = WEEK) -> dict[int, dict[int, Game]]:
    """Every club's games through the played week, with more drives in it than
    in the weeks before."""
    games: dict[int, dict[int, Game]] = {}
    for week, pairs in schedule().items():
        for home, away in pairs:
            for club, opponent in ((home, away), (away, home)):
                if week <= played:
                    games.setdefault(club, {})[week] = Game(
                        week=week,
                        opponent=opponent,
                        over_at=season.game[(club, week)][2] + OVER,
                        drives=14 if week == played else 11,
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


def moment(season: Season, played: int = WEEK) -> float:
    """An hour after the played week's first game is over."""
    return season.game[(1, played)][2] + OVER + 3600.0


def full_pass(season: Season, week: int, at: float) -> list[Change]:
    """A pass rewriting enough kickers and D/STs for it to count as full, with
    its kickers added to a league that has eight."""
    kickers = [9000 + k for k in range(FULL)]
    season.positions.update(dict.fromkeys(kickers, K))
    return [
        Change(rewritten, week, at)
        for k, kicker in enumerate(kickers)
        for rewritten in (kicker, DST_BASE - 1 - k)
    ]


def coming(
    season: Season,
    state_at: Callable[[float], State],
    games: dict[int, dict[int, Game]],
    kept: dict[tuple[int, float], Ratings | None],
    rewrites: Iterable[Change] = (),
    played: int = WEEK,
) -> Coming | None:
    return coming_lines(
        season,
        played,
        moment(season, played),
        rewrites,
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

    def state_at(at: float) -> State:
        asked.append(at)
        return lines

    found = coming(season, state_at, played_games(season), kept)

    assert found is not None
    assert found.week == WEEK
    assert found.pending == {club: Pending(True, True, True, True) for club in CLUBS}
    assert {week for _, week in found.lines} == {3, 4, 5, 6}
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


def test_a_pass_not_yet_settled_is_predicted_from_the_lines_before_it() -> None:
    season, inputs = league()
    rerated = copy.deepcopy(inputs)
    rerate(rerated)
    before, after = published(season, inputs), published(season, rerated)
    games = played_games(season)
    now = moment(season)
    first = now - 300.0
    # A pass seen over two reads, the kickers and D/STs at the first and the
    # rest at `now`, which may not be its last.
    written = full_pass(season, WEEK + 1, first) + [
        Change(player(club, RB1), WEEK + 1, now) for club in CLUBS
    ]

    unwritten = coming(season, lambda at: before, games, {})
    moved = coming(season, lambda at: after, games, {})
    found = coming(
        season, lambda at: before if at < first else after, games, {}, written
    )

    assert unwritten is not None and moved is not None and found is not None
    assert moved.lines != unwritten.lines
    assert found.lines == unwritten.lines


def test_three_later_weeks_read_each_pass_from_the_lines_and_give_none() -> None:
    season, inputs = league()
    played = 3
    games = played_games(season, played)
    rerated = copy.deepcopy(inputs)
    rerate(rerated)
    base, after = published(season, inputs), published(season, rerated)
    over = moment(season, played) - 3600.0
    intake = full_pass(season, played + 1, over + 60.0)
    rating = full_pass(season, played + 1, over + 1800.0)

    def state_at(at: float) -> State:
        return after if at >= over + 1800.0 else base

    found = [
        coming(season, state_at, games, {}, rewrites, played=played)
        for rewrites in ([], intake, intake + rating)
    ]

    assert [None if c is None else c.pending[1] for c in found] == [
        Pending(True, True, True, True),
        Pending(False, True, True, True),
        Pending(False, False, True, True),
    ]
    assert all(c is not None and c.lines == {} for c in found)


def test_a_club_missing_a_game_has_no_steps() -> None:
    season, inputs = league()
    games = played_games(season)
    # A game of the week before the played one ESPN would not serve.
    opponent = games[1][WEEK - 1].opponent
    del games[1][WEEK - 1], games[opponent][WEEK - 1]

    state = published(season, inputs)

    found = coming(season, lambda at: state, games, {})

    assert found is not None
    assert {club for club, steps in found.pending.items() if steps is None} == {
        1,
        opponent,
    }
