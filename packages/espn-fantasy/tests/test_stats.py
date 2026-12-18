"""A category named back to the wrong id scores a stat the owner never meant,
and nothing says so."""

import pytest
from espn_fantasy import STAT_NAMES, stat_id, stat_name


def test_every_category_is_named_back_to_its_own_id() -> None:
    unnamed = max(STAT_NAMES) + 1

    for stat in (*STAT_NAMES, unnamed):
        assert stat_id(stat_name(stat)) == stat


def test_a_name_no_category_has_is_refused() -> None:
    with pytest.raises(ValueError, match="no scoring category is named"):
        stat_id("stat 3")
