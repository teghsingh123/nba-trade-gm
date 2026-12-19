"""Tests for the availability fraction.

These use made-up players, not the database, so they don't change when the
data is refreshed. Run from the backend folder:  uv run pytest
"""

from app.valuation.availability import fraction_available
from datetime import date
import pytest

start = date(2027, 1, 1)    # year, month, day
end = date(2027, 1, 31)

def test_player_not_injured_is_fully_available():
    availability = fraction_available(None, start, end)
    assert availability == 1.0

def test_player_back_before_stretch_starts_is_fully_available():
    expected_return = date(2026, 12, 31)
    availability = fraction_available(expected_return, start, end)
    assert availability == 1.0

def test_player_back_after_stretch_ends_is_zero():
    expected_return = date(2027, 2, 1)
    availability = fraction_available(expected_return, start, end)
    assert availability == 0.0

def test_player_back_halfway_is_about_half():
    expected_return = date(2027, 1, 16)
    availability = fraction_available(expected_return, start, end)
    assert availability == pytest.approx(0.5)

def test_back_exactly_on_start_day_is_fully_available():
    expected_return = start
    availability = fraction_available(expected_return, start, end)
    assert availability == 1.0

def test_back_exactly_on_end_day_is_zero():
    expected_return = end
    availability = fraction_available(expected_return, start, end)
    assert availability == 0.0

def test_fraction_available():
    expected_return = date(2027, 1, 7)
    availability = fraction_available(expected_return, start, end)
    assert availability == pytest.approx(0.8)
