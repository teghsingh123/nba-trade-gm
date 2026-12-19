"""Tests for the skill rating.

These use made-up players, not the database, so they don't change when the
data is refreshed. Run from the backend folder:  uv run pytest
"""

from app.valuation.skill import PRIOR_PIE, SeasonLine, skill_rating


def test_player_with_no_stats_gets_the_prior():
    assert skill_rating([]) == PRIOR_PIE


def test_tiny_sample_stays_near_the_prior():
    # 2 minutes at an absurd PIE should barely move him off the prior.
    rating = skill_rating([SeasonLine(season=2026, games_played=1, minutes_per_game=2, pie=0.343)])
    assert abs(rating - PRIOR_PIE) < 0.005