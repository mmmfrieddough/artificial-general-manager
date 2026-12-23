import pytest
from fantasy_engine.playing_chance import Absence, Health, miss_chance
from fantasy_engine.position import Position


def test_a_healthy_player_is_likelier_to_miss_a_game_further_off() -> None:
    chances = [miss_chance(Health(Position.WR), ahead) for ahead in range(17)]
    assert chances[0] == 0.028
    assert chances == sorted(chances)
    assert chances[12] == chances[16] == pytest.approx(0.160)


def test_a_team_defence_misses_nothing() -> None:
    assert miss_chance(Health(Position.DST), 5) == 0.0


def test_a_reserve_minimum_is_certain_and_what_follows_is_not() -> None:
    player = Health(Position.RB, sits=1.0, reserve_games=3)
    assert [miss_chance(player, ahead) for ahead in range(5)] == [
        1.0,
        1.0,
        1.0,
        0.82,
        0.69,
    ]


def test_a_season_that_is_over_misses_every_game() -> None:
    assert miss_chance(Health(Position.RB, sits=1.0, season_over=True), 8) == 1.0


def test_a_doubt_weighs_staying_out_against_playing_through_it() -> None:
    player = Health(Position.WR, sits=0.5, absence=Absence.QUESTIONABLE)
    assert miss_chance(player, 0) == 0.5
    assert miss_chance(player, 1) == pytest.approx(0.5 * 0.37 + 0.5 * 0.10)


def test_a_long_absence_lasts_longer_than_a_new_one() -> None:
    new, long = (
        Health(Position.RB, sits=1.0, absence=absence)
        for absence in (Absence.OUT, Absence.OUT_MISSED_FOUR)
    )
    assert all(miss_chance(long, k) > miss_chance(new, k) for k in range(1, 9))
