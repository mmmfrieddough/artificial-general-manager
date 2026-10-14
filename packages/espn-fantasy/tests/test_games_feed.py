"""A game's stage read from the wrong field, or a postponement read as one of
the three, would end a game that is still to be played."""

from espn_fantasy.games_feed import parse_game_stages


def test_each_game_is_keyed_by_its_event_id_and_odd_stages_are_left_out() -> None:
    payload = {
        "events": [
            {"id": "401872981", "status": "post"},
            {"id": "401872990", "status": "in"},
            {"id": "401872992", "status": "pre"},
            {"id": "401872993", "status": "postponed"},
        ]
    }

    assert parse_game_stages(payload) == {
        401872981: "post",
        401872990: "in",
        401872992: "pre",
    }
