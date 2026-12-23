"""Numerical checks on the historical game analysis."""

import gzip
import importlib
import sys
from collections import Counter
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import pytest


@pytest.fixture
def games(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(
        Path(__file__).parents[1] / "tools" / "espn-projection-model"
    )
    with patch.dict(sys.modules):
        return importlib.import_module("games")


def test_drive_count_uses_first_possession_once_per_game(
    games: ModuleType, tmp_path: Path
) -> None:
    path = tmp_path / "plays.csv.gz"
    with gzip.open(path, "wt") as file:
        file.write(
            "season_type,week,game_id,fixed_drive,posteam\n"
            "REG,1,A,1,\n"
            "REG,1,A,1,LA\n"
            "REG,1,A,1,WAS\n"
            "REG,1,A,2,WAS\n"
            "REG,1,B,1,LV\n"
            "POST,1,C,1,LA\n"
        )
    season = SimpleNamespace(abbrev={14: "LAR", 28: "Wsh", 13: "Oak"})
    assert games.drives(path, season) == {(14, 1): 1, (28, 1): 1, (13, 1): 1}


def test_pairs_keep_both_receivers_and_only_the_opposing_defense(
    games: ModuleType,
) -> None:
    club = {1: 2, 2: 1, 3: 4}
    players = [
        games.Player(pid, pos, team, 10, 0, Counter(), Counter())
        for pid, pos, team in [
            (1, 1, 1),
            (2, 3, 1),
            (3, 3, 1),
            (-16002, 16, 2),
            (-16003, 16, 3),
        ]
    ]
    samples = Counter(key for key, _ in games.pairs(players, club))
    assert samples == {
        (1, 3, True): 2,
        (1, 16, False): 1,
        (3, 3, True): 1,
        (3, 16, False): 2,
    }


def test_correlation_parts_include_misses_and_scale_each_player(
    games: ModuleType,
) -> None:
    sample = []
    for i, (projection, score) in enumerate([(4, 0), (9, 3), (16, 12)]):
        qb = games.Player(1, 1, 1, 9, 3 * i, Counter(), Counter())
        wr = games.Player(
            2, 3, 1, projection, score - projection, Counter({43: 1}), Counter({43: i})
        )
        sample.append((qb, wr))
    parts = games.contributions(sample)
    y = [-4 / 5**0.5, -2, -1]
    assert sum(parts.values()) == pytest.approx(games.estimate(list(enumerate(y))))
    assert parts["TD"] > 0
    assert parts["other"] < 0


def test_allocation_uses_actual_volume_including_unprojected_carries(
    games: ModuleType,
) -> None:
    projected = {1: Counter({23: 3}), 2: Counter({23: 1})}
    actual = {1: Counter({23: 5}), 3: Counter({23: 3})}
    # At eight carries the projected split is six and two, with none for the third.
    summary = games.shares(projected, actual, 23)
    assert summary["count"] == 8
    assert summary["unlisted"] == 3
    assert summary["squared"] == 1 + 4 + 9
    assert summary["binomial"] == 3


@pytest.fixture
def replay(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(
        Path(__file__).parents[1] / "tools" / "espn-projection-model"
    )
    with patch.dict(sys.modules):
        return importlib.import_module("replay")


def test_repair_requires_unique_player_and_team_and_keeps_raw_line(
    replay: ModuleType,
) -> None:
    team = {1: Counter({1: 3, 3: 40, 4: 1})}
    line = Counter({58: 4, 53: 3, 42: 40, 43: 1})
    assert replay.recover({1: team}, {2: line}) == {2: 1}
    assert replay.recover({1: team, 3: team}, {2: line}) == {}
    assert replay.recover({1: team}, {2: line, 3: line}) == {}
    assert replay.recover({1: team}, {2: Counter({**line, 43: 0})}) == {}
    raw = {**team, 2: Counter({43: -0.2}), 3: Counter({43: 0.8}), 4: Counter({43: 0.4})}
    fixed = replay.reconcile(raw)
    assert raw[2][43] == -0.2
    assert [fixed[p][43] for p in (2, 3, 4)] == pytest.approx([0, 2 / 3, 1 / 3])


def test_joint_draw_tracks_possession_and_preserves_both_sides(
    replay: ModuleType,
) -> None:
    def play(team: str, drive: str, **values: str) -> dict[str, str]:
        return {
            **dict.fromkeys(replay.FIELDS, ""),
            "qtr": "4",
            "away_team": "A",
            "posteam": team,
            "fixed_drive": drive,
            **values,
        }

    rows = [
        play("H", "1", pass_attempt="1", interception="1"),
        play(
            "A",
            "2",
            game_seconds_remaining="15",
            down="4",
            ydstogo="2",
            yardline_100="8",
            score_differential="-7",
            posteam_timeouts_remaining="0",
            defteam_timeouts_remaining="2",
            pass_attempt="1",
            complete_pass="1",
            passing_yards="8",
            pass_touchdown="1",
        ),
        play("A", "2", extra_point_result="good"),
        play("H", "3", sack="1", fumble_lost="1", fumbled_1_team="H"),
        play("A", "4", field_goal_result="missed", kick_distance="50"),
        play(
            "A",
            "4",
            rush_attempt="1",
            rushing_yards="2",
            rush_touchdown="1",
            two_point_attempt="1",
        ),
        play("H", "5", qtr="5", pass_attempt="1"),
    ]

    def club(offset: int) -> dict[int, Counter[int]]:
        return {
            offset: Counter({0: 15, 4: 1}),
            offset + 1: Counter({58: 5, 53: 4, 43: 0.5}),
            offset + 2: Counter({58: 3, 53: 2, 43: 0.5}),
            offset + 3: Counter({99: 5}),
            -16000 - offset: Counter({99: 2}),
            offset + 4: Counter({84: 2}),
        }

    kickoff, live = replay.situations("game", (club(10), club(20)), rows)
    library = replay.Library()
    library.add(*kickoff)
    library.add(*live)
    pre = replay.Forecast(library, kickoff[0])
    now = replay.Forecast(library, live[0])
    assert live[0].state == replay.State(15, -7, 8, 4, 2, 0, 2)
    requests = [(4, pre), (4, now), (8, now), (9, pre)]
    strength = {23: 12, 58: 55}
    draws = list(replay.draw_batch(requests, seed=7, concentration=strength))
    assert draws == list(
        reversed(
            list(replay.draw_batch(reversed(requests), seed=7, concentration=strength))
        )
    )
    assert draws == [f.draw(i, seed=7, concentration=strength) for i, f in requests]
    home, away = draws[0].lines
    assert home[10][20] == away[-16020][95] == 1
    assert draws[0].drives == (2, 2)
    assert draws[1].drives == (1, 1)
    away, home = draws[1].lines
    assert home[10][20] == away[-16020][95] == 0
    assert home[10][64] == away[-16020][99] == home[10][72] == away[-16020][96] == 1
    assert not away[23]
    assert away[24][86] == away[24][85] == away[24][76] == 1
    assert away[24][83] == 0
    for outcome in draws:
        team = next(lines for lines in outcome.lines if 20 in lines)
        receiver = next(line for line in team.values() if line[53])
        assert team[20][4] == receiver[43] == receiver[58] == receiver[53] == 1
        assert team[20][3] == receiver[42] == 8
        assert replay.totals(team)[25] == 0
    assert replay.distribution(live[1]) == (1, 0, 1, 1, 1)


def test_neighbors_count_each_game_once_and_handle_zero_time(
    replay: ModuleType,
) -> None:
    library = replay.Library()

    def game(key: str, seconds: int) -> object:
        return replay.Game(key, ({}, {}), replay.State(seconds, -6, 3, 1, 3, 0, 1))

    for key, seconds in (("A", 55), ("B", 30), ("A", 15), ("C", 61)):
        library.add(game(key, seconds), seconds)
    assert library.neighbors(game("test", 15)) == [15, 30]
    assert replay.Forecast(library, game("test", 0)).draw(0).lines == ({}, {})
    assert replay.crps([0, 2], 1) == 0.5


def test_individual_sacks_cannot_replace_the_team_defense(replay: ModuleType) -> None:
    lines = {1: Counter({0: 30, 23: 20, 58: 28, 84: 2, 99: 1})}
    assert not replay.usable(lines)
    assert replay.usable({**lines, -16001: Counter({99: 2})})


def test_untimed_down_stays_in_first_half(replay: ModuleType) -> None:
    fields = {
        **dict.fromkeys(replay.FIELDS, ""),
        "away_team": "A",
        "game_seconds_remaining": "1800",
        "down": "1",
        "yardline_100": "26",
        "ydstogo": "10",
        "score_differential": "0",
        "posteam_timeouts_remaining": "0",
        "defteam_timeouts_remaining": "0",
    }
    kick = dict(
        fields, qtr="2", posteam="H", field_goal_result="made", kick_distance="44"
    )
    run = dict(
        fields,
        qtr="3",
        posteam="A",
        rush_attempt="1",
        rushing_yards="6",
        rush_touchdown="0",
    )
    home = {1: Counter({84: 1})}
    away = {2: Counter({23: 10})}
    start, live = replay.situations("game", (home, away), [kick, run])
    library = replay.Library()
    library.add(*start)
    library.add(*live)
    pre = replay.Forecast(library, start[0]).draw(0)
    after = replay.Forecast(library, live[0]).draw(0)
    assert pre.lines[0][1][77] == 1
    assert after.lines[1][1][77] == 0
    assert pre.lines[1][2][24] == after.lines[0][2][24] == 6


def test_red_zone_clock_baseline_counts_first_eligible_down_per_game(
    replay: ModuleType,
) -> None:
    def state(seconds: int, margin: int, spot: int) -> object:
        return replay.State(seconds, margin, spot, 1, 10, 0, 1)

    assert replay.checkpoint(state(10, -4, 20)) == "need TD"
    assert replay.checkpoint(state(20, -8, 10)) == "need TD"
    assert replay.checkpoint(state(20, -3, 10)) == "FG enough"
    assert replay.checkpoint(state(10, -1, 20)) == "FG enough"
    for clock, gap, spot in [(9, -4, 20), (21, -4, 20), (15, -9, 20), (15, -4, 21)]:
        assert replay.checkpoint(state(clock, gap, spot)) is None

    touchdown = replay.Sample(
        [replay.Play(0, False, ((replay.RUNNER, 25, ((25, 1),)),))]
    )
    empty = replay.Sample([])
    pool = [
        ("A", 21, (), empty),
        ("A", 20, (), touchdown),
        ("A", 15, (), empty),
        ("B", 10, (), empty),
        ("C", 9, (), touchdown),
    ]
    baseline = replay.clock_baseline(pool, 0)
    assert [row[-1] for row in baseline] == [1, 0]
