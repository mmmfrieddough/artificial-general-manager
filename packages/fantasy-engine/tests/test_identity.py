"""Joins that would put one player's report against another player's name."""

from fantasy_engine import Evidence, Identity, join_identity, normalized_name

LAMB = Identity(name="CeeDee Lamb", club="DAL", position="WR")


def test_a_suffix_or_an_accent_does_not_hide_a_player() -> None:
    assert normalized_name("Marvin Harrison Jr.") == normalized_name("Marvin Harrison")
    assert normalized_name("José Álvarez") == "jose alvarez"


def test_a_name_written_with_initials_matches_one_written_without() -> None:
    assert normalized_name("D.K. Metcalf") == normalized_name("DK Metcalf")
    assert normalized_name("Ja'Marr Chase") == normalized_name("JaMarr Chase")


def test_a_surname_alone_is_not_a_match() -> None:
    assert normalized_name("Diggs") != normalized_name("Trevon Diggs")


def test_a_name_nobody_carries_joins_to_nothing() -> None:
    join = join_identity(LAMB, [Identity("A.J. Brown", "PHI", "WR")])

    assert join.matched is None
    assert join.ambiguous == ()
    assert join.contradicted == ()


def test_a_changed_club_alone_leaves_the_join_standing() -> None:
    join = join_identity(LAMB, [Identity("CeeDee Lamb", "PHI", "WR")])

    assert join.matched is not None
    assert join.matched.club is Evidence.DISAGREES
    assert join.matched.position is Evidence.AGREES


def test_a_disagreeing_position_alone_leaves_the_join_standing() -> None:
    join = join_identity(LAMB, [Identity("CeeDee Lamb", "DAL", "TE")])

    assert join.matched is not None
    assert join.matched.position is Evidence.DISAGREES


def test_a_shared_name_over_another_club_and_position_is_refused() -> None:
    join = join_identity(LAMB, [Identity("CeeDee Lamb", "KC", "DT")])

    assert join.matched is None
    assert [one.candidate for one in join.contradicted] == [0]


def test_an_attribute_neither_side_published_is_not_a_disagreement() -> None:
    join = join_identity(
        Identity(name="CeeDee Lamb"), [Identity("CeeDee Lamb", "KC", "DT")]
    )

    assert join.matched is not None
    assert join.matched.club is Evidence.UNKNOWN
    assert join.matched.position is Evidence.UNKNOWN


def test_two_candidates_the_evidence_backs_equally_are_never_resolved_to_one() -> None:
    join = join_identity(
        Identity("Jaylon Jones", "IND", "CB"),
        [Identity("Jaylon Jones", "NYG", "CB"), Identity("Jaylon Jones", "LV", "CB")],
    )

    assert join.matched is None
    assert [one.candidate for one in join.ambiguous] == [0, 1]


def test_the_better_corroborated_of_two_namesakes_is_the_join() -> None:
    join = join_identity(
        Identity("Jaylon Jones", "IND", "CB"),
        [Identity("Jaylon Jones", "NYG", "CB"), Identity("Jaylon Jones", "IND", "CB")],
    )

    assert join.matched is not None
    assert join.matched.candidate == 1


def test_a_refused_candidate_does_not_make_the_survivor_ambiguous() -> None:
    join = join_identity(
        LAMB,
        [Identity("CeeDee Lamb", "KC", "DT"), Identity("CeeDee Lamb", "DAL", "WR")],
    )

    assert join.matched is not None
    assert join.matched.candidate == 1
    assert [one.candidate for one in join.contradicted] == [0]
