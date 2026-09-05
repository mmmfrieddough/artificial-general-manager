"""What one dataset refusing to answer costs the turn.

A refusal that quietly rendered as current state would be acted on, and one
that quietly blanked a block would leave the turn less oriented with nothing
saying so.
"""

import pytest
from espn_fantasy.transport import EspnUnavailableError
from fantasy_reference import DatasetState, SourceNote
from fantasy_reference.assembly import _dataset
from fantasy_state import CACHE_LIFETIME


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
