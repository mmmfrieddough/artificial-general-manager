"""Season odds drive which moves look worth making, so a seeding rule applied
wrongly or a bracket walked wrongly sends every decision built on them the
wrong way."""

import itertools
import math
from dataclasses import replace
from statistics import NormalDist
from time import monotonic

import pytest
from fantasy_engine import (
    Fixture,
    Position,
    Result,
    Season,
    Starter,
    TeamOdds,
    TeamScore,
    Winner,
    compare_seasons,
    lineup_score,
    matchup_score,
    season_odds,
)

LAST_WEEK = 14
SEMIFINAL = 15
FINAL = 16

MEANS = {
    (LAST_WEEK, 1): 110.0,
    (LAST_WEEK, 2): 104.0,
    (LAST_WEEK, 3): 98.0,
    (LAST_WEEK, 4): 101.0,
    (SEMIFINAL, 1): 108.0,
    (SEMIFINAL, 2): 103.0,
    (SEMIFINAL, 3): 106.0,
    (SEMIFINAL, 4): 99.0,
    (FINAL, 1): 107.0,
    (FINAL, 2): 109.0,
    (FINAL, 3): 102.0,
    (FINAL, 4): 100.0,
}
SPREAD = 18.0


def won(period: int, home: int, away: int, home_points: float = 100.0) -> Result:
    return Result(
        period=period,
        home=home,
        away=away,
        home_points=home_points,
        away_points=100.0,
        winner=Winner.HOME,
    )


def scores(spread: float = SPREAD) -> dict[tuple[int, int], TeamScore]:
    return {key: TeamScore(mean, spread) for key, mean in MEANS.items()}


def round_robin() -> list[Result]:
    """Team 1 beat everyone, 2 beat 3 and 4, 3 beat 4, and each winner's
    points set a points-for order wide enough that one more week cannot cross
    it."""
    return [
        won(11, 1, 2, home_points=400.0),
        won(12, 1, 3, home_points=400.0),
        won(13, 1, 4, home_points=400.0),
        won(11, 2, 3, home_points=300.0),
        won(12, 2, 4, home_points=300.0),
        won(13, 3, 4, home_points=200.0),
    ]


def four_teams(**changes: object) -> Season:
    fields: dict[str, object] = {
        "divisions": dict.fromkeys((1, 2, 3, 4), 0),
        "played": round_robin(),
        "to_play": [Fixture(LAST_WEEK, 1, 2), Fixture(LAST_WEEK, 3, 4)],
        "playoff_periods": [SEMIFINAL, FINAL],
        "scores": scores(),
        "playoff_teams": 3,
        "tiebreaker": "TOTAL_POINTS_SCORED",
        "reseed": False,
    }
    fields.update(changes)
    return Season(**fields)  # type: ignore[arg-type]


def beats(period: int, one: int, other: int) -> float:
    margin = MEANS[(period, one)] - MEANS[(period, other)]
    return NormalDist().cdf(margin / math.hypot(SPREAD, SPREAD))


def exact() -> dict[int, tuple[float, float, float]]:
    """Every team's playoff, bye and title chance, enumerated."""
    points_for = {1: 1200.0, 2: 800.0, 3: 400.0, 4: 300.0}
    odds = {team: [0.0, 0.0, 0.0] for team in points_for}
    for first, second in itertools.product((True, False), repeat=2):
        wins = {1: 3, 2: 2, 3: 1, 4: 0}
        wins[1 if first else 2] += 1
        wins[3 if second else 4] += 1
        chance = (beats(LAST_WEEK, 1, 2) if first else beats(LAST_WEEK, 2, 1)) * (
            beats(LAST_WEEK, 3, 4) if second else beats(LAST_WEEK, 4, 3)
        )
        seeds = sorted(points_for, key=lambda team: (-wins[team], -points_for[team]))
        top, two, three = seeds[:3]
        for team in (top, two, three):
            odds[team][0] += chance
        odds[top][1] += chance
        for finalist, reached in (
            (two, beats(SEMIFINAL, two, three)),
            (three, beats(SEMIFINAL, three, two)),
        ):
            odds[finalist][2] += chance * reached * beats(FINAL, finalist, top)
            odds[top][2] += chance * reached * beats(FINAL, top, finalist)
    return {team: (a, b, c) for team, (a, b, c) in odds.items()}


