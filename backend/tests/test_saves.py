"""Tests for putting a save's trades on top of the real league (app/saves.py)."""

from app.models import TeamDirection
from app.saves import PickMove, move_picks, move_players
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
    move_picks({50: pick}, two_teams(), {50: PickMove(MEM, ORL)})
    assert (pick.owner_team_id, pick.guaranteed_to) == (ORL, "ORL")


def test_a_protected_pick_is_sure_for_nobody_and_stays_put():
    pick = PickInputs(50, 2029, 1, "MEM", MEM, tradable=True, guaranteed_to="MEM", market_value=20 * M)
    move_picks({50: pick}, two_teams(), {50: PickMove(MEM, ORL, protected_top=5)})
    assert (pick.owner_team_id, pick.tradable, pick.guaranteed_to) == (ORL, False, None)
    assert "Top-5 protected: MEM keeps it" in pick.note


def test_swap_rights_tie_up_both_picks():
    theirs = PickInputs(50, 2029, 1, "MEM", MEM, tradable=True, guaranteed_to="MEM", market_value=20 * M)
    own = PickInputs(51, 2029, 1, "ORL", ORL, tradable=True, guaranteed_to="ORL", market_value=20 * M)
    move_picks({50: theirs, 51: own}, two_teams(), {50: PickMove(MEM, ORL, swap_pick_id=51)})
    assert not theirs.tradable and not own.tradable
    assert (theirs.guaranteed_to, own.guaranteed_to) == ("MEM", "ORL")  # each still ends up with a first


def test_the_worse_of_two_picks_leaves_each_team_sure_of_one():
    pick = PickInputs(50, 2029, 1, "MEM", MEM, tradable=True, guaranteed_to="MEM", market_value=20 * M)
    other = PickInputs(51, 2029, 1, "PHX", MEM, tradable=True, guaranteed_to="MEM", market_value=20 * M)
    move_picks({50: pick, 51: other}, two_teams(), {50: PickMove(MEM, ORL, pair_pick_id=51, pair_better=False)})
    assert not pick.tradable and not other.tradable
    assert (pick.guaranteed_to, other.guaranteed_to) == ("ORL", "MEM")
    assert pick.note.startswith("ORL gets the worse of this and the PHX 2029 first-round pick.")
