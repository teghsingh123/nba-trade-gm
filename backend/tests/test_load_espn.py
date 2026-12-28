"""Moving players to the teams ESPN has them on."""

from datetime import date

import pytest

from app.models import Player
from scripts.load_espn import move_players

TODAY = date(2026, 12, 27)
TEAMS = {"MIL": 1, "POR": 2}


def player(name: str, team_id: int | None) -> Player:
    return Player(name=name, nba_team_id=team_id, joined_on=date(2025, 7, 7))


def test_a_traded_player_moves_and_cant_be_combined_for_two_months():
    trent = player("Gary Trent Jr.", TEAMS["MIL"])
    assert move_players([trent], TEAMS, {"POR": ["Gary Trent"]}, TODAY) == ["Gary Trent Jr.: MIL -> POR"]
    assert (trent.nba_team_id, trent.joined_on) == (TEAMS["POR"], TODAY)
    assert (trent.banned_until, trent.alone_until) == (None, date(2027, 2, 27))


def test_a_signed_free_agent_cant_be_traded_for_three_months():
    signed = player("Blake Wesley", None)
    move_players([signed], TEAMS, {"POR": ["Blake Wesley"]}, TODAY)
    assert signed.nba_team_id == TEAMS["POR"]
    assert signed.banned_until == date(2027, 3, 27)


def test_a_player_on_no_roster_becomes_a_free_agent():
    cut, kept = player("Kobe Bufkin", TEAMS["MIL"]), player("Damian Lillard", TEAMS["POR"])
    move_players([cut, kept], TEAMS, {"POR": ["Damian Lillard"]}, TODAY)
    assert cut.nba_team_id is None
    assert (kept.nba_team_id, kept.joined_on) == (TEAMS["POR"], date(2025, 7, 7))  # nothing changed


def test_stops_when_espn_has_mostly_strangers():
    known = player("Damian Lillard", TEAMS["POR"])
    with pytest.raises(ValueError):
        move_players([known], TEAMS, {"POR": ["Someone Else", "Damian Lillard"]}, TODAY)
    assert known.nba_team_id == TEAMS["POR"]
