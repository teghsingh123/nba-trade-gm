"""Tests for the age curve.

These use made-up players, not the database, so they don't change when the
data is refreshed. Run from the backend folder:  uv run pytest
"""

from app.valuation.aging import FLOOR_SKILL, project_skill

def test_young_player_improves():
    skills = project_skill(0.10, 20, 3)
    assert skills[2] > skills[0]

def test_a_20_year_old_improves_more_than_a_23_year_old():
    at_20, at_23 = project_skill(0.12, 20, 3), project_skill(0.12, 23, 3)
    assert at_20[2] - at_20[0] > 1.5 * (at_23[2] - at_23[0])

def test_old_player_declines():
    skills = project_skill(0.25, 30, 4)
    assert skills[3] < skills[0]

def test_decline_speeds_up_in_the_late_30s():
    at_33 = project_skill(0.25, 33, 2)
    at_38 = project_skill(0.25, 38, 2)
    assert at_38[0] - at_38[1] > 2 * (at_33[0] - at_33[1])

def test_bad_player_never_goes_below_floor():
    skills = project_skill(0.02, 34, 3)
    assert skills[2] >= FLOOR_SKILL

