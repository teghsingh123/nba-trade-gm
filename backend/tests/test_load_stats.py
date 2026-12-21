"""Tests for the stat calculations in scripts/load_stats.py (no downloads, no database)."""

import pytest

from scripts.load_stats import build_stats, deflections_per_36, on_off, shot_defense_per_36

TEAM = {"GP": 40, "DEF_RATING": 110.0, "OFF_RATING": 115.0}  # 40 games = 1920 minutes


def player(**changes) -> dict:
    """24 minutes in all 40 games: on the court exactly half the time."""
    row = {
        "PLAYER_ID": 1, "TEAM_COUNT": 1, "GP": 40, "MIN": 24.0, "PIE": 0.1, "USG_PCT": 0.2, "TS_PCT": 0.55,
        "DEF_RATING": 105.0, "OFF_RATING": 118.0,
    }
    return row | changes


def test_on_off_recovers_the_off_rating():
    # On half the time at 105, 110 overall -> 115 without him -> on/off = -10.
    assert on_off(player(), TEAM, "DEF_RATING") == pytest.approx(-10)
    assert on_off(player(), TEAM, "OFF_RATING") == pytest.approx(6)


def test_allowing_fewer_points_is_positive_defense():
    stats = build_stats(player(), 2026, None, None, TEAM)
    assert stats.on_off_defense == pytest.approx(10)
    assert stats.on_off_offense == pytest.approx(6)


def test_traded_player_has_no_on_off():
    stats = build_stats(player(TEAM_COUNT=2), 2026, None, None, TEAM)
    assert stats.on_off_defense is None
    assert stats.on_off_offense is None


def test_making_shooters_miss_is_positive():
    good = {"PCT_PLUSMINUS": -0.05, "D_FGA": 14.0}
    bad = {"PCT_PLUSMINUS": 0.05, "D_FGA": 14.0}
    assert shot_defense_per_36(good, 36.0) == pytest.approx(1.4)
    assert shot_defense_per_36(bad, 36.0) == pytest.approx(-1.4)


def test_deflections_are_per_36_minutes():
    assert deflections_per_36({"DEFLECTIONS": 2.0, "MIN": 18.0}) == pytest.approx(4.0)


def test_missing_tables_give_none_not_zero():
    # 0 deflections would mean "terrible defender"; None means "we don't know".
    stats = build_stats(player(), 2026, None, None, TEAM)
    assert stats.deflections is None
    assert stats.shot_defense is None
