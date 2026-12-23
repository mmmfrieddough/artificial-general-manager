"""What the reference works out from the league it was given."""

from dataclasses import replace

import pytest
from espn_fantasy import (
    Player,
    StatKind,
    Transaction,
)
from fantasy_reference import assembly
from fantasy_reference.assembly import _surprises
from fantasy_state import (
    SeasonReads,
    SeasonStages,
    under_review,
)
from sample_league import (
    RUN_AT,
    SCORING_PERIOD,
    installation,
    league,
    nfl,
    pending,
    player,
    schedule,
    teams,
    weekly_line,
)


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
    ranked = (read(1, 10.0, 25.0), read(2, 20.0, 4.0))
    everyone = (*ranked, unscored, unprojected, unplaced)

    chosen = _surprises(
        {one.player_id: one for one in everyone},
        season=installation().season,
        period=finished,
    )
    unread = _surprises(
        {3: unscored, 4: unprojected}, season=installation().season, period=finished
    )

    assert unread is None
    assert chosen is not None
    assert chosen.scoring_period == finished
    assert [(one.player.player_id, one.result.difference) for one in chosen.above] == [
        (1, 15.0)
    ]
    assert [(one.player.player_id, one.result.difference) for one in chosen.below] == [
        (2, -16.0)
    ]


def season_outlook(
    pending: tuple[Transaction, ...] | None,
) -> assembly.SeasonOutlook:
    return assembly._season(
        league=league(),
        schedule=schedule(),
        teams=teams("One", "Two"),
        nfl=nfl(),
        rosters=(),
        pending=pending,
        now=RUN_AT,
    )


def test_the_season_odds_count_the_trades_under_review(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[SeasonReads] = []

    def stages(reads: SeasonReads, overrides: object = None) -> SeasonStages:
        seen.append(reads)
        raise ValueError("stopped once read")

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
