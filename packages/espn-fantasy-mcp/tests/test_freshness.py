"""A row takes its own player's verdict: a kicker's moves in a later pass
than the rest of his game's, so it is his game's kicker verdict."""

from espn_fantasy_mcp.freshness import WeekAssessment

DETROIT, CHICAGO = 8, 3
KICKER, RECEIVER = 5, 3


def test_a_kicker_takes_the_kicker_verdict_and_an_idle_team_is_settled() -> None:
    week = WeekAssessment(by_team={DETROIT: ("likely fresh", "unclear")})

    assert week.of(DETROIT, RECEIVER) == "likely fresh"
    assert week.of(DETROIT, KICKER) == "unclear"
    assert week.of(CHICAGO, RECEIVER) == "settled"
    assert not week.settled