def test_playing_the_season_out_lands_on_the_enumerated_answer() -> None:
    odds = season_odds(four_teams(), runs=40_000, seed=7)

    expected = exact()
    for team in odds.teams:
        playoffs, bye, title = expected[team.team_id]
        assert team.playoffs == pytest.approx(playoffs, abs=0.015)
        assert team.bye == pytest.approx(bye, abs=0.015)
        assert team.title == pytest.approx(title, abs=0.015)


def test_the_same_season_and_seed_give_the_same_odds() -> None:
    assert season_odds(four_teams(), runs=500, seed=3) == season_odds(
        four_teams(), runs=500, seed=3
    )


def test_a_team_s_luck_is_its_own_so_changing_another_s_leaves_it_alone() -> None:
    """Team 4 cannot reach the final, so lifting its final-week score changes
    nothing for anyone."""
    lifted = scores()
    lifted[(FINAL, 4)] = TeamScore(160.0, SPREAD)

    assert season_odds(four_teams(scores=lifted), runs=500, seed=3) == season_odds(
        four_teams(), runs=500, seed=3
    )


def by_team(season: Season, runs: int = 1) -> dict[int, tuple[float, float, float]]:
    return {
        team.team_id: (team.playoffs, team.bye, team.title)
        for team in season_odds(season, runs=runs, seed=1).teams
    }


def finished(results: list[Result], **changes: object) -> Season:
    """A regular season with nothing left to play and a one-team field, so the
    title goes to whoever is seeded first."""
    teams = {team for result in results for team in (result.home, result.away)}
    fields: dict[str, object] = {
        "divisions": dict.fromkeys(teams, 0),
        "played": results,
        "to_play": [],
        "playoff_periods": [],
        "scores": {},
        "playoff_teams": 1,
        "tiebreaker": "TOTAL_POINTS_SCORED",
        "reseed": False,
    }
    fields.update(changes)
    return Season(**fields)  # type: ignore[arg-type]


def champion(season: Season) -> int:
    (team,) = (team for team, (_, _, title) in by_team(season).items() if title == 1)
    return team


def test_points_against_breaks_a_tie_for_the_team_that_allowed_more() -> None:
    results = [
        Result(1, 1, 3, 120.0, 90.0, Winner.HOME),
        Result(1, 2, 4, 110.0, 105.0, Winner.HOME),
    ]

    assert champion(finished(results, tiebreaker="TOTAL_POINTS_AGAINST")) == 2
    assert champion(finished(results, tiebreaker="TOTAL_POINTS_SCORED")) == 1


def test_head_to_head_decides_a_tie_between_teams_that_met() -> None:
    """Teams 1 and 2 finish 2-1. Team 2 won their meeting; team 1 outscored
    everyone."""
    results = [
        Result(1, 2, 1, 100.0, 90.0, Winner.HOME),
        Result(2, 1, 3, 300.0, 50.0, Winner.HOME),
        Result(3, 1, 4, 300.0, 50.0, Winner.HOME),
        Result(2, 2, 4, 100.0, 90.0, Winner.HOME),
        Result(3, 4, 2, 100.0, 90.0, Winner.HOME),
    ]

    assert champion(finished(results, tiebreaker="H2H_RECORD")) == 2
    assert champion(finished(results, tiebreaker="TOTAL_POINTS_SCORED")) == 1


def test_head_to_head_is_skipped_when_the_tied_teams_met_unequally() -> None:
    """Teams 1, 2 and 3 finish 3-2. Team 2 leads head to head, but 1 and 2 met
    twice while every other pair met once, so points for decides."""
    results = [
        Result(1, 2, 1, 100.0, 90.0, Winner.HOME),
        Result(2, 2, 1, 100.0, 90.0, Winner.HOME),
        Result(3, 1, 3, 300.0, 50.0, Winner.HOME),
        Result(4, 3, 2, 100.0, 90.0, Winner.HOME),
        Result(5, 1, 4, 300.0, 50.0, Winner.HOME),
        Result(6, 1, 4, 300.0, 50.0, Winner.HOME),
        Result(5, 2, 4, 100.0, 90.0, Winner.HOME),
        Result(6, 4, 2, 100.0, 90.0, Winner.HOME),
        Result(7, 3, 4, 100.0, 90.0, Winner.HOME),
        Result(8, 3, 4, 100.0, 90.0, Winner.HOME),
        Result(9, 4, 3, 100.0, 90.0, Winner.HOME),
    ]

    assert champion(finished(results, tiebreaker="H2H_RECORD")) == 1


