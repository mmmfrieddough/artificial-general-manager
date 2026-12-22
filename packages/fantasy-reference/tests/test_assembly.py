"""What one dataset refusing to answer costs the turn.

A refusal that quietly rendered as current state would be acted on, and one
that quietly blanked a block would leave the turn less oriented with nothing
saying so. The optional projection record must cost the turn nothing when it
is absent.
"""

import asyncio
import math
import time
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import httpx
import pytest
from espn_fantasy import (
    MatchupSide,
    Player,
    PlayerRead,
    Roster,
    RosterEntry,
    StatKind,
    Transaction,
)
from espn_fantasy.transport import EspnUnavailableError
from fantasy_data import PageClient
from fantasy_engine import PeriodResult, Position, WinChance, typical_miss
from fantasy_reference import DatasetState, SourceNote, assembly
from fantasy_reference.assembly import (
    NFL_HEADLINES,
    NFL_MOVES,
    OFFICIAL_INACTIVES,
    OUT_OF_TIME,
    RecentSurprises,
    Surprise,
    _answered,
    _dataset,
    _headlines,
    _matchup_chance,
    _named_players,
    _nfl_moves,
    _official_inactives,
    _projection_changes,
    _surprises,
)
from fantasy_reference.tape import material
from fantasy_state import (
    CACHE_LIFETIME,
    SeasonReads,
    SeasonStages,
    SqliteProjectionObservations,
    open_projection_observations,
    under_review,
)
from sample_league import (
    BENCH,
    BUFFALO,
    DENVER,
    MIAMI,
    QB,
    RB,
    RUN_AT,
    SCORING_PERIOD,
    WR,
    figures,
    filed,
    installation,
    league,
    move,
    nfl,
    pending,
    player,
    schedule,
    teams,
    weekly_line,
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


def _in(seconds: float) -> float:
    """A deadline that many seconds from now, on the loop's own clock."""
    return asyncio.get_running_loop().time() + seconds


async def _never(max_age: float) -> str:
    await asyncio.sleep(3600)
    return "too late"


@pytest.mark.anyio
async def test_an_answered_read_leaves_no_note() -> None:
    notes: list[SourceNote] = []

    async def read(max_age: float) -> str:
        return "current"

    assert await _dataset(notes, _in(60), "league settings", read, 60.0) == "current"
    assert notes == []


@pytest.mark.anyio
async def test_a_refused_read_falls_back_to_what_was_stored() -> None:
    notes: list[SourceNote] = []
    reads = _Reads(stored=True)

    assembled = await _dataset(notes, _in(60), "league settings", reads, 60.0)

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

    assembled = await _dataset(notes, _in(60), "roster", _Reads(stored=False), 60.0)

    assert assembled is None
    assert [note.state for note in notes] == [DatasetState.UNAVAILABLE]


@pytest.mark.anyio
async def test_a_read_still_waiting_at_the_deadline_shows_what_was_stored() -> None:
    """A slow source costs its own block its freshness, rather than the whole
    reference arriving after the hook has stopped waiting for it."""
    notes: list[SourceNote] = []

    async def slow(max_age: float) -> str:
        if max_age < CACHE_LIFETIME:
            await asyncio.sleep(3600)
        return "what was retrieved earlier"

    assembled = await _dataset(notes, _in(0.01), "league activity feed", slow, 60.0)

    assert assembled == "what was retrieved earlier"
    assert notes == [
        SourceNote("league activity feed", DatasetState.STORED, OUT_OF_TIME)
    ]


@pytest.mark.anyio
async def test_past_the_deadline_nothing_waits_on_a_source_with_nothing_stored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(assembly, "STORED_GRACE", 0.01)
    notes: list[SourceNote] = []
    started = time.monotonic()

    assembled = await _dataset(notes, _in(0.01), "roster", _never, 60.0)
    unanswered = await _answered(
        notes, _in(-1), "NFL headlines", _never(60.0), (OSError,)
    )

    assert (assembled, unanswered) == (None, None)
    assert time.monotonic() - started < 1
    assert notes == [
        SourceNote("roster", DatasetState.UNAVAILABLE, OUT_OF_TIME),
        SourceNote("NFL headlines", DatasetState.UNAVAILABLE, OUT_OF_TIME),
    ]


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
        found = await _official_inactives(notes, _in(60), client, season=2026, week=1)
    finally:
        await client.aclose()

    assert found is None
    assert [note.dataset for note in notes] == [OFFICIAL_INACTIVES]
    assert notes[0].state is DatasetState.UNAVAILABLE


@pytest.mark.anyio
async def test_a_refused_transaction_feed_is_noted_rather_than_a_quiet_week() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text="<html>Access Denied</html>")

    client = PageClient(httpx.AsyncClient(transport=httpx.MockTransport(refuse)))
    notes: list[SourceNote] = []
    try:
        found = await _nfl_moves(notes, _in(60), client, run_at=RUN_AT)
    finally:
        await client.aclose()

    assert found is None
    assert [(note.dataset, note.state) for note in notes] == [
        (NFL_MOVES, DatasetState.UNAVAILABLE)
    ]


