"""What one dataset refusing to answer costs the turn.

A refusal that quietly rendered as current state would be acted on, and one
that quietly blanked a block would leave the turn less oriented with nothing
saying so. The optional projection record is held to the same rule from the
other side: its absence must cost the turn nothing at all.
"""

from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

import pytest
from espn_fantasy import PlayerRead
from espn_fantasy.transport import EspnUnavailableError
from fantasy_reference import DatasetState, SourceNote
from fantasy_reference.assembly import _dataset, _projection_changes
from fantasy_state import (
    CACHE_LIFETIME,
    SqliteProjectionObservations,
    open_projection_observations,
)
from sample_league import SCORING_PERIOD, figures, installation, player


class _Reads:
    """A read that refuses until it is asked for whatever was stored."""

    def __init__(self, *, stored: bool) -> None:
        self.stored = stored
        self.ages: list[float] = []

    async def __call__(self, max_age: float) -> str:
        self.ages.append(max_age)
        if max_age < CACHE_LIFETIME or not self.stored:
            raise EspnUnavailableError("league", "ESPN returned HTTP 503")
        return "what was retrieved earlier"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_an_answered_read_leaves_no_note() -> None:
    notes: list[SourceNote] = []

    async def read(max_age: float) -> str:
        return "current"

    assert await _dataset(notes, "league settings", read, 60.0) == "current"
    assert notes == []


@pytest.mark.anyio
async def test_a_refused_read_falls_back_to_what_was_stored() -> None:
    notes: list[SourceNote] = []
    reads = _Reads(stored=True)

    assembled = await _dataset(notes, "league settings", reads, 60.0)

    assert assembled == "what was retrieved earlier"
    assert reads.ages == [60.0, CACHE_LIFETIME]
    assert notes == [
        SourceNote(
            "league settings",
            DatasetState.STORED,
            "league: ESPN returned HTTP 503",
        )
    ]


@pytest.mark.anyio
async def test_a_dataset_with_nothing_stored_is_left_out_and_named() -> None:
    notes: list[SourceNote] = []

    assembled = await _dataset(notes, "roster", _Reads(stored=False), 60.0)

    assert assembled is None
    assert [note.state for note in notes] == [DatasetState.UNAVAILABLE]


def _figures(points: float) -> PlayerRead:
    return figures(player(11, "Starting Quarterback"), projection=points)


def _changes(
    projections: SqliteProjectionObservations | None,
    figures: PlayerRead,
    *,
    fresh: bool,
) -> Mapping[int, datetime]:
    return _projection_changes(
        projections,
        installation=installation(),
        scoring_period=SCORING_PERIOD,
        figures=figures,
        retrieved=fresh,
    )


def test_a_figure_served_from_store_is_not_dated_to_the_turn_espn_refused(
    tmp_path: Path,
) -> None:
    # The stored document is keyed by the exact player set asked for, so a
    # roster that moved sends the turn to a key holding an older figure. Taking
    # that for a change would tell the model the projection had just moved.
    clock = iter([100.0, 200.0])
    projections = open_projection_observations(
        tmp_path / "observations.sqlite3", now=lambda: next(clock)
    )

    assert _changes(projections, _figures(18.75), fresh=True) == {}
    assert _changes(projections, _figures(9.25), fresh=False) == {}


def test_a_record_that_cannot_be_read_leaves_the_turn_its_espn_figures(
    tmp_path: Path,
) -> None:
    projections = open_projection_observations(tmp_path / "observations.sqlite3")
    projections.close()

    assert _changes(projections, _figures(18.75), fresh=True) == {}


def test_a_turn_with_no_record_at_all_asks_for_none() -> None:
    assert _changes(None, _figures(18.75), fresh=True) == {}