def test_the_tiebreakers_restart_after_each_seed_is_taken() -> None:
    """Teams 1, 2 and 3 finish 1-1, each beating one of the others, so head to
    head leaves all three level and points for seeds team 1. Between the two
    left, head to head applies again and team 2, which beat team 3, goes ahead
    of a team 3 that outscored it."""
    results = [
        Result(1, 1, 2, 300.0, 50.0, Winner.HOME),
        Result(2, 2, 3, 60.0, 50.0, Winner.HOME),
        Result(3, 3, 1, 200.0, 100.0, Winner.HOME),
    ]
    season = finished(
        results,
        tiebreaker="H2H_RECORD",
        playoff_teams=2,
        playoff_periods=[SEMIFINAL],
        scores={(SEMIFINAL, team): TeamScore(100.0, SPREAD) for team in (1, 2, 3)},
    )

    playoffs = {team: odds[0] for team, odds in by_team(season).items()}
    assert playoffs == {1: 1.0, 2: 1.0, 3: 0.0}


def test_division_winners_are_seeded_ahead_of_a_better_record() -> None:
    results = [
        won(1, 1, 2),
        won(2, 1, 3),
        won(3, 1, 4),
        won(1, 2, 3),
        won(2, 2, 4),
        won(3, 3, 4),
    ]
    season = finished(
        results,
        divisions={1: 0, 2: 0, 3: 1, 4: 1},
        playoff_teams=2,
        playoff_periods=[SEMIFINAL],
        scores={(SEMIFINAL, team): TeamScore(100.0, SPREAD) for team in (1, 2, 3, 4)},
    )

    playoffs = {team: odds[0] for team, odds in by_team(season).items()}
    assert playoffs == {1: 1.0, 2: 0.0, 3: 1.0, 4: 0.0}


def test_a_decided_playoff_matchup_is_kept_rather_than_replayed() -> None:
    season = four_teams(
        to_play=[],
        played=[*round_robin(), won(LAST_WEEK, 1, 2), won(LAST_WEEK, 3, 4)],
        seeds=[1, 2, 3, 4],
        playoff_results=[won(SEMIFINAL, 3, 2)],
    )

    odds = by_team(season, runs=2_000)
    assert odds[2][2] == 0.0
    assert odds[1][2] + odds[3][2] == pytest.approx(1.0)


def test_reseeding_sends_the_top_seed_against_the_lowest_left() -> None:
    """Six teams, two byes. Seed 6 upsets 3 and seed 4 beats 5 in the first
    round, and 4 is unbeatable in the second. Following the bracket, the 1 seed
    meets 4 and goes out; reseeded, it meets 6 and goes on to win. A level
    matchup goes to the higher seed."""
    teams = range(1, 7)
    rounds = [20, 21, 22]
    means = {(period, team): 100.0 for period in rounds for team in teams}
    means[(20, 6)] = 200.0
    means[(21, 4)] = 200.0
    season = Season(
        divisions=dict.fromkeys(teams, 0),
        played=[],
        to_play=[],
        playoff_periods=rounds,
        scores={key: TeamScore(mean, 0.0) for key, mean in means.items()},
        playoff_teams=6,
        tiebreaker="TOTAL_POINTS_SCORED",
        reseed=False,
        seeds=list(teams),
    )

    assert champion(season) == 2
    assert champion(replace(season, reseed=True)) == 1


def test_a_bracket_the_playoff_periods_do_not_fit_is_refused() -> None:
    with pytest.raises(ValueError, match="plays 2 rounds"):
        season_odds(four_teams(playoff_periods=[SEMIFINAL]), runs=1, seed=0)


def by_id(season: Season, runs: int = 500) -> dict[int, TeamOdds]:
    odds = season_odds(season, runs=runs, seed=3, detail=True)
    return {team.team_id: team for team in odds.teams}


