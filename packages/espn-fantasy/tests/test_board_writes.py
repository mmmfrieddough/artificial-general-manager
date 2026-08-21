"""What ESPN's refusal of a board write meant, from the envelope it sent."""

from espn_fantasy import BoardWriteRefusal, classify_board_write_refusal
from espn_fantasy.transport import EspnErrorEnvelope, EspnStatusError


def untyped(status_code: int, message: str) -> EspnStatusError:
    return EspnStatusError(
        "draft_board", status_code, EspnErrorEnvelope((message,), None)
    )


def typed(status_code: int, error_type: str) -> EspnStatusError:
    return EspnStatusError(
        "draft_board", status_code, EspnErrorEnvelope(("refused",), error_type)
    )


def test_the_two_closing_conditions_share_a_status_and_stay_distinct() -> None:
    assert (
        classify_board_write_refusal(typed(409, "DRAFT_ALREADY_INPROGRESS"))
        is BoardWriteRefusal.DRAFT_IN_PROGRESS
    )
    assert (
        classify_board_write_refusal(typed(409, "DRAFT_ALREADY_COMPLETE"))
        is BoardWriteRefusal.DRAFT_COMPLETE
    )


def test_ownership_and_a_missing_address_are_told_apart() -> None:
    assert (
        classify_board_write_refusal(typed(401, "AUTH_UNAUTHORIZED_FOR_TEAM"))
        is BoardWriteRefusal.NOT_TEAM_OWNER
    )
    assert (
        classify_board_write_refusal(typed(404, "GENERAL_NOT_FOUND"))
        is BoardWriteRefusal.NOT_FOUND
    )


def test_every_bad_list_is_one_refusal() -> None:
    assert (
        classify_board_write_refusal(typed(400, "PLAYER_NOT_FOUND_PLAYERPOOL"))
        is BoardWriteRefusal.REJECTED_BOARD
    )
    assert (
        classify_board_write_refusal(typed(400, "DRAFTSTRATEGY_PLAYERLIST_DUPLICATE"))
        is BoardWriteRefusal.REJECTED_BOARD
    )


def test_an_envelope_with_no_details_falls_back_to_the_status() -> None:
    assert (
        classify_board_write_refusal(untyped(400, "Invalid Input."))
        is BoardWriteRefusal.REJECTED_BOARD
    )


def test_an_untyped_conflict_is_not_guessed_at() -> None:
    assert (
        classify_board_write_refusal(untyped(409, "Conflict"))
        is BoardWriteRefusal.UNCLASSIFIED
    )


def test_an_untyped_authorization_failure_is_not_read_as_ownership() -> None:
    assert (
        classify_board_write_refusal(untyped(401, "Not authorized."))
        is BoardWriteRefusal.UNCLASSIFIED
    )


def test_a_refusal_espn_did_not_write_borrows_nothing_from_its_status() -> None:
    edge_refusal = EspnStatusError("draft_board", 400, None)
    assert classify_board_write_refusal(edge_refusal) is BoardWriteRefusal.UNCLASSIFIED


def test_an_unrecognized_type_is_reported_rather_than_mapped_by_status() -> None:
    assert (
        classify_board_write_refusal(typed(400, "SOMETHING_ESPN_ADDED_LATER"))
        is BoardWriteRefusal.UNCLASSIFIED
    )
