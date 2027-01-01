"""A single set of NFL draws must explain every lineup and the final bracket."""

from dataclasses import dataclass, field, replace
from typing import Self

import numpy as np
import pytest
from fantasy_engine import (
    Fixture,
    Position,
    Result,
    Season,
    Starter,
    TeamScore,
    Winner,
    season_odds,
)
from fantasy_engine.game_season import (
    GameSeason,
    Lines,
    ScoredBatch,
    Scores,
    Week,
    compare_scores,
    draw_scores,
    game_odds,
    tie_share,
)
from fantasy_engine.nfl_draws import (
    Absences,
    Branch,
    Counts,
    SplitForecast,
    draw_nfl,
)
from fantasy_engine.scoring import ScoringRule
from fantasy_engine.season_odds import TIEBREAKERS
from fantasy_engine.uncertain_week import Candidate


@dataclass
class Box:
    lines: Lines
    drives: tuple[int, int] = (4, 3)


@dataclass
class Game:
    key: str
    recorded: Lines = ({11: {53: 2}}, {})
    absent: frozenset[int] = frozenset()
    draws: list[int] = field(default_factory=list)

    @property
    def positions(self) -> dict[int, int]:
        return {11: 3, 12: 3, 21: 4}

    def without(self, absent: frozenset[int]) -> Self:
        return replace(self, absent=absent)

    def draw(self, run: int, seed: int) -> Box:
        self.draws.append(run)
        catches = 1 + (run + seed) % 3
        if 11 in self.absent:
            return Box(({12: {53: 5}}, {21: {53: catches}}))
        return Box(({11: {53: catches}, 12: {53: 1}}, {21: {53: catches}}))


def plan(sits: float = 0, locked: bool = False) -> GameSeason:
    first = Candidate(11, frozenset({2}), Starter(Position.WR, 10), sits, locked)
    backup = Candidate(12, frozenset({2}), Starter(Position.WR, 5), 0)
    opponent = Candidate(21, frozenset({2}), Starter(Position.TE, 8), 0)
    season = Season(
        {1: 0, 2: 0},
        [],
        [Fixture(1, 1, 2)],
        [2],
        {(period, t): TeamScore(0, 0) for period in (1, 2) for t in (1, 2)},
        2,
        TIEBREAKERS[0],
        False,
    )
    weeks = [
        Week(w, 1 if w <= 2 else 2, {1: [first, backup], 2: [opponent]})
        for w in (1, 2, 3)
    ]
    return GameSeason(season, weeks, {2: 1}, {53: ScoringRule(1, {4: 2})})


def games() -> dict[int, list[Game]]:
    return {i: [Game(str(i))] for i in (1, 2, 3)}


def one_receiver(original: GameSeason, index: int) -> GameSeason:
    return replace(
        original,
        weeks=[
            replace(w, rosters={1: [w.rosters[1][index]], 2: w.rosters[2]})
            for w in original.weeks
        ],
    )


def test_games_are_shared_across_teams_weeks_and_lineup_choices() -> None:
    original = plan()
    bench = one_receiver(original, 1)
    forecasts = games()
    a, b = draw_scores([original, bench], forecasts, runs=6, seed=0)
    assert all(g.draws == list(range(6)) for (g,) in forecasts.values())
    assert a.points[1, 1].tolist() == [6, 8, 10] * 2
    assert b.points[1, 1].tolist() == [2] * 6
    assert a.points[1, 2].tolist() == b.points[1, 2].tolist() == [4, 8, 12] * 2
    outcomes = game_odds(a, detail=True)
    assert outcomes.teams[0].wins == ((0, 1 / 3), (0.5, 1 / 3), (1, 1 / 3))
    assert outcomes.teams[0].points_for == 8
    compared = compare_scores(a, b, detail=True)
    assert compared.first[0].title == outcomes.teams[0].title
    assert compared.second[0].title == 0
    assert compared.errors[0].title > 0
    assert compare_scores(a, a, detail=True).errors[0].title == 0