def test_the_detail_is_counted_only_when_asked_for_and_moves_no_odds() -> None:
    plain = season_odds(four_teams(), runs=500, seed=3)
    detailed = season_odds(four_teams(), runs=500, seed=3, detail=True)

    for summary, full in zip(plain.teams, detailed.teams, strict=True):
        assert (summary.playoffs, summary.bye, summary.title) == (
            full.playoffs,
            full.bye,
            full.title,
        )
        assert (summary.wins, summary.finish, summary.opponents) == ((), (), ())
        assert full.finish


def test_a_matchup_set_at_its_own_chance_plays_out_as_though_nothing_were_set() -> None:
    unset = by_id(four_teams())
    natural = by_id(four_teams(chances={(LAST_WEEK, 1): beats(LAST_WEEK, 1, 2)}))

    for team, odds in unset.items():
        same = natural[team]
        assert (odds.finish, odds.wins, odds.advanced) == (
            same.finish,
            same.wins,
            same.advanced,
        )
        assert odds.points_for == pytest.approx(same.points_for)


def test_a_matchup_set_to_a_result_always_goes_that_way() -> None:
    odds = by_id(four_teams(chances={(LAST_WEEK, 2): 1.0}))

    assert odds[1].wins == ((3.0, 1.0),)
    assert odds[2].wins == ((3.0, 1.0),)


def test_a_set_chance_is_how_often_the_matchup_goes_that_way() -> None:
    odds = by_id(four_teams(chances={(LAST_WEEK, 4): 0.7}), runs=4_000)

    # Team 4 has won nothing, so a win is the set matchup.
    assert dict(odds[4].wins)[1.0] == pytest.approx(0.7, abs=0.03)


def test_a_result_set_against_the_scores_carries_the_points_with_it() -> None:
    """Points for decides a tie for a seed, so the side set to win scores more
    than its luck alone gave it. With equal spreads the two sides' total is
    what the result says nothing about, and it stays as drawn."""
    unset = by_id(four_teams(), runs=2_000)
    upset = by_id(four_teams(chances={(LAST_WEEK, 2): 1.0}), runs=2_000)

    assert upset[2].points_for > unset[2].points_for
    assert upset[1].points_for < unset[1].points_for
    assert upset[1].points_for + upset[2].points_for == pytest.approx(
        unset[1].points_for + unset[2].points_for
    )


def test_a_long_shot_set_to_win_still_outscores_the_side_it_beats() -> None:
    """Twelve combined spreads behind, far past where a margin counted from
    the bottom of its range runs out of precision."""
    season = Season(
        divisions={1: 0, 2: 0},
        played=[],
        to_play=[Fixture(1, 1, 2)],
        playoff_periods=[2],
        scores={
            (1, 1): TeamScore(0.0, 5.0),
            (1, 2): TeamScore(140.0, 10.0),
            (2, 1): TeamScore(100.0, 10.0),
            (2, 2): TeamScore(100.0, 10.0),
        },
        playoff_teams=2,
        tiebreaker="TOTAL_POINTS_SCORED",
        reseed=False,
        chances={(1, 1): 1.0},
    )

    odds = by_id(season)

    assert odds[1].wins == ((1.0, 1.0),)
    assert odds[1].points_for > odds[2].points_for


def test_a_playoff_chance_holds_in_whichever_matchup_the_team_plays() -> None:
    """The top seed has the bye, so set to win the final it takes every title."""
    assert by_id(four_teams(chances={(FINAL, 1): 1.0}))[1].title == 1.0


def test_two_set_chances_for_one_matchup_have_to_agree() -> None:
    with pytest.raises(ValueError, match="do not add up to 1"):
        season_odds(
            four_teams(chances={(LAST_WEEK, 1): 0.7, (LAST_WEEK, 2): 0.7}),
            runs=1,
            seed=0,
        )


def test_two_set_chances_that_meet_in_the_playoffs_have_to_agree() -> None:
    """Seeds 2 and 3 are teams 2 and 3, which meet in the semifinal."""
    with pytest.raises(ValueError, match="do not add up to 1"):
        season_odds(
            four_teams(chances={(SEMIFINAL, 2): 0.8, (SEMIFINAL, 3): 0.8}),
            runs=50,
            seed=0,
        )


def test_every_place_and_round_adds_up_across_the_league() -> None:
    odds = by_id(four_teams())

    for place in range(len(odds)):
        assert sum(team.finish[place] for team in odds.values()) == pytest.approx(1.0)
    for team in odds.values():
        assert sum(team.finish) == pytest.approx(1.0)
        assert team.playoffs == pytest.approx(sum(team.finish[:3]))
        assert team.bye == team.finish[0]
        assert team.advanced[-1] == team.title
        for opponents in team.opponents:
            assert all(opponent.beaten <= opponent.met for opponent in opponents)


