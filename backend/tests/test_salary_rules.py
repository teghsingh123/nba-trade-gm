"""Tests for the salary matching rules (app/valuation/salary_rules.py)."""

from dataclasses import replace
from datetime import date

import pytest

from app.models import TeamDirection
from app.valuation.player import PlayerInputs
from app.valuation.salary_rules import (
    FIRST_APRON,
    SALARY_CAP,
    SECOND_APRON,
    fits_without_combining,
    matching_limit,
    max_incoming,
    salary_problem,
    trade_problems,
)
from app.valuation.skill import CURRENT_SEASON
from app.valuation.team_lens import TeamProfile

M = 1_000_000


def team(payroll: float) -> TeamProfile:
    return TeamProfile("AAA", TeamDirection.BUYING, payroll=int(payroll))


def players(*salaries: float) -> list[PlayerInputs]:
    return [
        PlayerInputs(i, f"Player {i}", None, 27, [0.1], [1.0], {CURRENT_SEASON: int(s)}) for i, s in enumerate(salaries)
    ]


@pytest.mark.parametrize("sends, limit", [(0, 0), (5, 10.25), (20, 29.096), (50, 62.75)])
def test_matching_limit_tiers(sends, limit):
    assert matching_limit(int(sends * M)) == pytest.approx(limit * M)


def test_sending_more_never_lowers_the_limit():
    limits = [matching_limit(s * M) for s in range(0, 70)]
    assert limits == sorted(limits)


def test_team_with_cap_room_can_take_a_player_for_nothing():
    under_the_cap = team(SALARY_CAP - 30 * M)
    assert salary_problem(under_the_cap, [], players(30 * M)) is None
    assert salary_problem(under_the_cap, [], players(31 * M)) is not None


def test_team_over_the_cap_cannot_take_a_player_for_nothing():
    assert "at most $0.0M" in salary_problem(team(190 * M), [], players(5 * M))


def test_giving_a_player_away_is_always_allowed_for_the_giver():
    assert salary_problem(team(230 * M), players(40 * M), []) is None


def test_matching_cannot_push_a_team_over_the_first_apron():
    # Under the first apron he could bring back $29M for $20M, but only $5M of room is left.
    assert max_incoming(FIRST_APRON - 5 * M, 20 * M) == 25 * M


def test_team_over_the_first_apron_cannot_take_back_more():
    over = team(FIRST_APRON + 5 * M)
    assert salary_problem(over, players(28 * M), players(28 * M)) is None
    assert salary_problem(over, players(28 * M), players(29 * M)) is not None


def test_second_apron_team_cannot_combine_salaries():
    over = team(SECOND_APRON + 10 * M)
    assert "second apron" in salary_problem(over, players(18 * M, 10 * M), players(25 * M))
    assert salary_problem(over, players(30 * M), players(18 * M, 10 * M)) is None


def test_team_that_drops_under_the_second_apron_may_combine():
    # Payroll is judged after the trade.
    assert salary_problem(team(SECOND_APRON + 2 * M), players(18 * M, 10 * M), players(25 * M)) is None


def test_fits_without_combining_uses_each_space_once():
    assert fits_without_combining([20, 10], [10, 20])
    assert not fits_without_combining([20, 10], [15, 15])


def test_draymond_for_garland_and_gordon_is_blocked():
    # The trade that showed why these rules matter: $27.7M for about $76M.
    warriors, clippers = team(219.8 * M), team(191.9 * M)
    [problem] = trade_problems(warriors, players(27.7 * M), clippers, players(42 * M, 34 * M))
    assert "at most $27.7M" in problem


def test_both_teams_are_checked():
    problems = trade_problems(team(190 * M), players(10 * M), team(190 * M), players(40 * M))
    assert len(problems) == 1  # the team taking $40M for $10M; the other one saves money


def test_a_new_rookie_extension_counts_as_its_average_for_the_team_getting_him():
    """Brandin Podziemski: $5.7M now, $19.3M on average."""
    [podziemski] = players(5.7 * M)
    podziemski = replace(podziemski, name="Podziemski", matching_salary=int(19.3 * M))
    over = team(FIRST_APRON + 5 * M)
    problem = salary_problem(over, players(10 * M), [podziemski])
    assert "Podziemski counts as $19.3M" in problem
    assert salary_problem(over, players(19.3 * M), [podziemski]) is None
    assert salary_problem(over, [podziemski], players(10 * M)) is not None  # sending him, he's still $5.7M
    assert salary_problem(over, [podziemski], players(5.7 * M)) is None


# --- players who have to wait ---------------------------------------------------

NEXT_YEAR = date(2027, 2, 10)


def test_a_player_who_just_signed_cannot_be_traded():
    [signed] = players(6 * M)
    signed = replace(signed, name="Signed", banned_until=NEXT_YEAR)
    [problem] = trade_problems(team(190 * M), [signed], team(190 * M), players(6 * M))
    assert "Signed" in problem and "February 10" in problem


def test_a_player_just_traded_for_cannot_be_combined():
    """Denver, Hachimura and Strawther for Porzingis."""
    hachimura, strawther = players(14 * M, 4.8 * M)
    hachimura = replace(hachimura, alone_until=NEXT_YEAR)
    denver = team(FIRST_APRON + 5 * M)
    assert salary_problem(denver, [hachimura, strawther], players(18.5 * M)) is not None
    assert salary_problem(denver, [replace(hachimura, alone_until=None), strawther], players(18.5 * M)) is None


def test_he_can_still_be_traded_when_his_salary_is_enough_alone():
    new, other = players(14 * M, 4.8 * M)
    new = replace(new, alone_until=NEXT_YEAR)
    assert salary_problem(team(FIRST_APRON + 5 * M), [new], players(14 * M)) is None
    assert salary_problem(team(FIRST_APRON + 5 * M), [new, other], players(13 * M, 4 * M)) is None
    assert salary_problem(team(190 * M), [new, other], players(20 * M)) is None  # under the apron, $14M brings back $23M
    assert salary_problem(team(SALARY_CAP - 20 * M), [new, other], players(30 * M)) is None  # cap room
