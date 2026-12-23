"""Each reference's season odds are kept as what the model said then, which the
agent reads back later. Odds that are lost, or kept twice, misdate when they
moved, and a store that cannot be written must not cost the reference."""

from contextlib import closing
from dataclasses import replace
from pathlib import Path

import fantasy_reference
import pytest
from fantasy_engine import SeasonOdds, TeamOdds
from fantasy_reference.assembly import SeasonOutlook
from fantasy_state import MODEL_RUNS_PATH_VARIABLE, KeptRun, open_model_runs
from fantasy_state.season_runner import Snapshot
from sample_league import RUN_AT, SEASON, installation, snapshot

ODDS = SeasonOdds(runs=2_000, seed=0, teams=(TeamOdds(1, 0.5, 0.0, 0.25),))

RESULT = Snapshot("id", "a1b2c3d4e5f6", RUN_AT, RUN_AT, ODDS)


@pytest.fixture(autouse=True)
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "model-runs.sqlite3"
    monkeypatch.setenv(MODEL_RUNS_PATH_VARIABLE, str(path))
    return path


def kept() -> tuple[KeptRun, ...]:
    bound = installation()
    with closing(open_model_runs()) as runs:
        return runs.between(
            season=SEASON, league_id=bound.league_id, since=RUN_AT, until=RUN_AT
        )


def test_a_turn_keeps_its_odds_with_its_time_and_the_model_s_version() -> None:
    turn = replace(snapshot(), season=SeasonOutlook(None, RESULT))

    fantasy_reference._keep_run(installation(), turn)
    fantasy_reference._keep_run(installation(), turn)

    assert kept() == (KeptRun(RUN_AT, "a1b2c3d4e5f6", ODDS),)


def test_a_turn_without_odds_keeps_nothing() -> None:
    turn = replace(snapshot(), season=SeasonOutlook("the standings were not read"))

    fantasy_reference._keep_run(installation(), turn)

    assert kept() == ()


def test_odds_played_out_between_a_poll_s_two_reads_are_not_kept() -> None:
    turn = replace(
        snapshot(),
        season=SeasonOutlook(None, RESULT),
        matchups_behind=True,
    )

    fantasy_reference._keep_run(installation(), turn)

    assert kept() == ()


def test_a_store_that_cannot_be_written_costs_the_turn_nothing(store: Path) -> None:
    store.mkdir()
    turn = replace(snapshot(), season=SeasonOutlook(None, RESULT))

    fantasy_reference._keep_run(installation(), turn)


def test_a_partial_or_previous_answer_cannot_enter_the_permanent_series() -> None:
    partial = SeasonOutlook(None, RESULT, preliminary=True)
    waiting = SeasonOutlook("pending", previous=RESULT)
    for outlook in (partial, waiting):
        fantasy_reference._keep_run(installation(), replace(snapshot(), season=outlook))
    assert kept() == ()