def test_the_top_seed_comes_through_its_bye_to_meet_the_semifinal_s_winner() -> None:
    top = by_id(four_teams())[1]

    assert top.advanced[0] == 1.0
    assert top.opponents[0] == ()
    met = {opponent.team_id: opponent.met for opponent in top.opponents[1]}
    assert met.keys() == {2, 3}
    assert sum(met.values()) == pytest.approx(1.0)


def test_a_lineup_s_spread_leaves_out_a_starter_projected_for_nothing() -> None:
    with_zero = lineup_score([Starter(Position.QB, 20.0), Starter(Position.WR, 0.0)])
    without = lineup_score([Starter(Position.QB, 20.0)])

    assert with_zero == without
    assert with_zero.mean == 20.0


QUARTERBACK = Starter(Position.QB, 20.0, club=1, facing=2)
RECEIVER = Starter(Position.WR, 15.0, club=1, facing=2)


def test_teammates_in_one_game_widen_a_lineup_s_spread() -> None:
    stacked = lineup_score([QUARTERBACK, RECEIVER])
    apart = lineup_score([QUARTERBACK, replace(RECEIVER, club=3, facing=4)])

    assert stacked.mean == apart.mean == 35.0
    assert stacked.spread > apart.spread


def test_the_same_clubs_in_two_weeks_are_two_games() -> None:
    two_weeks = matchup_score([lineup_score([QUARTERBACK]), lineup_score([RECEIVER])])

    assert two_weeks.spread == pytest.approx(
        math.hypot(lineup_score([QUARTERBACK]).spread, lineup_score([RECEIVER]).spread)
    )


@pytest.mark.parametrize(
    ("chances", "played"),
    [
        ({(SEMIFINAL, 1): 1.0}, []),
        ({(FINAL, 4): 1.0}, []),
        ({(SEMIFINAL, 2): 1.0}, [won(SEMIFINAL, 3, 2)]),
    ],
    ids=["the top seed's bye", "a team outside the field", "a decided matchup"],
)
def test_a_playoff_chance_no_run_plays_changes_nothing(
    chances: dict[tuple[int, int], float], played: list[Result]
) -> None:
    unset = four_teams(playoff_results=played)

    odds = season_odds(
        four_teams(chances=chances, playoff_results=played), runs=500, seed=3
    )

    assert odds == season_odds(unset, runs=500, seed=3)


@pytest.mark.parametrize(
    ("changes", "said"),
    [
        ({"chances": {(LAST_WEEK, 9): 1.0}}, "team 9 is not in this league"),
        ({"chances": {(13, 1): 1.0}}, "team 1 has no matchup still to be played"),
        (
            {"scores": {k: v for k, v in scores().items() if k != (LAST_WEEK, 3)}},
            "no score for team 3 in period 14",
        ),
    ],
)
def test_a_season_that_cannot_be_played_as_given_is_refused_when_built(
    changes: dict[str, object], said: str
) -> None:
    with pytest.raises(ValueError, match=said):
        four_teams(**changes)


def test_a_season_compared_with_itself_changes_nothing_and_errs_nothing() -> None:
    compared = compare_seasons(
        four_teams(), four_teams(), runs=500, seed=3, detail=True
    )

    alone = season_odds(four_teams(), runs=500, seed=3, detail=True)
    assert compared.first == compared.second == alone.teams
    for errors in compared.errors:
        assert (errors.playoffs, errors.bye, errors.title, errors.points_for) == (
            0.0,
            0.0,
            0.0,
            0.0,
        )
        assert set(errors.finish) | set(errors.advanced) == {0.0}
        assert {error for _, error in errors.wins} == {0.0}
        assert {
            error
            for opponents in errors.opponents
            for opponent in opponents
            for error in (opponent.met, opponent.beaten)
        } <= {0.0}


