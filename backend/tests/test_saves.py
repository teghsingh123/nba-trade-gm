"""Tests for putting a save's trades on top of the real league (app/saves.py)."""

from app.models import TeamDirection
from app.saves import move_picks, move_players
from app.valuation.picks import PickInputs
from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON
from app.valuation.team_lens import TeamProfile

M = 1_000_000
MEM, ORL = 1, 2


def two_teams() -> dict[int, TeamProfile]:
    return {
        MEM: TeamProfile("MEM", TeamDirection.BUYING, payroll=120 * M),
        ORL: TeamProfile("ORL", TeamDirection.BUYING, payroll=200 * M),
    }


def test_traded_player_takes_his_salary_to_the_new_team():
    teams = two_teams()
    players = {
        10: PlayerInputs(10, "Traded", ORL, 23, [0.1], [0.8], {CURRENT_SEASON: 10 * M}),
        11: PlayerInputs(11, "Stays", ORL, 23, [0.1], [0.8], {CURRENT_SEASON: 5 * M}),
    }
    move_players(players, teams, {10: MEM})
    assert (players[10].nba_team_id, players[11].nba_team_id) == (MEM, ORL)
    assert (teams[MEM].payroll, teams[ORL].payroll) == (130 * M, 190 * M)


def test_traded_pick_belongs_to_the_new_team():
    pick = PickInputs(50, 2029, 1, "MEM", MEM, tradable=True, guaranteed_to="MEM", market_value=20 * M)
    move_picks({50: pick}, two_teams(), {50: ORL})
    assert (pick.owner_team_id, pick.guaranteed_to) == (ORL, "ORL")
