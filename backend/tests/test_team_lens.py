"""Tests for the team lens (app/valuation/team_lens.py): one player, different teams."""

from datetime import date

import pytest

from app.models import TeamDirection
from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON
from app.valuation.team_lens import BUYERS, TeamProfile, keep_value, player_value, value_to_team

M = 1_000_000
PRESEASON = date(2026, 10, 1)  # before the season, so every season counts in full

# An aging star on a short, big contract.
OLD_STAR = dict(skills=[0.17, 0.16, 0.15], availability=[1.0, 1.0, 1.0], salaries={2026: 45 * M, 2027: 45 * M})
# A solid but not star-level player on an expensive deal.
EXPENSIVE_STARTER = dict(skills=[0.12, 0.12], availability=[1.0, 1.0], salaries={2026: 30 * M, 2027: 30 * M})


def value_for(player: dict, team: TeamProfile) -> float:
    return value_to_team(player["skills"], player["availability"], player["salaries"], PRESEASON, team)


def test_contender_values_old_star_more_than_tanking_team():
    contending = TeamProfile("CON", TeamDirection.CONTENDING)
    tanking = TeamProfile("TNK", TeamDirection.TANKING)
    assert value_for(OLD_STAR, contending) > value_for(OLD_STAR, tanking)


def test_win_now_directions_value_old_star_more_the_more_win_now_they_are():
    # Ordered from "future" to "now": each should value the old star at least as much as the one before.
    order = [
        TeamDirection.TANKING,
        TeamDirection.REBUILDING,
        TeamDirection.SELLING,
        TeamDirection.RETOOLING,
        TeamDirection.BUYING,
        TeamDirection.CONTENDING,
        TeamDirection.ALL_IN,
    ]
    values = [value_for(OLD_STAR, TeamProfile("X", d)) for d in order]
    assert values == sorted(values)


def test_cutting_salary_team_values_expensive_player_less():
    normal = TeamProfile("A", TeamDirection.RETOOLING)
    cutting = TeamProfile("B", TeamDirection.RETOOLING, cutting_salary=True)
    assert value_for(EXPENSIVE_STARTER, cutting) < value_for(EXPENSIVE_STARTER, normal)


def test_star_hunting_team_values_a_star_more():
    normal = TeamProfile("A", TeamDirection.REBUILDING)
    hunting = TeamProfile("B", TeamDirection.REBUILDING, star_hunting=True)
    assert value_for(OLD_STAR, hunting) > value_for(OLD_STAR, normal)


def test_star_hunting_does_not_change_a_non_star():
    normal = TeamProfile("A", TeamDirection.REBUILDING)
    hunting = TeamProfile("B", TeamDirection.REBUILDING, star_hunting=True)
    assert value_for(EXPENSIVE_STARTER, hunting) == pytest.approx(value_for(EXPENSIVE_STARTER, normal))


def test_player_with_no_contract_is_worth_nothing():
    free_agent = dict(skills=[0.20, 0.20], availability=[1.0, 1.0], salaries={})
    assert value_for(free_agent, TeamProfile("X", TeamDirection.ALL_IN)) == 0.0


def test_seasons_after_the_contract_count_for_a_star_only():
    # The same two contract seasons, with and without later seasons to look forward to.
    team = TeamProfile("X", TeamDirection.CONTENDING)
    salaries = {2026: 40 * M, 2027: 40 * M}

    def value(skill: float, seasons: int) -> float:
        return value_to_team([skill] * seasons, [1.0] * seasons, salaries, PRESEASON, team)

    assert value(0.22, 4) > value(0.22, 2)
    assert value(0.12, 4) == pytest.approx(value(0.12, 2))


def test_keep_value_is_never_negative():
    assert keep_value(0.0, 3) == 0.0
    assert keep_value(200 * M, 3) > 0


def test_a_rebuilding_team_does_not_sell_its_star_at_a_big_discount():
    """Phoenix used to give up Devin Booker for about 70% of what a buyer would pay."""
    star = PlayerInputs(1, "Star", None, 30, [0.19] * 6, [0.8] * 6, {CURRENT_SEASON + i: 50 * M for i in range(3)}, 0.95)
    today = date(2026, 12, 22)
    market = max(player_value(star, buyer, today) for buyer in BUYERS)
    tanking = player_value(star, TeamProfile("TNK", TeamDirection.TANKING), today)
    assert market > 0
    assert tanking == pytest.approx(0.9 * market)
