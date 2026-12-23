"""Tests for the team lens (app/valuation/team_lens.py): one player, different teams."""

from dataclasses import replace
from datetime import date

import pytest

from app.models import TeamDirection
from app.valuation.player import PlayerInputs
from app.valuation.team_lens import (
    TeamProfile,
    certainty,
    keep_value,
    player_price,
    player_value,
    resale_share,
    restricted_value,
    value_to_team,
)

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


@pytest.mark.parametrize(
    "age, years_ahead, expected",
    [
        (24, 5, 1.0),  # still only 29
        (30, 1, 1.0),
        (30, 2, 0.9),  # his first season at 32
        (30, 4, 0.7),
        (38, 0, 1.0),  # this season always counts in full
        (38, 2, 0.8),
    ],
)
def test_far_off_seasons_of_older_players_count_less(age, years_ahead, expected):
    assert certainty(age, years_ahead) == pytest.approx(expected)


def test_same_long_contract_is_worth_less_on_an_older_player():
    def star(age: int) -> PlayerInputs:
        salaries = {2026 + i: 50_000_000 for i in range(5)}
        return PlayerInputs(1, "Star", 1, age, [0.2] * 6, [0.76] * 6, salaries, 0.9)

    team = TeamProfile("AAA", TeamDirection.CONTENDING)
    today = date(2026, 10, 1)
    assert player_value(star(30), team, today) < player_value(star(24), team, today)


def test_player_coming_off_a_rookie_deal_keeps_some_value():
    # Same young starter on the same expiring contract. Only one team can match offers for him.
    def starter(restricted: bool) -> PlayerInputs:
        return PlayerInputs(1, "Young", 1, 23, [0.11] * 6, [0.77] * 6, {2026: 10 * M}, 0.8, restricted)

    team = TeamProfile("AAA", TeamDirection.BUYING)
    assert player_value(starter(True), team, PRESEASON) > player_value(starter(False), team, PRESEASON) + 5 * M


def test_young_star_is_a_bigger_bargain_because_his_max_is_lower():
    assert restricted_value(20 * M, 0) == pytest.approx(4 * M)  # a starter: just the 20% share
    assert restricted_value(61 * M, 0) == pytest.approx(0.2 * 41 * M + 0.6 * 20 * M)
    assert restricted_value(61 * M, 0) > keep_value(61 * M, 0)


def test_restricted_seasons_stop_after_a_second_contract():
    # Contract ends in 2026, so 2027 to 2030 count and 2031 doesn't.
    def value(seasons: int) -> float:
        team = TeamProfile("AAA", TeamDirection.BUYING)
        return value_to_team([0.11] * seasons, [0.77] * seasons, {2026: 10 * M}, PRESEASON, team, 0.8, True)

    assert value(5) > value(4)
    assert value(6) == pytest.approx(value(5))


def test_a_season_that_is_not_guaranteed_cannot_hurt_much():
    """Out for good, $20M a year, but only $3M of next season is guaranteed."""
    team = TeamProfile("ANY", TeamDirection.BUYING)
    salaries, summer = {2026: 20 * M, 2027: 20 * M}, date(2026, 9, 1)
    full = value_to_team([0.1] * 6, [0.0] * 6, salaries, summer, team)
    waivable = value_to_team([0.1] * 6, [0.0] * 6, salaries, summer, team, guaranteed={2027: 3 * M})
    assert waivable - full == pytest.approx(17 * M * team.cost_weight)


def test_a_good_player_is_kept_even_if_his_deal_is_not_guaranteed():
    team = TeamProfile("ANY", TeamDirection.BUYING)
    args = ([0.2] * 6, [0.76] * 6, {2026: 20 * M, 2027: 20 * M}, date(2026, 9, 1), team)
    assert value_to_team(*args, guaranteed={2027: 3 * M}) == value_to_team(*args)


@pytest.mark.parametrize("age, share", [(19, 1.0), (23, 1.0), (24, 0.85), (25, 0.7), (35, 0.7)])
def test_young_players_keep_their_full_price(age, share):
    assert resale_share(age) == share


def test_no_team_pays_much_more_than_the_going_rate_to_lose_a_bad_contract():
    """Sacramento added a lottery pick to get rid of Keegan Murray, whom others minded far less."""
    contract = {2026 + i: 30 * M for i in range(4)}
    player = PlayerInputs(1, "Bad Contract", 1, 28, [0.10] * 6, [0.8] * 6, contract)
    price = player_price(player, TeamProfile("TNK", TeamDirection.TANKING), PRESEASON)
    assert price.own < price.market < 0
    assert price.value == price.resale == pytest.approx(price.market / price.share)


def test_a_team_never_pays_to_lose_a_long_time_player():
    """Golden State was happy to give up Draymond Green, who has been there since 2012."""
    veteran = PlayerInputs(7, "Long-Timer", 1, 36, [0.06] * 6, [0.7] * 6, {2026: 28 * M})
    his_team = TeamProfile("GSW", TeamDirection.ALL_IN, long_time=frozenset({7}))
    assert player_value(veteran, his_team, PRESEASON) == 0
    assert player_value(veteran, TeamProfile("NOP", TeamDirection.ALL_IN), PRESEASON) < 0

    benched = replace(veteran, minutes_share=0.4)  # about 14 minutes a night
    assert player_value(benched, his_team, PRESEASON) < 0

    star = PlayerInputs(7, "Star", 1, 28, [0.2] * 6, [0.8] * 6, {2026: 28 * M})
    assert player_value(star, his_team, PRESEASON) == player_value(star, TeamProfile("X", TeamDirection.ALL_IN), PRESEASON)
