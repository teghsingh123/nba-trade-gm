"""Tests for the small helpers in app/player_data.py."""

from datetime import date

from app.player_data import just_joined

M = 1_000_000
BIG = {2026: 20 * M, 2027: 21 * M, 2028: 22 * M}
SMALL = {2026: 9 * M, 2027: 9 * M, 2028: 9 * M}
AUGUST, LAST_SEASON = date(2026, 8, 20), date(2026, 2, 4)


def test_a_big_contract_since_the_summer_counts():
    assert just_joined(AUGUST, 2022, 30, BIG)
    assert not just_joined(LAST_SEASON, 2009, 3, BIG)
    assert not just_joined(None, 2020, 3, BIG)


def test_a_small_contract_does_not():
    """Like Kyle Anderson, signed by Golden State and traded the same season."""
    assert not just_joined(AUGUST, 2014, 30, SMALL)


def test_a_big_extension_counts():
    assert just_joined(None, 2023, 19, {2026: 6 * M, 2027: 19 * M, 2028: 21 * M})


def test_this_years_draft_picks_count_whatever_they_are_paid():
    assert just_joined(None, 2026, 8, SMALL)
