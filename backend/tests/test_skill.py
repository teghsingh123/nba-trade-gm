"""Tests for the skill rating.

These use made-up players, not the database, so they don't change when the
data is refreshed. Run from the backend folder:  uv run pytest
"""

import pytest

from app.valuation.skill import PRIOR_PIE, SeasonLine, minutes_share, season_skill, skill_rating


def test_player_with_no_stats_gets_the_prior():
    assert skill_rating([]) == PRIOR_PIE


def test_tiny_sample_stays_near_the_prior():
    # 2 minutes at an absurd PIE should barely move him off the prior.
    rating = skill_rating([SeasonLine(season=2026, games_played=1, minutes_per_game=2, pie=0.343)])
    assert abs(rating - PRIOR_PIE) < 0.005


def test_average_scorer_keeps_his_pie():
    assert season_skill(SeasonLine(2026, 60, 30, pie=0.12)) == pytest.approx(0.12)


def test_same_pie_but_a_better_scorer_rates_higher():
    scorer = SeasonLine(2026, 60, 34, pie=0.13, usage=0.30, true_shooting=0.60)
    low_usage_big = SeasonLine(2026, 60, 34, pie=0.13, usage=0.13, true_shooting=0.60)
    assert season_skill(scorer) > season_skill(low_usage_big)


def test_star_who_missed_last_season_is_not_treated_as_unknown():
    # Haliburton's case: only the season before last to go on.
    assert skill_rating([SeasonLine(2024, 73, 33.6, pie=0.15)]) > PRIOR_PIE + 0.03


def test_minutes_share_follows_the_role():
    starter = minutes_share([SeasonLine(2026, 60, 34, pie=0.12)])
    backup = minutes_share([SeasonLine(2026, 60, 17, pie=0.12)])
    assert 0.85 < starter <= 1.0
    assert backup < 0.6 * starter


def test_one_big_game_does_not_make_a_starter():
    assert minutes_share([SeasonLine(2026, 1, 40, pie=0.12)]) < 0.5