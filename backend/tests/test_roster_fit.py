"""Roster fit: a player is worth more to a team that's thin at his position."""

from datetime import date

import pytest

from app.models import TeamDirection
from app.valuation.player import PlayerInputs
from app.valuation.roster_fit import Shift, play_value, set_roster_fit
from app.valuation.team_lens import TeamProfile, fit_value, player_value

PRESEASON = date(2026, 10, 1)
GUARDS, FORWARDS = 1, 2  # team ids: one has only guards, the other only forwards


def player(pid: int, team_id: int | None, position: str, skill: float = 0.12) -> PlayerInputs:
    return PlayerInputs(pid, f"P{pid}", team_id, 25, [skill] * 6, [1.0] * 6, {2026: 5_000_000, 2027: 5_000_000}, 0.8, position=position)


def league(extra: PlayerInputs) -> dict[int, TeamProfile]:
    players = [player(i, GUARDS, "G") for i in range(1, 9)] + [player(i, FORWARDS, "F") for i in range(11, 19)]
    teams = {
        GUARDS: TeamProfile("GGG", TeamDirection.BUYING),
        FORWARDS: TeamProfile("FFF", TeamDirection.BUYING),
    }
    set_roster_fit({p.nba_player_id: p for p in [*players, extra]}, teams)
    return teams


def test_best_players_get_the_minutes_first():
    assert play_value([Shift(1, 1.0, 30), Shift(2, 2.0, 30)], 48) == pytest.approx(30 * 2 + 18 * 1)


def test_guard_is_worth_more_to_the_team_without_guards():
    guard = player(99, None, "G")
    teams = league(guard)
    assert teams[GUARDS].fit[99] < 0 < teams[FORWARDS].fit[99]
    assert player_value(guard, teams[GUARDS], PRESEASON) < player_value(guard, teams[FORWARDS], PRESEASON)


def test_fit_averages_out_over_the_league():
    teams = league(player(99, None, "G-F"))
    assert sum(t.fit[99] for t in teams.values()) == pytest.approx(0)


def test_own_player_on_a_crowded_team_is_easier_to_give_up():
    guard = player(1, GUARDS, "G")
    teams = league(player(99, None, "F"))
    assert fit_value(guard, teams[GUARDS], PRESEASON) < 0


def test_no_fit_loaded_changes_nothing():
    assert fit_value(player(1, GUARDS, "G"), TeamProfile("AAA", TeamDirection.BUYING), PRESEASON) == 0


def test_player_without_a_position_is_left_out():
    assert 99 not in league(player(99, None, ""))[GUARDS].fit
