"""Tests for the small helpers in app/player_data.py."""

from datetime import date

import pytest

from app.models import TeamDirection
from app.player_data import just_joined, roster_strength, years_with_team
from app.valuation.aging import project_skill
from app.valuation.player import PlayerInputs
from app.valuation.team_lens import TeamProfile

M = 1_000_000
BIG = {2026: 20 * M, 2027: 21 * M, 2028: 22 * M}
SMALL = {2026: 9 * M, 2027: 9 * M, 2028: 9 * M}
AUGUST, LAST_SEASON = date(2026, 8, 20), date(2026, 2, 4)


def test_a_big_contract_since_the_summer_counts():
    assert just_joined(AUGUST, 2022, 30, BIG)
    assert not just_joined(LAST_SEASON, 2009, 3, BIG)
    assert not just_joined(None, 2020, 3, BIG)


def test_a_small_contract_does_not():
    """Like Kyle Anderson, signed by Golden State and traded the same season."""
    assert not just_joined(AUGUST, 2014, 30, SMALL)


def test_a_big_extension_counts():
    assert just_joined(None, 2023, 19, {2026: 6 * M, 2027: 19 * M, 2028: 21 * M})


def test_a_big_new_deal_with_his_old_team_counts():
    """Coby White: traded to Charlotte in February, then signed again in July."""
    assert just_joined(LAST_SEASON, 2019, 7, BIG, new_deal="re-signed")
    assert just_joined(None, 2020, 28, BIG, new_deal="extended")
    assert not just_joined(LAST_SEASON, 2019, 7, SMALL, new_deal="re-signed")


def test_this_years_draft_picks_count_whatever_they_are_paid():
    assert just_joined(None, 2026, 8, SMALL)


def test_an_old_roster_gets_worse_by_a_later_draft():
    def player(number: int, team: int, age: int) -> PlayerInputs:
        return PlayerInputs(number, "P", team, age, project_skill(0.15, age, 6), [0.8] * 6, SMALL)

    players = {1: player(1, 1, 35), 2: player(2, 2, 21)}
    teams = {1: TeamProfile("OLD", TeamDirection.BUYING), 2: TeamProfile("YNG", TeamDirection.BUYING)}
    now, later = roster_strength(players, teams), roster_strength(players, teams, 4)
    assert now[1] == pytest.approx(now[2])
    assert later[1] < now[1] and later[2] > now[2]
    assert roster_strength(players, teams, 20) == roster_strength(players, teams, 5)  # the last season we project


def test_years_with_his_team():
    assert years_with_team(None, 2012) == 14  # drafted by them and never left
    assert years_with_team(date(2018, 7, 6), 2012) == 8
    assert years_with_team(date(2024, 2, 1), 2013) == 3  # a midseason trade, during 2023-24
    assert years_with_team(None, None) == 0
