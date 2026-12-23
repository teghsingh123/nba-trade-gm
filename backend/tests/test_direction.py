"""Tests for working out a team's direction (app/valuation/direction.py), with made-up numbers."""

import pytest

from app.models import TeamDirection as D
from app.valuation.direction import core_age, expected_win_rate, team_direction
from app.valuation.player import PlayerInputs

LEAGUE = [80.0, 100.0, 120.0]


def player(pid: int, age: int, skill: float, minutes_share: float) -> PlayerInputs:
    return PlayerInputs(pid, f"P{pid}", 1, age, [skill] * 6, [0.76] * 6, {}, minutes_share)


@pytest.mark.parametrize(
    ("win_rate", "age", "expected"),
    [
        (0.70, 25, D.CONTENDING),
        (0.70, 31, D.ALL_IN),
        (0.52, 25, D.RETOOLING),
        (0.52, 28, D.BUYING),
        (0.52, 31, D.ALL_IN),
        (0.45, 28, D.RETOOLING),
        (0.35, 25, D.REBUILDING),
        (0.35, 28, D.SELLING),
        (0.20, 25, D.TANKING),
    ],
)
def test_direction_from_win_rate_and_age(win_rate, age, expected):
    assert team_direction(win_rate, age, has_own_next_first=True) is expected


def test_nobody_tanks_for_a_pick_they_do_not_have():
    assert team_direction(0.20, 25, has_own_next_first=False) is D.REBUILDING
    assert team_direction(0.20, 28, has_own_next_first=False) is D.SELLING


def test_core_age_follows_the_best_players():
    young_star, old_bench = player(1, 20, 0.20, 1.0), player(2, 36, 0.06, 0.2)
    assert core_age([young_star, old_bench]) < 21.5


def test_an_empty_roster_has_a_neutral_age():
    assert 26 < core_age([]) < 30


def test_the_record_counts_more_as_the_season_goes_on():
    """An average roster that wins every game."""
    rates = [expected_win_rate(wins, 0, 100.0, LEAGUE) for wins in (0, 5, 40)]
    assert rates[0] == pytest.approx(0.5)
    assert rates[0] < rates[1] < rates[2]
    assert rates[1] < 0.6  # 5-0 isn't proof yet


def test_a_better_roster_means_a_better_team():
    assert expected_win_rate(10, 10, 120.0, LEAGUE) > expected_win_rate(10, 10, 80.0, LEAGUE)
