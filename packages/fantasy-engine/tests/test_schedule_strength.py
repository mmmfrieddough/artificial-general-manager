"""Each team's all-play record and the strength of its fantasy opponents."""

from fantasy_engine import AllPlayRecord, Meeting, OpponentStrength, schedule_strength


def test_a_week_is_replayed_against_every_other_team_s_score() -> None:
    standings = schedule_strength(
        {1: {1: 100.0, 2: 70.0}, 2: {1: 90.0, 2: 80.0}, 3: {1: 90.0, 2: 120.0}},
        [],
    )

    assert standings[1].all_play == AllPlayRecord(wins=2, losses=2, ties=0)
    assert standings[2].all_play == AllPlayRecord(wins=1, losses=2, ties=1)
    assert standings[3].all_play == AllPlayRecord(wins=2, losses=1, ties=1)


def test_an_opponent_met_twice_counts_twice() -> None:
    # Strengths: team 1 100, team 2 80, team 3 120, team 4 60.
    scores = {
        1: {1: 100.0, 2: 100.0},
        2: {1: 70.0, 2: 90.0},
        3: {1: 120.0, 2: 120.0},
        4: {1: 60.0, 2: 60.0},
    }
    meetings = [
        Meeting(home=1, away=2, settled=True),
        Meeting(home=3, away=4, settled=True),
        Meeting(home=1, away=2, settled=True),
        Meeting(home=3, away=4, settled=True),
        Meeting(home=1, away=3, settled=True),
        Meeting(home=2, away=4, settled=True),
    ]

    standings = schedule_strength(scores, meetings)

    assert standings[4].past == OpponentStrength(value=(120 + 120 + 80) / 3, rank=1)
    assert standings[1].past == OpponentStrength(value=(80 + 80 + 120) / 3, rank=2)
    assert standings[2].past == OpponentStrength(value=(100 + 100 + 60) / 3, rank=3)
    assert standings[3].past == OpponentStrength(value=(60 + 60 + 100) / 3, rank=4)


def test_teams_with_equal_opponents_share_a_rank() -> None:
    scores = {1: {1: 100.0}, 2: {1: 80.0}, 3: {1: 120.0}}
    meetings = [
        Meeting(home=1, away=3, settled=False),
        Meeting(home=2, away=3, settled=False),
        Meeting(home=3, away=1, settled=False),
    ]

    standings = schedule_strength(scores, meetings)

    assert standings[1].remaining == OpponentStrength(value=120.0, rank=1)
    assert standings[2].remaining == OpponentStrength(value=120.0, rank=1)
    assert standings[3].remaining == OpponentStrength(
        value=(100 + 80 + 100) / 3, rank=3
    )


def test_past_and_remaining_split_on_whether_the_meeting_has_settled() -> None:
    scores = {1: {1: 100.0}, 2: {1: 80.0}, 3: {1: 120.0}}
    meetings = [
        Meeting(home=1, away=2, settled=True),
        Meeting(home=1, away=3, settled=False),
    ]

    standings = schedule_strength(scores, meetings)

    assert standings[1].past == OpponentStrength(value=80.0, rank=2)
    assert standings[1].remaining == OpponentStrength(value=120.0, rank=1)
    assert standings[3].past is None
    assert standings[2].remaining is None


def test_a_team_with_no_settled_week_has_no_strength_to_lend() -> None:
    standings = schedule_strength(
        {1: {1: 100.0}, 2: {}},
        [Meeting(home=1, away=2, settled=False)],
    )

    assert standings[1].remaining is None
    assert 2 not in standings


def test_no_settled_week_gives_no_standing_at_all() -> None:
    assert schedule_strength({1: {}, 2: {}}, [Meeting(1, 2, settled=False)]) == {}