def test_each_side_of_a_comparison_plays_out_as_it_would_alone() -> None:
    changed = four_teams(chances={(LAST_WEEK, 2): 1.0})

    plain = compare_seasons(four_teams(), changed, runs=500, seed=3)
    detailed = compare_seasons(four_teams(), changed, runs=500, seed=3, detail=True)

    assert plain.first == season_odds(four_teams(), runs=500, seed=3).teams
    assert plain.second == season_odds(changed, runs=500, seed=3).teams
    assert detailed.second == season_odds(changed, runs=500, seed=3, detail=True).teams


def test_a_change_every_run_makes_the_same_way_carries_no_error() -> None:
    """The top seed always has the bye, so it plays every final."""
    compared = compare_seasons(
        four_teams(chances={(FINAL, 1): 1.0}),
        four_teams(chances={(FINAL, 1): 0.0}),
        runs=500,
        seed=3,
    )

    top = (compared.first[0], compared.second[0], compared.errors[0])
    assert [odds.title for odds in top] == [1.0, 0.0, 0.0]


def test_a_change_s_error_comes_from_the_runs_it_changes() -> None:
    """The top seed wins every final in the first season and about half in the
    second, so the change is 1 in the runs it loses there and 0 elsewhere."""
    compared = compare_seasons(
        four_teams(chances={(FINAL, 1): 1.0}),
        four_teams(chances={(FINAL, 1): 0.5}),
        runs=2_000,
        seed=3,
    )

    lost = 1.0 - compared.second[0].title
    assert compared.errors[0].title == pytest.approx(
        math.sqrt(lost * (1.0 - lost) / 2_000)
    )


def test_a_small_change_is_measured_more_finely_than_either_side() -> None:
    """A point more for team 2 in the final flips only the finals it decides,
    so the change's error is far below what either title chance carries."""
    nudged = scores()
    nudged[(FINAL, 2)] = TeamScore(MEANS[(FINAL, 2)] + 1.0, SPREAD)

    compared = compare_seasons(
        four_teams(scores=nudged), four_teams(), runs=4_000, seed=3
    )

    title = compared.first[1].title
    assert compared.errors[1].title < math.sqrt(title * (1 - title) / 4_000) / 3
    assert compared.first[1].title > compared.second[1].title


def test_a_change_and_its_error_cover_what_either_season_reaches() -> None:
    """Team 2 can finish on two or three wins unless it is set to win."""
    compared = compare_seasons(
        four_teams(),
        four_teams(chances={(LAST_WEEK, 2): 1.0}),
        runs=500,
        seed=3,
        detail=True,
    )

    first, second, errors = (
        side[1] for side in (compared.first, compared.second, compared.errors)
    )
    assert [total for total, _ in first.wins] == [2.0, 3.0]
    assert [total for total, _ in errors.wins] == [2.0, 3.0]
    assert second.wins == ((3.0, 1.0),)
    assert [[one.team_id for one in round_] for round_ in first.opponents] == [
        [one.team_id for one in round_] for round_ in errors.opponents
    ]


def test_a_season_is_compared_with_itself_a_week_later() -> None:
    """The earlier season is certain to play the last week as the later one has
    it, so only a playoff drawn differently could set them apart."""
    results = [won(LAST_WEEK, 1, 2), won(LAST_WEEK, 3, 4)]
    earlier = four_teams(chances={(LAST_WEEK, 1): 1.0, (LAST_WEEK, 3): 1.0})
    later = four_teams(played=[*round_robin(), *results], to_play=[])

    compared = compare_seasons(later, earlier, runs=500, seed=3)

    assert [(team.playoffs, team.bye, team.title) for team in compared.first] == [
        (team.playoffs, team.bye, team.title) for team in compared.second
    ]
    assert compared.first == season_odds(later, runs=500, seed=3).teams


def test_no_run_starts_after_the_deadline_but_the_first() -> None:
    passed = monotonic() - 1.0

    assert season_odds(four_teams(), runs=500, seed=3, deadline=passed).runs == 1
    compared = compare_seasons(
        four_teams(), four_teams(), runs=500, seed=3, deadline=passed
    )
    assert compared.runs == 1


def test_seasons_of_different_leagues_are_not_compared() -> None:
    with pytest.raises(ValueError, match="not the same league's"):
        compare_seasons(four_teams(), finished([won(13, 1, 2)]), runs=10, seed=1)
    with pytest.raises(ValueError, match="not the same league's"):
        compare_seasons(four_teams(), four_teams(playoff_teams=4), runs=10, seed=1)