def test_absences_change_both_workload_and_starters_and_survive_slicing() -> None:
    p = plan(0.5)
    (whole,) = draw_scores([p], games(), runs=60, seed=7)
    (part,) = draw_scores([p], games(), runs=41, seed=7, start=19)
    for key, array in whole.points.items():
        np.testing.assert_array_equal(array[19:], part.points[key])
    # The backup gets all five catches only on a run where the starter sits.
    assert set(whole.points[2, 1]) == {3, 4, 5}
    (out,) = draw_scores([plan(1)], games(), runs=3, seed=0)
    (locked,) = draw_scores([plan(1, True)], games(), runs=3, seed=0)
    assert out.points[2, 1].tolist() == [5] * 3
    assert locked.points[2, 1].tolist() == [2] * 3


@dataclass
class Usage(Game):
    """Everyone who plays catches what he is given, drawn by the block."""

    catches: dict[int, int] = field(default_factory=dict)

    def draw_batch(
        self, runs: range, seed: int, absent: Absences
    ) -> tuple[dict[int, dict[int, Counts]], Counts]:
        self.draws += runs
        n = len(runs)
        caught = {
            player: {
                53: np.full(n, count, np.int16) * ~absent.get(player, np.zeros(n, bool))
            }
            for player, count in self.catches.items()
        }
        return caught, np.full((n, 2), self.catches[21], np.int16)


def test_a_game_and_its_lineups_follow_who_plays() -> None:
    (week,) = plan(0.5).weeks[:1]
    first, backup = week.rosters[1]
    # He is projected for nothing now, and his backup for nothing where he plays.
    first = replace(first, starter=Starter(Position.WR, 0))
    when = frozenset({11})
    original = replace(
        plan(),
        weeks=[
            replace(
                week,
                rosters={1: [first, backup], 2: week.rosters[2]},
                branches=(Branch(when, frozenset(), {11: 10, 12: 0}),),
            )
        ],
    )
    without = Usage("1", recorded=({}, {}), catches={12: 7, 21: 3})
    with_him = Usage("1", recorded=({}, {}), catches={11: 9, 12: 1, 21: 4})
    split = SplitForecast((Branch(when, frozenset(), with_him),), without)
    nfl = draw_nfl({1: [split]}, runs=60, seed=7, sits=original.availability)
    out = nfl.weeks[1]["1"].absent[11]
    assert 0 < out.sum() < 60
    scores = ScoredBatch(nfl, original.rules).replay(original)
    np.testing.assert_array_equal(scores.points[1, 1], np.where(out, 7, 9))
    np.testing.assert_array_equal(scores.points[1, 2], np.where(out, 6, 8))
    drives = nfl.weeks[1]["1"].drives
    assert drives is not None
    np.testing.assert_array_equal(drives[:, 0], np.where(out, 3, 4))

    # Where he is sure to play or to sit, only that game is drawn.
    for chance, drawn, other in ((0.0, with_him, without), (1.0, without, with_him)):
        other.draws.clear()
        draw_nfl({1: [split]}, runs=4, seed=7, sits={1: {11: chance}})
        assert drawn.draws and not other.draws

    # The same game put the other way round: as it is unless he sits.
    turned = SplitForecast((Branch(frozenset(), when, without),), with_him)
    again = draw_nfl({1: [turned]}, runs=60, seed=7, sits=original.availability)
    for player in (11, 12, 21):
        np.testing.assert_array_equal(
            again.weeks[1]["1"].stats[player][53], nfl.weeks[1]["1"].stats[player][53]
        )
    # His backup is worth a start over the other receiver only where he sits.
    turned_plan = replace(
        original,
        weeks=[
            replace(
                week,
                rosters={
                    1: [
                        replace(first, starter=Starter(Position.WR, 10)),
                        replace(backup, starter=Starter(Position.WR, 0)),
                        week.rosters[2][0],
                    ]
                },
                branches=(Branch(frozenset(), when, {11: 0, 12: 9}),),
            )
        ],
    )
    scores = ScoredBatch(again, original.rules).replay(turned_plan)
    np.testing.assert_array_equal(scores.points[1, 1], np.where(out, 7, 9))