@pytest.mark.anyio
async def test_a_refused_headline_feed_is_noted_rather_than_rendering_as_no_news() -> (
    None
):
    def refuse(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    client = PageClient(httpx.AsyncClient(transport=httpx.MockTransport(refuse)))
    notes: list[SourceNote] = []
    try:
        found = await _headlines(notes, _in(60), client)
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


def test_a_surprising_player_is_read_with_the_turn_for_who_holds_him_now() -> None:
    surprising = player(31, "Surprising Quarterback")
    finished = PeriodResult(
        player_id=31, position=Position.QB, projection=2.0, actual=20.0
    )
    surprises = RecentSurprises(
        scoring_period=SCORING_PERIOD - 1,
        above=(Surprise(surprising, finished),),
        below=(),
    )

    assert _named_players(None, None, None, surprises) == (31,)


def test_only_a_player_both_projected_and_scored_in_the_period_is_ranked() -> None:
    finished = SCORING_PERIOD - 1

    def read(player_id: int, projection: float | None, actual: float | None) -> Player:
        return replace(
            player(player_id, f"Player {player_id}"),
            stats=(
                weekly_line(StatKind.PROJECTION, finished, projection),
                weekly_line(StatKind.ACTUAL, finished, actual),
            ),
        )

    unscored = read(3, 15.0, None)
    unprojected = read(4, None, 30.0)
    # An individual defensive player, a position no lineup here starts.
    unplaced = replace(read(5, 2.0, 30.0), default_position_id=7)
    pool = PlayerRead(
        players=(
            read(1, 10.0, 25.0),
            read(2, 20.0, 4.0),
            unscored,
            unprojected,
            unplaced,
        ),
        scoring_period=finished,
        age_seconds=0.0,
    )

    chosen = _surprises(pool, season=installation().season)

    assert chosen.scoring_period == finished
    assert [(one.player.player_id, one.result.difference) for one in chosen.above] == [
        (1, 15.0)
    ]
    assert [(one.player.player_id, one.result.difference) for one in chosen.below] == [
        (2, -16.0)
    ]


STARTING = {QB: 1, RB: 1, WR: 1}
ESPN_RB, ESPN_WR = 2, 3


def starter(
    player_id: int,
    slot: int,
    *,
    position_id: int,
    club: int,
    projection: float | None,
    status: str | None = "ACTIVE",
) -> RosterEntry:
    one = replace(
        player(player_id, f"Player {player_id}"),
        default_position_id=position_id,
        pro_team_id=club,
        injury_status=status,
    )
    return RosterEntry(
        lineup_slot_id=slot,
        status="NORMAL",
        injury_status=None,
        player=one,
        projection=weekly_line(StatKind.PROJECTION, SCORING_PERIOD, projection),
        result=None,
    )


def roster(team_id: int, *entries: RosterEntry) -> Roster:
    return Roster(team_id=team_id, entries=entries)


def live(yours: float | None, theirs: float | None) -> tuple[MatchupSide, MatchupSide]:
    def side(team_id: int, projected: float | None) -> MatchupSide:
        return MatchupSide(
            team_id=team_id,
            points=0.0,
            projected_points=projected,
            pregame_projected_points=projected,
            win_probability=0.5,
        )

    return side(1, yours), side(2, theirs)


def calculated(
    yours: Roster,
    theirs: Roster,
    matchup: tuple[MatchupSide, MatchupSide],
    *,
    played: Mapping[int, float] | None = None,
) -> WinChance | None:
    return _matchup_chance(
        yours,
        theirs,
        matchup,
        starting=STARTING,
        nfl=nfl(),
        week=SCORING_PERIOD,
        played={401: 0.0} if played is None else played,
        now=RUN_AT,
    )


def spread(
    yours: Roster,
    theirs: Roster,
    matchup: tuple[MatchupSide, MatchupSide],
    *,
    played: float = 0.0,
) -> float | None:
    chance = calculated(yours, theirs, matchup, played={401: played})
    return None if chance is None else chance.spread


def test_the_spread_covers_both_sides_starters_and_leaves_out_the_bench() -> None:
    yours = roster(
        1,
        starter(1, RB, position_id=ESPN_RB, club=BUFFALO, projection=16.0),
        starter(2, BENCH, position_id=ESPN_WR, club=MIAMI, projection=30.0),
    )
    theirs = roster(2, starter(3, WR, position_id=ESPN_WR, club=MIAMI, projection=12))

    assert spread(yours, theirs, live(110.0, 100.0)) == pytest.approx(
        math.hypot(typical_miss(Position.RB, 16.0), typical_miss(Position.WR, 12.0))
    )


def test_the_margin_is_espn_s_live_projection_for_each_side() -> None:
    yours = roster(1, starter(1, RB, position_id=ESPN_RB, club=BUFFALO, projection=16))
    theirs = roster(2, starter(3, WR, position_id=ESPN_WR, club=MIAMI, projection=12))

    chance = calculated(yours, theirs, live(100.0, 110.0))

    assert chance is not None
    assert chance.margin == pytest.approx(-10.0)
    assert chance.chance < 0.5


def test_a_starter_on_bye_adds_no_spread_and_needs_no_projection() -> None:
    yours = roster(
        1,
        starter(1, RB, position_id=ESPN_RB, club=BUFFALO, projection=16.0),
        starter(2, WR, position_id=ESPN_WR, club=DENVER, projection=None),
    )

    assert spread(yours, roster(2), live(16.0, 0.0)) == pytest.approx(
        typical_miss(Position.RB, 16.0)
    )


def test_a_game_half_played_leaves_half_its_variance() -> None:
    yours = roster(1, starter(1, RB, position_id=ESPN_RB, club=BUFFALO, projection=16))

    assert spread(yours, roster(2), live(16.0, 0.0), played=0.5) == pytest.approx(
        typical_miss(Position.RB, 16.0) * math.sqrt(0.5)
    )


def test_a_starter_ruled_out_during_his_game_adds_no_spread() -> None:
    yours = roster(
        1,
        starter(1, RB, position_id=ESPN_RB, club=BUFFALO, projection=16, status="OUT"),
    )

    assert spread(yours, roster(2), live(1.7, 0.0), played=0.2) == 0.0


def test_a_starter_espn_publishes_no_projection_for_counts_zero() -> None:
    yours = roster(1, starter(1, RB, position_id=ESPN_RB, club=MIAMI, projection=None))

    assert spread(yours, roster(2), live(0.0, 0.0)) == 0.0


@pytest.mark.parametrize(
    ("yours", "matchup", "played"),
    [
        # ESPN serves no live projection for one side.
        (
            roster(1, starter(1, RB, position_id=ESPN_RB, club=MIAMI, projection=9)),
            live(9.0, None),
            {401: 0.0},
        ),
        # The games feed could not place his game.
        (
            roster(1, starter(1, RB, position_id=ESPN_RB, club=MIAMI, projection=9)),
            live(9.0, 0.0),
            {},
        ),
    ],
)
def test_a_side_with_a_figure_missing_is_not_calculated(
    yours: Roster, matchup: tuple[MatchupSide, MatchupSide], played: Mapping[int, float]
) -> None:
    assert calculated(yours, roster(2), matchup, played=played) is None


def test_a_starter_whose_game_is_over_needs_no_projection() -> None:
    yours = roster(
        1, starter(1, RB, position_id=ESPN_RB, club=BUFFALO, projection=None)
    )

    assert spread(yours, roster(2), live(12.0, 0.0), played=1.0) == 0.0


def season_outlook(pending: tuple[Transaction, ...] | None) -> object:
    async def outlook() -> object:
        return await assembly._season(
            [],
            asyncio.get_running_loop().time() + 60,
            None,  # type: ignore[arg-type]
            installation(),
            league=league(),
            schedule=schedule(),
            teams=teams("One", "Two"),
            nfl=nfl(),
            rosters=(),
            pending=pending,
            now=RUN_AT,
        )

    return asyncio.run(outlook())


def test_the_season_odds_count_the_trades_under_review(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def projections(*_: object, **__: object) -> tuple[Player, ...]:
        return figures().players

    seen: list[SeasonReads] = []

    def stages(reads: SeasonReads, overrides: object = None) -> SeasonStages:
        seen.append(reads)
        raise ValueError("stopped once read")

    monkeypatch.setattr(assembly, "read_season_projections", projections)
    monkeypatch.setattr(assembly, "season_stages", stages)
    (claim,) = pending(9)
    accepted = replace(claim, stage="TRADE_ACCEPT", processed_at=RUN_AT)

    season_outlook((accepted,))

    (reads,) = seen
    assert reads.trades == under_review((accepted,))


def test_the_season_odds_wait_on_the_outstanding_transactions() -> None:
    assert season_outlook(None) == assembly.SeasonOutlook(
        None, "the outstanding transactions were not read"
    )
