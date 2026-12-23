"""Tests for player and team options (expected_deal in app/valuation/team_lens.py)."""

from datetime import date

from app.models import ContractOption, TeamDirection
from app.valuation.explain import explain_player
from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON
from app.valuation.team_lens import TeamProfile, expected_deal, player_value

M = 1_000_000
TODAY = date(2026, 12, 23)
NEXT = CURRENT_SEASON + 1
TEAM = TeamProfile("CON", TeamDirection.CONTENDING)


def player(skill: float, salary: float, option: ContractOption | None = None, option_season: int = NEXT) -> PlayerInputs:
    """Two seasons at the same salary, the second one with the option."""
    return PlayerInputs(
        nba_player_id=1,
        name="Player",
        nba_team_id=None,
        age=27,
        skills=[skill] * 6,
        availability=[1.0] * 6,
        salaries={CURRENT_SEASON: int(salary), NEXT: int(salary)},
        options={option_season: option} if option else {},
    )


def value(p: PlayerInputs) -> float:
    return player_value(p, TEAM, TODAY)


def test_an_underpaid_player_opts_out_so_next_season_is_worth_nothing():
    free_to_go = player(0.14, 10 * M, ContractOption.PLAYER)
    assert expected_deal(free_to_go).opts_out == NEXT
    assert list(expected_deal(free_to_go).salaries) == [CURRENT_SEASON]
    assert 0 < value(free_to_go) < value(player(0.14, 10 * M))


def test_an_overpaid_player_stays_so_the_team_is_stuck_with_him():
    stuck = player(0.08, 30 * M, ContractOption.PLAYER)
    assert expected_deal(stuck).opts_out is None
    assert value(stuck) == value(player(0.08, 30 * M)) < 0


def test_a_star_already_paid_the_max_has_nothing_to_gain_by_leaving():
    assert expected_deal(player(0.25, 63 * M, ContractOption.PLAYER)).opts_out is None


def test_a_team_option_can_only_help_the_team():
    bad, good = (player(skill, 20 * M, ContractOption.TEAM) for skill in (0.07, 0.15))
    assert value(bad) > value(player(0.07, 20 * M))  # it drops the bad year
    assert value(good) == value(player(0.15, 20 * M))  # and keeps the good one


def test_an_option_for_this_season_is_already_settled():
    assert expected_deal(player(0.14, 10 * M, ContractOption.PLAYER, CURRENT_SEASON)).opts_out is None


def test_why_says_he_can_leave():
    reason = explain_player(player(0.14, 10 * M, ContractOption.PLAYER), TEAM, TODAY)
    assert any("can opt out of 2027-28" in fact for fact in reason.facts)
    assert not any("later seasons" in line.label for line in reason.lines)
