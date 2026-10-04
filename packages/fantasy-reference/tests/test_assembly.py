"""What one dataset refusing to answer costs the turn.

A refusal that quietly rendered as current state would be acted on, and one
that quietly blanked a block would leave the turn less oriented with nothing
saying so. The optional projection record must cost the turn nothing when it
is absent.
"""

from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

import httpx
import pytest
from espn_fantasy import PlayerRead
from espn_fantasy.transport import EspnUnavailableError
from fantasy_data import PageClient
from fantasy_reference import DatasetState, SourceNote
from fantasy_reference.assembly import (
    NFL_HEADLINES,
    OFFICIAL_INACTIVES,
    _dataset,
    _headlines,
    _named_players,
    _official_inactives,
    _projection_changes,
)
from fantasy_reference.tape import material
from fantasy_state import (
    CACHE_LIFETIME,
    SqliteProjectionObservations,
    open_projection_observations,
)
from sample_league import (
    RUN_AT,
    SCORING_PERIOD,
    figures,
    filed,
    installation,
    move,
    pending,
    player,
)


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
    # roster that moved sends the turn to a key holding an older figure.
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


@pytest.mark.anyio
async def test_a_refused_inactive_source_is_noted_rather_than_rendering_as_quiet() -> (
    None
):
    """No block and no note would read as a slate nobody has filed for, which
    is the same shape as the source being down."""

    def refuse(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    client = PageClient(httpx.AsyncClient(transport=httpx.MockTransport(refuse)))
    notes: list[SourceNote] = []
    try:
        found = await _official_inactives(notes, client, season=2026, week=1)
    finally:
        await client.aclose()

    assert found is None
    assert [note.dataset for note in notes] == [OFFICIAL_INACTIVES]
    assert notes[0].state is DatasetState.UNAVAILABLE


@pytest.mark.anyio
async def test_a_refused_headline_feed_is_noted_rather_than_rendering_as_no_news() -> (
    None
):
    def refuse(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    client = PageClient(httpx.AsyncClient(transport=httpx.MockTransport(refuse)))
    notes: list[SourceNote] = []
    try:
        found = await _headlines(notes, client)
    finally:
        await client.aclose()

    assert found is None
    assert [(note.dataset, note.state) for note in notes] == [
        (NFL_HEADLINES, DatasetState.UNAVAILABLE)
    ]


def test_a_player_the_tape_names_is_read_alongside_the_roster() -> None:
    """One figures read carries every player the turn will name. A player the
    tape names and the read leaves out renders as a bare ESPN id, and a traded
    player is on nobody's roster here by definition."""
    traded, claimed = 21, 22
    tape = material([filed("trade", move(traded, sender=2, receiver=3))], now=RUN_AT)

    assert _named_players(None, pending(claimed), tape) == (traded, claimed)