def test_missing_or_duplicate_games_and_unpaired_runs_are_not_silent() -> None:
    p = plan()
    with pytest.raises(ValueError, match="duplicate scoring week"):
        replace(p, weeks=[p.weeks[0], *p.weeks])
    with pytest.raises(ValueError, match="missing NFL"):
        draw_scores([p], {**games(), 1: []}, runs=1, seed=5)
    with pytest.raises(ValueError, match="duplicate NFL"):
        draw_scores([p], {**games(), 1: [Game("1"), Game("1")]}, runs=1, seed=5)
    with pytest.raises(ValueError, match="availability"):
        draw_scores([p, plan(1)], games(), runs=1, seed=5)
    with pytest.raises(ValueError, match="set matchup"):
        draw_scores(
            [replace(p, season=replace(p.season, chances={(1, 1): 1}))],
            games(),
            runs=1,
            seed=5,
        )
    (a,) = draw_scores([p], games(), runs=3, seed=5)
    with pytest.raises(ValueError, match="same league"):
        compare_scores(a, replace(a, seed=6))


@pytest.mark.parametrize("criterion", TIEBREAKERS)
@pytest.mark.parametrize("reseed", [False, True])
def test_vector_standings_match_scalar_through_divisions_byes_and_ties(
    criterion: str, reseed: bool
) -> None:
    teams = range(1, 9)
    scores = {
        (p, t): TeamScore(float((p * t) % 3), 0) for t in teams for p in range(2, 7)
    }
    season = Season(
        {t: t % 2 for t in teams},
        [Result(1, 1, 2, 5, 5, Winner.AWAY)],
        [Fixture(2, t, t + 1) for t in teams if t % 2]
        + [Fixture(3, t, t + 4) for t in range(1, 5)],
        [4, 5, 6],
        scores,
        6,
        criterion,
        reseed,
    )
    draws = Scores(
        season, range(48), 32, {k: np.full(48, v.mean) for k, v in scores.items()}
    )
    assert game_odds(draws, detail=True) == season_odds(
        season, runs=48, seed=32, detail=True
    )


def test_settled_playoffs_are_preserved_even_without_scores() -> None:
    season = replace(
        plan().season,
        to_play=[],
        seeds=[1, 2],
        playoff_results=[Result(2, 1, 2, 0, 1, Winner.AWAY)],
    )
    result = game_odds(Scores(season, range(1), 0, {}))
    assert result.teams[1].title == 1


def test_a_level_playoff_matchup_goes_to_the_higher_seed() -> None:
    league = Season({1: 0, 2: 0, 3: 0}, [], [], [5], {}, 2, TIEBREAKERS[0], False)
    assert tie_share(league, 5, 1, 2) == 0.5
    seeded = replace(league, seeds=[2, 1, 3])
    assert (tie_share(seeded, 5, 1, 2), tie_share(seeded, 5, 2, 1)) == (0, 1)
    assert tie_share(seeded, 4, 1, 2) == 0.5


def test_equal_points_totals_use_the_next_tiebreaker() -> None:
    season = replace(
        plan().season,
        to_play=[Fixture(1, 1, 2), Fixture(2, 1, 2)],
        playoff_periods=(),
        playoff_teams=1,
    )
    points = {(1, 1): 100.01, (1, 2): 100.0, (2, 1): 100.01, (2, 2): 100.02}
    result = game_odds(
        Scores(season, range(100), 0, {k: np.full(100, v) for k, v in points.items()})
    )
    assert 0 < result.teams[0].title < 1


def test_later_candidate_uses_all_player_lines_without_new_draws() -> None:
    forecasts = games()
    nfl = draw_nfl(forecasts, runs=24, seed=3, start=7)
    game = nfl.weeks[1]["1"]
    assert game.drives is not None
    assert game.drives.tolist() == [[4, 3]] * 24
    assert not game.stats[11][53].flags.writeable

    full = plan()
    initial = one_receiver(full, 0)
    scoring = ScoredBatch(nfl, initial.rules)
    first = scoring.replay(initial)
    # Player 12 wasn't on either fantasy team at the time of the first run.
    pickup = one_receiver(full, 1)
    later = scoring.replay(pickup)
    assert later.points[1, 1].tolist() == [2] * 24
    assert not scoring.points[game][12].flags.writeable
    assert all(g.draws == list(range(7, 31)) for (g,) in forecasts.values())

    b, a = draw_scores([pickup, initial], games(), runs=24, seed=3, start=7)
    assert compare_scores(first, later, detail=True) == compare_scores(
        a, b, detail=True
    )


