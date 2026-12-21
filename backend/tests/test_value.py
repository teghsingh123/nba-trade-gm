"""Tests for season value in dollars (app/valuation/value.py)."""

from datetime import date

import pytest

from app.valuation.value import (
    REPLACEMENT_PIE,
    on_court_value,
    season_fraction_left,
    season_surplus,
    surplus_by_season,
)

M = 1_000_000  # one million dollars, to keep the numbers readable

def test_player_below_replacement_has_no_on_court_value():
    assert on_court_value(skill=0.04, available=1.0) == 0.0


def test_replacement_level_player_has_no_on_court_value():
    assert on_court_value(skill=REPLACEMENT_PIE, available=1.0) == 0.0


def test_better_player_is_worth_more():
    assert on_court_value(skill=0.15, available=1.0) > on_court_value(skill=0.12, available=1.0)


@pytest.mark.parametrize("skill, minutes_share, salary", [(0.12, 0.72, 16), (0.14, 0.8, 24)])
def test_ordinary_starters_are_worth_about_what_teams_pay_them(skill, minutes_share, salary):
    # The average real 2026-27 salary of veterans at these skill levels, in $M.
    assert on_court_value(skill, 0.76, minutes_share) == pytest.approx(salary * M, rel=0.3)


def test_star_premium_value_grows_faster_than_skill():
    # The same +0.05 of skill is worth clearly more at the top than in the middle
    # (about 1.7x with STAR_POWER 1.75). Require at least 1.2x: with a straight line
    # the two gains are equal, and decimal rounding alone could make ">" pass.
    top_gain = on_court_value(0.20, 1.0) - on_court_value(0.15, 1.0)
    middle_gain = on_court_value(0.15, 1.0) - on_court_value(0.10, 1.0)
    assert top_gain > 1.2 * middle_gain


def test_on_court_value_scales_with_availability():
    assert on_court_value(0.15, available=0.5) == pytest.approx(on_court_value(0.15, available=1.0) / 2)


def test_on_court_value_scales_with_minutes():
    # A backup who plays as well as a starter for half the minutes helps half as much.
    assert on_court_value(0.15, 1.0, minutes_share=0.5) == pytest.approx(on_court_value(0.15, 1.0) / 2)


def test_same_play_is_worth_more_in_later_seasons():
    # The salary cap rises every year, so the price of good play does too.
    assert on_court_value(0.15, 1.0, years_ahead=3) > on_court_value(0.15, 1.0, years_ahead=1) > on_court_value(0.15, 1.0)


def test_player_injured_all_season_still_costs_his_salary():
    surplus = season_surplus(skill=0.20, available=0.0, salary=30 * M, fraction_left=1.0)
    assert surplus == pytest.approx(-30 * M)


def test_half_a_season_left_is_half_the_surplus():
    full = season_surplus(skill=0.18, available=1.0, salary=20 * M, fraction_left=1.0)
    half = season_surplus(skill=0.18, available=1.0, salary=20 * M, fraction_left=0.5)
    assert half == pytest.approx(full / 2)


def test_future_season_is_whole_and_finished_season_is_gone():
    today = date(2026, 12, 19)
    assert season_fraction_left(2027, today) == 1.0
    assert season_fraction_left(2025, today) == 0.0
    assert 0.0 < season_fraction_left(2026, today) < 1.0


def test_seasons_without_a_contract_are_left_out():
    by_season = surplus_by_season(
        skills=[0.15, 0.15, 0.15],
        availability=[1.0, 1.0, 1.0],
        salaries={2026: 10 * M, 2027: 10 * M},  # contract ends after 2027-28
        today=date(2026, 10, 1),
    )
    assert set(by_season) == {2026, 2027}
