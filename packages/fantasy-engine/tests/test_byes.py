"""Which teams can no longer earn a first-round bye."""

import pytest
from fantasy_engine import Contender, bye_count, out_of_bye_race


def team(
    team_id: int,
    wins: int,
    losses: int,
    *,
    left: int,
    division: int = 0,
    ties: int = 0,
) -> Contender:
    return Contender(
        team_id=team_id,
        division_id=division,
        wins=wins,
        losses=losses,
        ties=ties,
        games_left=left,
    )


@pytest.mark.parametrize(
    ("playoff_teams", "byes"), [(0, 0), (2, 0), (3, 1), (4, 0), (5, 3), (6, 2), (8, 0)]
)
def test_byes_fill_the_first_round_out_to_a_power_of_two(
    playoff_teams: int, byes: int
) -> None:
    assert bye_count(playoff_teams) == byes


def test_a_team_level_on_its_best_record_is_still_in_the_race() -> None:
    # Points break the tie, and the points still to come cannot be known.
    teams = [team(1, 8, 4, left=2), team(2, 6, 6, left=2)]

    assert out_of_bye_race(teams, byes=1) == frozenset()


def test_a_team_out_of_reach_of_every_bye_is_out() -> None:
    teams = [
        team(1, 9, 3, left=2),
        team(2, 9, 3, left=2),
        team(3, 6, 6, left=2),
        team(4, 7, 5, left=2),
    ]

    # Team 3 tops out at 8-6, below both 9-3 teams already, so with two byes
    # it is out; team 4 can reach 9-5 and stays in.
    assert out_of_bye_race(teams, byes=2) == {3}


def test_a_tie_counts_half_a_win() -> None:
    # 8-4-2 and 9-5-0 are the same percentage, so neither is ahead.
    teams = [team(1, 8, 4, left=0, ties=2), team(2, 9, 5, left=0)]

    assert out_of_bye_race(teams, byes=1) == frozenset()


def test_a_team_that_can_still_win_its_division_is_judged_by_the_other_winners() -> (
    None
):
    teams = [
        team(1, 4, 8, left=2, division=0),
        team(2, 3, 9, left=2, division=0),
        team(3, 11, 1, left=2, division=1),
        team(4, 10, 2, left=2, division=1),
        team(5, 11, 1, left=2, division=2),
    ]

    # Team 1 can still take division 0, and only two other divisions hold a
    # team ahead of it, so it can seed third behind their winners. Two byes are
    # out of its reach and three are not.
    assert 1 not in out_of_bye_race(teams, byes=3)
    assert 1 in out_of_bye_race(teams, byes=2)


def test_a_wild_card_never_seeds_above_a_division_winner() -> None:
    teams = [
        team(1, 11, 1, left=2, division=0),
        team(2, 8, 4, left=2, division=0),
        team(3, 3, 9, left=2, division=1),
        team(4, 2, 10, left=2, division=1),
    ]

    # Team 2 can finish ahead of both teams in the other division, but not
    # ahead of team 1, so it is a wild card at best and seeds third.
    assert out_of_bye_race(teams, byes=2) == {2}


def test_a_wild_card_can_reach_a_bye_where_there_are_more_byes_than_divisions() -> None:
    teams = [
        team(1, 11, 1, left=2, division=0),
        team(2, 9, 3, left=2, division=0),
        team(3, 3, 9, left=2, division=1),
        team(4, 2, 10, left=2, division=1),
    ]

    assert 2 not in out_of_bye_race(teams, byes=3)


def test_nothing_is_out_before_a_game_is_scheduled() -> None:
    teams = [team(1, 0, 0, left=0), team(2, 0, 0, left=0)]

    assert out_of_bye_race(teams, byes=1) == frozenset()


def test_a_wild_card_seeds_below_every_division_winner_and_every_wild_card_ahead() -> (
    None
):
    teams = [
        team(1, 11, 1, left=2, division=0),
        team(2, 10, 2, left=2, division=0),
        team(3, 5, 7, left=2, division=0),
        team(4, 6, 6, left=2, division=1),
        team(5, 5, 7, left=2, division=1),
    ]

    # Team 3 cannot win its division, so both division winners seed above it,
    # and whichever of teams 1 and 2 misses division 0 is a wild card above it
    # too: three seeds, and three byes out of its reach.
    assert 3 in out_of_bye_race(teams, byes=3)