def test_same_nfl_draws_score_under_different_league_rules() -> None:
    forecasts = games()
    nfl = draw_nfl(forecasts, runs=3, seed=0)
    base = plan()
    other = replace(base, rules={53: ScoringRule(0.5)})
    original = ScoredBatch(nfl, base.rules)
    alternate = ScoredBatch(nfl, other.rules, previous=[original])
    assert alternate.replay(other).points[1, 2].tolist() == [1, 2, 3]
    assert original.replay(base).points[1, 2].tolist() == [4, 8, 12]
    assert all(len(g.draws) == 3 for (g,) in forecasts.values())
    with pytest.raises(ValueError, match="scoring rules"):
        original.replay(other)
    with pytest.raises(ValueError, match="availability"):
        original.replay(plan(0.4))


class OtherGame(Game):
    @property
    def positions(self) -> dict[int, int]:
        return {31: 3}

    def draw(self, run: int, seed: int) -> Box:
        self.draws.append(run)
        return Box(({31: {42: -2}}, {}))


def test_refresh_changes_only_one_game_and_matches_a_fresh_run() -> None:
    other = OtherGame("other", recorded=({}, {}))
    forecasts = games()
    forecasts[1].append(other)
    p = plan(0.4)
    original = draw_nfl(forecasts, runs=24, seed=3, start=7, sits=p.availability)
    scoring = ScoredBatch(original, p.rules)
    before = scoring.replay(p)
    updated = Game("1", recorded=({11: {53: 6}, 0: {53: 2}}, {99: {53: 1}}))
    changed = original.replace_game(1, updated)
    new = ScoredBatch(changed, p.rules, previous=[scoring])
    after = new.replay(p)
    assert sorted(updated.draws) == list(range(7, 31))
    assert set(changed.weeks[1]["1"].stats) == {11, 12, 21}
    assert min(changed.weeks[1]["1"].stats[11][53]) == 6
    assert all(len(g.draws) == 24 for slate in forecasts.values() for g in slate)
    retained = original.weeks[1]["other"]
    assert changed.weeks[1]["other"] is retained
    assert changed.weeks[2] is original.weeks[2]
    assert new.points[retained] is scoring.points[retained]
    assert retained.stats[31][42].tolist() == [-2] * 24
    assert np.any(after.points[1, 1] != before.points[1, 1])
    np.testing.assert_array_equal(before.points[1, 1], scoring.replay(p).points[1, 1])

    fresh = games()
    fresh[1] = [replace(updated, draws=[]), OtherGame("other", recorded=({}, {}))]
    (expected,) = draw_scores([p], fresh, runs=24, seed=3, start=7)
    for key, values in expected.points.items():
        np.testing.assert_array_equal(after.points[key], values)
    assert game_odds(after, detail=True) == game_odds(expected, detail=True)


def test_scores_stay_the_same_without_their_stat_lines() -> None:
    p = plan(0.4)
    whole = ScoredBatch(
        draw_nfl(games(), runs=24, seed=3, sits=p.availability), p.rules
    )
    slim = whole.without_stats()
    assert not any(game.stats for game in slim.points)
    for key, values in whole.replay(p).points.items():
        np.testing.assert_array_equal(slim.replay(p).points[key], values)


def test_changed_sit_chance_applies_to_unrostered_teammates_too() -> None:
    nfl = draw_nfl(games(), runs=2, seed=5)
    revised = nfl.replace_game(1, Game("1"), sits={11: 1})
    p = plan()
    backup = one_receiver(p, 1)
    scored = ScoredBatch(revised, p.rules)
    assert scored.replay(backup).points[1, 1].tolist() == [6, 6]
    with pytest.raises(ValueError, match="availability"):
        scored.replay(p)
    with pytest.raises(ValueError, match="multiple games"):
        draw_nfl({1: [Game("a"), Game("b")]}, runs=1, seed=1)
    with pytest.raises(KeyError):
        nfl.replace_game(1, Game("not-in-schedule"))
